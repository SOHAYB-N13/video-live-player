"""Bridge from the Qt-free event bus to Qt signals.

This is the **only** place where the player layer meets Qt, and it exists to solve exactly
one problem: libVLC publishes events on its own threads, while every widget must be
touched from the GUI thread.

The mechanism
-------------
The bridge is a :class:`QObject` created on the GUI thread.  When a signal is emitted from
a worker thread, Qt's automatic connection type sees that the receiver lives in another
thread and queues the call, delivering it through the GUI thread's event loop.  That single
indirection is what makes the whole application thread-safe: no widget ever needs to know
that playback happens on a different thread, and no backend code ever needs to know Qt
exists.

Everything is emitted as the typed event object itself, so subscribers receive structured
data (``PositionChanged``) rather than a pile of positional arguments.
"""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QObject, Signal

from LiveStreamer.player.events import (
    AudioTrackChanged,
    BufferingProgress,
    ConnectionStateChanged,
    EventBus,
    LengthChanged,
    MediaOpened,
    MuteChanged,
    PlaybackFinished,
    PlayerError,
    PlayerEvent,
    PositionChanged,
    RateChanged,
    SeekCompleted,
    SnapshotTaken,
    StateChanged,
    SubtitleDelayChanged,
    SubtitleTrackChanged,
    TracksDiscovered,
    VolumeChanged,
)

__all__ = ["QtEventBridge"]

logger = logging.getLogger(__name__)


class QtEventBridge(QObject):
    """Re-emits :class:`~LiveStreamer.player.events.EventBus` events as Qt signals.

    Usage
    -----
    >>> bridge = QtEventBridge(engine.events)          # doctest: +SKIP
    >>> bridge.position_changed.connect(self._on_position)  # doctest: +SKIP

    The bridge subscribes to *every* event and fans them out by type, so adding a new event
    type only requires a new signal here plus a connection in the UI.
    """

    #: Any event, useful for logging and for debug overlays.
    any_event = Signal(object)

    state_changed = Signal(object)            # StateChanged
    position_changed = Signal(object)         # PositionChanged
    length_changed = Signal(object)           # LengthChanged
    seek_completed = Signal(object)           # SeekCompleted
    volume_changed = Signal(object)           # VolumeChanged
    mute_changed = Signal(object)             # MuteChanged
    rate_changed = Signal(object)             # RateChanged
    tracks_discovered = Signal(object)        # TracksDiscovered
    audio_track_changed = Signal(object)      # AudioTrackChanged
    subtitle_track_changed = Signal(object)   # SubtitleTrackChanged
    subtitle_delay_changed = Signal(object)   # SubtitleDelayChanged
    buffering = Signal(object)                # BufferingProgress
    media_opened = Signal(object)             # MediaOpened
    playback_finished = Signal(object)        # PlaybackFinished
    player_error = Signal(object)             # PlayerError
    connection_state_changed = Signal(object) # ConnectionStateChanged
    snapshot_taken = Signal(object)           # SnapshotTaken

    def __init__(self, bus: EventBus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus = bus
        self._routes: dict[type, Signal] = {
            StateChanged: self.state_changed,
            PositionChanged: self.position_changed,
            LengthChanged: self.length_changed,
            SeekCompleted: self.seek_completed,
            VolumeChanged: self.volume_changed,
            MuteChanged: self.mute_changed,
            RateChanged: self.rate_changed,
            TracksDiscovered: self.tracks_discovered,
            AudioTrackChanged: self.audio_track_changed,
            SubtitleTrackChanged: self.subtitle_track_changed,
            SubtitleDelayChanged: self.subtitle_delay_changed,
            BufferingProgress: self.buffering,
            MediaOpened: self.media_opened,
            PlaybackFinished: self.playback_finished,
            PlayerError: self.player_error,
            ConnectionStateChanged: self.connection_state_changed,
            SnapshotTaken: self.snapshot_taken,
        }
        self._unsubscribe = bus.subscribe_all(self._dispatch)

    # ----------------------------------------------------------------------------------
    # Dispatch
    # ----------------------------------------------------------------------------------
    def _dispatch(self, event: PlayerEvent) -> None:
        """Forward one event to its dedicated signal.

        Runs on the publishing (backend) thread.  Emitting a Qt signal from here is safe
        precisely because Qt queues the delivery to the GUI thread; nothing else in this
        method touches application state.
        """
        try:
            signal = self._routes.get(type(event))
            if signal is not None:
                signal.emit(event)
            self.any_event.emit(event)
        except RuntimeError:
            # Raised when the C++ object has already been destroyed (application shutdown).
            # Dropping the event is the correct behaviour.
            pass
        except Exception:  # noqa: BLE001 - a bad bridge must not break playback
            logger.exception("failed to forward %s", type(event).__name__)

    # ----------------------------------------------------------------------------------
    # Lifecycle
    # ----------------------------------------------------------------------------------
    def detach(self) -> None:
        """Unsubscribe from the bus.  Call before destroying the bridge."""
        unsubscribe, self._unsubscribe = self._unsubscribe, None  # type: ignore[assignment]
        if unsubscribe is not None:
            try:
                unsubscribe()
            except Exception:  # noqa: BLE001
                pass

    @property
    def event_bus(self) -> EventBus:
        """The bus this bridge is attached to."""
        return self._bus

    def describe_routes(self) -> dict[str, str]:
        """Diagnostic listing of event type to signal name, used by the About dialog."""
        return {cls.__name__: signal.signal for cls, signal in self._routes.items()}

    def __del__(self) -> None:  # pragma: no cover - best-effort cleanup
        try:
            self.detach()
        except Exception:  # noqa: BLE001
            pass
