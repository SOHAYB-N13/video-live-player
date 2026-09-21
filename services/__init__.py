"""Service layer: use cases between the UI and the persistence/player layers.

``stream_service``      URL validation and probing
``subtitle_service``    subtitle preference storage and cache housekeeping
``screenshot_service``  screenshot naming, retention and cleanup
``event_service``       persistent notifications, errors and crash records
``resume_service``      per-media resume positions ("continue watching")

Services depend on repositories and on the player's *ports* — never on the UI, and never on
Qt.  Every service is therefore testable without a display, and the widgets stay thin.
"""

from LiveStreamer.services.event_service import EventLevel, EventService, EventSummary
from LiveStreamer.services.resume_service import (
    COMPLETION_HEADROOM_MS,
    MIN_RESUME_POSITION_MS,
    SAVE_INTERVAL_S,
    ResumePoint,
    ResumeService,
    media_key,
)
from LiveStreamer.services.screenshot_service import ScreenshotRecord, ScreenshotService
from LiveStreamer.services.stream_service import (
    StreamProbeResult,
    StreamService,
    UrlValidation,
    normalise_url,
    validate_url,
)
from LiveStreamer.services.subtitle_service import (
    SubtitlePreferences,
    SubtitleService,
    subtitle_files_in,
)

__all__ = [
    "StreamService",
    "StreamProbeResult",
    "UrlValidation",
    "validate_url",
    "normalise_url",
    "SubtitleService",
    "SubtitlePreferences",
    "subtitle_files_in",
    "ScreenshotService",
    "ScreenshotRecord",
    "EventService",
    "EventLevel",
    "EventSummary",
    "ResumeService",
    "ResumePoint",
    "media_key",
    "MIN_RESUME_POSITION_MS",
    "COMPLETION_HEADROOM_MS",
    "SAVE_INTERVAL_S",
]
