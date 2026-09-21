"""Typed playback events and a thread-safe publish/subscribe bus.

Why this module exists
----------------------
libVLC invokes its event callbacks on **internal C threads**, not on the Qt main thread.
Touching a widget from those callbacks corrupts the UI and is one of the classic causes
of random crashes in Python media players.

The architecture therefore splits the problem in two:

1. :class:`VLCBackend` translates raw libVLC callbacks into the typed dataclasses defined
   here and publishes them on an :class:`EventBus`.  This layer knows nothing about Qt.
2. :class:`~LiveStreamer.player.qt_bridge.QtEventBridge` subscribes to the bus and
   re-emits every event as a Qt signal, which Qt then delivers on the main thread.

Keeping this module free of Qt imports means the whole event pipeline can be unit-tested
without a display, and the player layer stays reusable outside a GUI context.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, TypeVar

from LiveStreamer.player.state import MediaInfo, PlaybackState, TrackInfo

__all__ = [
    "PlayerEvent",
    "StateChanged",
    "PositionChanged",
    "LengthChanged",
    "SeekCompleted",
    "VolumeChanged",
    "MuteChanged",
    "RateChanged",
    "TracksDiscovered",
    "AudioTrackChanged",
    "SubtitleTrackChanged",
    "SubtitleDelayChanged",
    "BufferingProgress",
    "MediaOpened",
    "PlaybackFinished",
    "PlayerError",
    "ConnectionStateChanged",
    "SnapshotTaken",
    "EventBus",
    "ErrorSeverity",
]

logger = logging.getLogger(__name__)

E = TypeVar("E", bound="PlayerEvent")


# --------------------------------------------------------------------------------------
# Event payloads
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class PlayerEvent:
    """Base class for every event published by the player layer.

    Events are frozen dataclasses: they cross thread boundaries and are sometimes queued,
    so immutability removes a whole class of race conditions.
    """

    #: Monotonic sequence number assigned by the bus, useful for debugging ordering.
    sequence: int = field(default=0, compare=False)


@dataclass(frozen=True, slots=True)
class StateChanged(PlayerEvent):
    """The playback state machine advanced."""

    state: PlaybackState = PlaybackState.IDLE
    previous: PlaybackState = PlaybackState.IDLE
    reason: str = ""


@dataclass(frozen=True, slots=True)
class PositionChanged(PlayerEvent):
    """Transport position advanced.  Emitted at a throttled rate, not per frame."""

    position_ms: int = 0
    duration_ms: int = 0
    progress: float = 0.0

    @property
    def is_live(self) -> bool:
        """``True`` when the source reports no finite duration."""
        return self.duration_ms <= 0


@dataclass(frozen=True, slots=True)
class LengthChanged(PlayerEvent):
    """The reported media duration changed (common for HLS/DASH as segments arrive)."""

    duration_ms: int = 0


@dataclass(frozen=True, slots=True)
class SeekCompleted(PlayerEvent):
    """A seek request finished, successfully or not."""

    requested_ms: int = 0
    actual_ms: int = 0
    success: bool = True


@dataclass(frozen=True, slots=True)
class VolumeChanged(PlayerEvent):
    """Output volume changed (0-100)."""

    volume: int = 0


@dataclass(frozen=True, slots=True)
class MuteChanged(PlayerEvent):
    """Mute state toggled."""

    muted: bool = False


@dataclass(frozen=True, slots=True)
class RateChanged(PlayerEvent):
    """Playback speed changed."""

    rate: float = 1.0


@dataclass(frozen=True, slots=True)
class TracksDiscovered(PlayerEvent):
    """The elementary stream list is known and can be presented to the user."""

    audio: tuple[TrackInfo, ...] = ()
    video: tuple[TrackInfo, ...] = ()
    subtitles: tuple[TrackInfo, ...] = ()
    media_info: MediaInfo | None = None


@dataclass(frozen=True, slots=True)
class AudioTrackChanged(PlayerEvent):
    """The active audio track changed."""

    track_id: int = -1
    track: TrackInfo | None = None


@dataclass(frozen=True, slots=True)
class SubtitleTrackChanged(PlayerEvent):
    """The active subtitle track changed (including selection of "Disable")."""

    track_id: int = -1
    track: TrackInfo | None = None


@dataclass(frozen=True, slots=True)
class SubtitleDelayChanged(PlayerEvent):
    """Subtitle synchronisation offset changed."""

    delay_ms: int = 0


@dataclass(frozen=True, slots=True)
class BufferingProgress(PlayerEvent):
    """The engine is filling its buffer.  ``percent`` is 0-100, or 100 when unknown."""

    percent: int = 0


@dataclass(frozen=True, slots=True)
class MediaOpened(PlayerEvent):
    """A media item finished opening and metadata is available."""

    uri: str = ""
    media_info: MediaInfo | None = None


@dataclass(frozen=True, slots=True)
class PlaybackFinished(PlayerEvent):
    """The media reached its natural end."""

    uri: str = ""


class ErrorSeverity(str):
    """Marker namespace documenting the ``severity`` values used by :class:`PlayerError`."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    FATAL = "fatal"


@dataclass(frozen=True, slots=True)
class PlayerError(PlayerEvent):
    """Something went wrong.  Always surfaced to the user as a notification + log line."""

    message: str = ""
    severity: str = ErrorSeverity.ERROR
    category: str = "general"
    detail: str = ""
    recoverable: bool = True


@dataclass(frozen=True, slots=True)
class ConnectionStateChanged(PlayerEvent):
    """Network-level state for the reconnect subsystem and the status indicator."""

    connected: bool = False
    reconnecting: bool = False
    attempt: int = 0
    max_attempts: int = 0
    detail: str = ""


@dataclass(frozen=True, slots=True)
class SnapshotTaken(PlayerEvent):
    """A screenshot was written to disk."""

    path: str = ""
    success: bool = True


# --------------------------------------------------------------------------------------
# Event bus
# --------------------------------------------------------------------------------------
EventHandler = Callable[[Any], None]


class EventBus:
    """Thread-safe synchronous publish/subscribe dispatcher.

    Dispatch is *synchronous*: the publishing thread runs the handlers.  That is the
    right trade-off here because the only subscriber that matters
    (:class:`~LiveStreamer.player.qt_bridge.QtEventBridge`) does nothing but emit a Qt
    signal, and Qt handles the cross-thread hop itself.  Handlers must therefore stay
    cheap — they must never block, and they must never touch widgets directly.

    A misbehaving handler is logged and skipped rather than being allowed to break the
    publishing path: a broken listener must never take down playback.
    """

    def __init__(self, *, name: str = "player") -> None:
        self._handlers: dict[type, list[EventHandler]] = defaultdict(list)
        self._global_handlers: list[EventHandler] = []
        self._lock = threading.RLock()
        self._sequence = 0
        self._name = name
        #: Set to ``False`` to silence dispatch entirely (used during shutdown).
        self.enabled = True

    # -- Subscription -----------------------------------------------------------------
    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> Callable[[], None]:
        """Register *handler* for *event_type* and return an unsubscribe callable.

        Handlers registered for a base class (e.g. :class:`PlayerEvent`) receive every
        subclass instance, which is what :meth:`subscribe_all` relies on.
        """
        with self._lock:
            self._handlers[event_type].append(handler)

        def _unsubscribe() -> None:
            with self._lock:
                try:
                    self._handlers[event_type].remove(handler)
                except (KeyError, ValueError):  # pragma: no cover - already removed
                    pass

        return _unsubscribe

    def subscribe_all(self, handler: EventHandler) -> Callable[[], None]:
        """Register *handler* for every event, in addition to typed subscriptions."""
        with self._lock:
            self._global_handlers.append(handler)

        def _unsubscribe() -> None:
            with self._lock:
                try:
                    self._global_handlers.remove(handler)
                except ValueError:  # pragma: no cover - already removed
                    pass

        return _unsubscribe

    def unsubscribe_all(self, handler: EventHandler) -> None:
        """Remove *handler* from every subscription list it appears in."""
        with self._lock:
            for handlers in self._handlers.values():
                while handler in handlers:
                    handlers.remove(handler)
            while handler in self._global_handlers:
                self._global_handlers.remove(handler)

    def clear(self) -> None:
        """Drop every subscription.  Called during orderly shutdown."""
        with self._lock:
            self._handlers.clear()
            self._global_handlers.clear()

    # -- Publication ------------------------------------------------------------------
    def publish(self, event: PlayerEvent) -> None:
        """Deliver *event* to every interested handler."""
        if not self.enabled:
            return

        with self._lock:
            self._sequence += 1
            # ``sequence`` is the first field of the base dataclass, so it can be replaced
            # positionally via ``object.__setattr__`` on a frozen instance.
            try:
                object.__setattr__(event, "sequence", self._sequence)
            except (AttributeError, TypeError):  # pragma: no cover - defensive
                pass
            matching: list[EventHandler] = list(self._global_handlers)
            for event_type, handlers in self._handlers.items():
                if isinstance(event, event_type):
                    matching.extend(handlers)

        for handler in matching:
            try:
                handler(event)
            except Exception:  # noqa: BLE001 - a broken subscriber must not stop playback
                logger.exception(
                    "event handler %r failed while handling %s on bus %r",
                    getattr(handler, "__qualname__", handler),
                    type(event).__name__,
                    self._name,
                )

    # -- Introspection ----------------------------------------------------------------
    def handler_count(self, event_type: type | None = None) -> int:
        """Number of registered handlers, in total or for one event type."""
        with self._lock:
            if event_type is None:
                return len(self._global_handlers) + sum(
                    len(h) for h in self._handlers.values()
                )
            return len(self._handlers.get(event_type, ()))

    def __iter__(self) -> Iterator[type]:  # pragma: no cover - debugging aid
        with self._lock:
            return iter(list(self._handlers))
