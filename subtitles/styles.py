"""Subtitle styling: presets, colour conversion and ASS style generation.

Two styling mechanisms are used together, and the split matters:

**libVLC instance options** (``--freetype-*``) style *embedded* subtitle tracks.  They are
applied when the subtitle renderer is created, so they cannot be changed mid-playback.

**Generated ASS files** style *external* subtitles.  ASS is expressive enough to control
vertical placement, background boxes and per-cue positioning — none of which libVLC exposes
as an option — while still being rendered natively by libass inside libVLC.  No HTML or Qt
overlay is involved anywhere.

This module owns both paths so that the rest of the application deals in one vocabulary
(the :class:`~LiveStreamer.config.settings.SubtitleSettings` model) regardless of which
mechanism ends up being used.
"""

from __future__ import annotations

import dataclasses
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable, Iterator

from LiveStreamer.i18n import t
from LiveStreamer.subtitles.parser import SubtitleStyleDefinition

__all__ = [
    "StylePreset",
    "STYLE_PRESETS",
    "hex_to_ass_colour",
    "hex_to_decimal_rgb",
    "alignment_to_ass",
    "build_ass_style",
    "apply_preset",
    "build_vlc_options",
    "describe_active_style",
    "freetype_rel_fontsize",
    "abs_fontsize",
]

logger = logging.getLogger(__name__)


class StylePreset(str, Enum):
    """Named style presets offered in the settings dialog."""

    CINEMA = "cinema"
    BROADCAST = "broadcast"
    MINIMAL = "minimal"
    HIGH_CONTRAST = "high_contrast"
    ACCESSIBILITY = "accessibility"
    KARAOKE = "karaoke"

    @property
    def label(self) -> str:
        """The preset's menu label, in the active interface language."""
        return t(f"preset.{self.value}")


@dataclass(frozen=True, slots=True)
class StylePresetValues:
    """The concrete style values a preset expands to.

    The class is deliberately **iterable**, yielding ``(field, value)`` pairs, because the
    natural way to use it is ``dict(values)`` — to feed ``model_copy(update=…)`` when
    re-styling a live session, or to build a settings patch.  Without ``__iter__`` that
    raises ``TypeError: 'StylePresetValues' object is not iterable``, which is exactly the
    defect that made every style preset silently do nothing.

    Note the field names are the *preset's* vocabulary, not
    :class:`~LiveStreamer.config.settings.SubtitleSettings`': ``bold`` is a bool here while
    the model stores ``font_weight``.  Use :func:`apply_preset` to get a model-shaped
    mapping; iterate this class only when the caller genuinely wants the raw preset fields.
    """

    font_family: str = "Segoe UI"
    font_size: int = 28
    bold: bool = True
    text_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_thickness: int = 2
    shadow_thickness: int = 1
    background_enabled: bool = False
    background_color: str = "#000000"
    background_opacity: float = 0.45
    margin_vertical: int = 28

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yield ``(field_name, value)`` pairs in declaration order."""
        for field in dataclasses.fields(self):
            yield field.name, getattr(self, field.name)


#: The "cinema style" the brief specifies as the default: white text, black outline,
#: bottom centre.  The other presets are variations a user can reach in one click.
STYLE_PRESETS: dict[StylePreset, StylePresetValues] = {
    StylePreset.CINEMA: StylePresetValues(),
    StylePreset.BROADCAST: StylePresetValues(
        font_size=30,
        outline_thickness=3,
        shadow_thickness=2,
        margin_vertical=34,
    ),
    StylePreset.MINIMAL: StylePresetValues(
        font_size=26,
        bold=False,
        outline_thickness=1,
        shadow_thickness=0,
        margin_vertical=22,
    ),
    StylePreset.HIGH_CONTRAST: StylePresetValues(
        font_size=30,
        text_color="#FFE94A",
        outline_color="#000000",
        outline_thickness=4,
        shadow_thickness=0,
        background_enabled=True,
        background_opacity=0.7,
        margin_vertical=30,
    ),
    StylePreset.ACCESSIBILITY: StylePresetValues(
        font_size=38,
        text_color="#FFFFFF",
        outline_color="#000000",
        outline_thickness=3,
        shadow_thickness=0,
        background_enabled=True,
        background_color="#101010",
        background_opacity=0.85,
        margin_vertical=44,
    ),
    StylePreset.KARAOKE: StylePresetValues(
        font_size=36,
        text_color="#FFFFFF",
        outline_color="#101010",
        outline_thickness=4,
        shadow_thickness=2,
        margin_vertical=40,
    ),
}


# --------------------------------------------------------------------------------------
# Colour conversion
# --------------------------------------------------------------------------------------
def _parse_hex_colour(value: str) -> tuple[int, int, int]:
    """Parse ``"#RGB"`` or ``"#RRGGBB"`` into an ``(r, g, b)`` tuple."""
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    try:
        number = int(text, 16)
    except ValueError:
        logger.warning("invalid colour %r, falling back to white", value)
        return (255, 255, 255)
    return ((number >> 16) & 0xFF, (number >> 8) & 0xFF, number & 0xFF)


def hex_to_ass_colour(value: str, *, alpha: int = 0) -> str:
    """Convert a hex colour to ASS's ``&HAABBGGRR`` form.

    ASS stores colours byte-reversed (blue first) and inverted-alpha (``00`` is opaque), so
    a naive hex pass-through produces the wrong colour — a mistake that shows up as red text
    where blue was requested.
    """
    red, green, blue = _parse_hex_colour(value)
    return f"&H{max(0, min(255, alpha)):02X}{blue:02X}{green:02X}{red:02X}"


def hex_to_decimal_rgb(value: str) -> int:
    """Convert a hex colour to the decimal integer libVLC's freetype module expects."""
    red, green, blue = _parse_hex_colour(value)
    return (red << 16) | (green << 8) | blue


# --------------------------------------------------------------------------------------
# Alignment
# --------------------------------------------------------------------------------------
#: ASS uses a numeric keypad layout for alignment:
#: ``7 8 9`` top, ``4 5 6`` middle, ``1 2 3`` bottom, with 1/4/7 left, 2/5/8 centre,
#: 3/6/9 right.
_ASS_ALIGNMENT = {
    ("top", "left"): 7,
    ("top", "center"): 8,
    ("top", "right"): 9,
    ("middle", "left"): 4,
    ("middle", "center"): 5,
    ("middle", "right"): 6,
    ("bottom", "left"): 1,
    ("bottom", "center"): 2,
    ("bottom", "right"): 3,
}


def alignment_to_ass(vertical: str, horizontal: str = "center") -> int:
    """Map a vertical/horizontal placement onto the ASS alignment number.

    This is how the "Position" control in the settings dialog is honoured: libVLC has no
    option for vertical subtitle placement, but ASS does.
    """
    vertical_key = str(vertical).lower()
    horizontal_key = str(horizontal).lower()
    if vertical_key not in ("top", "middle", "bottom"):
        vertical_key = "bottom"
    if horizontal_key not in ("left", "center", "right"):
        horizontal_key = "center"
    return _ASS_ALIGNMENT[(vertical_key, horizontal_key)]


# --------------------------------------------------------------------------------------
# Style construction
# --------------------------------------------------------------------------------------
def _setting(settings: Any, name: str, fallback: Any) -> Any:
    """Read a settings attribute tolerantly, for callers passing plain objects or dicts."""
    if settings is None:
        return fallback
    if isinstance(settings, dict):
        return settings.get(name, fallback)
    value = getattr(settings, name, fallback)
    return fallback if value is None else value


def build_ass_style(
    settings: Any,
    *,
    alignment_override: str | None = None,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> SubtitleStyleDefinition:
    """Translate :class:`SubtitleSettings` into an ASS style definition.

    Parameters
    ----------
    settings:
        A :class:`~LiveStreamer.config.settings.SubtitleSettings` instance (or any object
        exposing the same attributes).
    alignment_override:
        Force a vertical placement, used by the on-the-fly position menu.
    play_res_x, play_res_y:
        Script resolution the style is authored against.  **These must match the real video
        dimensions**, because libass scales the whole script canvas to fit the video: if the
        canvas is 16:9 while the video is wider (most cinema releases are ~2.2:1), libass
        letterboxes the canvas and shrinks the text with it — which is what made subtitles
        appear microscopically small on widescreen content.  ``font_size`` below is expressed
        against a 1080-tall reference and scaled to *play_res_y*.
    """
    font_family = _setting(settings, "font_family", "Segoe UI")
    font_size = int(_setting(settings, "font_size", 28))
    text_color = _setting(settings, "text_color", "#FFFFFF")
    outline_color = _setting(settings, "outline_color", "#000000")
    outline_thickness = int(_setting(settings, "outline_thickness", 2))
    shadow_thickness = int(_setting(settings, "shadow_thickness", 1))
    background_enabled = bool(_setting(settings, "background_enabled", False))
    background_color = _setting(settings, "background_color", "#000000")
    background_opacity = float(_setting(settings, "background_opacity", 0.45))
    margin_vertical = int(_setting(settings, "margin_vertical", 28))
    margin_horizontal = int(_setting(settings, "margin_horizontal", 24))
    bold_setting = _setting(settings, "font_weight", "bold")
    vertical = alignment_override or _setting(settings, "alignment", "bottom")
    vertical = str(getattr(vertical, "value", vertical))

    # The size is authored against a 1080-tall reference and scaled to the script height, so
    # a cue stays the same fraction of the picture whatever the resolution.  The script height
    # must be the video's own height for this to hold — see the docstring above.
    scaled_size = max(8, round(font_size * (play_res_y / 1080.0)))

    # ASS alpha is inverted: 00 is fully opaque, FF fully transparent.
    background_alpha = 0
    if background_enabled:
        background_alpha = max(0, min(255, round((1.0 - background_opacity) * 255)))

    # A background box is border_style 3; an outline with no box is border_style 1.
    border_style = 3 if background_enabled else 1

    return SubtitleStyleDefinition(
        name="LiveStreamer",
        font_name=font_family,
        font_size=scaled_size,
        primary_colour=hex_to_ass_colour(text_color, alpha=0),
        secondary_colour=hex_to_ass_colour("#FFFFFF", alpha=0),
        outline_colour=hex_to_ass_colour(outline_color, alpha=0),
        back_colour=hex_to_ass_colour(background_color, alpha=background_alpha),
        bold=-1 if str(getattr(bold_setting, "value", bold_setting)) == "bold" else 0,
        italic=0,
        underline=0,
        strike_out=0,
        border_style=border_style,
        outline=float(max(0, outline_thickness)),
        shadow=float(max(0, shadow_thickness)),
        alignment=alignment_to_ass(vertical),
        margin_l=margin_horizontal,
        margin_r=margin_horizontal,
        margin_v=margin_vertical,
        encoding=1,  # 1 = default; 134 would force GB2312, 178 forces UTF-8 in some tools
    )


#: Fields a preset owns.  A preset is a *starting point*: any of these the user has already
#: set by hand must survive the preset being applied on top.
PRESET_FIELDS: tuple[str, ...] = (
    "font_family",
    "font_size",
    "font_weight",
    "text_color",
    "outline_color",
    "outline_thickness",
    "shadow_thickness",
    "background_enabled",
    "background_color",
    "background_opacity",
    "margin_vertical",
)


def apply_preset(
    settings: Any,
    preset: StylePreset,
    *,
    keep: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Return the settings fields that *preset* would set.

    Returned as a dictionary rather than by mutating *settings* so the caller (the settings
    dialog) decides when to commit the change.

    *keep* names fields that must **not** be overwritten by the preset.  This exists because a
    preset is a preset, not a reset: if the user has picked a subtitle colour by hand, then
    applying "Cinema" must not silently repaint it white.  Without that carve-out the colour
    control looks broken — the user sets red, clicks a style, and gets white back with no
    indication why.  The settings dialog, which *is* deliberately resetting every field from
    the preset, simply passes no *keep*.
    """
    values = STYLE_PRESETS.get(preset)
    if values is None:
        return {}

    expanded: dict[str, Any] = {
        "font_family": values.font_family,
        "font_size": values.font_size,
        "font_weight": "bold" if values.bold else "normal",
        "text_color": values.text_color,
        "outline_color": values.outline_color,
        "outline_thickness": values.outline_thickness,
        "shadow_thickness": values.shadow_thickness,
        "background_enabled": values.background_enabled,
        "background_color": values.background_color,
        "background_opacity": values.background_opacity,
        "margin_vertical": values.margin_vertical,
    }

    for field in keep or ():
        if field in PRESET_FIELDS:
            expanded.pop(field, None)
    return expanded


def explicit_appearance_fields(settings: Any) -> set[str]:
    """Fields in *settings* whose value differs from the factory default.

    Used to decide what a preset must leave alone.  Comparing against the model defaults
    rather than against a hard-coded list means a newly customised field is honoured
    automatically, with no second place to keep in step.
    """
    try:
        from LiveStreamer.config.settings import SubtitleSettings

        baseline = SubtitleSettings()
    except Exception:  # noqa: BLE001 - the subsystem is usable without the config tree
        return set()

    changed: set[str] = set()
    for field in PRESET_FIELDS:
        if not hasattr(settings, field):
            continue
        current = getattr(settings, field)
        default = getattr(baseline, field, None)
        current_value = getattr(current, "value", current)
        default_value = getattr(default, "value", default)
        if current_value != default_value:
            changed.add(field)
    return changed


def detect_preset(settings: Any) -> StylePreset | None:
    """Identify which preset *settings* currently matches, if any.

    Lets the dialog show the right selection when it opens instead of always defaulting to
    "Cinema".
    """
    for preset, values in STYLE_PRESETS.items():
        if (
            _setting(settings, "font_size", None) == values.font_size
            and _setting(settings, "outline_thickness", None) == values.outline_thickness
            and str(_setting(settings, "text_color", "")).upper() == values.text_color.upper()
            and bool(_setting(settings, "background_enabled", None))
            == values.background_enabled
        ):
            return preset
    return None


# --------------------------------------------------------------------------------------
# libVLC options
# --------------------------------------------------------------------------------------
#: The model's default ``font_size`` (28) anchored onto libVLC's "Normal" preset (16).
#: 28 × 16 = 448 — see :func:`freetype_rel_fontsize`.
_REL_FONTSIZE_ANCHOR: int = 448


def freetype_rel_fontsize(font_size: int) -> int:
    """Translate a model ``font_size`` into libVLC's ``--freetype-rel-fontsize``.

    Measured against the VLC 3.0.23 source (``modules/text_renderer/freetype/
    freetype.c`` + ``platform_fonts.c``): the rendered pixel size is
    ``video_height * (100 / rel) / 100`` — i.e. the option value is the **divisor of
    the video height**, so a *larger* value produces *smaller* text.  libVLC's own
    presets are 20 (Smaller), 18 (Small), 16 (Normal), 12 (Large), 6 (Larger); the
    choice list is UI metadata only and any positive integer is honoured.

    The mapping is therefore inverse-proportional, anchored so the default
    ``font_size`` of 28 lands exactly on 16 ("Normal"):

    =========  ======  ==========================
    font_size  rel     rendered (fraction of h)
    =========  ======  ==========================
    22         20      5.0 %  (Smaller)
    28         16      6.25 % (Normal — default)
    36         12      8.3 %  (Large)
    96         5       20 %
    =========  ======  ==========================

    The old ``round(font_size * 0.7)`` mapping was inverted: it sent the default 28 to
    20 ("Smaller") and made *raising* the size render *smaller* text.
    """
    try:
        size = int(font_size)
    except (TypeError, ValueError):
        size = 28
    if size < 1:
        size = 1
    return max(4, min(64, round(_REL_FONTSIZE_ANCHOR / size)))


#: Anchor mapping for the absolute pixel size.  ``font_size=28`` (the model's default)
#: lands on ``48`` px, which is what the player renders at on a 1080p source with
#: ``rel=16`` (≈6.25 % of the picture height).  The two paths therefore agree at the
#: reference resolution, but the absolute value stays put when an embedded cue declares
#: its own (small) ``Fontsize`` — see :func:`build_vlc_options` for why that matters.
_ABS_FONTSIZE_ANCHOR_PX: int = 48
_ABS_FONTSIZE_ANCHOR_MODEL: int = 28


def abs_fontsize(font_size: int) -> int:
    """Translate ``font_size`` into libVLC's ``--freetype-fontsize`` (pixels).

    Linear in ``font_size``, anchored so the default (``28``) lands at ``48`` px and
    the slider stays meaningful across the full model range (``8…96`` →
    ``14…164`` px).  Returns a hard floor of ``14`` so a stray low value cannot
    collapse the cue to nothing.  Mirrors
    :meth:`SubtitleSettings._abs_fontsize` for the test path that bypasses the model.
    """
    try:
        size = int(font_size)
    except (TypeError, ValueError):
        size = _ABS_FONTSIZE_ANCHOR_MODEL
    if size < 1:
        size = 1
    scale = _ABS_FONTSIZE_ANCHOR_PX / float(_ABS_FONTSIZE_ANCHOR_MODEL)
    return max(14, min(164, round(size * scale)))


def build_vlc_options(settings: Any, *, alignment_override: str | None = None) -> list[str]:
    """Build the libVLC instance options that style embedded subtitle tracks.

    Delegates to the settings model when available (which owns the canonical translation)
    and falls back to a local implementation for plain objects, so the subtitle subsystem
    works in tests without the full configuration tree.
    """
    if settings is None:
        return []

    to_options = getattr(settings, "to_vlc_options", None)
    if callable(to_options):
        options = list(to_options())

        # Vertical placement cannot be expressed as a libVLC option, so for anything other
        # than the default bottom position the margin is adjusted to approximate it and the
        # UI is expected to prefer the generated-ASS path for exact control.
        vertical = str(
            getattr(
                alignment_override if alignment_override is not None else _setting(settings, "alignment", "bottom"),
                "value",
                alignment_override if alignment_override is not None else _setting(settings, "alignment", "bottom"),
            )
        )
        if vertical == "middle":
            options = [opt for opt in options if not opt.startswith("--sub-margin=")]
            options.append("--sub-margin=180")
        elif vertical == "top":
            options = [opt for opt in options if not opt.startswith("--sub-margin=")]
            options.append("--sub-margin=320")
        return options

    return [
        "--sub-text-scale=100",
        f"--freetype-font={_setting(settings, 'font_family', 'Segoe UI')}",
        # ``--freetype-fontsize`` (absolute pixels) is checked *before* the rel-size branch
        # inside VLC's ``ConvertToLiveSize``, so it pins the rendered cue height even when
        # an embedded cue declares its own (small) ``Fontsize``.  Without this, an embedded
        # MKV/ASS track collapses the cue to a microscopic size that ``rel-fontsize`` alone
        # cannot fix.  Anchored to 48 px at ``font_size=28`` (the model's default), the
        # mapping lives in :meth:`SubtitleSettings._abs_fontsize`.
        f"--freetype-fontsize={abs_fontsize(_setting(settings, 'font_size', 28))}",
        f"--freetype-rel-fontsize={freetype_rel_fontsize(_setting(settings, 'font_size', 28))}",
        f"--freetype-color={hex_to_decimal_rgb(_setting(settings, 'text_color', '#FFFFFF'))}",
        f"--freetype-outline-color={hex_to_decimal_rgb(_setting(settings, 'outline_color', '#000000'))}",
        f"--freetype-outline-thickness={int(_setting(settings, 'outline_thickness', 2))}",
        f"--sub-margin={int(_setting(settings, 'margin_vertical', 28))}",
    ]


def describe_active_style(settings: Any) -> str:
    """One-line human summary of the current subtitle style, for the status bar."""
    if settings is None:
        return "default"
    preset = detect_preset(settings)
    if preset is not None:
        return preset.label
    family = _setting(settings, "font_family", "Segoe UI")
    size = _setting(settings, "font_size", 28)
    return f"{family} {size}pt"
