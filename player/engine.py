"""The :class:`MediaEngine` interface — the only playback contract the UI knows about.

Design intent
-------------
The UI layer must never import :mod:`vlc`.  Everything it needs is expressed by this
abstract base class, so a different backend (mpv, GStreamer, a headless test double)
could be dropped in without touching a single widget.  That is what makes the player
layer unit-testable and the application genuinely modular.

The concrete implementation lives in
:mod:`LiveStreamer.player.vlc_backend` and is instantiated through :func:`create_engine`.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from LiveStreamer.i18n import t
from LiveStreamer.player.events import EventBus
from LiveStreamer.player.state import MediaInfo, PlaybackState, TrackInfo

__all__ = [
    "MediaEngine",
    "EngineCapabilities",
    "PlayerError",
    "EngineUnavailableError",
    "MediaOpenError",
    "TrackOperationError",
    "UnsupportedOperationError",
    "create_engine",
]

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------------------
# Exception hierarchy
# --------------------------------------------------------------------------------------
class PlayerError(Exception):
    """Base class for every recoverable player failure."""

    def __init__(self, message: str, *, detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class EngineUnavailableError(PlayerError):
    """libVLC (or the chosen backend) could not be initialised on this machine."""


class MediaOpenError(PlayerError):
    """The media could not be opened (bad URL, unsupported container, dead server)."""


class TrackOperationError(PlayerError):
    """A track selection or subtitle operation failed."""


class UnsupportedOperationError(PlayerError):
    """The backend does not implement the requested operation."""


# --------------------------------------------------------------------------------------
# Capabilities
# --------------------------------------------------------------------------------------
@dataclass(slots=True)
class EngineCapabilities:
    """What the active backend can actually do on this machine.

    The UI consults this to grey out controls instead of offering buttons that silently
    do nothing — a small detail that separates a polished application from a demo.
    """

    name: str = "unknown"
    version: str = ""
    can_seek: bool = True
    can_set_rate: bool = True
    can_snapshot: bool = True
    can_select_audio_track: bool = True
    can_select_subtitle_track: bool = True
    can_set_subtitle_delay: bool = True
    can_load_external_subtitles: bool = True
    supports_hardware_decoding: bool = True
    supports_fullscreen: bool = True
    supported_schemes: tuple[str, ...] = ()
    hardware_decoding_mode: str = "auto"
    extra: dict[str, Any] = field(default_factory=dict)

    def describe(self) -> str:
        """Single-line summary for the About dialog and the logs."""
        version = f" {self.version}" if self.version else ""
        return f"{self.name}{version}"


# --------------------------------------------------------------------------------------
# The interface
# --------------------------------------------------------------------------------------
class MediaEngine(ABC):
    """Abstract playback engine.

    Implementations own a media session and publish typed events on :attr:`events`.
    Every method is expected to be **non-blocking**: network work happens on the
    backend's own threads, never on the caller's.

    Threading contract
    ------------------
    All public methods may be called from the GUI thread.  Implementations must marshal
    internally where a library call is not thread-safe.  Callbacks published on
    :attr:`events` originate from backend threads — subscribers must not touch widgets
    from them (see :mod:`LiveStreamer.player.events`).
    """

    def __init__(self) -> None:
        self.events = EventBus(name=type(self).__name__)

    # -- Capabilities -----------------------------------------------------------------
    @property
    @abstractmethod
    def capabilities(self) -> EngineCapabilities:
        """Static capabilities of the backend on this machine."""

    # -- State observation ------------------------------------------------------------
    @property
    @abstractmethod
    def state(self) -> PlaybackState:
        """Current playback state."""

    @property
    @abstractmethod
    def position_ms(self) -> int:
        """Current transport position in milliseconds."""

    @property
    @abstractmethod
    def duration_ms(self) -> int:
        """Media duration in milliseconds; ``0`` for live sources."""

    @property
    @abstractmethod
    def volume(self) -> int:
        """Output volume, 0-100."""

    @property
    @abstractmethod
    def muted(self) -> bool:
        """Whether audio output is muted."""

    @property
    @abstractmethod
    def rate(self) -> float:
        """Playback speed multiplier."""

    @property
    @abstractmethod
    def subtitle_delay_ms(self) -> int:
        """Active subtitle synchronisation offset in milliseconds."""

    @property
    @abstractmethod
    def media_info(self) -> MediaInfo:
        """Most recent metadata snapshot for the loaded media."""

    @property
    def is_live(self) -> bool:
        """``True`` when the current source is live (no finite duration)."""
        return self.media_info.is_live or self.duration_ms <= 0

    @property
    def recovery_position_ms(self) -> int:
        """The position a recovery should restore, or ``0`` when there is none to restore.

        This is deliberately *not* the same question as :attr:`position_ms`.  After an input
        failure libVLC reports ``0`` — the position of the stream it has just torn down — so
        asking the transport clock where the viewer was is exactly how a recoverable network
        fault turned into "the film starts again from the beginning".  Implementations that
        can remember the last position that was genuinely playable report it here.
        """
        return 0 if self.is_live else max(0, self.position_ms)

    # -- Transport --------------------------------------------------------------------
    @abstractmethod
    def open(
        self,
        uri: str,
        *,
        autoplay: bool = True,
        start_position_ms: int = 0,
        extra_options: list[str] | None = None,
    ) -> None:
        """Load *uri* and optionally start playback.

        Parameters
        ----------
        uri:
            Any URL or path accepted by the backend.
        autoplay:
            Start playing as soon as the media is parsed.
        start_position_ms:
            Resume point.  Ignored for live sources.
        extra_options:
            Backend-specific ``key=value`` options appended to the media item, e.g.
            ``["http-referrer=https://example.com"]``.
        """

    @abstractmethod
    def play(self) -> None:
        """Start or resume playback."""

    @abstractmethod
    def pause(self) -> None:
        """Pause playback.  A no-op when nothing is playing."""

    @abstractmethod
    def stop(self) -> None:
        """Stop playback and release the media."""

    def toggle_pause(self) -> None:
        """Pause when playing, resume otherwise."""
        if self.state is PlaybackState.PLAYING:
            self.pause()
        else:
            self.play()

    @abstractmethod
    def seek(self, position_ms: int) -> None:
        """Jump to an absolute *position_ms*."""

    def nudge(self) -> bool:
        """Ask the backend to re-fetch the current position *without* recreating anything.

        This is the cheap, non-destructive recovery a stall detector should try before it
        destroys the session.  Returning ``False`` means the backend cannot do it in place,
        which is the safe default: a backend that does not override this simply escalates to
        whatever recovery its owner provides.

        The concrete implementation is :meth:`VLCBackend.nudge`, which re-issues ``set_time``
        at the current position so the HTTP access drops a dead connection and issues a fresh
        ``Range`` request.
        """
        return False

    def seek_relative(self, delta_ms: int) -> None:
        """Jump *delta_ms* relative to the current position, clamped to the media.

        The arithmetic lives in :meth:`relative_target_ms` so that a backend with a seek in
        flight can resolve the step against the position the viewer *intends* to be at.
        """
        self.seek(self.relative_target_ms(delta_ms))

    def relative_target_ms(self, delta_ms: int) -> int:
        """Resolve *delta_ms* against the current position, clamped to the media.

        Backends override this when a seek can be outstanding: stepping from the last
        transport *reading* collapses four quick Right presses into a single +10 s, because
        every one of them observes the same not-yet-updated position.
        """
        target = max(0, self.position_ms + delta_ms)
        if self.duration_ms > 0:
            target = min(target, max(0, self.duration_ms - 500))
        return target

    # -- Audio ------------------------------------------------------------------------
    @abstractmethod
    def set_volume(self, volume: int) -> None:
        """Set output volume, clamped to 0-100."""

    @abstractmethod
    def set_muted(self, muted: bool) -> None:
        """Enable or disable mute."""

    # -- Video ------------------------------------------------------------------------
    @abstractmethod
    def set_rate(self, rate: float) -> None:
        """Set the playback speed multiplier (clamped to the backend's supported range)."""

    @abstractmethod
    def attach_video_window(self, handle: int) -> None:
        """Render video into the native window identified by *handle*.

        On Windows this is an ``HWND``; on X11 an ``Window`` id; on macOS an ``NSView``
        pointer.  Passing ``0`` detaches.
        """

    @abstractmethod
    def set_fullscreen(self, fullscreen: bool) -> None:
        """Ask the backend to take over the display for fullscreen playback."""

    @abstractmethod
    def take_snapshot(self, destination: str | Path, width: int = 0, height: int = 0) -> bool:
        """Write a PNG/JPEG snapshot of the current frame to *destination*."""

    # -- Tracks -----------------------------------------------------------------------
    @abstractmethod
    def audio_tracks(self) -> list[TrackInfo]:
        """All available audio tracks, including the synthetic "Disable" entry."""

    @abstractmethod
    def video_tracks(self) -> list[TrackInfo]:
        """All available video tracks (multi-angle MKV files can expose several)."""

    @abstractmethod
    def subtitle_tracks(self) -> list[TrackInfo]:
        """All available subtitle tracks, including the synthetic "Disable" entry."""

    @abstractmethod
    def set_audio_track(self, track_id: int) -> None:
        """Switch the active audio track.  ``-1`` disables audio."""

    @abstractmethod
    def set_subtitle_track(self, track_id: int) -> None:
        """Switch the active subtitle track.  ``-1`` disables subtitles."""

    @property
    @abstractmethod
    def audio_track_id(self) -> int:
        """Identifier of the active audio track, or ``-1``."""

    @property
    @abstractmethod
    def subtitle_track_id(self) -> int:
        """Identifier of the active subtitle track, or ``-1``."""

    # -- Subtitles --------------------------------------------------------------------
    @abstractmethod
    def add_subtitle_file(self, path: str | Path, *, select: bool = True) -> int:
        """Attach an external subtitle file.

        Returns the identifier of the newly created subtitle track, or ``-1`` when the
        backend could not add it.
        """

    @abstractmethod
    def set_subtitle_delay(self, delay_ms: int) -> None:
        """Apply a subtitle synchronisation offset, in milliseconds."""

    # -- Metadata ---------------------------------------------------------------------
    @abstractmethod
    def refresh_media_info(self) -> MediaInfo:
        """Re-read metadata and statistics from the backend."""

    @abstractmethod
    def shutdown(self) -> None:
        """Release every native resource.  After this call the engine is unusable."""

    # -- Lifecycle helpers ------------------------------------------------------------
    def __enter__(self) -> "MediaEngine":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.shutdown()


# --------------------------------------------------------------------------------------
# Factory
# --------------------------------------------------------------------------------------
def create_engine(
    *,
    settings: Any | None = None,
    subtitle_options: list[str] | None = None,
    prefer: str = "vlc",
) -> MediaEngine:
    """Instantiate the best available backend.

    Parameters
    ----------
    settings:
        Optional :class:`~LiveStreamer.config.settings.ApplicationSettings` used to seed
        engine options (buffering, hardware decoding, subtitle styling).
    subtitle_options:
        Extra libVLC *instance* options that style embedded subtitle tracks
        (``--freetype-font``, ``--freetype-color`` …).  They are read by libVLC when the
        subtitle decoder is instantiated, so they can only be supplied here, at construction
        — a later style change needs the stream reopened.  The subtitle subsystem builds
        them; this module stays free of styling knowledge.
    prefer:
        Backend name to prefer.  Only ``"vlc"`` ships today; the parameter exists so that
        alternative backends can be added without changing call sites.

    Raises
    ------
    EngineUnavailableError
        When no usable backend is present.  The message is written to be shown directly
        to the user, including the exact download link for libVLC.
    """
    if prefer != "vlc":
        raise EngineUnavailableError(
            t("engine.unavailable.unknown_backend", backend=prefer),
            detail=t("engine.unavailable.supported_backends"),
        )

    # Imported lazily so that merely importing the player package never requires libVLC
    # to be installed — important for the test-suite and for the config/build tooling.
    from LiveStreamer.player.vlc_backend import VLCBackend

    return VLCBackend(settings=settings, subtitle_options=subtitle_options)
