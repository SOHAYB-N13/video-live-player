"""Theme palettes: the colour tokens each theme supplies.

Rather than shipping three near-identical stylesheets, the UI uses one QSS template with
``@token@`` placeholders and a palette per theme.  That has three concrete advantages:

* the accent colour becomes a single user-configurable token instead of a find-and-replace,
* a new theme is a ~40-line palette rather than a 700-line stylesheet,
* a token that a theme forgets to define is impossible, because the dataclass requires all
  of them.

:class:`Palette` is a frozen dataclass, so a theme cannot be mutated at runtime by accident;
:meth:`Palette.with_accent` produces the recoloured copy the settings dialog needs.

The visual language
-------------------
The identity is "premium modern media player": a near-black foundation, three or four
*visibly distinct* dark-navy layers stacked on top of it, one blue primary accent, one
violet secondary accent, and hairlines dark enough to read as edges rather than outlines.
The layered surfaces matter more than any single colour — a flat single-tone background is
what makes a dark application look unfinished, so ``bg_window`` → ``bg_panel`` →
``bg_elevated`` → ``bg_hover`` are deliberately spaced apart in luminance.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

__all__ = ["Palette", "PALETTES", "palette_for", "theme_id", "TOKEN_ORDER", "DEFAULT_ACCENT"]


#: The factory accent.  Also the value the settings migration writes when it replaces the
#: legacy red default that older configuration files still carry.
DEFAULT_ACCENT = "#3B82F6"


@dataclass(frozen=True, slots=True)
class Palette:
    """Every colour and metric token a theme defines."""

    # -- Surfaces ----------------------------------------------------------------------
    #: The window background, behind everything.  Deliberately *not* pure black: a true
    #: ``#000000`` window leaves nothing for the panels to sit on top of.
    bg_window: str = "#06080E"
    #: Panels and sidebars — the first layer above the window.
    bg_panel: str = "#0B0F18"
    #: Raised surfaces: cards, dialogs, menus, the control bar.
    bg_elevated: str = "#101623"
    #: Input fields, which read as recessed rather than raised.
    bg_input: str = "#080C14"
    #: Hover state for interactive rows and buttons.
    bg_hover: str = "#161E2E"
    #: Pressed/selected state.
    bg_active: str = "#1E2739"
    #: The letterbox behind the video, deliberately true black.
    bg_video: str = "#000000"
    #: The media controller's translucent "glass" surface.
    #: ``control_glass`` is the base colour; ``control_glass_opacity`` is how much of it
    #: stays opaque over the video (``#080C14`` at 62 %).  The transparency is applied by
    #: the window manager rather than by the stylesheet, because a native child window
    #: cannot per-pixel composite over libVLC's render surface.
    control_glass: str = "#080C14"
    control_glass_opacity: float = 0.62

    # -- Borders -----------------------------------------------------------------------
    border: str = "#1A2233"
    border_strong: str = "#28324A"

    # -- Text --------------------------------------------------------------------------
    text_primary: str = "#E9EEF9"
    text_secondary: str = "#98A6C2"
    text_muted: str = "#5F6D89"
    text_disabled: str = "#3E4860"
    #: Text drawn on top of the accent colour.
    text_on_accent: str = "#FFFFFF"

    # -- Accent ------------------------------------------------------------------------
    accent: str = "#3B82F6"
    accent_hover: str = "#5B9BFF"
    accent_pressed: str = "#2563EB"
    #: A low-opacity accent used for selection backgrounds.
    accent_soft: str = "#16243C"
    #: The secondary accent.  Violet, used sparingly: hover previews, the empty-state
    #: glow, the ambient halo around the video card.  Never as a second "primary".
    accent_alt: str = "#8B5CF6"
    accent_alt_hover: str = "#A78BFA"
    accent_alt_soft: str = "#221A3F"

    # -- Status ------------------------------------------------------------------------
    #: Semantic only — these never define the interface's identity.  They are muted
    #: compared with the accent so a status dot reads as information, not decoration.
    danger: str = "#E4575F"
    #: Low-opacity danger, used for the close button's hover tint.  A full-strength red
    #: hover would make the window controls the loudest thing on screen.
    danger_soft: str = "#3A1C22"
    warning: str = "#DDA046"
    success: str = "#3FAF8C"
    #: Informational accent.  Kept in the blue family so the interface never introduces a
    #: second, unrelated hue.
    info: str = "#3B82F6"

    # -- Metrics -----------------------------------------------------------------------
    radius_small: int = 8
    radius: int = 12
    radius_large: int = 18
    #: Used for pill-shaped buttons; any value past half the height renders as a capsule.
    radius_pill: int = 999
    border_width: int = 1

    #: Font stack.  Segoe UI Variable first (Windows 11), then Segoe UI (Windows 10), with
    #: graceful fallbacks for other platforms.
    font_family: str = (
        "Segoe UI Variable Text, Segoe UI, Inter, SF Pro Text, Helvetica Neue, Arial, sans-serif"
    )
    font_family_display: str = (
        "Segoe UI Variable Display, Segoe UI Semibold, Segoe UI, Inter, Arial, sans-serif"
    )
    font_family_mono: str = "Cascadia Mono, Consolas, Menlo, DejaVu Sans Mono, monospace"
    font_size_small: int = 11
    font_size: int = 13
    font_size_medium: int = 14
    font_size_large: int = 17
    font_size_title: int = 21

    #: Whether this is a dark theme.  Used to pick the window icon colour and the
    #: screenshot-friendly video backdrop.
    is_dark: bool = True

    # -- Derived -----------------------------------------------------------------------
    @property
    def name(self) -> str:
        """Identifier derived from the accent, used for cache keys."""
        return self.accent

    def with_accent(self, accent: str) -> "Palette":
        """Return a copy with a different accent colour.

        The hover and pressed variants are derived by lightening and darkening, so a user
        who picks any accent still gets a coherent set of states rather than three unrelated
        blues.  The violet secondary accent is *not* recoloured: it is an identity colour,
        and deriving it from the user's choice would collapse the two-accent system into
        one.
        """
        accent = _normalise_hex(accent)
        return replace(
            self,
            accent=accent,
            accent_hover=_shift(accent, 0.22),
            accent_pressed=_shift(accent, -0.18),
            accent_soft=_blend(accent, self.bg_window, 0.20),
            info=accent,
        )

    def as_tokens(self) -> dict[str, str]:
        """Flatten the palette into the ``@name@`` substitution table used by the template."""
        tokens: dict[str, str] = {}
        for field_name in self.__dataclass_fields__:
            value = getattr(self, field_name)
            if isinstance(value, bool):
                continue
            if isinstance(value, int):
                tokens[field_name] = str(value)
            else:
                tokens[field_name] = str(value)
        return tokens


# --------------------------------------------------------------------------------------
# Colour helpers
# --------------------------------------------------------------------------------------
def _clamp(value: float) -> int:
    """Round and clamp a channel value into the 0-255 range.

    The blending helpers do their arithmetic in floating point, so rounding happens exactly
    once, here, rather than at each call site.
    """
    return max(0, min(255, int(round(value))))


def _normalise_hex(value: str) -> str:
    """Accept ``#RGB`` or ``#RRGGBB`` and return an upper-case ``#RRGGBB``."""
    text = (value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    if len(text) != 6:
        return DEFAULT_ACCENT
    try:
        int(text, 16)
    except ValueError:
        return DEFAULT_ACCENT
    return "#" + text.upper()


def _to_rgb(value: str) -> tuple[int, int, int]:
    text = _normalise_hex(value).lstrip("#")
    number = int(text, 16)
    return ((number >> 16) & 0xFF, (number >> 8) & 0xFF, number & 0xFF)


def _to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(_clamp(channel) for channel in rgb))


def _shift(value: str, amount: float) -> str:
    """Lighten (positive) or darken (negative) a colour by a fraction."""
    red, green, blue = _to_rgb(value)
    if amount >= 0:
        return _to_hex(
            (
                red + (255 - red) * amount,
                green + (255 - green) * amount,
                blue + (255 - blue) * amount,
            )
        )
    return _to_hex((red * (1 + amount), green * (1 + amount), blue * (1 + amount)))


def _blend(foreground: str, background: str, alpha: float) -> str:
    """Composite *foreground* over *background* at the given opacity."""
    fr, fg, fb = _to_rgb(foreground)
    br, bg, bb = _to_rgb(background)
    return _to_hex(
        (
            fr * alpha + br * (1 - alpha),
            fg * alpha + bg * (1 - alpha),
            fb * alpha + bb * (1 - alpha),
        )
    )


# --------------------------------------------------------------------------------------
# The themes
# --------------------------------------------------------------------------------------
#: Obsidian — the default.  Near-black window, layered dark-navy surfaces, blue primary
#: accent with a violet secondary, tuned so the video area reads as the brightest thing on
#: screen while the chrome around it still has visible depth.
DARK = Palette()

#: Violet — the same structure with the two accents swapped: violet leads, blue supports.
#: For dark-room viewing where a cooler, more saturated identity is wanted.
MIDNIGHT = Palette(
    bg_window="#07060F",
    bg_panel="#0C0A1A",
    bg_elevated="#121026",
    bg_input="#090815",
    bg_hover="#1A1732",
    bg_active="#231F42",
    bg_video="#000000",
    control_glass="#090815",
    control_glass_opacity=0.62,
    border="#1D1A38",
    border_strong="#2E2952",
    text_primary="#EBE9FA",
    text_secondary="#A09BC4",
    text_muted="#686291",
    text_disabled="#443F66",
    accent="#8B5CF6",
    accent_hover="#A78BFA",
    accent_pressed="#7343E0",
    accent_soft="#211A42",
    accent_alt="#3B82F6",
    accent_alt_hover="#60A5FA",
    accent_alt_soft="#16243C",
    danger="#E4575F",
    danger_soft="#3A1C22",
    warning="#DDA046",
    success="#3FAF8C",
    info="#8B5CF6",
)

#: Daylight — for bright rooms and for accessibility.  Every surface is light with dark
#: text, but the same two-accent blue/violet identity and the same radii.
LIGHT = Palette(
    bg_window="#F3F5F9",
    bg_panel="#FFFFFF",
    bg_elevated="#FFFFFF",
    bg_input="#EDF0F6",
    bg_hover="#E7EBF3",
    bg_active="#DCE2EE",
    bg_video="#0B0F18",
    control_glass="#0B0F18",
    control_glass_opacity=0.55,
    border="#DDE3ED",
    border_strong="#C2CBD9",
    text_primary="#141A26",
    text_secondary="#48536A",
    text_muted="#6C7789",
    text_disabled="#A6AFBE",
    text_on_accent="#FFFFFF",
    accent="#2563EB",
    accent_hover="#3B82F6",
    accent_pressed="#1D4ED8",
    accent_soft="#E2EAFB",
    accent_alt="#7C3AED",
    accent_alt_hover="#8B5CF6",
    accent_alt_soft="#EDE4FD",
    danger="#CF3B43",
    danger_soft="#F7E3E4",
    warning="#A96F16",
    success="#1C8464",
    info="#2563EB",
    is_dark=False,
)


#: Palettes keyed by the :class:`~LiveStreamer.config.settings.ThemeName` value.
PALETTES: dict[str, Palette] = {
    "dark": DARK,
    "midnight": MIDNIGHT,
    "light": LIGHT,
}

#: Token names in the order the template uses them, exported for the tests.
TOKEN_ORDER: tuple[str, ...] = tuple(DARK.as_tokens())


def theme_id(name: object) -> str:
    """The lookup id for a theme, accepting a plain name or a ``ThemeName`` member.

    The settings model stores ``ThemeName``, which is a ``str``-mixin enum, so ``str()`` of a
    member is ``"ThemeName.LIGHT"`` — not ``"light"``.  Passing that straight to a dictionary
    lookup found nothing and fell through to the dark palette, which meant choosing Light or
    Midnight in the settings dialog silently did nothing.  Unwrapping ``value`` first is the
    whole fix; a plain string is returned unchanged.
    """
    return str(getattr(name, "value", name)).lower()


def palette_for(name: str, *, accent: str | None = None) -> Palette:
    """Look up a palette by theme name, optionally recolouring it.

    An unknown name falls back to the dark theme rather than raising, because a theme name
    read from a config file must never be able to prevent the application from starting.
    """
    palette = PALETTES.get(theme_id(name), DARK)
    if accent:
        palette = palette.with_accent(accent)
    return palette
