"""Resume playback: remember where the viewer stopped, and offer to continue.

What this module owns
---------------------
Everything about *where the viewer stopped* and *whether that is worth offering again*:

* the canonical media identity (:func:`media_key`), so a saved position belongs to one
  media no matter how often the player is recreated,
* the persistence of that position through
  :class:`~LiveStreamer.database.repositories.PlaybackHistoryRepository`,
* the policy — which positions are meaningless, when a media counts as finished, how often
  a position is written,
* the decision the UI asks for: "is there a position worth resuming from?".

What it deliberately does **not** own
-------------------------------------
Any playback state.  The engine remains the single authority on position, duration and
state; this service only *observes* the events the engine already publishes and writes a
note to the database.  It never seeks, never opens media and never touches a widget, which
is what keeps the feature additive: with no history and no database, playback behaves
exactly as it did before.

Threading
---------
:meth:`ResumeService.attach` subscribes to the player's event bus, whose handlers run on
libVLC's own threads.  Every handler here is cheap and does nothing but arithmetic plus at
most one throttled SQLite write; the repositories hand out a per-thread connection, so no
cross-thread connection is ever shared.

Error policy
------------
Resume history is an enhancement, not a dependency.  Every database call is wrapped: a
failure is logged and the feature degrades to "no history" while playback continues
untouched.  Nothing in this module may raise into the player.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from LiveStreamer.database.repositories import PlaybackHistoryRepository
from LiveStreamer.player.events import (
    EventBus,
    PlaybackFinished,
    PositionChanged,
    StateChanged,
)
from LiveStreamer.player.state import PlaybackState, StreamKind, classify_stream

__all__ = [
    "ResumePoint",
    "ResumeService",
    "media_key",
    "MIN_RESUME_POSITION_MS",
    "COMPLETION_HEADROOM_MS",
    "SAVE_INTERVAL_S",
]

logger = logging.getLogger(__name__)

#: Positions closer to the start than this are not worth offering.  A prompt reading
#: "Resume from 00:00:01" is noise, and a viewer who watched a few seconds has not really
#: started the media.
MIN_RESUME_POSITION_MS = 15_000

#: How close to the end counts as "finished".  Deliberately a little generous: a stream's
#: reported duration is frequently a second or two short of the real end, and the last
#: few seconds are credits, so requiring an exact landing would leave resume entries behind
#: for media the viewer considers watched.
COMPLETION_HEADROOM_MS = 20_000

#: Minimum seconds between two automatic writes while playing.  The transport advances
#: continuously; the database does not need to hear about every step of it.
SAVE_INTERVAL_S = 5.0

#: History rows older than this are candidates for cleanup…
HISTORY_KEEP_DAYS = 30

#: …but the most recent rows are always kept, however old they are, so a viewer who comes
#: back to a paused series months later has not silently lost their place.
HISTORY_KEEP_MINIMUM = 50


# --------------------------------------------------------------------------------------
# Media identity
# --------------------------------------------------------------------------------------
def media_key(uri: str) -> str:
    """The canonical identifier a saved position is filed under.

    Local files are reduced to a normalised absolute path — separators unified, drive
    letter case-folded — so ``C:\\Media\\Film.mkv``, ``c:/media/film.MKV`` and a relative
    ``./film.mkv`` all name the same media.  Network URLs are kept as given, because every
    part of a URL can be significant (signed query strings included) and the application
    already treats the URI string as the media's identity elsewhere.

    Returns ``""`` for an empty URI, which callers must treat as "no identity" rather than
    as a key.
    """
    raw = (uri or "").strip().strip('"').strip("'").strip()
    if not raw:
        return ""
    if classify_stream(raw) is StreamKind.LOCAL_FILE:
        return _local_path_key(raw)
    return raw


def _local_path_key(uri: str) -> str:
    """Normalise a local path or ``file://`` URL into a stable key."""
    text = uri
    if text.lower().startswith("file://"):
        parsed = urlparse(text)
        text = unquote(parsed.path or "")
        if parsed.netloc:
            # ``file://host/share`` is a UNC path, not a root-relative one.
            text = f"//{parsed.netloc}{text}"
        elif _looks_like_windows_drive_path(text):
            # A ``file:///C:/Media/film.mkv`` URL parses to ``/C:/Media/film.mkv``.  On
            # Windows that leading slash is an artifact of the URL form, not a root
            # component: ``Path("/C:/...")`` is treated as *relative*, so the path would be
            # silently re-rooted at the current directory and the same media would end up
            # filed under two different keys depending on how it was opened.
            text = text[1:]
    try:
        path = Path(text).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        normalised = os.path.normpath(str(path))
    except (OSError, ValueError):  # pragma: no cover - defensive, path parsing is lenient
        normalised = text
    # ``normcase`` lower-cases the whole path on Windows (where the filesystem is
    # case-insensitive) and is a no-op elsewhere, which is exactly the right behaviour for
    # an identity key on each platform.
    return os.path.normcase(normalised).replace("\\", "/")


def _looks_like_windows_drive_path(text: str) -> bool:
    """Whether *text* is ``/C:/…`` — a ``file://`` URL's rendering of a drive path."""
    return len(text) >= 3 and text[0] == "/" and text[1].isalpha() and text[2] == ":"


# --------------------------------------------------------------------------------------
# The decision
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ResumePoint:
    """A stored position that is worth offering to the viewer."""

    media_key: str
    position_ms: int
    duration_ms: int

    @property
    def progress(self) -> float:
        """How far through the media the position is, 0.0-1.0."""
        if self.duration_ms <= 0:
            return 0.0
        return max(0.0, min(1.0, self.position_ms / self.duration_ms))


def is_finished(position_ms: int, duration_ms: int) -> bool:
    """Whether *position_ms* means the media was watched to the end.

    Used both as the backstop for a stream that ended without libVLC announcing it and as
    the final check before offering a position that is only a few seconds from the end.
    """
    if duration_ms <= 0:
        return False
    return position_ms >= max(0, duration_ms - COMPLETION_HEADROOM_MS)


# --------------------------------------------------------------------------------------
# Service
# --------------------------------------------------------------------------------------
class ResumeService:
    """Tracks, persists and serves per-media resume positions.

    Parameters
    ----------
    repository:
        The playback-history repository.  ``None`` disables the feature entirely, which is
        what the application passes when the database could not be opened.
    clock:
        Monotonic time source, injected so the throttling logic is testable without
        sleeping.
    """

    def __init__(
        self,
        repository: PlaybackHistoryRepository | None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._unsubscribe: list[Callable[[], None]] = []

        #: Identity of the media the engine is currently on.  Set from the *open request*
        #: rather than from an asynchronous callback, so it is always the media the user
        #: actually asked for even when opens overlap.
        self._media_key = ""
        #: Last position/duration seen for that media, and the position the session started
        #: from.  Seeding with the start position is what stops a viewer who resumes and
        #: immediately stops from being recorded as having watched only a second.
        self._tracked_position = 0
        self._tracked_duration = 0
        self._last_save = 0.0

    # ==================================================================================
    # Lifecycle
    # ==================================================================================
    def attach(self, bus: EventBus) -> None:
        """Observe the player's event bus.  Safe to call more than once."""
        if self._unsubscribe:
            return
        self._unsubscribe = [
            bus.subscribe(PositionChanged, self._on_position_changed),
            bus.subscribe(StateChanged, self._on_state_changed),
            bus.subscribe(PlaybackFinished, self._on_playback_finished),
        ]

    def shutdown(self) -> None:
        """Flush the last position and stop observing.  Safe to call more than once."""
        self.flush("shutdown")
        for unsubscribe in self._unsubscribe:
            try:
                unsubscribe()
            except Exception:  # noqa: BLE001 - teardown must never raise
                logger.debug("could not unsubscribe the resume service", exc_info=True)
        self._unsubscribe = []

    @property
    def enabled(self) -> bool:
        """Whether positions are being persisted at all."""
        return self._repository is not None

    @property
    def media_key(self) -> str:
        """Identity of the media the current session belongs to, or ``""``."""
        return self._media_key

    # ==================================================================================
    # Session identity
    # ==================================================================================
    def begin_session(self, uri: str, *, start_position_ms: int = 0) -> None:
        """Point the service at *uri*, flushing whatever media it was on before.

        Called by the playback controller at *request* time — synchronously with the user's
        action and in the same order — so the identity can never be attached to the wrong
        media when one open is still loading as the next is requested.
        """
        self.flush("switch")
        self._media_key = media_key(uri)
        self._tracked_position = max(0, int(start_position_ms))
        self._tracked_duration = 0
        self._last_save = 0.0

    def end_session(self) -> None:
        """Flush and forget the current media.

        Only for a genuine teardown — not for a plain stop, after which libVLC still holds
        the media and a later play must keep being tracked under the same identity.
        """
        self.flush("stop")
        self._media_key = ""
        self._tracked_position = 0
        self._tracked_duration = 0

    # ==================================================================================
    # Persisting
    # ==================================================================================
    def flush(self, reason: str = "") -> None:
        """Write the current position now, if it is worth writing.

        Called on the moments that end a viewing: pause, stop, switching media, closing the
        window, shutting down.  A position below :data:`MIN_RESUME_POSITION_MS` is never
        written, and a position is never *deleted* here — only
        :meth:`discard` and completion do that.
        """
        if not self._media_key or self._repository is None:
            return
        if self._tracked_duration <= 0:
            return
        if self._tracked_position < MIN_RESUME_POSITION_MS:
            return
        self._persist(self._tracked_position, self._tracked_duration, reason)

    def _persist(self, position_ms: int, duration_ms: int, reason: str = "") -> None:
        """Write one history row, swallowing every failure."""
        key = self._media_key
        repository = self._repository
        if not key or repository is None:
            return
        try:
            repository.save_position(key, position_ms, duration_ms)
        except Exception:  # noqa: BLE001 - history must never break playback
            logger.warning(
                "could not save the resume position for %s (%s)", key, reason or "auto",
                exc_info=True,
            )
            return
        self._last_save = self._clock()
        logger.debug(
            "resume position saved: %s at %d ms (%s)", key, position_ms, reason or "auto"
        )

    def discard(self, uri: str) -> None:
        """Forget the saved position for *uri*.

        Used by "Restart": the viewer has explicitly chosen to start over, so the old
        position is removed rather than left to prompt again.
        """
        key = media_key(uri)
        repository = self._repository
        if not key or repository is None:
            return
        if key == self._media_key:
            self._tracked_position = 0
        try:
            repository.clear(key)
        except Exception:  # noqa: BLE001
            logger.warning("could not discard the resume position for %s", key, exc_info=True)

    def mark_completed(self, uri: str = "") -> None:
        """Record that *uri* (or the current media) was watched to the end."""
        key = media_key(uri) if uri else self._media_key
        repository = self._repository
        if not key or repository is None:
            return
        if key == self._media_key:
            self._tracked_position = 0
        try:
            repository.mark_completed(key, self._tracked_duration)
        except Exception:  # noqa: BLE001
            logger.warning("could not mark %s as completed", key, exc_info=True)
            return
        logger.debug("media completed, resume entry cleared: %s", key)

    def prune(self) -> int:
        """Drop stale history rows.  Returns how many were removed."""
        repository = self._repository
        if repository is None:
            return 0
        try:
            removed = repository.prune(
                keep_days=HISTORY_KEEP_DAYS, keep_at_least=HISTORY_KEEP_MINIMUM
            )
        except Exception:  # noqa: BLE001
            logger.warning("could not prune the playback history", exc_info=True)
            return 0
        if removed:
            logger.info("pruned %d stale playback-history row(s)", removed)
        return removed

    # ==================================================================================
    # The question the UI asks
    # ==================================================================================
    def resume_point_for(self, uri: str) -> ResumePoint | None:
        """The position worth offering for *uri*, or ``None``.

        ``None`` covers every "do not prompt" case: no history, a media that was already
        finished, a position too close to the start to be meaningful, a media with no known
        duration (a live stream), and any storage failure.
        """
        key = media_key(uri)
        repository = self._repository
        if not key or repository is None:
            return None

        try:
            record = repository.get(key)
        except Exception:  # noqa: BLE001
            logger.warning("could not read the resume position for %s", key, exc_info=True)
            return None

        if record is None or record.completed:
            return None
        if record.duration_ms <= 0:
            # Without a duration the position cannot be judged, and a live stream has no
            # meaningful "where I stopped".
            return None
        if record.position_ms < MIN_RESUME_POSITION_MS:
            return None
        if is_finished(record.position_ms, record.duration_ms):
            # The viewer reached the end but the finish was never announced — for example a
            # stream that stopped reporting before its final frame.  Tidy the entry up so
            # the next open is clean.
            logger.debug("stored position for %s is at the end; treating it as finished", key)
            self.mark_completed(uri)
            return None

        return ResumePoint(
            media_key=key,
            position_ms=int(record.position_ms),
            duration_ms=int(record.duration_ms),
        )

    def has_resume_point(self, uri: str) -> bool:
        """Whether :meth:`resume_point_for` would return something."""
        return self.resume_point_for(uri) is not None

    # ==================================================================================
    # Event handlers
    # ==================================================================================
    def _on_position_changed(self, event: PositionChanged) -> None:
        """Track the transport and write it out on a throttle."""
        if not self._media_key:
            return
        duration = int(event.duration_ms or 0)
        position = int(event.position_ms or 0)
        if duration <= 0 or position < 0:
            # Live source, or a duration libVLC has not reported yet: nothing to resume.
            return

        self._tracked_position = position
        self._tracked_duration = duration

        if position < MIN_RESUME_POSITION_MS:
            return
        if self._clock() - self._last_save < SAVE_INTERVAL_S:
            return
        self._persist(position, duration, "playing")

    def _on_state_changed(self, event: StateChanged) -> None:
        """Flush at the moments that end or suspend a viewing."""
        state = event.state
        if state in (PlaybackState.PAUSED, PlaybackState.STOPPED):
            self.flush(state.value)
        elif state is PlaybackState.ENDED:
            self.mark_completed()

    def _on_playback_finished(self, event: PlaybackFinished) -> None:
        """The media reached its natural end: it is finished, not resumable."""
        self.mark_completed(event.uri or self._media_key)
