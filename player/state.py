"""Framework-agnostic domain models describing playback state, tracks and metadata.

This module deliberately imports **nothing** from Qt or from :mod:`vlc`.  It is the
shared vocabulary spoken by the player layer, the service layer and the UI layer, which
is what allows the UI to be tested and driven without a running multimedia engine.

Contents
--------
* :class:`PlaybackState` – the authoritative playback state machine vocabulary.
* :class:`TrackType` / :class:`TrackInfo` – audio, video and subtitle track models.
* :class:`MediaInfo` – a snapshot of the currently loaded media.
* :class:`StreamKind` / :func:`classify_stream` – URL classification used to pick
  per-protocol libVLC options (HLS, DASH, RTSP, RTMP, progressive HTTP, local file).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import PurePosixPath
from urllib.parse import urlparse

from LiveStreamer.i18n import t

__all__ = [
    "PlaybackState",
    "TrackType",
    "TrackInfo",
    "MediaInfo",
    "StreamKind",
    "classify_stream",
    "is_live_url",
    "TERMINAL_STATES",
]


# --------------------------------------------------------------------------------------
# Playback state machine
# --------------------------------------------------------------------------------------
class PlaybackState(str, Enum):
    """States a media session can occupy.

    The transitions are intentionally close to libVLC's own vocabulary so that the
    backend can map its native events onto them without inventing behaviour.

    ``IDLE -> OPENING -> BUFFERING -> PLAYING <-> PAUSED``
    ``PLAYING -> RECONNECTING -> PLAYING``
    ``* -> STOPPED -> IDLE``
    """

    IDLE = "idle"
    OPENING = "opening"
    BUFFERING = "buffering"
    PLAYING = "playing"
    PAUSED = "paused"
    STOPPED = "stopped"
    ENDED = "ended"
    RECONNECTING = "reconnecting"
    ERROR = "error"

    @property
    def is_active(self) -> bool:
        """``True`` when a media session exists and is expected to produce frames."""
        return self in _ACTIVE_STATES

    @property
    def is_terminal(self) -> bool:
        """``True`` when the state ends a session and no further media will be played."""
        return self in TERMINAL_STATES

    @property
    def is_transport_running(self) -> bool:
        """``True`` when the transport clock is advancing (playing or buffering)."""
        return self in (PlaybackState.PLAYING, PlaybackState.BUFFERING)


_ACTIVE_STATES = frozenset(
    {
        PlaybackState.OPENING,
        PlaybackState.BUFFERING,
        PlaybackState.PLAYING,
        PlaybackState.PAUSED,
        PlaybackState.RECONNECTING,
    }
)

TERMINAL_STATES = frozenset(
    {PlaybackState.IDLE, PlaybackState.STOPPED, PlaybackState.ENDED, PlaybackState.ERROR}
)


# --------------------------------------------------------------------------------------
# Track models
# --------------------------------------------------------------------------------------
class TrackType(str, Enum):
    """The three elementary stream categories exposed by libVLC."""

    VIDEO = "video"
    AUDIO = "audio"
    SUBTITLE = "subtitle"


@dataclass(slots=True)
class TrackInfo:
    """A single elementary stream (one audio language, one subtitle, one video layer).

    Attributes
    ----------
    track_id:
        libVLC's numeric identifier.  ``-1`` is the canonical "disabled" pseudo-track.
    type:
        Which elementary stream category this track belongs to.
    name:
        Human readable label, already disambiguated for display in a menu.
    language:
        ISO-639-1/2 code when libVLC reports one (``"fa"``, ``"eng"`` …).  Empty when
        the container carries no language metadata.
    codec:
        Four-character codec tag or codec description (``"aac"``, ``"subt"``, ``"h264"``).
    """

    track_id: int
    type: TrackType
    name: str = ""
    language: str = ""
    codec: str = ""
    channels: int = 0
    sample_rate: int = 0
    bitrate: int = 0
    width: int = 0
    height: int = 0
    frame_rate: float = 0.0
    description: str = ""

    @property
    def is_disabled(self) -> bool:
        """``True`` for the synthetic "Disable"/"None" entry that libVLC always emits."""
        return self.track_id < 0

    @property
    def language_tag(self) -> str:
        """Short uppercase language badge for compact UI presentation."""
        return self.language.split("-")[0].upper() if self.language else ""

    def display_label(self, *, fallback_index: int | None = None) -> str:
        """Return the best available label, never an empty string."""
        if self.name:
            return self.name
        if self.language:
            return self.language.upper()
        if self.codec:
            return self.codec.upper()
        if fallback_index is not None:
            return t("track.n", id=fallback_index)
        return t("track.n", id=self.track_id)

    def merged_with(self, other: "TrackInfo") -> "TrackInfo":
        """Return a copy enriched with the non-empty fields of *other*.

        libVLC reports track metadata from two independent sources – the container
        description list and :meth:`libvlc.Media.get_tracks` – and neither is complete on
        its own.  Merging them yields labels such as ``"Persian (fa) [subt]"`` instead of
        a bare ``"Track 3"``.
        """
        return replace(
            self,
            name=self.name or other.name,
            language=self.language or other.language,
            codec=self.codec or other.codec,
            channels=self.channels or other.channels,
            sample_rate=self.sample_rate or other.sample_rate,
            bitrate=self.bitrate or other.bitrate,
            width=self.width or other.width,
            height=self.height or other.height,
            frame_rate=self.frame_rate or other.frame_rate,
            description=self.description or other.description,
        )


# --------------------------------------------------------------------------------------
# Media information
# --------------------------------------------------------------------------------------
@dataclass(slots=True)
class MediaInfo:
    """Snapshot of everything the engine knows about the loaded media.

    The UI renders this verbatim in the stream-information panel, so the field set is
    intentionally close to what a broadcast engineer expects to see.
    """

    uri: str = ""
    title: str = ""
    duration_ms: int = 0
    is_live: bool = False
    is_seekable: bool = True
    kind: "StreamKind" = None  # type: ignore[assignment]  # filled below
    video_tracks: list[TrackInfo] = field(default_factory=list)
    audio_tracks: list[TrackInfo] = field(default_factory=list)
    subtitle_tracks: list[TrackInfo] = field(default_factory=list)
    video_codec: str = ""
    audio_codec: str = ""
    width: int = 0
    height: int = 0
    frame_rate: float = 0.0
    bitrate: int = 0
    container: str = ""
    audio_channels: int = 0
    audio_sample_rate: int = 0
    dropped_frames: int = 0
    decoded_video: int = 0
    decoded_audio: int = 0
    demux_bitrate: float = 0.0
    input_bitrate: float = 0.0
    hardware_decoding: str = ""
    read_bytes: int = 0
    demux_read_bytes: int = 0

    def __post_init__(self) -> None:
        if self.kind is None:
            self.kind = classify_stream(self.uri)

    # -- Derived presentation helpers -------------------------------------------------
    @property
    def resolution_label(self) -> str:
        """``"1920 x 1080"`` or an em dash when unknown."""
        if self.width and self.height:
            return f"{self.width} x {self.height}"
        return "—"

    @property
    def fps_label(self) -> str:
        """Frame rate with a sensible number of decimals."""
        if self.frame_rate <= 0:
            return "—"
        return f"{self.frame_rate:.2f} fps"

    @property
    def bitrate_label(self) -> str:
        """Human readable bitrate for the information panel."""
        if self.bitrate <= 0:
            return "—"
        if self.bitrate >= 1_000_000:
            return f"{self.bitrate / 1_000_000:.2f} Mb/s"
        return f"{self.bitrate / 1000:.0f} kb/s"

    @property
    def duration_label(self) -> str:
        """``"LIVE"`` for live sources, otherwise a formatted duration."""
        if self.is_live:
            return t("status.live")
        return format_timecode(self.duration_ms)

    @property
    def aspect_ratio(self) -> float:
        """Width divided by height, or ``16/9`` when the size is not yet known."""
        if self.width and self.height:
            return self.width / self.height
        return 16.0 / 9.0


def format_timecode(milliseconds: int) -> str:
    """Format *milliseconds* as ``H:MM:SS`` (or ``MM:SS`` for sub-hour durations)."""
    if milliseconds is None or milliseconds < 0:
        return "--:--"
    total_seconds = int(milliseconds // 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


# --------------------------------------------------------------------------------------
# Stream classification
# --------------------------------------------------------------------------------------
class StreamKind(str, Enum):
    """Transport family of a stream, used to select protocol-specific options."""

    HLS = "hls"
    DASH = "dash"
    RTSP = "rtsp"
    RTMP = "rtmp"
    MMS = "mms"
    HTTP = "http"
    UDP = "udp"
    LOCAL_FILE = "local_file"
    UNKNOWN = "unknown"

    @property
    def label(self) -> str:
        """Human readable transport name for the UI, in the active language."""
        return t(_STREAM_KIND_KEYS[self])

    @property
    def is_network(self) -> bool:
        """``True`` for anything that is not read from the local filesystem."""
        return self is not StreamKind.LOCAL_FILE and self is not StreamKind.UNKNOWN

    @property
    def is_streaming(self) -> bool:
        """``True`` for transports that are normally live and non-seekable."""
        return self in _LIVE_ORIENTED_KINDS


#: Catalog key per transport family.  Protocol acronyms (HLS, RTSP, DASH …) are proper
#: names and read the same in every language, but "Local file" and "Unknown" do not.
_STREAM_KIND_KEYS: dict[StreamKind, str] = {
    StreamKind.HLS: "stream_kind.hls",
    StreamKind.DASH: "stream_kind.dash",
    StreamKind.RTSP: "stream_kind.rtsp",
    StreamKind.RTMP: "stream_kind.rtmp",
    StreamKind.MMS: "stream_kind.mms",
    StreamKind.HTTP: "stream_kind.http",
    StreamKind.UDP: "stream_kind.udp",
    StreamKind.LOCAL_FILE: "stream_kind.local_file",
    StreamKind.UNKNOWN: "stream_kind.unknown",
}


_LIVE_ORIENTED_KINDS = frozenset(
    {
        StreamKind.HLS,
        StreamKind.DASH,
        StreamKind.RTSP,
        StreamKind.RTMP,
        StreamKind.MMS,
        StreamKind.UDP,
    }
)

#: Local file extensions libVLC plays natively.  Used by the URL classifier and by the
#: subtitle sidecar discovery logic.
VIDEO_EXTENSIONS = frozenset(
    {
        ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpg",
        ".mpeg", ".ts", ".m2ts", ".mts", ".vob", ".ogv", ".3gp", ".divx", ".rmvb",
    }
)

_SCHEME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://")


def classify_stream(url: str) -> StreamKind:
    """Determine the transport family of *url*.

    The function tolerates the sloppy input users paste into a URL box: bare
    ``host/path`` strings, uppercase schemes, query strings that hide the real extension
    (very common for CDN signed URLs) and Windows paths.

    Examples
    --------
    >>> classify_stream("https://cdn.example.com/live/index.m3u8?token=abc")
    <StreamKind.HLS: 'hls'>
    >>> classify_stream("D:/media/movie.mkv")
    <StreamKind.LOCAL_FILE: 'local_file'>
    """
    if not url:
        return StreamKind.UNKNOWN

    candidate = url.strip().strip('"').strip("'")
    if not candidate:
        return StreamKind.UNKNOWN

    lowered = candidate.lower()

    # A Windows drive letter ("C:\..." or "C:/...") or a UNC path is always a local file.
    if re.match(r"^[a-zA-Z]:[\\/]", candidate) or lowered.startswith("\\\\"):
        return StreamKind.LOCAL_FILE

    if not _SCHEME_PATTERN.match(candidate):
        # No scheme at all: treat as a local path when the extension matches, otherwise
        # assume the user pasted a host and be permissive about it being a stream.
        suffix = _suffix_of(lowered)
        if suffix in VIDEO_EXTENSIONS or suffix in {".m3u8", ".mpd", ".m3u"}:
            return _kind_from_extension(suffix)
        return StreamKind.HTTP if "/" in candidate else StreamKind.LOCAL_FILE

    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()

    if scheme in ("rtsp", "rtsps"):
        return StreamKind.RTSP
    if scheme in ("rtmp", "rtmps", "rtmpt", "rtmpe"):
        return StreamKind.RTMP
    if scheme in ("mms", "mmsh", "mmst"):
        return StreamKind.MMS
    if scheme in ("udp", "rtp"):
        return StreamKind.UDP
    if scheme == "file":
        return StreamKind.LOCAL_FILE
    if scheme in ("http", "https"):
        # Inspect both the path and the full query string: signed CDN URLs frequently
        # append the manifest name inside a query parameter.
        suffix = _suffix_of(parsed.path.lower())
        if suffix in (".m3u8", ".m3u"):
            return StreamKind.HLS
        if suffix == ".mpd":
            return StreamKind.DASH
        if suffix in VIDEO_EXTENSIONS:
            return StreamKind.HTTP
        if ".m3u8" in lowered or "m3u8" in lowered:
            return StreamKind.HLS
        if ".mpd" in lowered:
            return StreamKind.DASH
        return StreamKind.HTTP

    return StreamKind.UNKNOWN


def _suffix_of(path: str) -> str:
    """Return the lower-case suffix of *path*, or ``""`` when there is none."""
    suffix = PurePosixPath(path).suffix
    return suffix.lower()


def _kind_from_extension(suffix: str) -> StreamKind:
    if suffix in (".m3u8", ".m3u"):
        return StreamKind.HLS
    if suffix == ".mpd":
        return StreamKind.DASH
    return StreamKind.LOCAL_FILE


def is_live_url(url: str) -> bool:
    """Best-effort guess at whether *url* denotes a live source.

    Only used to pre-configure the UI before the engine has probed the media; the
    authoritative answer always comes from libVLC (``duration <= 0``).
    """
    kind = classify_stream(url)
    if kind is StreamKind.LOCAL_FILE:
        return False
    return kind.is_streaming
