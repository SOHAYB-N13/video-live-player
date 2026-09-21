"""Automatic recovery for unreliable live streams.

Live streams fail in two distinct ways, and a professional player must handle both:

**Hard failure.**  libVLC reports an error (server refused the connection, the manifest
404'd, the TLS handshake failed).  Detected through :class:`PlayerError`.

**Soft failure (stall).**  The connection is still nominally open but no new frames are
arriving — the classic "the picture is frozen but the player thinks it is playing" case
that viewers hit on flaky mobile or satellite links.  This is *not* reported by libVLC at
all; it can only be detected by watching whether the transport position is still
advancing.  That is the main reason this watchdog exists as its own component.

Recovery uses exponential backoff with a cap, and gives up after a configurable number of
attempts so that a permanently dead URL does not retry forever in the background.

A stall is answered in two stages.  The first is an *in-place re-fetch* — asking the engine
to re-issue the byte-range request it is already on, which costs one HTTP request and
nothing else — and only if that fails within :data:`_NUDGE_GRACE_S` is the session torn down
and reconnected.  Tearing the session down is what makes a viewer watch the film start again
from 00:00, so it is the last resort rather than the first response.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from LiveStreamer.i18n import t
from LiveStreamer.player.events import (
    EventBus,
    PlayerError,
    PositionChanged,
    SeekCompleted,
    StateChanged,
)
from LiveStreamer.player.state import PlaybackState

__all__ = ["ReconnectWatchdog", "NoticeLevel"]

logger = logging.getLogger(__name__)

#: How long a stalled stream is given to answer an in-place re-fetch before the session is
#: torn down and reconnected.  Deliberately much shorter than the stall threshold itself: a
#: re-issued Range request either produces bytes within a second or two or the connection is
#: genuinely dead, and the grace period is added to the recovery latency in the bad case.
_NUDGE_GRACE_S = 5.0


class NoticeLevel:
    """Severity levels passed to the watchdog's notice callback."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"


class ReconnectWatchdog:
    """Monitors a media session and re-establishes it when it fails or stalls.

    Parameters
    ----------
    engine:
        Used for state inspection and as the default event source.
    settings_provider:
        Zero-argument callable returning the live settings tree, so that changes made in
        the Settings dialog apply without a restart.
    reconnect:
        Callable that actually re-establishes the stream (typically
        :meth:`PlaybackController.recover`).
    nudge:
        Optional callable that asks the engine to re-fetch the current byte range *without*
        recreating anything, returning ``True`` when it did.  Tried once per stall episode
        before the destructive reconnect, because a stalled HTTP input is usually a dead
        connection rather than a dead stream — and the destructive path costs a new
        connection, a full re-buffer and a visible restart from 00:00.
    events:
        Event bus to observe and publish on.  Defaults to ``engine.events``.
    on_notice:
        ``(level, message)`` callback used to drive user-visible notifications.
    on_give_up:
        Invoked once when the retry budget is exhausted.
    """

    def __init__(
        self,
        engine: Any,
        *,
        settings_provider: Callable[[], Any] | None = None,
        reconnect: Callable[[], None],
        nudge: Callable[[], bool] | None = None,
        events: EventBus | None = None,
        on_notice: Callable[[str, str], None] | None = None,
        on_give_up: Callable[[], None] | None = None,
    ) -> None:
        self._engine = engine
        self._settings_provider = settings_provider
        self._reconnect = reconnect
        self._nudge = nudge
        self._events = events or getattr(engine, "events", None)
        self._on_notice = on_notice
        self._on_give_up = on_give_up

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()

        # -- Observed session state ----------------------------------------------------
        self._last_position = 0
        self._last_progress_at = time.monotonic()
        self._playing_since: float | None = None
        #: When a seek was last issued.  A seek holds the stall detector off for one full
        #: window, because a network seek produces no clock progress while the demuxer
        #: repositions — see :meth:`_tick`.
        self._last_seek_at = 0.0
        self._attempts = 0
        self._reconnect_in_progress = False
        #: Whether the in-place nudge has already been tried for the current stall, so a
        #: permanently dead stream still escalates to a real reconnect.
        self._nudged_for_stall = False
        #: When the in-place re-fetch was issued, and the point after which it is judged to
        #: have failed.  Both 0.0 when no nudge is outstanding.
        self._nudged_at = 0.0
        self._nudge_deadline = 0.0
        self._suspended = True  # nothing to watch until a stream is opened

        self._unsubscribers: list[Callable[[], None]] = []
        self._subscribe()

    # ==================================================================================
    # Subscription
    # ==================================================================================
    def _subscribe(self) -> None:
        if self._events is None:
            return
        self._unsubscribers.append(self._events.subscribe(StateChanged, self._on_state_changed))
        self._unsubscribers.append(
            self._events.subscribe(PositionChanged, self._on_position_changed)
        )
        self._unsubscribers.append(self._events.subscribe(PlayerError, self._on_player_error))
        self._unsubscribers.append(self._events.subscribe(SeekCompleted, self._on_seek_completed))

    def _on_state_changed(self, event: StateChanged) -> None:
        """Track when playback started so the stall detector has a reference point."""
        with self._lock:
            if event.state is PlaybackState.PLAYING:
                if self._playing_since is None:
                    self._playing_since = time.monotonic()
                self._last_progress_at = time.monotonic()
                self._last_position = 0
            else:
                self._playing_since = None

            # A successful reconnect resets the retry budget only after playback has been
            # stable for a while; otherwise a stream that plays for 200 ms and dies would
            # loop forever with a fresh budget each time.
            if event.state is PlaybackState.PLAYING and self._reconnect_in_progress:
                self._reconnect_in_progress = False

    def _on_position_changed(self, event: PositionChanged) -> None:
        with self._lock:
            if event.position_ms != self._last_position:
                self._last_position = event.position_ms
                self._last_progress_at = time.monotonic()
                # Progress resumed, so a later stall is a new episode and earns a fresh
                # in-place attempt.
                self._clear_nudge()

    def _on_seek_completed(self, _event: SeekCompleted) -> None:
        """Count an issued seek as progress, so it cannot be mistaken for a stalled stream.

        Seeking is the one legitimate operation that stops the transport clock advancing
        while the connection stays perfectly healthy.  Without this, a seek that took longer
        than ``stall_threshold`` to reposition was judged a dead stream and answered with a
        reconnect — a normal Right Arrow turning into a stream reload.
        """
        with self._lock:
            self._last_seek_at = time.monotonic()

    def _on_player_error(self, event: PlayerError) -> None:
        if not event.recoverable:
            return
        # The main loop notices the ERROR state; this only records the reason for the
        # notification text.
        with self._lock:
            self._last_error_detail = event.message

    # ==================================================================================
    # Settings
    # ==================================================================================
    @property
    def _network(self) -> Any:
        settings = self._settings_provider() if self._settings_provider else None
        return getattr(settings, "network", None)

    def _config(self) -> dict[str, Any]:
        """Read the current network settings, falling back to sane defaults."""
        network = self._network
        if network is None:
            return {
                "enabled": True,
                "max_attempts": 5,
                "initial_delay": 1.0,
                "backoff": 1.8,
                "max_delay": 20.0,
                "interval": 2.0,
                "stall_threshold": 12.0,
                "settle_time": 10.0,
            }
        return {
            "enabled": bool(network.auto_reconnect),
            "max_attempts": int(network.max_reconnect_attempts),
            "initial_delay": network.reconnect_initial_delay_ms / 1000.0,
            "backoff": float(network.reconnect_backoff_factor),
            "max_delay": network.reconnect_max_delay_ms / 1000.0,
            "interval": network.watchdog_interval_ms / 1000.0,
            "stall_threshold": network.stall_threshold_ms / 1000.0,
            "settle_time": 10.0,
        }

    # ==================================================================================
    # Lifecycle
    # ==================================================================================
    def start(self) -> None:
        """Start monitoring.  Idempotent."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="reconnect-watchdog", daemon=True)
        self._thread.start()
        logger.debug("reconnect watchdog started")

    def stop(self, timeout: float = 2.0) -> None:
        """Stop monitoring and wait for the thread to finish."""
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        self._thread = None

    def shutdown(self) -> None:
        """Stop monitoring and release event subscriptions."""
        self.stop()
        for unsubscribe in self._unsubscribers:
            try:
                unsubscribe()
            except Exception:  # noqa: BLE001
                pass
        self._unsubscribers.clear()

    # ==================================================================================
    # Session control
    # ==================================================================================
    def _clear_nudge(self) -> None:
        """Forget the in-place re-fetch, so the next stall earns a fresh one.

        The three fields move together, so they are reset in one place: an edit that cleared
        only the flag would leave a stale deadline behind and escalate the next stall
        instantly, and one that cleared only the deadline would leave the flag set and never
        nudge again.
        """
        with self._lock:
            self._nudged_for_stall = False
            self._nudged_at = 0.0
            self._nudge_deadline = 0.0

    def begin_session(self) -> None:
        """Reset all counters for a freshly opened stream.

        Called by the controller whenever the user opens something, so that a manual
        action always gets a full retry budget.
        """
        with self._lock:
            self._attempts = 0
            self._suspended = False
            self._reconnect_in_progress = False
            self._last_position = 0
            self._last_progress_at = time.monotonic()
            self._playing_since = None
            self._last_seek_at = 0.0
            self._clear_nudge()

    def end_session(self) -> None:
        """Suspend monitoring; nothing is loaded any more."""
        with self._lock:
            self._suspended = True
            self._attempts = 0
            self._playing_since = None

    @property
    def attempts(self) -> int:
        """Number of reconnect attempts made for the current session."""
        return self._attempts

    # ==================================================================================
    # Main loop
    # ==================================================================================
    def _run(self) -> None:
        """Poll for failure conditions until asked to stop."""
        while not self._stop_event.is_set():
            config = self._config()
            interval = max(0.25, float(config["interval"]))
            try:
                self._tick(config)
            except Exception:  # noqa: BLE001 - the watchdog must never die
                logger.exception("watchdog iteration failed")
            self._stop_event.wait(interval)
        logger.debug("reconnect watchdog stopped")

    def _tick(self, config: dict[str, Any]) -> None:
        """Evaluate the current session once and recover if needed."""
        with self._lock:
            if self._suspended or self._reconnect_in_progress:
                return
            state = self._engine.state

        if state is PlaybackState.ERROR:
            self._attempt_recovery(config, reason="connection error")
            return

        if state is not PlaybackState.PLAYING:
            return

        # -- Stall detection -----------------------------------------------------------
        with self._lock:
            playing_since = self._playing_since
            idle_for = time.monotonic() - self._last_progress_at

        # A grace period after playback starts: the first frames legitimately take a while
        # on a high-latency stream, and firing a reconnect during start-up would be wrong.
        if playing_since is not None and time.monotonic() - playing_since < config["settle_time"]:
            return

        # A seek is not a stall.  It hands the detector a *fresh* window rather than a
        # shortened one, so a slow reposition can never be misread as a dead connection.
        if time.monotonic() - self._last_seek_at < config["stall_threshold"]:
            return

        if idle_for >= config["stall_threshold"]:
            # Before destroying the session, try the cheap thing.  A stalled HTTP input is
            # almost always a dead connection rather than a dead stream, and asking the
            # engine to re-fetch the byte range it is already on costs one Range request
            # instead of a media recreation, a full re-buffer and a visible restart from
            # 00:00.  Tried once per stall episode, so a genuinely dead stream still
            # escalates to a real reconnect.
            with self._lock:
                nudge_deadline = self._nudge_deadline
            if nudge_deadline:
                # An in-place re-fetch is outstanding.  Escalate as soon as it is judged to
                # have failed — deliberately *not* by waiting out a second full stall
                # threshold, which would add that whole window to the recovery latency for
                # no benefit: a re-issued Range request either produces bytes within a second
                # or two or the connection is genuinely dead.
                if time.monotonic() >= nudge_deadline:
                    logger.warning(
                        "stream still stalled %.0f s after an in-place re-fetch", idle_for
                    )
                    self._attempt_recovery(
                        config, reason="stream stalled after an in-place re-fetch"
                    )
                return
            if self._try_nudge():
                return
            logger.warning("stream stalled: no progress for %.1f s", idle_for)
            self._attempt_recovery(config, reason=f"stream stalled for {idle_for:.0f} s")

    def _try_nudge(self) -> bool:
        """Ask the engine to re-fetch in place.  ``True`` when it was asked to.

        A successful nudge hands the stream a short grace of its own rather than counting as
        a reconnect attempt: nothing was torn down, so nothing needs a retry budget.
        """
        with self._lock:
            if self._nudged_for_stall:
                return False
            nudge = self._nudge
        if nudge is None:
            return False
        try:
            issued = bool(nudge())
        except Exception:  # noqa: BLE001 - an escalation is still available
            logger.exception("in-place recovery failed; falling back to a reconnect")
            return False
        if not issued:
            return False
        now = time.monotonic()
        with self._lock:
            self._nudged_for_stall = True
            self._nudged_at = now
            self._nudge_deadline = now + _NUDGE_GRACE_S
        logger.info(
            "stalled stream re-fetched in place; escalating in %.0f s if it does not resume",
            _NUDGE_GRACE_S,
        )
        return True

    # ==================================================================================
    # Recovery
    # ==================================================================================
    def _attempt_recovery(self, config: dict[str, Any], *, reason: str) -> None:
        """Try to re-establish the stream, honouring the retry budget and backoff."""
        if not config["enabled"]:
            logger.info("reconnect skipped: automatic reconnection is disabled")
            return

        with self._lock:
            if self._reconnect_in_progress:
                return
            self._attempts += 1
            attempt = self._attempts
            self._reconnect_in_progress = True

        if attempt > config["max_attempts"]:
            logger.error("giving up after %d reconnect attempts", attempt - 1)
            self._notify(
                NoticeLevel.ERROR,
                t("watchdog.reconnect_failed", count=config["max_attempts"]),
            )
            with self._lock:
                self._suspended = True
            try:
                if hasattr(self._engine, "mark_connection_failed"):
                    self._engine.mark_connection_failed(detail=reason)
            except Exception:  # noqa: BLE001
                pass
            if self._on_give_up is not None:
                try:
                    self._on_give_up()
                except Exception:  # noqa: BLE001
                    logger.exception("give-up callback failed")
            return

        # Exponential backoff, capped so a long outage does not wait for minutes.
        delay = min(
            config["max_delay"],
            config["initial_delay"] * (config["backoff"] ** (attempt - 1)),
        )
        logger.info(
            "reconnect attempt %d/%d in %.1f s (%s)",
            attempt,
            config["max_attempts"],
            delay,
            reason,
        )
        self._notify(
            NoticeLevel.WARNING,
            t("watchdog.reconnecting", attempt=attempt, total=config["max_attempts"]),
        )
        try:
            if hasattr(self._engine, "mark_reconnecting"):
                self._engine.mark_reconnecting(attempt, config["max_attempts"], detail=reason)
        except Exception:  # noqa: BLE001
            pass

        if self._stop_event.wait(delay):
            return  # shutting down mid-backoff

        try:
            self._reconnect()
        except Exception:  # noqa: BLE001 - a failed attempt is expected; the loop retries
            logger.exception("reconnect attempt %d failed", attempt)
            with self._lock:
                self._reconnect_in_progress = False
            return

        with self._lock:
            # Give the stream a moment to produce frames before the stall detector is
            # allowed to judge it again.
            self._last_progress_at = time.monotonic()
            self._playing_since = time.monotonic()
            self._clear_nudge()
        self._notify(NoticeLevel.INFO, t("watchdog.reconnected"))

    def _notify(self, level: str, message: str) -> None:
        if self._on_notice is None:
            return
        try:
            self._on_notice(level, message)
        except Exception:  # noqa: BLE001
            logger.exception("notice callback failed")
