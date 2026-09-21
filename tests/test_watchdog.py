"""Tests for the reconnect watchdog's two-stage answer to a stall.

The watchdog is the component that decides a stream is dead, and getting that wrong is
expensive: the destructive recovery tears down the session and reopens the URL, which is
what makes a viewer watch the film start again from 00:00.

So a stall is now answered in two stages.  The first is an *in-place re-fetch* — asking the
engine to re-issue the byte-range request it is already on, which costs one HTTP request and
nothing else.  Only if that fails within the grace period is the session recreated.

These tests drive :meth:`ReconnectWatchdog._tick` directly with an explicit config, so no
threads, no real timers and no network are involved: every timing decision is made by a
value the test sets.
"""

from __future__ import annotations

import time

from LiveStreamer.player.events import EventBus, PositionChanged
from LiveStreamer.player.state import PlaybackState
from LiveStreamer.player.watchdog import _NUDGE_GRACE_S, ReconnectWatchdog


class _Network:
    """The slice of the settings tree the watchdog reads."""

    auto_reconnect = True
    max_reconnect_attempts = 3
    reconnect_initial_delay_ms = 0
    reconnect_backoff_factor = 1.0
    reconnect_max_delay_ms = 0
    watchdog_interval_ms = 2000
    stall_threshold_ms = 12_000


class _Settings:
    network = _Network()


class _Engine:
    """Minimal engine: the watchdog only inspects ``state``."""

    def __init__(self, state: PlaybackState = PlaybackState.PLAYING) -> None:
        self.state = state
        self.events = EventBus(name="engine")
        self.reconnecting: list[tuple[int, int, str]] = []
        self.failed: list[str] = []

    def mark_reconnecting(self, attempt: int, total: int, detail: str = "") -> None:
        self.reconnecting.append((attempt, total, detail))

    def mark_connection_failed(self, detail: str = "") -> None:
        self.failed.append(detail)


class _Harness:
    """A watchdog with every clock the tick reads pinned to a value the test controls."""

    def __init__(self, *, nudge: object = None, state: PlaybackState = PlaybackState.PLAYING):
        self.engine = _Engine(state)
        self.nudge_calls = 0
        self.reconnects = 0

        def _nudge() -> bool:
            self.nudge_calls += 1
            if callable(nudge):
                return bool(nudge())
            return bool(nudge) if nudge is not None else True

        def _reconnect() -> None:
            self.reconnects += 1

        self.watchdog = ReconnectWatchdog(
            self.engine,
            settings_provider=lambda: _Settings(),
            reconnect=_reconnect,
            nudge=_nudge if nudge is not None else None,
            events=self.engine.events,
        )
        self.watchdog.begin_session()

    @property
    def config(self) -> dict:
        config = self.watchdog._config()
        # The real settle window is 10 s; the tests set the clocks directly instead.
        config["settle_time"] = 10.0
        config["stall_threshold"] = 12.0
        return config

    def stall(self, idle_for: float = 30.0) -> None:
        """Make the session look stalled for *idle_for* seconds."""
        now = time.monotonic()
        with self.watchdog._lock:
            self.watchdog._playing_since = now - 600.0
            self.watchdog._last_progress_at = now - idle_for
            self.watchdog._last_seek_at = 0.0

    def tick(self) -> None:
        self.watchdog._tick(self.config)


class TestAStallIsNudgedBeforeItIsDestroyed:
    def test_a_stall_nudges_instead_of_reconnecting(self) -> None:
        """The whole point: one HTTP request instead of a session teardown."""
        harness = _Harness(nudge=True)
        harness.stall()
        harness.tick()

        assert harness.nudge_calls == 1
        assert harness.reconnects == 0, "the destructive path must not run while a nudge is live"

    def test_the_nudge_is_not_repeated_while_it_is_outstanding(self) -> None:
        harness = _Harness(nudge=True)
        harness.stall()
        harness.tick()
        harness.tick()
        harness.tick()

        assert harness.nudge_calls == 1, "one re-fetch per stall episode, not one per tick"

    def test_it_escalates_once_the_grace_has_expired(self) -> None:
        harness = _Harness(nudge=True)
        harness.stall()
        harness.tick()
        assert harness.reconnects == 0

        # The grace has not passed yet.
        harness.tick()
        assert harness.reconnects == 0, "the nudge must be given its grace"

        # Wind the deadline back rather than sleeping.
        with harness.watchdog._lock:
            harness.watchdog._nudge_deadline = time.monotonic() - 1.0
        harness.tick()
        assert harness.reconnects == 1, "a nudge that did not work must still escalate"

    def test_the_grace_is_shorter_than_the_stall_threshold(self) -> None:
        """Otherwise the nudge would add a whole stall window to the recovery latency."""
        assert 0 < _NUDGE_GRACE_S < 12.0

    def test_progress_earns_a_fresh_nudge_for_the_next_stall(self) -> None:
        harness = _Harness(nudge=True)
        harness.stall()
        harness.tick()
        assert harness.nudge_calls == 1

        # The transport produced a frame, so the stream recovered and the episode is over.
        harness.engine.events.publish(PositionChanged(position_ms=1000, duration_ms=600_000))

        harness.stall()
        harness.tick()
        assert harness.nudge_calls == 2, "a recovered stream earns a fresh in-place attempt"

    def test_a_refused_nudge_escalates_immediately(self) -> None:
        """``False`` means the engine had nothing to re-fetch, so waiting would be pointless."""
        harness = _Harness(nudge=False)
        harness.stall()
        harness.tick()

        assert harness.nudge_calls == 1
        assert harness.reconnects == 1

    def test_a_nudge_that_raises_falls_back_to_the_reconnect(self) -> None:
        def _boom() -> bool:
            raise RuntimeError("the command thread is gone")

        harness = _Harness(nudge=_boom)
        harness.stall()
        harness.tick()

        assert harness.reconnects == 1, "a broken nudge must not swallow the recovery"


class TestTheWatchdogWithoutANudgeIsUnchanged:
    """A regression guard: the nudge is opt-in, and its absence must change nothing."""

    def test_a_stall_reconnects_as_before(self) -> None:
        harness = _Harness(nudge=None)
        harness.stall()
        harness.tick()

        assert harness.nudge_calls == 0
        assert harness.reconnects == 1


class TestAStallIsNotDeclaredTooEagerly:
    def test_a_freshly_started_stream_is_given_its_settle_window(self) -> None:
        """The first frames legitimately take a while on a high-latency stream."""
        harness = _Harness(nudge=True)
        now = time.monotonic()
        with harness.watchdog._lock:
            harness.watchdog._playing_since = now  # playback just began
            harness.watchdog._last_progress_at = now - 60.0
            harness.watchdog._last_seek_at = 0.0
        harness.tick()

        assert harness.nudge_calls == 0
        assert harness.reconnects == 0

    def test_a_slow_seek_is_not_a_stall(self) -> None:
        """This is what used to turn a Right Arrow into a stream reload.

        A seek produces no clock progress while the demuxer repositions, so without this
        hold-off a slow reposition was judged a dead connection.
        """
        harness = _Harness(nudge=True)
        harness.stall()
        with harness.watchdog._lock:
            harness.watchdog._last_seek_at = time.monotonic()
        harness.tick()

        assert harness.nudge_calls == 0
        assert harness.reconnects == 0

    def test_a_non_playing_stream_is_left_alone(self) -> None:
        """``OPENING``/``BUFFERING`` are normal, not a stall."""
        harness = _Harness(nudge=True, state=PlaybackState.BUFFERING)
        harness.stall()
        harness.tick()

        assert harness.nudge_calls == 0
        assert harness.reconnects == 0

    def test_an_error_state_reconnects_without_a_nudge(self) -> None:
        """A hard failure has no live input to re-fetch, so the cheap path is not applicable."""
        harness = _Harness(nudge=True, state=PlaybackState.ERROR)
        harness.tick()

        assert harness.nudge_calls == 0
        assert harness.reconnects == 1


class TestBeginSessionClearsTheNudgeEpisode:
    def test_a_new_stream_earns_a_fresh_nudge(self) -> None:
        harness = _Harness(nudge=True)
        harness.stall()
        harness.tick()
        assert harness.nudge_calls == 1

        harness.watchdog.begin_session()
        harness.stall()
        harness.tick()

        assert harness.nudge_calls == 2

    def test_begin_session_clears_the_deadline_too(self) -> None:
        """A stale deadline would escalate the next stall on its very first tick."""
        harness = _Harness(nudge=True)
        harness.stall()
        harness.tick()

        harness.watchdog.begin_session()
        with harness.watchdog._lock:
            assert harness.watchdog._nudge_deadline == 0.0
            assert harness.watchdog._nudged_at == 0.0
            assert harness.watchdog._nudged_for_stall is False
