"""Playback layer: the engine interface, the libVLC backend and the command controller.

Importing this package is deliberately cheap and dependency-free — it pulls in no Qt and
no libVLC.  The native backend is imported lazily by
:func:`~LiveStreamer.player.engine.create_engine`, so the configuration tooling, the build
script and the test-suite can import the player package on a machine with no multimedia
stack installed.

Layering
--------
``state``    domain vocabulary (states, tracks, media metadata, stream classification)
``events``   typed events and the thread-safe bus
``engine``   the abstract :class:`MediaEngine` contract and the factory
``vlc_backend``  the concrete libVLC implementation
``controls`` the command layer the UI binds to
``renderer`` video geometry and aspect-ratio maths
``watchdog`` stall detection and automatic reconnection
``qt_bridge`` the single Qt hand-off point
"""

from LiveStreamer.player.controls import (
    RATE_PRESETS,
    SUBTITLE_DELAY_STEP_MS,
    PlaybackController,
)
from LiveStreamer.player.engine import (
    EngineCapabilities,
    EngineUnavailableError,
    MediaEngine,
    MediaOpenError,
    PlayerError,
    TrackOperationError,
    UnsupportedOperationError,
    create_engine,
)
from LiveStreamer.player.events import EventBus, PlayerEvent
from LiveStreamer.player.renderer import AspectRatioMode, Rect, compute_viewport
from LiveStreamer.player.state import (
    MediaInfo,
    PlaybackState,
    StreamKind,
    TrackInfo,
    TrackType,
    classify_stream,
    format_timecode,
    is_live_url,
)
from LiveStreamer.player.watchdog import ReconnectWatchdog

__all__ = [
    # state
    "PlaybackState",
    "TrackType",
    "TrackInfo",
    "MediaInfo",
    "StreamKind",
    "classify_stream",
    "is_live_url",
    "format_timecode",
    # events
    "EventBus",
    "PlayerEvent",
    # engine
    "MediaEngine",
    "EngineCapabilities",
    "create_engine",
    "PlayerError",
    "EngineUnavailableError",
    "MediaOpenError",
    "TrackOperationError",
    "UnsupportedOperationError",
    # controls
    "PlaybackController",
    "RATE_PRESETS",
    "SUBTITLE_DELAY_STEP_MS",
    # renderer
    "AspectRatioMode",
    "Rect",
    "compute_viewport",
    # watchdog
    "ReconnectWatchdog",
]
