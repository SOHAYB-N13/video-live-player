"""Subtitle rendering strategy: decides how each source reaches libVLC, and prepares it.

The brief is explicit that subtitles must be rendered natively by libVLC rather than by a
custom overlay, and that subtitles must not be parsed manually unless it is required.  This
module is where that boundary is drawn, and it is worth stating precisely:

* **Embedded tracks** (MKV/MP4 internal, HLS ``EXT-X-MEDIA``) are never touched.  libVLC
  demuxes and renders them; the application only enumerates and selects them.
* **External files** are parsed only because they *must* be: a subtitle file in Windows-1256
  cannot be handed to libVLC as-is, and vertical placement or a background box cannot be
  expressed through libVLC options.  Parsing is the only way to deliver those two features,
  so the file is normalised and re-emitted, then handed back to libVLC for rendering.

The result is a single artefact — a :class:`SubtitleRenderPlan` — describing exactly which
file libVLC should be given, and why.  Every decision is recorded so the UI can explain
itself to the user instead of silently doing something surprising.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from LiveStreamer.subtitles.parser import (
    SubtitleDocument,
    SubtitleFormat,
    detect_format,
    parse_subtitle_file,
    serialize_ass,
    serialize_srt,
)
from LiveStreamer.subtitles.rtl import (
    contains_arabic,
    is_rtl_text,
    prepare_for_renderer,
    to_persian_characters,
)
from LiveStreamer.subtitles.styles import build_ass_style, build_vlc_options

__all__ = [
    "RenderStrategy",
    "SubtitleRenderPlan",
    "SubtitleRenderer",
]

logger = logging.getLogger(__name__)


class RenderStrategy(str, Enum):
    """How a subtitle source will be delivered to libVLC."""

    #: The container's own track; libVLC handles everything.
    EMBEDDED = "embedded"
    #: An external file handed to libVLC unchanged (already UTF-8, no styling needed).
    EXTERNAL_PASSTHROUGH = "external_passthrough"
    #: An external file transcoded to UTF-8 and re-emitted as SRT.
    EXTERNAL_TRANSCODED = "external_transcoded"
    #: An external file re-emitted as a styled ASS file.
    EXTERNAL_STYLED_ASS = "external_styled_ass"

    @property
    def label(self) -> str:
        return {
            RenderStrategy.EMBEDDED: "embedded track (native)",
            RenderStrategy.EXTERNAL_PASSTHROUGH: "external file (native)",
            RenderStrategy.EXTERNAL_TRANSCODED: "external file (UTF-8 normalised)",
            RenderStrategy.EXTERNAL_STYLED_ASS: "external file (styled ASS)",
        }[self]


@dataclass(slots=True)
class SubtitleRenderPlan:
    """Everything the application decided about one subtitle source."""

    strategy: RenderStrategy
    #: File to hand to libVLC.  Empty for :attr:`RenderStrategy.EMBEDDED`.
    output_path: Path | None = None
    #: Original file, when the source was external.
    source_path: Path | None = None
    #: Encoding the source was written in.
    source_encoding: str = ""
    #: Whether the source encoding had to be repaired.
    encoding_repaired: bool = False
    #: Whether the text was reshaped / reordered before writing.
    rtl_processed: bool = False
    #: Whether a styled ASS file was generated to honour the style settings.
    styled: bool = False
    #: Number of cues written.
    cue_count: int = 0
    #: Human readable notes, surfaced in the log and the UI.
    notes: list[str] = field(default_factory=list)

    @property
    def is_external(self) -> bool:
        """Whether this plan produces a file for libVLC to load."""
        return self.strategy is not RenderStrategy.EMBEDDED

    def describe(self) -> str:
        """One-line summary for the status bar and notifications."""
        parts = [self.strategy.label]
        if self.cue_count:
            parts.append(f"{self.cue_count} cues")
        if self.encoding_repaired and self.source_encoding:
            parts.append(f"converted from {self.source_encoding.upper()}")
        if self.rtl_processed:
            parts.append("RTL normalised")
        return " · ".join(parts)


class SubtitleRenderer:
    """Turns subtitle sources into files libVLC can render, and styles embedded tracks.

    Parameters
    ----------
    cache_dir:
        Directory for generated subtitle files.  They are derived artefacts, so they live in
        the cache rather than beside the user's media.
    """

    def __init__(self, cache_dir: str | Path) -> None:
        self._cache_dir = Path(cache_dir) / "subtitles"
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.warning("could not create subtitle cache directory %s", self._cache_dir)

    @property
    def cache_dir(self) -> Path:
        """Where generated subtitle files are written."""
        return self._cache_dir

    # ==================================================================================
    # Embedded tracks
    # ==================================================================================
    def embedded_options(self, settings: Any) -> list[str]:
        """libVLC instance options that style embedded subtitle tracks.

        These are applied when the instance is created, so changing them requires the stream
        to be reopened — the UI presents style changes accordingly rather than pretending
        they apply instantly.
        """
        return build_vlc_options(settings)

    #: ASS script resolution used when the video's own dimensions are unknown.
    REFERENCE_RESOLUTION: tuple[int, int] = (1920, 1080)

    @classmethod
    def script_resolution(cls, video_width: int, video_height: int) -> tuple[int, int]:
        """The ASS ``PlayRes`` to author against for a video of this size.

        libass maps the script canvas onto the video, and the canvas **must carry the video's
        own aspect ratio**.  Authoring a 16:9 canvas for a 2.2:1 film letterboxes the canvas
        and shrinks every cue with it — measured as subtitles too small to read on widescreen
        content, which is the defect this method exists to prevent.

        The canvas height is pinned to the 1080 reference so that ``font_size`` (authored
        against 1080) keeps its meaning; the width follows from the aspect ratio.  A video
        shorter than 1080 is used as-is, and the font scales down with it.
        """
        width = int(video_width or 0)
        height = int(video_height or 0)
        if width <= 0 or height <= 0:
            return cls.REFERENCE_RESOLUTION

        if height >= cls.REFERENCE_RESOLUTION[1]:
            script_y = cls.REFERENCE_RESOLUTION[1]
        else:
            script_y = height
        script_x = max(1, round(width * (script_y / float(height))))
        return script_x, script_y

    # ==================================================================================
    # External files
    # ==================================================================================
    def plan(
        self,
        path: str | Path,
        settings: Any,
        *,
        force_styled_ass: bool = False,
        video_width: int = 0,
        video_height: int = 0,
    ) -> SubtitleRenderPlan:
        """Decide how to deliver *path* to libVLC and produce the artefact.

        The decision order is:

        1. Parse the file, repairing its encoding.  This always happens, because a legacy
           encoding is never acceptable to libVLC.
        2. Apply RTL preprocessing when the settings ask for it.
        3. Re-emit as a styled ASS file when the style requires it (vertical placement other
           than bottom, a background box, or an explicit override), otherwise re-emit as
           plain UTF-8 SRT.

        *video_width* / *video_height* are the real dimensions of the playing video.  They are
        written into the ASS ``PlayRes`` header, and getting them right is what keeps the cue a
        sensible size: libass scales the entire script canvas to fit the video, so a 16:9
        canvas on a 2.2:1 film is letterboxed and the text shrinks with it.  Zero means
        "unknown", and the 1080p reference is used.
        """
        source = Path(path)
        if not source.is_file():
            raise FileNotFoundError(f"Subtitle file not found: {source}")

        document = parse_subtitle_file(source)
        plan = SubtitleRenderPlan(
            strategy=RenderStrategy.EXTERNAL_TRANSCODED,
            source_path=source,
            source_encoding=document.encoding.encoding if document.encoding else "",
            encoding_repaired=bool(document.encoding and not document.encoding.is_utf8),
            cue_count=len(document.cues),
        )
        if document.warnings:
            plan.notes.extend(document.warnings[:3])

        if not document.cues:
            plan.notes.append("no cues were found; the file may be empty or unsupported")

        # -- RTL preprocessing ---------------------------------------------------------
        self._apply_rtl(document, settings, plan)

        # -- Decide the output format --------------------------------------------------
        needs_styling = force_styled_ass or self._style_requires_ass(settings, document)
        script_x, script_y = self.script_resolution(video_width, video_height)
        style = build_ass_style(settings, play_res_x=script_x, play_res_y=script_y) if needs_styling else None

        if needs_styling:
            payload = serialize_ass(document, style, play_res_x=script_x, play_res_y=script_y)
            plan.strategy = RenderStrategy.EXTERNAL_STYLED_ASS
            plan.styled = True
            suffix = ".ass"
        else:
            payload = serialize_srt(document)
            plan.strategy = RenderStrategy.EXTERNAL_TRANSCODED
            suffix = ".srt"

        # A file that needs no repair and no styling could be passed through untouched, but
        # re-emitting is still preferable: it normalises line endings, drops a BOM and strips
        # markup that libVLC would otherwise print literally.
        if not needs_styling and plan.encoding_repaired is False:
            plan.notes.append("re-encoded as UTF-8 for consistent rendering")

        output = self._materialise(source, payload, suffix)
        plan.output_path = output
        logger.info(
            "subtitle plan for %s: %s -> %s",
            source.name,
            plan.strategy.label,
            output.name,
        )
        return plan

    def _style_requires_ass(self, settings: Any, document: SubtitleDocument) -> bool:
        """Whether the style settings can only be honoured by generating an ASS file.

        Two distinct reasons force the ASS path:

        * **Structure** — libVLC's options cannot express vertical placement or a background
          box, so those two settings always need ASS.
        * **Appearance that differs from the default** — font, colour, outline, shadow and
          the side margins.  A plain SRT carries *no* styling at all: libVLC renders it with
          whatever ``--freetype-*`` instance options the player was started with.  Re-emitting
          SRT therefore cannot honour a colour or thickness change, and the change appears to
          do nothing.  This is the defect that made the style controls feel inert, so any
          departure from the default appearance now selects ASS.

        Only when the settings match the defaults exactly is SRT used, which keeps the common
        case simple and marginally faster to render.
        """
        if settings is None:
            return False

        alignment = str(getattr(getattr(settings, "alignment", "bottom"), "value", "bottom"))
        if alignment != "bottom":
            return True

        if bool(getattr(settings, "background_enabled", False)):
            return True

        # If the source is already ASS and the user wants the file's own styling honoured,
        # leave the format alone: libass reads it natively and better than a rewrite would.
        if document.format.is_styled and bool(getattr(settings, "use_ass_styling", True)):
            return False

        return self._appearance_is_customised(settings)

    #: Fields whose *default* value means "nothing to express", so a plain SRT is enough.
    #: ``SubtitleSettings`` is the reference for these; when a field is absent from the
    #: settings object (a plain dict in a test, say) it is treated as default.
    _DEFAULT_APPEARANCE: dict[str, Any] = {
        "font_family": "Segoe UI",
        "font_size": 28,
        "font_weight": "bold",
        "text_color": "#FFFFFF",
        "outline_color": "#000000",
        "outline_thickness": 2,
        "shadow_thickness": 1,
        "background_color": "#000000",
        "background_opacity": 0.45,
        "margin_vertical": 28,
        "margin_horizontal": 24,
    }

    def _appearance_is_customised(self, settings: Any) -> bool:
        """Whether any appearance setting differs from the default it ships with.

        Colours are compared case-insensitively (the model upper-cases them, a preset may
        not) and enums are unwrapped through their ``value``, which is how the settings model
        stores things like font weight.
        """
        for field, default in self._DEFAULT_APPEARANCE.items():
            if isinstance(settings, dict):
                value = settings.get(field, default)
            else:
                value = getattr(settings, field, default)
            if value is None:
                continue
            value = getattr(value, "value", value)
            if isinstance(default, str) and isinstance(value, str):
                if value.strip().upper() != default.upper():
                    return True
                continue
            try:
                if float(value) != float(default):
                    return True
            except (TypeError, ValueError):
                if value != default:
                    return True
        return False

    def _apply_rtl(self, document: SubtitleDocument, settings: Any, plan: SubtitleRenderPlan) -> None:
        """Optionally reshape and reorder right-to-left cue text, in place.

        Only applied when the settings ask for it.  The reason is documented at length in
        :mod:`LiveStreamer.subtitles.rtl`: official libVLC builds already shape and reorder
        Arabic script, and doing it twice produces text that is worse than either alone.
        """
        if settings is None or not document.uses_rtl:
            return

        shape = bool(getattr(settings, "arabic_shaping", False))
        reorder = bool(getattr(settings, "force_rtl", False))
        normalise = bool(getattr(settings, "rtl_autodetect", True))

        if not (shape or reorder):
            return

        # Determine the base direction once for the whole document rather than per cue:
        # a single Latin-only line inside a Persian film must not flip the paragraph.
        sample = " ".join(cue.plain_text for cue in document.cues[:40])
        base_rtl = is_rtl_text(sample)

        processed = 0
        for cue in document.cues:
            if not contains_arabic(cue.text):
                continue
            cue.text = prepare_for_renderer(
                cue.text,
                shape=shape,
                reorder=reorder,
                to_persian=normalise,
                base_rtl=base_rtl,
            )
            processed += 1

        plan.rtl_processed = processed > 0
        if plan.rtl_processed:
            steps = []
            if shape:
                steps.append("Arabic shaping")
            if reorder:
                steps.append("bidirectional reordering")
            if normalise:
                steps.append("Persian character normalisation")
            plan.notes.append(f"applied {', '.join(steps)} to {processed} cues")
            logger.info("RTL preprocessing applied to %d cues", processed)

    def _materialise(self, source: Path, payload: str, suffix: str) -> Path:
        """Write *payload* into the cache directory and return the path.

        The filename is derived from the source path *and* its content, so editing a
        subtitle file produces a new cache entry rather than silently reusing a stale one —
        a subtle bug that is very confusing when it happens.
        """
        digest = hashlib.sha1(
            (str(source.resolve()) + payload).encode("utf-8", errors="replace")
        ).hexdigest()[:12]
        stem = _safe_stem(source.stem)
        output = self._cache_dir / f"{stem}.{digest}{suffix}"
        try:
            output.write_text(payload, encoding="utf-8", newline="\n")
        except OSError:
            logger.exception("could not write subtitle cache file %s", output)
            raise
        return output

    # ==================================================================================
    # Maintenance
    # ==================================================================================
    def clear_cache(self) -> int:
        """Delete generated subtitle files, returning how many were removed."""
        removed = 0
        try:
            for entry in self._cache_dir.glob("*"):
                if entry.is_file():
                    try:
                        entry.unlink()
                        removed += 1
                    except OSError:
                        continue
        except OSError:
            logger.exception("could not clear the subtitle cache")
        return removed

    def cache_size_bytes(self) -> int:
        """Total size of generated subtitle files."""
        total = 0
        try:
            for entry in self._cache_dir.glob("*"):
                if entry.is_file():
                    total += entry.stat().st_size
        except OSError:
            pass
        return total


def _safe_stem(value: str) -> str:
    """Sanitise a filename stem for use inside the cache directory."""
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid or ord(ch) < 32 else ch for ch in value)
    return (cleaned.strip(" .") or "subtitle")[:60]
