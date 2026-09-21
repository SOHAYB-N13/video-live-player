"""Subtitle file parsing and re-serialisation.

The parser exists for three concrete reasons, all of which are prerequisites for the
Persian subtitle support the application promises:

**Encoding repair.**  A subtitle file in Windows-1256 cannot be handed to libVLC.  Parsing
it and re-serialising as UTF-8 is what actually fixes it.

**Style injection.**  Vertical placement (top / middle / bottom), background boxes and
custom fonts cannot be expressed through libVLC's instance options.  Rewriting the cue text
as a styled ASS file *can* express them, so the parser doubles as a writer.

**Reliability.**  Sidecar files in the wild are frequently malformed: missing final blank
lines, BOMs, CRLF mixed with LF, non-monotonic indices, ``-->`` arrows with stray spaces.
Every parser here is deliberately lenient, because refusing to load a subtitle track over a
cosmetic defect is a worse outcome than tolerating it.

Supported formats: SubRip (``.srt``), WebVTT (``.vtt``), Advanced SubStation Alpha
(``.ass``), SubStation Alpha (``.ssa``) and MicroDVD (``.sub``).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from LiveStreamer.subtitles.rtl import EncodingDetection, detect_encoding, transcode_to_utf8

__all__ = [
    "SubtitleFormat",
    "SubtitleCue",
    "SubtitleStyleDefinition",
    "SubtitleDocument",
    "detect_format",
    "parse_subtitle_text",
    "parse_subtitle_file",
    "serialize_srt",
    "serialize_ass",
    "SUBTITLE_EXTENSIONS",
]

logger = logging.getLogger(__name__)


#: File extensions the application will offer to load as subtitles.
SUBTITLE_EXTENSIONS = frozenset({".srt", ".ass", ".ssa", ".vtt", ".sub", ".txt", ".smi"})

#: Extensions that indicate a text-based format worth transcoding.
_TEXT_FORMATS = frozenset({".srt", ".ass", ".ssa", ".vtt", ".sub", ".txt"})


class SubtitleFormat(str, Enum):
    """Container format of a subtitle file."""

    SRT = "srt"
    VTT = "vtt"
    ASS = "ass"
    SSA = "ssa"
    MICRODVD = "microdvd"
    UNKNOWN = "unknown"

    @property
    def label(self) -> str:
        return {
            SubtitleFormat.SRT: "SubRip (.srt)",
            SubtitleFormat.VTT: "WebVTT (.vtt)",
            SubtitleFormat.ASS: "Advanced SubStation Alpha (.ass)",
            SubtitleFormat.SSA: "SubStation Alpha (.ssa)",
            SubtitleFormat.MICRODVD: "MicroDVD (.sub)",
            SubtitleFormat.UNKNOWN: "Unknown",
        }[self]

    @property
    def is_styled(self) -> bool:
        """Whether the format carries its own styling (ASS/SSA do)."""
        return self in (SubtitleFormat.ASS, SubtitleFormat.SSA)

    @property
    def supports_rtl_natively(self) -> bool:
        """Whether the format's own renderer handles RTL text properly.

        ASS/SSA are rendered by libass, which performs full shaping and bidirectional
        reordering.  Re-processing their text would break it, so the manager must not.
        """
        return self.is_styled


# --------------------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------------------
@dataclass(slots=True)
class SubtitleCue:
    """One subtitle entry."""

    start_ms: int
    end_ms: int
    text: str
    index: int = 0
    #: ASS/SSA style name this cue references.  Empty for plain formats.
    style: str = ""
    #: ASS ``Dialogue`` fields after the style, preserved so a round-trip loses nothing.
    raw_fields: list[str] = field(default_factory=list)

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)

    def contains(self, position_ms: int) -> bool:
        """Whether *position_ms* falls inside this cue."""
        return self.start_ms <= position_ms <= self.end_ms

    @property
    def plain_text(self) -> str:
        """Cue text with markup removed, for search and for the library preview."""
        return _strip_markup(self.text)


@dataclass(slots=True)
class SubtitleStyleDefinition:
    """A single ``[V4+ Styles]`` entry."""

    name: str = "Default"
    font_name: str = "Segoe UI"
    font_size: int = 28
    primary_colour: str = "&H00FFFFFF"
    secondary_colour: str = "&H000000FF"
    outline_colour: str = "&H00000000"
    back_colour: str = "&H80000000"
    bold: int = -1
    italic: int = 0
    underline: int = 0
    strike_out: int = 0
    scale_x: int = 100
    scale_y: int = 100
    spacing: int = 0
    angle: int = 0
    border_style: int = 1
    outline: float = 2.0
    shadow: float = 1.0
    alignment: int = 2
    margin_l: int = 24
    margin_r: int = 24
    margin_v: int = 28
    encoding: int = 1

    def to_ass_line(self) -> str:
        """Render this definition as an ASS ``Style:`` line."""
        return (
            f"Style: {self.name},{self.font_name},{self.font_size},"
            f"{self.primary_colour},{self.secondary_colour},{self.outline_colour},"
            f"{self.back_colour},{self.bold},{self.italic},{self.underline},"
            f"{self.strike_out},{self.scale_x},{self.scale_y},{self.spacing},{self.angle},"
            f"{self.border_style},{self.outline:.1f},{self.shadow:.1f},{self.alignment},"
            f"{self.margin_l},{self.margin_r},{self.margin_v},{self.encoding}"
        )


@dataclass(slots=True)
class SubtitleDocument:
    """A parsed subtitle file."""

    cues: list[SubtitleCue] = field(default_factory=list)
    format: SubtitleFormat = SubtitleFormat.UNKNOWN
    styles: list[SubtitleStyleDefinition] = field(default_factory=list)
    script_info: dict[str, str] = field(default_factory=dict)
    encoding: EncodingDetection | None = None
    source_path: str = ""
    #: Non-fatal problems encountered while parsing, surfaced in the log and the UI.
    warnings: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.cues)

    def __bool__(self) -> bool:
        return bool(self.cues)

    @property
    def duration_ms(self) -> int:
        """End time of the last cue."""
        return max((cue.end_ms for cue in self.cues), default=0)

    @property
    def is_empty(self) -> bool:
        return not self.cues

    @property
    def uses_rtl(self) -> bool:
        """Whether a meaningful share of the cues are right-to-left.

        Sampled rather than exhaustive: checking every cue of a feature-length subtitle file
        to answer a yes/no question would be wasteful.
        """
        from LiveStreamer.subtitles.rtl import contains_arabic

        sample = self.cues[:200]
        if not sample:
            return False
        arabic = sum(1 for cue in sample if contains_arabic(cue.text))
        return arabic / len(sample) >= 0.2

    def sorted_cues(self) -> list[SubtitleCue]:
        """Cues in chronological order, with indices renumbered."""
        ordered = sorted(self.cues, key=lambda c: (c.start_ms, c.end_ms))
        for position, cue in enumerate(ordered, start=1):
            cue.index = position
        return ordered

    def cue_at(self, position_ms: int) -> SubtitleCue | None:
        """The cue active at *position_ms*, or ``None``.

        Used for the subtitle preview in the settings dialog and for delay estimation.
        """
        for cue in self.cues:
            if cue.contains(position_ms):
                return cue
        return None


# --------------------------------------------------------------------------------------
# Format detection
# --------------------------------------------------------------------------------------
def detect_format(path_or_text: str | Path) -> SubtitleFormat:
    """Identify the subtitle format from a filename or from raw text."""
    text = str(path_or_text)

    if "\n" not in text and len(text) < 400:
        suffix = Path(text).suffix.lower()
        if suffix:
            return {
                ".srt": SubtitleFormat.SRT,
                ".vtt": SubtitleFormat.VTT,
                ".ass": SubtitleFormat.ASS,
                ".ssa": SubtitleFormat.SSA,
                ".sub": SubtitleFormat.MICRODVD,
            }.get(suffix, SubtitleFormat.UNKNOWN)

    head = text.lstrip("\ufeff").strip()

    if head.upper().startswith("WEBVTT"):
        return SubtitleFormat.VTT
    if "[Script Info]" in head or "[V4+ Styles]" in head:
        return SubtitleFormat.ASS
    if "[V4 Styles]" in head:
        return SubtitleFormat.SSA
    # MicroDVD is "{start}{end}text" with numeric frame counters.
    if re.match(r"^\{\d+\}\{\d+\}", head):
        return SubtitleFormat.MICRODVD
    # SubRip: a numeric index line followed by a "start --> end" timestamp line.
    if re.search(r"\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}", head):
        return SubtitleFormat.SRT
    if "-->" in head:
        return SubtitleFormat.VTT

    return SubtitleFormat.UNKNOWN


# --------------------------------------------------------------------------------------
# Timecode helpers
# --------------------------------------------------------------------------------------
_SRT_TIME = re.compile(
    r"(?P<h>\d{1,3}):(?P<m>\d{1,2}):(?P<s>\d{1,2})[,.](?P<ms>\d{1,3})"
)
_VTT_SHORT_TIME = re.compile(r"(?P<m>\d{1,3}):(?P<s>\d{1,2})\.(?P<ms>\d{1,3})")
_ASS_TIME = re.compile(r"(?P<h>\d+):(?P<m>\d{1,2}):(?P<s>\d{1,2})[.:](?P<cs>\d{1,2})")


def _parse_srt_time(value: str) -> int | None:
    """Parse an SRT/VTT timestamp into milliseconds."""
    value = value.strip()
    match = _SRT_TIME.search(value)
    if match:
        return (
            int(match.group("h")) * 3_600_000
            + int(match.group("m")) * 60_000
            + int(match.group("s")) * 1000
            + int(match.group("ms").ljust(3, "0"))
        )
    match = _VTT_SHORT_TIME.search(value)
    if match:
        return (
            int(match.group("m")) * 60_000
            + int(match.group("s")) * 1000
            + int(match.group("ms").ljust(3, "0"))
        )
    return None


def _parse_ass_time(value: str) -> int | None:
    """Parse an ASS timestamp (centiseconds) into milliseconds."""
    match = _ASS_TIME.search(value.strip())
    if not match:
        return None
    return (
        int(match.group("h")) * 3_600_000
        + int(match.group("m")) * 60_000
        + int(match.group("s")) * 1000
        + int(match.group("cs").ljust(2, "0")) * 10
    )


def format_srt_time(milliseconds: int) -> str:
    """Format milliseconds as an SRT timestamp."""
    milliseconds = max(0, int(milliseconds))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def format_ass_time(milliseconds: int) -> str:
    """Format milliseconds as an ASS timestamp."""
    milliseconds = max(0, int(milliseconds))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:d}:{minutes:02d}:{seconds:02d}.{millis // 10:02d}"


def _strip_markup(text: str) -> str:
    """Remove formatting tags and ASS override blocks from cue text."""
    # ASS override blocks: {\an8}, {\pos(..)}, {\c&H..&}
    text = re.sub(r"\{[^}]*\}", "", text)
    # HTML-ish tags used by SRT and WebVTT: <i>, </b>, <c.color>, <00:00:01.000>
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


# --------------------------------------------------------------------------------------
# Parsers
# --------------------------------------------------------------------------------------
def _parse_srt(text: str) -> tuple[list[SubtitleCue], list[str]]:
    """Parse SubRip content."""
    cues: list[SubtitleCue] = []
    warnings: list[str] = []

    # Blocks are separated by one or more blank lines.
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        lines = [line for line in block.split("\n")]
        if not lines:
            continue

        # An index line is optional in the wild; find the timestamp line instead of
        # assuming it is always first.
        time_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if time_index is None:
            continue

        try:
            start_raw, end_raw = lines[time_index].split("-->", 1)
        except ValueError:
            warnings.append("skipped a malformed timestamp line")
            continue

        # Strip any trailing WebVTT cue settings ("align:start position:10%").
        end_raw = end_raw.strip().split(" ")[0]
        start_ms = _parse_srt_time(start_raw)
        end_ms = _parse_srt_time(end_raw)
        if start_ms is None or end_ms is None:
            warnings.append(f"unparseable timestamp: {lines[time_index]!r}")
            continue

        payload = "\n".join(lines[time_index + 1 :]).strip("\n")
        if not payload.strip():
            continue

        cues.append(SubtitleCue(start_ms=start_ms, end_ms=end_ms, text=payload))

    return cues, warnings


def _parse_vtt(text: str) -> tuple[list[SubtitleCue], list[str]]:
    """Parse WebVTT content.

    WebVTT adds ``NOTE`` blocks, ``STYLE`` blocks and per-cue settings, none of which the
    player needs; all three are skipped.
    """
    cues: list[SubtitleCue] = []
    warnings: list[str] = []

    body = text.lstrip("\ufeff")
    if body.upper().startswith("WEBVTT"):
        body = body.split("\n", 1)[1] if "\n" in body else ""

    # Drop NOTE and STYLE blocks, which run until the next blank line.
    body = re.sub(r"(?m)^(NOTE|STYLE|REGION)\b.*?(?=\n\s*\n|\Z)", "", body, flags=re.S)

    blocks = re.split(r"\n\s*\n", body.strip())
    for block in blocks:
        lines = block.split("\n")
        time_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if time_index is None:
            continue

        try:
            start_raw, end_raw = lines[time_index].split("-->", 1)
        except ValueError:
            continue
        end_raw = end_raw.strip().split(" ")[0]

        start_ms = _parse_srt_time(start_raw)
        end_ms = _parse_srt_time(end_raw)
        if start_ms is None or end_ms is None:
            warnings.append(f"unparseable WebVTT timestamp: {lines[time_index]!r}")
            continue

        payload = "\n".join(lines[time_index + 1 :]).strip("\n")
        if not payload.strip():
            continue

        cues.append(SubtitleCue(start_ms=start_ms, end_ms=end_ms, text=payload))

    return cues, warnings


def _parse_ass(text: str) -> tuple[list[SubtitleCue], list[SubtitleStyleDefinition], dict[str, str], list[str]]:
    """Parse ASS/SSA content, returning cues, styles, script info and warnings."""
    cues: list[SubtitleCue] = []
    styles: list[SubtitleStyleDefinition] = []
    script_info: dict[str, str] = {}
    warnings: list[str] = []

    section = ""
    dialogue_fields: list[str] = []
    style_fields: list[str] = []

    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("[") and line.endswith("]"):
            section = line.strip("[]").lower()
            continue

        if section == "script info" and ":" in line:
            key, _, value = line.partition(":")
            script_info[key.strip()] = value.strip()
            continue

        if section in ("v4+ styles", "v4 styles"):
            if line.lower().startswith("format:"):
                style_fields = [part.strip() for part in line.split(":", 1)[1].split(",")]
                continue
            if line.lower().startswith("style:") and style_fields:
                values = line.split(":", 1)[1].split(",")
                styles.append(_build_style(style_fields, values))
                continue
            continue

        if section == "events":
            if line.lower().startswith("format:"):
                dialogue_fields = [part.strip() for part in line.split(":", 1)[1].split(",")]
                continue
            lowered = line.lower()
            if lowered.startswith("dialogue:") and dialogue_fields:
                cue = _build_cue(dialogue_fields, line.split(":", 1)[1], warnings)
                if cue is not None:
                    cues.append(cue)
                continue
            # Comment: lines are intentionally ignored.

    if not dialogue_fields:
        warnings.append("ASS file has no [Events] Format line; cues may be incomplete")

    return cues, styles, script_info, warnings


def _build_style(fields: list[str], values: list[str]) -> SubtitleStyleDefinition:
    """Build a :class:`SubtitleStyleDefinition` from ASS field names and values."""
    data = dict(zip(fields, values))
    style = SubtitleStyleDefinition()

    def _get(*names: str, default: str = "") -> str:
        for name in names:
            for key, value in data.items():
                if key.lower() == name.lower():
                    return value.strip()
        return default

    style.name = _get("Name", default="Default") or "Default"
    style.font_name = _get("Fontname", "FontName", default="Segoe UI") or "Segoe UI"

    def _int(name: str, fallback: int) -> int:
        raw = _get(name)
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            return fallback

    def _float(name: str, fallback: float) -> float:
        raw = _get(name)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return fallback

    style.font_size = _int("Fontsize", style.font_size)
    style.primary_colour = _get("PrimaryColour", default=style.primary_colour) or style.primary_colour
    style.secondary_colour = _get("SecondaryColour", default=style.secondary_colour) or style.secondary_colour
    style.outline_colour = _get("OutlineColour", "BackColour", default=style.outline_colour) or style.outline_colour
    style.back_colour = _get("BackColour", default=style.back_colour) or style.back_colour
    style.bold = _int("Bold", style.bold)
    style.italic = _int("Italic", style.italic)
    style.underline = _int("Underline", style.underline)
    style.strike_out = _int("StrikeOut", style.strike_out)
    style.scale_x = _int("ScaleX", style.scale_x)
    style.scale_y = _int("ScaleY", style.scale_y)
    style.spacing = _int("Spacing", style.spacing)
    style.angle = _int("Angle", style.angle)
    style.border_style = _int("BorderStyle", style.border_style)
    style.outline = _float("Outline", style.outline)
    style.shadow = _float("Shadow", style.shadow)
    style.alignment = _int("Alignment", style.alignment)
    style.margin_l = _int("MarginL", style.margin_l)
    style.margin_r = _int("MarginR", style.margin_r)
    style.margin_v = _int("MarginV", style.margin_v)
    style.encoding = _int("Encoding", style.encoding)
    return style


def _build_cue(fields: list[str], payload: str, warnings: list[str]) -> SubtitleCue | None:
    """Build a :class:`SubtitleCue` from an ASS ``Dialogue:`` line.

    The final field is always the text and may itself contain commas, so the split is
    limited to ``len(fields) - 1`` separators — the classic ASS parsing trap.
    """
    parts = payload.split(",", len(fields) - 1)
    if len(parts) < len(fields):
        warnings.append("skipped an ASS dialogue line with too few fields")
        return None

    data = dict(zip(fields, parts))
    start_ms = _parse_ass_time(data.get("Start", ""))
    end_ms = _parse_ass_time(data.get("End", ""))
    if start_ms is None or end_ms is None:
        warnings.append("skipped an ASS dialogue line with unparseable timestamps")
        return None

    text = data.get("Text", "")
    return SubtitleCue(
        start_ms=start_ms,
        end_ms=end_ms,
        text=text.replace("\\N", "\n").replace("\\n", "\n"),
        style=data.get("Style", "Default").strip(),
        raw_fields=[
            data.get("Layer", "0"),
            data.get("MarginL", "0"),
            data.get("MarginR", "0"),
            data.get("MarginV", "0"),
            data.get("Effect", ""),
        ],
    )


def _parse_microdvd(text: str, fps: float = 23.976) -> tuple[list[SubtitleCue], list[str]]:
    """Parse MicroDVD content, which stores frame numbers rather than timestamps."""
    cues: list[SubtitleCue] = []
    warnings: list[str] = []
    frame_ms = 1000.0 / (fps if fps > 0 else 23.976)

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        match = re.match(r"^\{(\d+)\}\{(\d+)\}(.*)$", line)
        if not match:
            continue
        start_frame, end_frame, payload = match.groups()
        cues.append(
            SubtitleCue(
                start_ms=int(int(start_frame) * frame_ms),
                end_ms=int(int(end_frame) * frame_ms),
                text=payload.replace("|", "\n").strip(),
            )
        )

    if cues:
        warnings.append(f"MicroDVD timings assume {fps:g} fps")
    return cues, warnings


# --------------------------------------------------------------------------------------
# Public entry points
# --------------------------------------------------------------------------------------
def parse_subtitle_text(
    text: str, *, fmt: SubtitleFormat | None = None, fps: float = 23.976
) -> SubtitleDocument:
    """Parse already-decoded subtitle *text*."""
    document = SubtitleDocument()
    resolved = fmt or detect_format(text)
    document.format = resolved

    if resolved is SubtitleFormat.SRT:
        document.cues, document.warnings = _parse_srt(text)
    elif resolved is SubtitleFormat.VTT:
        document.cues, document.warnings = _parse_vtt(text)
    elif resolved in (SubtitleFormat.ASS, SubtitleFormat.SSA):
        (
            document.cues,
            document.styles,
            document.script_info,
            document.warnings,
        ) = _parse_ass(text)
    elif resolved is SubtitleFormat.MICRODVD:
        document.cues, document.warnings = _parse_microdvd(text, fps=fps)
    else:
        # Last resort: several formats in circulation are plain "time --> time / text" with
        # no header at all.  Trying SubRip costs nothing and rescues those files.
        document.cues, document.warnings = _parse_srt(text)
        if document.cues:
            document.format = SubtitleFormat.SRT
            document.warnings.append("format could not be identified; parsed as SubRip")

    document.cues = document.sorted_cues()
    return document


def parse_subtitle_file(path: str | Path, *, fps: float = 23.976) -> SubtitleDocument:
    """Read and parse a subtitle file, repairing its encoding.

    The file's encoding is detected automatically and the content is decoded to text, so the
    returned document is always clean Unicode regardless of what was on disk.  This is the
    step that makes a Windows-1256 Persian subtitle file usable.
    """
    subtitle_path = Path(path)
    if not subtitle_path.is_file():
        raise FileNotFoundError(f"Subtitle file not found: {subtitle_path}")

    text, detection = transcode_to_utf8(subtitle_path)
    document = parse_subtitle_text(text, fps=fps)
    document.encoding = detection
    document.source_path = str(subtitle_path)

    if not detection.is_utf8:
        logger.info(
            "subtitle %s was %s; decoded and normalised to UTF-8",
            subtitle_path.name,
            detection.encoding,
        )
    if document.warnings:
        logger.debug("subtitle %s: %s", subtitle_path.name, "; ".join(document.warnings))
    return document


def serialize_srt(document: SubtitleDocument | list[SubtitleCue]) -> str:
    """Render cues as SubRip text.

    Markup is stripped rather than carried over: SRT has no way to express ASS override
    blocks, and leaving ``{\\an8}`` in the text would display it literally.
    """
    cues = document.cues if isinstance(document, SubtitleDocument) else document
    blocks: list[str] = []
    for position, cue in enumerate(sorted(cues, key=lambda c: c.start_ms), start=1):
        text = _strip_markup(cue.text) if isinstance(document, SubtitleDocument) else cue.text
        if not text.strip():
            continue
        blocks.append(
            f"{position}\n"
            f"{format_srt_time(cue.start_ms)} --> {format_srt_time(cue.end_ms)}\n"
            f"{text.strip()}\n"
        )
    return "\n".join(blocks)


def serialize_ass(
    document: SubtitleDocument | list[SubtitleCue],
    style: SubtitleStyleDefinition | None = None,
    *,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
    title: str = "LiveStreamer",
) -> str:
    """Render cues as an ASS file using *style*.

    This is the mechanism behind the style controls that libVLC's own options cannot
    express: vertical placement (``alignment`` 1-9), a background box (``border_style`` 3)
    and exact font metrics are all native ASS concepts, so writing a styled ASS file gives
    the player control that would otherwise be impossible while keeping rendering native to
    libVLC (libass).
    """
    active_style = style or SubtitleStyleDefinition()
    cues = document.cues if isinstance(document, SubtitleDocument) else document
    cues = sorted(cues, key=lambda c: c.start_ms)

    header = [
        "[Script Info]",
        f"Title: {title}",
        "ScriptType: v4.00+",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        f"PlayResX: {play_res_x}",
        f"PlayResY: {play_res_y}",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        active_style.to_ass_line(),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    body: list[str] = []
    for cue in cues:
        text = cue.text.strip()
        if not text:
            continue
        # ASS uses a literal \N for a line break; any pre-existing escapes must not double up.
        text = text.replace("\r\n", "\n").replace("\n", "\\N")
        body.append(
            f"Dialogue: 0,{format_ass_time(cue.start_ms)},{format_ass_time(cue.end_ms)},"
            f"{active_style.name},,0,0,0,,{text}"
        )

    return "\n".join(header + body) + "\n"
