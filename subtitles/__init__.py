"""Subtitle subsystem.

Responsibilities, and the module that owns each:

``rtl``       encoding detection, Arabic/Persian shaping, bidirectional reordering
``parser``    reading and writing SRT / WebVTT / ASS / SSA / MicroDVD
``tracks``    track enumeration, language naming and selection policy
``styles``    style presets, colour conversion, ASS style generation
``renderer``  the strategy that decides how each source reaches libVLC
``manager``   orchestration: auto-selection, sidecar discovery, synchronisation

Rendering itself is always performed by libVLC (libass for ASS, FreeType for text
subtitles).  Nothing in this package draws anything on screen — it prepares inputs and
drives libVLC's own subtitle engine, which is what makes subtitles survive seeking,
fullscreen transitions and hardware-accelerated video.
"""

from LiveStreamer.subtitles.manager import (
    MAX_DELAY_MS,
    SUBTITLE_DELAY_STEP_MS,
    SidecarCandidate,
    SubtitleManager,
)
from LiveStreamer.subtitles.parser import (
    SUBTITLE_EXTENSIONS,
    SubtitleCue,
    SubtitleDocument,
    SubtitleFormat,
    SubtitleStyleDefinition,
    detect_format,
    parse_subtitle_file,
    parse_subtitle_text,
    serialize_ass,
    serialize_srt,
)
from LiveStreamer.subtitles.renderer import (
    RenderStrategy,
    SubtitleRenderPlan,
    SubtitleRenderer,
)
from LiveStreamer.subtitles.rtl import (
    EncodingDetection,
    contains_arabic,
    detect_encoding,
    is_rtl_text,
    prepare_for_renderer,
    reorder_bidi,
    shape_arabic,
    to_persian_characters,
    transcode_to_utf8,
)
from LiveStreamer.subtitles.styles import (
    STYLE_PRESETS,
    StylePreset,
    alignment_to_ass,
    apply_preset,
    build_ass_style,
    build_vlc_options,
    detect_preset,
    hex_to_ass_colour,
    hex_to_decimal_rgb,
)
from LiveStreamer.subtitles.tracks import (
    LANGUAGE_NAMES,
    TrackCatalog,
    choose_default_audio,
    choose_default_subtitle,
    language_display_name,
    normalise_language,
    rank_audio_tracks,
    rank_subtitle_tracks,
)

__all__ = [
    # rtl
    "detect_encoding",
    "transcode_to_utf8",
    "shape_arabic",
    "reorder_bidi",
    "prepare_for_renderer",
    "contains_arabic",
    "is_rtl_text",
    "to_persian_characters",
    "EncodingDetection",
    # parser
    "SubtitleFormat",
    "SubtitleCue",
    "SubtitleDocument",
    "SubtitleStyleDefinition",
    "detect_format",
    "parse_subtitle_text",
    "parse_subtitle_file",
    "serialize_srt",
    "serialize_ass",
    "SUBTITLE_EXTENSIONS",
    # tracks
    "TrackCatalog",
    "LANGUAGE_NAMES",
    "language_display_name",
    "normalise_language",
    "rank_subtitle_tracks",
    "rank_audio_tracks",
    "choose_default_subtitle",
    "choose_default_audio",
    # styles
    "StylePreset",
    "STYLE_PRESETS",
    "build_ass_style",
    "apply_preset",
    "detect_preset",
    "build_vlc_options",
    "hex_to_ass_colour",
    "hex_to_decimal_rgb",
    "alignment_to_ass",
    # renderer
    "SubtitleRenderer",
    "SubtitleRenderPlan",
    "RenderStrategy",
    # manager
    "SubtitleManager",
    "SidecarCandidate",
    "SUBTITLE_DELAY_STEP_MS",
    "MAX_DELAY_MS",
]
