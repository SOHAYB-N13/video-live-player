"""Typed, validated configuration models.

The settings tree is modelled with Pydantic so that every value written to disk is
validated on load and on save.  Each section maps to a nested object inside the
JSON configuration file, which keeps the file human-editable while guaranteeing
that the application never runs with a malformed configuration.

Design notes
------------
* All models are frozen-by-convention snapshots: mutating them is allowed, but the
  authoritative owner is :class:`~LiveStreamer.config.manager.ConfigManager`, which
  is responsible for persisting changes.
* Defaults are chosen to match the "premium player" experience: hardware decoding
  enabled, a generous network cache, cinema-style subtitles, dark theme.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# --------------------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------------------
class ThemeName(str, Enum):
    """Available UI themes."""

    DARK = "dark"
    MIDNIGHT = "midnight"
    LIGHT = "light"


class HardwareAcceleration(str, Enum):
    """libVLC hardware decoding modes."""

    DISABLED = "disabled"
    AUTO = "auto"
    DXVA2 = "dxva2"
    D3D11VA = "d3d11va"
    NVDEC = "nvdec"
    VAAPI = "vaapi"
    VIDEOTOOLBOX = "videotoolbox"


class LogLevel(str, Enum):
    """Supported logging levels."""

    TRACE = "TRACE"
    DEBUG = "DEBUG"
    INFO = "INFO"
    SUCCESS = "SUCCESS"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class FontWeight(str, Enum):
    """Subtitle font weight options."""

    NORMAL = "normal"
    BOLD = "bold"


class SubtitleAlignment(str, Enum):
    """Vertical placement of the subtitle overlay."""

    TOP = "top"
    MIDDLE = "middle"
    BOTTOM = "bottom"


class RTSPTransport(str, Enum):
    """RTSP transport protocol preference."""

    AUTO = "auto"
    TCP = "tcp"
    UDP = "udp"


# --------------------------------------------------------------------------------------
# Section models
# --------------------------------------------------------------------------------------
class PlaybackSettings(BaseModel):
    """Everything that influences how the media engine plays a stream."""

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    volume: Annotated[int, Field(ge=0, le=100)] = 80
    muted: bool = False
    speed: Annotated[float, Field(ge=0.25, le=4.0)] = 1.0
    autoplay: bool = True
    seek_step_seconds: Annotated[int, Field(ge=1, le=120)] = 10
    seek_step_long_seconds: Annotated[int, Field(ge=5, le=600)] = 60
    hardware_acceleration: HardwareAcceleration = HardwareAcceleration.AUTO
    buffer_size_ms: Annotated[int, Field(ge=0, le=60_000)] = 3000
    network_caching_ms: Annotated[int, Field(ge=0, le=60_000)] = 1500
    file_caching_ms: Annotated[int, Field(ge=0, le=60_000)] = 300
    low_latency: bool = False
    drop_late_frames: bool = True
    audio_passthrough: bool = False
    audio_output_gain: Annotated[float, Field(ge=0.0, le=4.0)] = 1.0
    replay_gain_mode: Literal["none", "track", "album"] = "none"
    rtsp_transport: RTSPTransport = RTSPTransport.AUTO
    loop_single: bool = False
    loop_playlist: bool = False
    start_muted_if_silent_audio: bool = False
    equalizer_preset: str = "flat"

    @field_validator("speed")
    @classmethod
    def _normalise_speed(cls, value: float) -> float:
        return round(value, 3)


class SubtitleSettings(BaseModel):
    """Native libVLC subtitle rendering preferences.

    libVLC renders subtitles inside the video surface (no HTML/Qt overlay), which is
    required for correct behaviour during seeking, fullscreen transitions and
    hardware accelerated rendering.
    """

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    enabled: bool = True
    auto_load_external: bool = True
    preferred_languages: list[str] = Field(
        default_factory=lambda: ["fa", "per", "fas", "en", "eng"]
    )
    directory_scan_depth: Annotated[int, Field(ge=0, le=4)] = 1
    font_family: str = "Segoe UI"
    font_size: Annotated[int, Field(ge=8, le=96)] = 28
    font_weight: FontWeight = FontWeight.BOLD
    text_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_thickness: Annotated[int, Field(ge=0, le=8)] = 2
    shadow_thickness: Annotated[int, Field(ge=0, le=8)] = 1
    background_enabled: bool = False
    background_color: str = "#000000"
    background_opacity: Annotated[float, Field(ge=0.0, le=1.0)] = 0.45
    alignment: SubtitleAlignment = SubtitleAlignment.BOTTOM
    margin_vertical: Annotated[int, Field(ge=0, le=200)] = 28
    margin_horizontal: Annotated[int, Field(ge=0, le=200)] = 24
    delay_ms: Annotated[int, Field(ge=-600_000, le=600_000)] = 0
    forced_only: bool = False
    # -- Right-to-left handling --------------------------------------------------------
    # These three flags control the *preprocessing fallback* in
    # LiveStreamer.subtitles.rtl, not the encoding repair (which always runs).
    #
    # Official libVLC builds link FreeType against HarfBuzz and FriBidi, so they already
    # shape Arabic script and apply bidirectional reordering correctly.  Re-doing that work
    # in Python and handing the result to libVLC would process the text twice.
    #
    # Consequently ``arabic_shaping`` and ``force_rtl`` default to False: the native path is
    # preferred, exactly as the brief requires.  They are switched on only for libVLC builds
    # that lack those libraries, where the symptoms are unjoined letters and reversed text.
    rtl_autodetect: bool = True
    force_rtl: bool = False
    arabic_shaping: bool = False
    use_ass_styling: bool = True

    @field_validator("text_color", "outline_color", "background_color")
    @classmethod
    def _validate_hex_colour(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("#") or len(value) not in (4, 7):
            raise ValueError(f"colour must be a #RGB or #RRGGBB value, got {value!r}")
        int(value[1:], 16)  # raises ValueError when not hexadecimal
        return value.upper()

    @field_validator("preferred_languages", mode="before")
    @classmethod
    def _repair_preferred_languages(cls, value: Any) -> list[str]:
        """Normalise *value* into a flat list of language codes.

        This exists because the field can arrive **already flattened once too often**: a
        settings file written by a buggy round-trip holds ``["['fa'", "'per'", ...]`` — that is,
        the ``repr`` of the original list split on its commas.  Pydantic accepts that happily
        (it is a ``list[str]``), the settings dialog joins it back into a string, splits it
        again, and writes the identical corruption — so the defect was self-perpetuating and a
        user could never escape it.

        The consequence was not cosmetic: the language codes are what rank subtitle tracks for
        auto-selection, so garbage here means automatic track choice silently stops working.
        Repairing on load heals every existing config, whatever path wrote it.
        """
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, (list, tuple, set)):
            return []

        codes: list[str] = []
        for entry in value:
            text = str(entry)
            # Strip the debris a double-flattening leaves behind, then split any inner list
            # back into individual codes.
            text = text.strip().strip("[]")
            for part in text.split(","):
                code = part.strip().strip("'\"").strip().lower()
                if code:
                    codes.append(code)
        return codes

    def to_vlc_options(self, surface_width: int | None = None) -> list[str]:
        """Translate the style model into libVLC ``--sub-*`` / ``--freetype-*`` options.

        These are *instance* options: libVLC reads them when the subtitle renderer is
        instantiated, so a style change takes effect the next time a stream is opened.

        Option names are **verified against the bundled libVLC 3.0.23**, because several
        plausible-looking names are rejected by the real engine and an invalid option makes
        ``libvlc_new`` return ``NULL`` — i.e. the whole player fails to start, not just the
        styling.  Measured on this build:

        * ``--sub-align`` does **not** exist; the horizontal alignment option is
          ``--subsdec-align``, taking the words ``center`` / ``left`` / ``right``.
        * ``--freetype-shadow-thickness`` does **not** exist; the shadow is controlled by
          ``--freetype-shadow-distance`` plus ``--freetype-shadow-opacity``.
        * ``--freetype-italic`` / ``-underline`` / ``-strikeout`` do **not** exist either.
        * ``--sub-margin`` is the vertical offset from the bottom, in pixels.
        * ``--freetype-*`` options expect colours as **decimal RGB integers**, not hex.
        * ``--freetype-fontsize`` is the **absolute** pixel size and takes **precedence
          over** ``--freetype-rel-fontsize`` inside VLC's ``ConvertToLiveSize``
          (``modules/text_renderer/freetype/platform_fonts.c`` — the ``i_font_size``
          branch is checked first).  Pinning it guarantees the cue height regardless of
          what an embedded MKV/ASS track declares in its own style; without it, a small
          embedded ``Fontsize`` plus the ``100 / rel`` divisor leaves the cue at a
          microscopic size that ``--freetype-rel-fontsize`` alone cannot fix.  This is
          the "embedded track ignores the size setting" defect.
        * ``--freetype-rel-fontsize`` is the **divisor of the video height** — the rendered
          pixel size is ``height / value``, so a *larger* value means *smaller* text
          (verified against the VLC 3.0.23 source: ``f_font_relsize = 100.0 / rel``).
          libVLC's own presets are ``20`` (Smaller), ``18`` (Small), ``16`` (Normal),
          ``12`` (Large) and ``6`` (Larger); the choice list is UI-only, any positive
          integer is honoured.  The model's default ``font_size`` of 28 maps onto
          ``16`` — VLC's "Normal".
        * ``--sub-text-scale`` is a **percentage** (default ``100``, range 10–500), not a
          ``1.0``-style factor.  Passing ``1.000`` parses as the integer ``1``, clamps to
          the declared minimum ``10`` and renders text at a tenth of its computed size —
          the "microscopic subtitles" defect.
        * ``--freetype-shadow-distance`` is a **float in ``[0.0, 1.0]``** — the shadow's
          pixel offset is ``font_size * distance * (cos(angle), sin(angle))``.  VLC's own
          default is ``0.06`` (≈3 px at 48 px).  Passing the model's integer
          ``shadow_thickness`` directly (``shadow_thickness=1`` → ``=1`` → the option is
          parsed as ``1.0``) produces a ~34 px shadow at the default font size — the
          shadow glyph is rendered as a separate subpicture and reads as a duplicate
          text row, exactly what the user reported.  The mapping lives in
          :meth:`_shadow_distance` and is documented there.
        * An option carrying a value **must** use ``name=value``; libVLC treats a bare
          unknown token as a media filename and errors out.

        Parameters
        ----------
        surface_width:
            Kept for API compatibility; the style is expressed relative to a 1080p
            reference so that subtitles look identical at every window size, exactly as a
            broadcast player behaves.
        """
        options = [
            f"--sub-margin={self.margin_vertical}",
            "--subsdec-align=center",
            # A percentage, not a factor: pinning 100 keeps a stray vlcrc from
            # re-shrinking the text (see the docstring for the 1.000 defect).
            "--sub-text-scale=100",
            f"--freetype-font={self.font_family}",
            # ``--freetype-fontsize`` is honoured *before* the rel-size branch inside
            # ``ConvertToLiveSize`` (platform_fonts.c), so it pins the rendered cue height
            # to a known-readable pixel value regardless of what the embedded cue style
            # declares.  We always pass it; for non-embedded subtitles ``--freetype-rel-
            # fontsize`` provides the relative fallback.
            f"--freetype-fontsize={self._abs_fontsize()}",
            f"--freetype-rel-fontsize={self._rel_fontsize()}",
            f"--freetype-color={_hex_to_decimal_rgb(self.text_color)}",
            f"--freetype-outline-color={_hex_to_decimal_rgb(self.outline_color)}",
            f"--freetype-outline-thickness={self.outline_thickness}",
            # ``--freetype-shadow-distance`` is a *float* in [0, 1] (default 0.06) — the
            # pixel offset of the shadow glyph is ``font_size * distance * (cos, sin)``.
            # Passing the integer ``shadow_thickness`` directly produces ``=1.0`` which
            # shifts the shadow ≈half a glyph height, reading as a duplicate text row.
            # :meth:`_shadow_distance` does the unit conversion.
            f"--freetype-shadow-distance={self._shadow_distance()}",
            f"--freetype-background-color={_hex_to_decimal_rgb(self.background_color)}",
            f"--freetype-background-opacity={self._background_alpha()}",
        ]
        if self.font_weight is FontWeight.BOLD:
            options.append("--freetype-bold")
        # libVLC's shadow is drawn at full opacity or not at all; tie it to the requested
        # thickness so "shadow thickness 0" really means no shadow.
        options.append(
            "--freetype-shadow-opacity=128"
            if self.shadow_thickness > 0
            else "--freetype-shadow-opacity=0"
        )
        return options

    #: Anchor mapping for the absolute pixel size.  ``font_size=28`` (the model's default)
    #: lands on ``48`` px, which is what the player renders at on a 1080p source with
    #: ``rel=16`` (≈6.25 % of the picture height).  The formula is anchored so the two
    #: paths produce the same cue height at the reference resolution, but the absolute
    #: value stays put when an embedded cue declares its own (small) ``Fontsize`` — see
    #: :meth:`to_vlc_options` for why this matters.
    _ABS_FONTSIZE_ANCHOR_PX: int = 48
    _ABS_FONTSIZE_ANCHOR_MODEL: int = 28

    def _abs_fontsize(self) -> int:
        """Translate ``font_size`` into libVLC's ``--freetype-fontsize`` (pixels).

        Linear in ``font_size``, anchored so the default (``28``) lands at ``48`` px and
        the slider stays meaningful across the full model range (``8…96`` →
        ``14…164`` px).  Returns a hard floor of ``14`` so a stray low value cannot
        collapse the cue to nothing.
        """
        try:
            size = int(self.font_size)
        except (TypeError, ValueError):
            size = self._ABS_FONTSIZE_ANCHOR_MODEL
        if size < 1:
            size = 1
        scale = self._ABS_FONTSIZE_ANCHOR_PX / float(self._ABS_FONTSIZE_ANCHOR_MODEL)
        return max(14, min(164, round(size * scale)))

    # Anchor for the shadow-distance mapping.  ``shadow_thickness=1`` (the model's default)
    # must produce VLC's own default of 0.06, otherwise the shadow glyph renders as a
    # duplicate text row at ≈half a glyph height.  The full scale runs 0..0.48 over the
    # model's 0..8 range, well inside VLC's documented ``[0.0, 1.0]`` float window.
    _SHADOW_DISTANCE_ANCHOR: float = 0.06
    _SHADOW_DISTANCE_STEP: float = 0.06

    def _shadow_distance(self) -> float:
        """Translate ``shadow_thickness`` (0..8) into VLC's ``--freetype-shadow-distance``.

        VLC stores the shadow as a separate glyph and offsets it by
        ``font_size * distance * (cos(angle), sin(angle))``.  With the default angle
        (-45°) and a 48 px cue, ``distance=1.0`` produces a ~34 px shift — which the
        subtitle renderer draws as a *second* text row offset from the first, reading
        as a duplicate ("the box is shown in one place and the text in another").  The
        fix is a unit conversion: model thickness ``n`` → ``n * 0.06`` so the default
        lands on VLC's own default and the maximum lands on ``0.48``, comfortably
        inside VLC's ``[0.0, 1.0]`` float window.  ``shadow_thickness=0`` returns
        ``0.0`` so the shadow glyph is not computed at all (the corresponding
        ``--freetype-shadow-opacity=0`` keeps it invisible either way).
        """
        try:
            thickness = int(self.shadow_thickness)
        except (TypeError, ValueError):
            thickness = 1
        if thickness <= 0:
            return 0.0
        distance = self._SHADOW_DISTANCE_ANCHOR + (thickness - 1) * self._SHADOW_DISTANCE_STEP
        return float(min(1.0, max(0.0, distance)))

    def _rel_fontsize(self) -> int:
        """Map the point-like ``font_size`` onto libVLC's relative font size scale.

        ``--freetype-rel-fontsize`` is the divisor of the video height (rendered size =
        ``height / rel``), so the mapping is **inverse-proportional**: doubling the
        requested ``font_size`` must halve the divisor.  It is anchored so the model's
        default of 28 lands exactly on ``16`` — libVLC's own "Normal" preset — hence the
        448 constant (28 × 16).  Raising ``font_size`` above 28 therefore renders
        *larger* text, as the settings dialog promises, and the presets land sensibly
        (MINIMAL 26 → 17, ACCESSIBILITY 38 → 12 "Large").
        """
        try:
            from LiveStreamer.subtitles.styles import freetype_rel_fontsize

            return freetype_rel_fontsize(self.font_size)
        except Exception:  # noqa: BLE001 - never let styling break instance creation
            return max(4, min(64, round(448.0 / max(1, int(self.font_size)))))

    def _background_alpha(self) -> int:
        """Convert the 0.0-1.0 background opacity to libVLC's 0-255 alpha."""
        if not self.background_enabled:
            return 0
        return max(0, min(255, round(self.background_opacity * 255)))


def _hex_to_decimal_rgb(value: str) -> int:
    """Convert ``"#RRGGBB"`` (or ``"#RGB"``) to the decimal integer libVLC expects."""
    text = value.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    return int(text, 16)


class UISettings(BaseModel):
    """Window chrome, layout and behaviour of the interface layer."""

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    theme: ThemeName = ThemeName.DARK
    language: str = "en"
    #: The user's accent override.  Defaults to the palette's own blue so that an untouched
    #: installation gets the intended identity rather than a recoloured copy of it; the
    #: settings migration rewrites the legacy red value older files still carry.
    accent_color: str = "#3B82F6"
    show_status_bar: bool = True
    show_toasts: bool = True
    toast_duration_ms: Annotated[int, Field(ge=500, le=20_000)] = 3200
    animate_transitions: bool = True
    window_width: Annotated[int, Field(ge=800, le=10_000)] = 1360
    window_height: Annotated[int, Field(ge=480, le=10_000)] = 820
    window_x: int | None = None
    window_y: int | None = None
    maximized: bool = False
    remember_window_geometry: bool = True
    control_bar_auto_hide_ms: Annotated[int, Field(ge=0, le=60_000)] = 2600
    remember_last_url: bool = True
    last_url: str = ""
    osd_on_seek: bool = True
    confirm_on_exit_while_playing: bool = False

    @field_validator("accent_color")
    @classmethod
    def _validate_accent(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("#") or len(value) not in (4, 7):
            raise ValueError("accent_color must be a hex colour")
        int(value[1:], 16)
        return value.upper()


class NetworkSettings(BaseModel):
    """Resilience settings for unreliable live streams."""

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    auto_reconnect: bool = True
    max_reconnect_attempts: Annotated[int, Field(ge=0, le=100)] = 5
    reconnect_initial_delay_ms: Annotated[int, Field(ge=100, le=60_000)] = 1000
    reconnect_backoff_factor: Annotated[float, Field(ge=1.0, le=5.0)] = 1.8
    reconnect_max_delay_ms: Annotated[int, Field(ge=100, le=120_000)] = 20_000
    watchdog_interval_ms: Annotated[int, Field(ge=500, le=30_000)] = 2000
    stall_threshold_ms: Annotated[int, Field(ge=2000, le=300_000)] = 12_000
    connection_timeout_s: Annotated[int, Field(ge=1, le=120)] = 15
    user_agent: str = "LiveStreamer/1.0 (libVLC)"
    http_referrer: str = ""
    proxy_url: str = ""
    probe_streams_for_info: bool = True
    verify_ssl: bool = True


class PathSettings(BaseModel):
    """Resolved runtime directories.

    The values are filled in by :class:`~LiveStreamer.config.manager.ConfigManager`
    at startup and are not meant to be edited by hand.
    """

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    data_dir: str = ""
    config_file: str = ""
    database_file: str = ""
    logs_dir: str = ""
    cache_dir: str = ""
    screenshots_dir: str = ""
    subtitles_dir: str = ""


class ApplicationSettings(BaseModel):
    """Aggregate of the four user-facing sections plus derived runtime paths."""

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    playback: PlaybackSettings = Field(default_factory=PlaybackSettings)
    subtitles: SubtitleSettings = Field(default_factory=SubtitleSettings)
    ui: UISettings = Field(default_factory=UISettings)
    network: NetworkSettings = Field(default_factory=NetworkSettings)
    # ``paths`` is derived state populated by ConfigManager._resolve_paths() at load
    # time.  It is declared here so the manager can write to it, and stripped before the
    # document is serialised so machine-specific paths never reach the settings file.
    paths: PathSettings = Field(default_factory=PathSettings)


# Backwards friendly alias used throughout the code base.
AppSettings = ApplicationSettings


# --------------------------------------------------------------------------------------
# Logging settings live in their own module-level model to keep the tree shallow.
# --------------------------------------------------------------------------------------
class LoggingSettings(BaseModel):
    """Logging verbosity and rotation."""

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    level: LogLevel = LogLevel.INFO
    console: bool = True
    file: bool = True
    rotation_mb: Annotated[int, Field(ge=1, le=512)] = 10
    retention_files: Annotated[int, Field(ge=1, le=100)] = 10
    capture_vlc_logs: bool = False
    log_playback_errors: bool = True
    log_network_errors: bool = True


class RootSettings(BaseModel):
    """Root of the on-disk configuration document."""

    model_config = ConfigDict(validate_assignment=True, extra="ignore")

    version: Annotated[int, Field(ge=1)] = 1
    application: ApplicationSettings = Field(default_factory=ApplicationSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)

    @model_validator(mode="after")
    def _migrate(self) -> "RootSettings":
        # Future migrations hook in here; keeping the hook in place today avoids a
        # breaking refactor later.
        if self.version < 1:  # pragma: no cover - defensive
            self.version = 1
        return self
