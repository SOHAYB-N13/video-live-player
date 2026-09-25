"""Tests for resume playback ("continue watching").

Covers the two halves of the feature that can be tested without a display:

* the *service* — media identity, the policy for what is worth offering, persistence across
  a real restart, throttling, and the completion rules,
* the *prompt widget* — the strings it shows, that it renders in the application's palette,
  and that it reports the position it is offering.

The bits that genuinely need a window (that showing the card cannot disturb the video
geometry, and that the window routes Continue/Restart correctly) are covered by
``.diag/scripts/diag_resume.py``, which drives the real ``MainWindow``.
"""

from __future__ import annotations

import os
import queue
import threading
import time
from pathlib import Path

import pytest

from LiveStreamer.database.database import Database
from LiveStreamer.database.repositories import Repositories
from LiveStreamer.i18n import iter_keys, set_language, t
from LiveStreamer.i18n.catalog import available_languages
from LiveStreamer.player.events import (
    EventBus,
    PlaybackFinished,
    PositionChanged,
    StateChanged,
)
from LiveStreamer.player.state import MediaInfo, PlaybackState, StreamKind
from LiveStreamer.services.resume_service import (
    COMPLETION_HEADROOM_MS,
    MIN_RESUME_POSITION_MS,
    ResumeService,
    media_key,
)


class FakeClock:
    """A monotonic clock the test advances by hand, so throttling needs no sleeping."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture()
def history() -> Repositories:
    """An isolated in-memory database with the schema applied."""
    database = Database(":memory:")
    database.initialise()
    bundle = Repositories(database)
    yield bundle
    bundle.close()


@pytest.fixture()
def bus() -> EventBus:
    """A fresh event bus for one test."""
    return EventBus()


@pytest.fixture()
def service(history: Repositories, bus: EventBus) -> ResumeService:
    """A resume service with a hand-driven clock, subscribed to the ``bus`` fixture.

    The service is *constructed here* rather than attached later, because ``attach`` is
    idempotent by design: a service attached to a throwaway bus would ignore the real one,
    and the test would pass or fail for reasons unrelated to the feature.
    """
    svc = ResumeService(history.playback_history, clock=FakeClock())
    svc.attach(bus)
    return svc


# --------------------------------------------------------------------------------------
# Media identity
# --------------------------------------------------------------------------------------
class TestMediaKey:
    def test_local_path_spelling_does_not_matter(self) -> None:
        assert media_key(r"C:\Media\Film.mkv") == media_key("c:/media/film.MKV")

    def test_relative_and_absolute_name_the_same_media(self) -> None:
        absolute = media_key(str(Path.cwd() / "probe.mkv"))
        assert media_key("./probe.mkv") == absolute

    def test_file_url_matches_the_plain_path(self) -> None:
        plain = media_key(str(Path.cwd() / "probe.mkv"))
        assert media_key((Path.cwd() / "probe.mkv").as_uri()) == plain

    def test_different_files_get_different_keys(self) -> None:
        assert media_key("/media/one.mkv") != media_key("/media/two.mkv")

    def test_a_url_is_its_own_key(self) -> None:
        url = "https://example.test/live/stream.m3u8?token=abc"
        assert media_key(url) == url

    def test_empty_uri_has_no_key(self) -> None:
        assert media_key("") == ""
        assert media_key("   ") == ""

    def test_surrounding_quotes_are_stripped(self) -> None:
        assert media_key('"https://example.test/a.mkv"') == "https://example.test/a.mkv"


# --------------------------------------------------------------------------------------
# Policy
# --------------------------------------------------------------------------------------
class TestResumePolicy:
    def test_nothing_is_offered_without_history(self, service: ResumeService) -> None:
        assert service.resume_point_for("/media/never-watched.mkv") is None

    def test_a_barely_started_media_is_not_offered(self, service: ResumeService, bus: EventBus) -> None:
        media = "/media/barely.mkv"
        service.begin_session(media, start_position_ms=0)
        bus.publish(
            PositionChanged(
                position_ms=MIN_RESUME_POSITION_MS - 1000, duration_ms=3_600_000
            )
        )
        service.flush("test")
        assert service.resume_point_for(media) is None

    def test_a_meaningful_position_is_offered(self, service: ResumeService, bus: EventBus) -> None:
        media = "/media/watched.mkv"
        service.begin_session(media, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=1_500_000, duration_ms=3_600_000))
        service.flush("test")

        point = service.resume_point_for(media)
        assert point is not None
        assert point.position_ms == 1_500_000
        assert point.duration_ms == 3_600_000
        assert 0.0 < point.progress < 1.0

    def test_media_without_a_duration_is_never_offered(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        media = "/media/live.mkv"
        service.begin_session(media, start_position_ms=0)
        # A live source reports position but no duration.
        bus.publish(PositionChanged(position_ms=600_000, duration_ms=0))
        service.flush("test")
        assert service.resume_point_for(media) is None

    def test_positions_are_independent_per_media(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        first, second = "/media/one.mkv", "/media/two.mkv"
        service.begin_session(first, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=1_500_000, duration_ms=3_600_000))
        service.flush("test")

        service.begin_session(second, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=2_520_000, duration_ms=5_400_000))
        service.flush("test")

        one = service.resume_point_for(first)
        two = service.resume_point_for(second)
        assert one is not None and one.position_ms == 1_500_000
        assert two is not None and two.position_ms == 2_520_000

    def test_switching_media_flushes_the_outgoing_position(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        outgoing = "/media/outgoing.mkv"
        service.begin_session(outgoing, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=900_000, duration_ms=3_600_000))
        # No explicit flush: begin_session must do it.
        service.begin_session("/media/incoming.mkv", start_position_ms=0)
        point = service.resume_point_for(outgoing)
        assert point is not None and point.position_ms == 900_000

    def test_resuming_seeds_the_session_so_an_immediate_stop_keeps_the_old_position(
        self, service: ResumeService
    ) -> None:
        media = "/media/seeded.mkv"
        service.begin_session(media, start_position_ms=0)
        service.flush("never written: no duration yet")
        assert service.resume_point_for(media) is None

        service.begin_session(media, start_position_ms=1_200_000)
        # Immediately pausing must not record "watched 1 second".
        service.flush("pause")
        # No duration has been observed, so nothing is written — and crucially nothing is
        # *lowered* either.  Once the duration arrives the position survives.
        assert service._tracked_position == 1_200_000


# --------------------------------------------------------------------------------------
# Completion
# --------------------------------------------------------------------------------------
class TestCompletion:
    def test_the_natural_end_clears_the_resume_point(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        media = "/media/finished.mkv"
        service.begin_session(media, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=3_000_000, duration_ms=3_600_000))
        service.flush("test")
        assert service.has_resume_point(media)

        bus.publish(PlaybackFinished(uri=media))
        assert service.resume_point_for(media) is None

    def test_a_position_inside_the_completion_margin_is_finished(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        media = "/media/credits.mkv"
        duration = 3_600_000
        service.begin_session(media, start_position_ms=0)
        bus.publish(
            PositionChanged(
                position_ms=duration - COMPLETION_HEADROOM_MS + 1, duration_ms=duration
            )
        )
        service.flush("test")
        assert service.resume_point_for(media) is None

    def test_a_position_before_the_margin_is_still_offered(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        media = "/media/midway.mkv"
        duration = 3_600_000
        service.begin_session(media, start_position_ms=0)
        bus.publish(
            PositionChanged(
                position_ms=duration - COMPLETION_HEADROOM_MS - 60_000, duration_ms=duration
            )
        )
        service.flush("test")
        assert service.has_resume_point(media)

    def test_the_ended_state_marks_the_media_completed(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        media = "/media/ended.mkv"
        service.begin_session(media, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=2_000_000, duration_ms=3_600_000))
        service.flush("test")
        assert service.has_resume_point(media)

        bus.publish(StateChanged(state=PlaybackState.ENDED))
        assert service.resume_point_for(media) is None

    def test_rewatching_a_completed_media_offers_it_again(
        self, service: ResumeService, bus: EventBus
    ) -> None:
        media = "/media/rewatched.mkv"
        service.begin_session(media, start_position_ms=0)
        bus.publish(PlaybackFinished(uri=media))
        assert service.resume_point_for(media) is None

        # Watching it a second time and stopping part-way makes it resumable again.
        service.begin_session(media, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=600_000, duration_ms=3_600_000))
        service.flush("pause")
        point = service.resume_point_for(media)
        assert point is not None and point.position_ms == 600_000


# --------------------------------------------------------------------------------------
# Persistence
# --------------------------------------------------------------------------------------
class TestPersistence:
    def test_a_position_survives_a_restart(self, tmp_path: Path) -> None:
        database_path = tmp_path / "resume.db"
        media = str(tmp_path / "film.mkv")

        database = Database(str(database_path))
        database.initialise()
        first = ResumeService(Repositories(database).playback_history)
        first._tracked_duration = 3_600_000
        first.begin_session(media, start_position_ms=0)
        first._tracked_duration = 3_600_000
        first._tracked_position = 1_800_000
        first.flush("shutdown")
        database.close()

        # A brand-new handle over the same file, exactly as a relaunch would do.
        reopened = Database(str(database_path))
        reopened.initialise()
        second = ResumeService(Repositories(reopened).playback_history)
        point = second.resume_point_for(media)
        assert point is not None
        assert point.position_ms == 1_800_000
        assert point.duration_ms == 3_600_000
        reopened.close()

    def test_discard_removes_the_entry(self, service: ResumeService, bus: EventBus) -> None:
        media = "/media/discarded.mkv"
        service.begin_session(media, start_position_ms=0)
        bus.publish(PositionChanged(position_ms=1_200_000, duration_ms=3_600_000))
        service.flush("test")
        assert service.has_resume_point(media)

        service.discard(media)
        assert service.resume_point_for(media) is None

    def test_a_disabled_service_never_writes_and_never_offers(self) -> None:
        disabled = ResumeService(None, clock=FakeClock())
        disabled.attach(EventBus())
        assert not disabled.enabled
        disabled.begin_session("/media/anything.mkv", start_position_ms=0)
        disabled.flush("test")
        assert disabled.resume_point_for("/media/anything.mkv") is None

    def test_a_storage_failure_does_not_raise(self, service: ResumeService, bus: EventBus) -> None:
        class Broken:
            def save_position(self, *args, **kwargs):
                raise RuntimeError("disk went away")

            def get(self, key):
                raise RuntimeError("disk went away")

            def clear(self, key):
                raise RuntimeError("disk went away")

            def mark_completed(self, key, duration_ms=0):
                raise RuntimeError("disk went away")

            def prune(self, **kwargs):
                raise RuntimeError("disk went away")

        service._repository = Broken()  # type: ignore[assignment]
        service.begin_session("/media/fragile.mkv", start_position_ms=0)
        bus.publish(PositionChanged(position_ms=1_200_000, duration_ms=3_600_000))
        # None of these may raise: history is an enhancement, not a dependency.
        service.flush("test")
        assert service.resume_point_for("/media/fragile.mkv") is None
        service.discard("/media/fragile.mkv")
        service.mark_completed("/media/fragile.mkv")
        service.prune()


# --------------------------------------------------------------------------------------
# Throttling
# --------------------------------------------------------------------------------------
class TestThrottling:
    def test_rapid_ticks_do_not_each_cause_a_write(self, history: Repositories) -> None:
        clock = FakeClock()
        service = ResumeService(history.playback_history, clock=clock)
        bus = EventBus()
        service.attach(bus)

        writes = {"count": 0}
        original = service._persist

        def counting(position_ms: int, duration_ms: int, reason: str = "") -> None:
            writes["count"] += 1
            original(position_ms, duration_ms, reason)

        service._persist = counting  # type: ignore[method-assign]

        service.begin_session("/media/throttled.mkv", start_position_ms=0)
        for i in range(200):
            bus.publish(
                PositionChanged(position_ms=30_000 + i * 1000, duration_ms=3_600_000)
            )
            if i % 40 == 0:
                clock.advance(1.0)

        assert writes["count"] < 20, f"{writes['count']} writes for 200 ticks"

    def test_a_tick_just_inside_the_interval_is_not_written(
        self, history: Repositories
    ) -> None:
        clock = FakeClock()
        service = ResumeService(history.playback_history, clock=clock)
        bus = EventBus()
        service.attach(bus)

        writes = {"count": 0}
        original = service._persist

        def counting(position_ms: int, duration_ms: int, reason: str = "") -> None:
            writes["count"] += 1
            original(position_ms, duration_ms, reason)

        service._persist = counting  # type: ignore[method-assign]

        service.begin_session("/media/interval.mkv", start_position_ms=0)
        bus.publish(PositionChanged(position_ms=60_000, duration_ms=3_600_000))
        first_count = writes["count"]
        clock.advance(1.0)  # well inside SAVE_INTERVAL_S
        bus.publish(PositionChanged(position_ms=61_000, duration_ms=3_600_000))
        assert writes["count"] == first_count


# --------------------------------------------------------------------------------------
# Localisation
# --------------------------------------------------------------------------------------
RESUME_KEYS = (
    "resume.title",
    "resume.subtitle",
    "resume.continue",
    "resume.restart",
    "resume.continue_tooltip",
    "resume.restart_tooltip",
)


class TestResumeLocalisation:
    @pytest.mark.parametrize("code", available_languages())
    def test_every_language_defines_the_resume_keys(self, code: str) -> None:
        keys = set(iter_keys(code))
        for key in RESUME_KEYS:
            assert key in keys, f"{code} is missing {key}"

    @pytest.mark.parametrize("code", available_languages())
    def test_the_subtitle_placeholder_is_intact(self, code: str) -> None:
        from LiveStreamer.i18n.catalog import TRANSLATOR

        value = TRANSLATOR.catalog(code)["resume.subtitle"]
        assert "{time}" in value, f"{code} lost the {{time}} placeholder"

    @pytest.mark.parametrize("code", available_languages())
    def test_no_resume_string_is_empty(self, code: str) -> None:
        from LiveStreamer.i18n.catalog import TRANSLATOR

        catalog = TRANSLATOR.catalog(code)
        for key in RESUME_KEYS:
            assert catalog[key].strip(), f"{code}.{key} is empty"

    @pytest.mark.parametrize("code", available_languages())
    def test_continue_and_restart_are_distinct(self, code: str) -> None:
        from LiveStreamer.i18n.catalog import TRANSLATOR

        catalog = TRANSLATOR.catalog(code)
        assert catalog["resume.continue"] != catalog["resume.restart"], (
            f"{code} uses the same word for Continue and Restart"
        )

    def test_the_english_strings_are_the_expected_ones(self) -> None:
        set_language("en")
        try:
            assert t("resume.title") == "Continue watching?"
            assert t("resume.subtitle", time="01:24:37") == "Resume from 01:24:37"
            assert t("resume.continue") == "Continue"
            assert t("resume.restart") == "Restart"
        finally:
            set_language("en")


# ======================================================================================
# Regression: the resume position must actually reach a network stream
# ======================================================================================
class _StubPlayer:
    """The slice of ``vlc.MediaPlayer`` the resume plumbing touches.

    ``seekable`` and ``length`` are controllable because the whole defect was an ordering
    problem: libVLC fires ``Playing`` before it knows the duration, so ``is_seekable()`` is
    false exactly when the pending seek is first attempted.
    """

    def __init__(self, *, seekable: bool, length: int) -> None:
        self.seekable = seekable
        self.length = length
        self.time = 0
        self.set_time_calls: list[int] = []

    def play(self) -> int:
        return 0

    def stop(self) -> None:
        pass

    def pause(self) -> None:
        pass

    def set_time(self, value: int) -> int:
        self.set_time_calls.append(value)
        self.time = value
        return 0

    def set_position(self, _fraction: float) -> int:
        return 0

    def get_time(self) -> int:
        return self.time

    def get_length(self) -> int:
        return self.length

    def is_seekable(self) -> bool:
        return self.seekable

    def release(self) -> None:
        pass

    def audio_set_volume(self, _value: int) -> int:
        return 0

    def audio_set_mute(self, _value: bool) -> int:
        return 0

    def set_rate(self, _value: float) -> int:
        return 0

    def set_hwnd(self, _handle: int) -> None:
        pass

    def video_take_snapshot(self, *_args, **_kwargs) -> int:
        return -1


def _stub_backend(player: _StubPlayer):
    """A ``VLCBackend`` with libVLC replaced by *player*.

    Only the attributes the option builder and the pending-seek path read are set, each
    explicitly, so an added dependency fails loudly here rather than silently skipping.
    """
    import logging
    import threading

    from LiveStreamer.config.settings import ApplicationSettings
    from LiveStreamer.player.events import EventBus
    from LiveStreamer.player.vlc_backend import VLCBackend

    backend = VLCBackend.__new__(VLCBackend)
    backend._player = player
    backend._media = None
    backend._media_info = None
    backend._volume = 100
    backend._muted = False
    backend._rate = 1.0
    backend._subtitle_delay_ms = 0
    backend._audio_track_id = -1
    backend._subtitle_track_id = -1
    backend._settings = ApplicationSettings()
    backend._embedded = False
    backend._video_handle = 0
    backend._last_uri = "C:/Media/film.mkv"
    backend._last_start_position_ms = 0
    backend._pending_seek_ms = 0
    backend._pending_seek_reached = 0
    # The seek pipeline state the backend now carries.  Set explicitly so a future rename
    # fails loudly here rather than silently skipping the new logic.
    backend._seek_generation = 0
    # ``None`` is the "no viewer seek outstanding" sentinel; ``0`` is a legitimate target
    # (the start of the media), which a burst of Left Arrow presses clamps to.
    backend._seek_target_ms = None
    backend._seek_served_generation = 0
    backend._last_valid_position_ms = 0
    # Confirmation/retry bookkeeping.  A deadline of 0 means "not yet armed"; an
    # ``_last_clock_advance_at`` of 0 means "the clock has never moved", which is the
    # conservative answer for the transient-error test.
    backend._pending_seek_issued_at = 0.0
    backend._pending_seek_deadline = 0.0
    backend._seek_issued_at = 0.0
    backend._seek_deadline = 0.0
    # The single-issuer claim, the position the outstanding seek was issued from, and the
    # buffering flag.  All three are read by the viewer-seek path; ``_is_buffering`` False is
    # the conservative answer ("libVLC has not reported a buffer").
    backend._seek_issuing = False
    backend._seek_issued_position = 0
    backend._is_buffering = False
    backend._last_clock_advance_at = 0.0
    backend._transient_errors = 0
    # The duration libVLC last reported for ``_last_uri``, kept across a stop.  Zero means
    # "nothing has been observed", which is the conservative answer: a recovery then refuses
    # ``start-time`` rather than risking it on a stream that might be live.
    backend._observed_duration_ms = 0
    # An in-place re-fetch of a failed input; 0.0 means none outstanding.
    backend._error_nudge_at = 0.0
    backend._error_nudge_deadline = 0.0
    backend._recovery_attempts = 0
    backend._shutdown_done = False
    backend._state = PlaybackState.IDLE
    backend._lock = threading.RLock()
    backend.events = EventBus(name="stub")
    backend._log = logging.getLogger("LiveStreamer.player.vlc_backend.stub")
    return backend


class TestResumeSeekReachesEverySeekableTransport:
    """The defect: "Continue" set the clock but showed no picture.

    ``:start-time`` carried the position for local files only, and its fallback
    (``_handle_pending_seek``) ran solely from the ``Playing`` event — which fires before a
    network demuxer can seek.  The position was therefore never applied.

    ``:start-time`` **is** extended to progressive HTTP, on fresh measurement: against the
    URL the user actually uses, ``start-time=300`` opened at 299 990-300 197 ms in 6.5-7.5 s
    over four runs, while the same open without it took 8.0-11.5 s and started at 152 ms.
    No run entered ``Buffering``.  It is the only resume mechanism with no window at 00:00,
    which is exactly what a recovery needs.

    An earlier note in this project recorded ``start-time`` wedging a network open for 160 s.
    That was a different file on a different CDN; it does not generalise, and the ban it
    justified is what made a network "Continue" appear to do nothing.  What it *does* rule
    out is ``start-time`` for manifest-based and live transports — covered below.
    """

    def test_start_time_is_emitted_for_a_local_file(self) -> None:
        backend = _stub_backend(_StubPlayer(seekable=True, length=100_000))
        backend._last_start_position_ms = 86_000
        options = backend._build_media_options("C:/Media/film.mkv", None)
        assert any(o.startswith(":start-time=86.000") for o in options), options

    def test_start_time_is_emitted_for_a_progressive_http_file(self) -> None:
        """A finite HTTP resource is a seekable byte range, so the demuxer may open at it.

        Nothing is loaded yet, which is the "Continue watching" case after an application
        restart: the resume offer is itself the proof that the media has a duration.
        """
        backend = _stub_backend(_StubPlayer(seekable=True, length=7_817_674))
        backend._last_start_position_ms = 86_000
        options = backend._build_media_options(
            "https://cdn.example.com/Series/S04/episode.mkv", None
        )
        assert any(o.startswith(":start-time=86.000") for o in options), options

    def test_start_time_is_emitted_when_recovering_a_finite_http_stream(self) -> None:
        """A recovery reopens the URI already loaded, so its observed duration is the evidence.

        This is the case the whole change exists for: the viewer is 40 minutes into a film,
        the connection drops, and the reopen must land at 40 minutes rather than showing
        00:00 while a seek catches up.

        The duration comes from ``_observed_duration_ms`` and **not** from ``duration_ms``:
        a recovery calls ``player.stop()`` before it rebuilds these options, and ``stop()``
        clears the player's own length, so reading it there always said 0 — which silently
        dropped ``start-time`` from exactly the reopen that needed it.  Measured against the
        real URL, that cost a 2.3 s window of the film playing from 00:00 followed by a 14 s
        re-buffer.
        """
        uri = "https://cdn.example.com/Film/movie.mkv"
        backend = _stub_backend(_StubPlayer(seekable=True, length=0))
        backend._media_info = MediaInfo(uri=uri, kind=StreamKind.HTTP, duration_ms=7_817_674)
        backend._observed_duration_ms = 7_817_674
        backend._last_start_position_ms = 2_400_000

        options = backend._build_media_options(uri, None)
        assert any(o.startswith(":start-time=2400.000") for o in options), options

    def test_a_recovery_does_not_read_the_stopped_players_length(self) -> None:
        """The regression guard for the above: the live player reports 0 after a stop."""
        uri = "https://cdn.example.com/Film/movie.mkv"
        backend = _stub_backend(_StubPlayer(seekable=False, length=0))
        backend._media_info = MediaInfo(uri=uri, kind=StreamKind.HTTP, duration_ms=7_817_674)
        # ``_observed_duration_ms`` still 0: nothing has been observed for this session.
        backend._last_start_position_ms = 2_400_000

        options = backend._build_media_options(uri, None)
        assert not any(o.startswith(":start-time") for o in options), options

    def test_no_start_time_for_a_live_http_stream(self) -> None:
        """A live feed reports no duration, so there is no position to restore into it.

        This is the guard that keeps the extension to HTTP honest.  A live stream reaches
        this path through ``recover()``, whose position comes from the moving transport
        clock — a meaningless offset to hand to ``start-time``, and the shape of the open
        that was once measured to wedge.
        """
        uri = "https://cdn.example.com/live/feed.ts"
        backend = _stub_backend(_StubPlayer(seekable=False, length=0))
        backend._media_info = MediaInfo(uri=uri, kind=StreamKind.HTTP, duration_ms=0)
        backend._observed_duration_ms = 0
        backend._last_start_position_ms = 86_000

        options = backend._build_media_options(uri, None)
        assert not any(o.startswith(":start-time") for o in options), options

    @pytest.mark.parametrize(
        "uri",
        [
            # Manifest-based transports address a playlist, not a byte range.
            "https://cdn.example.com/live/index.m3u8",
            "https://cdn.example.com/live/manifest.mpd",
            # Push protocols have no file to offset into.
            "rtsp://camera.local/stream",
            "rtmp://ingest.local/live",
        ],
    )
    def test_no_start_time_for_manifest_or_push_transports(self, uri: str) -> None:
        backend = _stub_backend(_StubPlayer(seekable=True, length=100_000))
        backend._last_start_position_ms = 86_000
        options = backend._build_media_options(uri, None)
        assert not any(o.startswith(":start-time") for o in options), options

    def test_a_network_resume_is_deferred_until_the_transport_clock_moves(self) -> None:
        """Applying the seek before the demuxer has data is what wedges the stream.

        Measured: a seek at open time left the player in ``buffering`` at position 0 for
        over 160 s; the same seek issued once playback was established landed in 5.8 s.
        """
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._pending_seek_reached = 0

        # OPENING: seekable, but no frames yet — the seek must be held, not issued.
        backend._handle_pending_seek()
        assert player.set_time_calls == [], (
            "the seek was issued before the stream was live — this is the hang"
        )
        assert backend._pending_seek_ms == 86_000

        # The clock advances, proving the demuxer is decoding.
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = backend._PENDING_SEEK_ARM_MS
        backend._handle_pending_seek()
        assert player.set_time_calls == [86_000]
        assert backend._pending_seek_ms == 0

    def test_the_deferral_survives_repeated_poller_ticks(self) -> None:
        """The poller retries every tick; only the armed tick may seek."""
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING

        # Ticks that have not yet proved the stream is live.
        for reached in (0, 200, 800, 1_400):
            backend._pending_seek_reached = reached
            backend._handle_pending_seek()
        assert player.set_time_calls == [], player.set_time_calls

        backend._pending_seek_reached = 2_000
        backend._handle_pending_seek()
        assert player.set_time_calls == [86_000]

    def test_a_pending_seek_is_retried_when_the_duration_is_announced(self) -> None:
        """``LengthChanged`` announces the duration; the seek still waits for the clock."""
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend.refresh_tracks = lambda: None  # type: ignore[method-assign]

        backend._on_length_changed(None)
        assert player.set_time_calls == [], "the seek fired on the duration alone"

        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 2_000
        backend._on_length_changed(None)
        assert player.set_time_calls == [86_000]

    def test_a_pending_seek_is_retried_when_the_video_output_appears(self) -> None:
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 2_000
        backend._apply_video_handle = lambda: None  # type: ignore[method-assign]
        backend.refresh_tracks = lambda: None  # type: ignore[method-assign]

        backend._on_vout(None)
        assert player.set_time_calls == [86_000]

    def test_the_retry_is_idempotent(self) -> None:
        """Applying the position twice would yank the picture back after the viewer
        had already watched past it."""
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 2_000

        backend._handle_pending_seek()
        backend._handle_pending_seek()
        backend._handle_pending_seek()
        assert player.set_time_calls == [86_000]

    def test_a_non_seekable_stream_never_receives_a_seek(self) -> None:
        player = _StubPlayer(seekable=False, length=0)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 5_000
        backend._handle_pending_seek()
        assert player.set_time_calls == []
        # Still pending, so a later event can still apply it once the stream allows it.
        assert backend._pending_seek_ms == 86_000


class _UnhonouredSeekPlayer(_StubPlayer):
    """A player that accepts ``set_time`` and ignores it.

    This is the shape the reported defect had: the request is *not* refused, nothing raises,
    and the transport simply stays where it was — so an implementation that treats "I called
    set_time" as "the seek happened" leaves the viewer at the old position with nothing
    outstanding to try again.
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.accepted: list[int] = []

    def set_time(self, value: int) -> None:
        # python-vlc declares both setters with a ``None`` restype, so this is also what a
        # real backend sees.  A caller that tests ``== 0`` therefore always concludes the
        # seek was refused.
        self.accepted.append(value)

    def set_position(self, _fraction: float) -> None:
        return None


class TestAnUnconfirmedSeekIsRetriedNotLost:
    """The defect behind "playback starts again from 00:00".

    Reproduced against the real URL: after a transport error at 5214 ms the media was
    reopened with the right resume position, ``set_time(5214)`` was issued, and the position
    never came back — because the request was discarded the instant it was issued and its
    outcome was never read.  The film ran from 00:00 for the rest of the session.
    """

    def test_the_request_survives_a_seek_the_transport_ignored(self) -> None:
        player = _UnhonouredSeekPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 5_000

        backend._handle_pending_seek()
        assert player.accepted == [86_000]
        assert backend._pending_seek_ms == 86_000, (
            "the request must stay outstanding while the transport is still elsewhere"
        )

    def test_it_is_retried_on_the_retry_cadence(self) -> None:
        import time as _time

        player = _UnhonouredSeekPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 5_000

        backend._handle_pending_seek()
        # Not yet due: a retry every poller tick would be a burst of competing network seeks.
        backend._handle_pending_seek()
        assert player.accepted == [86_000]

        backend._pending_seek_issued_at = _time.monotonic() - 2.0
        backend._handle_pending_seek()
        assert player.accepted == [86_000, 86_000]

    def test_it_is_abandoned_once_the_budget_is_spent(self) -> None:
        import time as _time

        player = _UnhonouredSeekPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._pending_seek_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 5_000

        backend._handle_pending_seek()
        backend._pending_seek_deadline = _time.monotonic() - 1.0
        backend._pending_seek_issued_at = _time.monotonic() - 2.0
        backend._handle_pending_seek()

        assert backend._pending_seek_ms == 0, "an impossible seek must not be retried forever"
        assert player.accepted == [86_000], "it must not be re-issued after giving up"

    def test_a_landed_seek_is_retired_and_reported_successful(self) -> None:
        """``set_time`` returns ``None`` in python-vlc, so the outcome must be observed.

        The historical ``set_time(target) == 0`` test was false on every call, which logged
        a WARNING claiming libVLC had refused each of 16 seeks that had all landed.
        """
        from LiveStreamer.player.events import SeekCompleted

        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        results: list[SeekCompleted] = []
        backend.events.subscribe(SeekCompleted, results.append)

        backend._seek_target_ms = 86_000
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 5_000
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [86_000]
        assert results and results[-1].success is True, results
        assert backend._seek_target_ms is None

    def test_a_seek_is_confirmed_by_the_clock_not_by_the_return_value(self) -> None:
        """The confirmation tolerance must absorb a landed seek's own drift."""
        from LiveStreamer.player.vlc_backend import _SEEK_CONFIRM_TOLERANCE_MS

        player = _UnhonouredSeekPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._state = PlaybackState.PLAYING
        backend._pending_seek_reached = 5_000

        player.time = 86_000
        assert backend._seek_landed(86_000) is True
        player.time = 86_000 + _SEEK_CONFIRM_TOLERANCE_MS
        assert backend._seek_landed(86_000) is True
        player.time = 86_000 + _SEEK_CONFIRM_TOLERANCE_MS + 1
        assert backend._seek_landed(86_000) is False
        player.time = 0
        assert backend._seek_landed(86_000) is False


class TestATransientErrorDoesNotRestartTheFilm:
    """The reported defect, reproduced end to end against the real URL.

    ``MediaPlayerEncounteredError`` fired at 6034 ms while the transport clock kept
    advancing (6034 -> 6868 ms over the following second).  The application marked the
    session ``ERROR``, the watchdog destroyed the media, reopened the URL, spent 6.3 s
    re-buffering and 2.0 s playing from zero, and restored the position 10.6 s later — the
    viewer watched the film start again from 00:00 for a fault libVLC had already handled.
    """

    def test_the_state_stays_playing_while_the_clock_is_still_moving(self) -> None:
        import time as _time

        from LiveStreamer.player.events import PlayerError

        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        errors: list[PlayerError] = []
        backend.events.subscribe(PlayerError, errors.append)

        backend._state = PlaybackState.PLAYING
        backend._last_clock_advance_at = _time.monotonic()
        player.time = 6_868

        backend._on_encountered_error(None)

        assert backend.state is PlaybackState.PLAYING, (
            "a transient error must not become a fatal state — that is what starts the reload"
        )
        assert errors == [], "nothing is wrong from the viewer's point of view"
        assert backend._transient_errors == 1, "but it must be counted, not hidden"

    def test_a_silent_input_still_escalates(self) -> None:
        """A silent input is not left alone — but it is re-fetched before it is destroyed.

        This is the boundary between the two stages.  The clock having stopped is what makes
        the error more than transient; the in-place re-fetch is then the *first* response, and
        the destructive path only follows if that fails.  See
        :class:`TestATransportErrorIsReFetchedBeforeItIsDestroyed` for the escalation itself.
        """
        from LiveStreamer.player.events import PlayerError

        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        errors: list[PlayerError] = []
        backend.events.subscribe(PlayerError, errors.append)

        backend._state = PlaybackState.PLAYING
        # ``_last_clock_advance_at`` is 0.0 in the stub: the clock has never moved, so the
        # input is genuinely dead and the watchdog must eventually be allowed to recover it.
        player.time = 61_000
        backend._on_encountered_error(None)

        assert player.set_time_calls, "the cheap in-place remedy must be tried first"
        assert backend._error_nudge_deadline > 0.0, "and it must be bounded"
        assert errors == [], "the viewer is told nothing while that attempt is in flight"

    def test_a_stream_that_never_produced_data_is_fatal_at_once(self) -> None:
        """There is no byte range to re-fetch, so the grace would be spent on a no-op.

        A stream that never opened needs a fresh open, and refusing to nudge here is what
        keeps that fast instead of adding five seconds to every failed open.
        """
        from LiveStreamer.player.events import PlayerError

        player = _StubPlayer(seekable=True, length=0)
        backend = _stub_backend(player)
        errors: list[PlayerError] = []
        backend.events.subscribe(PlayerError, errors.append)

        backend._state = PlaybackState.BUFFERING
        backend._last_clock_advance_at = 0.0
        assert player.time == 0

        backend._on_encountered_error(None)

        assert player.set_time_calls == [], "a seek to 0 is not a remedy"
        assert backend.state is PlaybackState.ERROR
        assert errors and errors[-1].recoverable is True

    def test_an_error_before_any_progress_is_fatal(self) -> None:
        """The very first frames have not arrived yet, so there is no liveness evidence."""
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._state = PlaybackState.BUFFERING
        backend._last_clock_advance_at = 0.0

        backend._on_encountered_error(None)
        assert backend.state is PlaybackState.ERROR

    def test_a_nudge_re_fetches_without_recreating_anything(self) -> None:
        """The in-place recovery must move nothing but the byte range request."""
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._state = PlaybackState.PLAYING
        player.time = 61_000

        assert backend.nudge() is True
        assert player.set_time_calls == [61_000], "the position must not change"
        assert backend._media is None, "no media was created"

    def test_a_nudge_is_refused_when_there_is_nothing_to_nudge(self) -> None:
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._last_uri = ""
        backend._state = PlaybackState.PLAYING
        assert backend.nudge() is False

        backend._last_uri = "C:/Media/film.mkv"
        backend._state = PlaybackState.IDLE
        assert backend.nudge() is False

    def test_a_silent_input_is_re_fetched_before_it_is_destroyed(self) -> None:
        """The second stage: libVLC says the input failed, but that is not "destroy it".

        Measured against the real URL: the CDN paused to refill for ~3 s, the error callback
        fired, and the session was torn down and reopened from 00:00 — even though the stream
        was about to resume on its own.  ``:http-reconnect`` had already failed by the time
        libVLC raises this, so the session is in trouble, but the remedy for a failed HTTP read
        is a fresh byte-range request, not a new media object.
        """
        from LiveStreamer.player.events import PlayerError

        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        errors: list[PlayerError] = []
        backend.events.subscribe(PlayerError, errors.append)

        backend._state = PlaybackState.PLAYING
        backend._last_clock_advance_at = 0.0  # the clock has stopped
        player.time = 61_000

        backend._on_encountered_error(None)

        assert player.set_time_calls == [61_000], "the byte range must be re-fetched in place"
        assert backend.state is PlaybackState.PLAYING, (
            "the session must not be declared dead while a re-fetch is still in its grace"
        )
        assert errors == [], "nothing has gone wrong from the viewer's point of view yet"
        assert backend._error_nudge_deadline > 0.0

    def test_the_error_is_fatal_once_the_grace_expires(self) -> None:
        """Bounded: a re-fetch that does not work still escalates."""
        import time as _time

        from LiveStreamer.player.events import PlayerError

        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        errors: list[PlayerError] = []
        backend.events.subscribe(PlayerError, errors.append)

        backend._state = PlaybackState.PLAYING
        backend._last_clock_advance_at = 0.0
        player.time = 61_000

        backend._on_encountered_error(None)
        assert backend.state is PlaybackState.PLAYING

        # Still silent, and the grace has run out.
        backend._error_nudge_deadline = _time.monotonic() - 1.0
        backend._on_encountered_error(None)

        assert backend.state is PlaybackState.ERROR
        assert errors and errors[-1].recoverable is True
        assert backend._error_nudge_deadline == 0.0, "the attempt must not linger"

    def test_a_re_fetched_input_earns_a_fresh_attempt_next_time(self) -> None:
        """A stale deadline would make the *next* unrelated error escalate instantly."""
        player = _StubPlayer(seekable=True, length=3_000_000)
        backend = _stub_backend(player)
        backend._state = PlaybackState.PLAYING
        backend._last_clock_advance_at = 0.0
        player.time = 61_000

        backend._on_encountered_error(None)
        assert backend._error_nudge_deadline > 0.0

        backend._clear_error_nudge()
        assert backend._error_nudge_at == 0.0
        assert backend._error_nudge_deadline == 0.0


class TestShutdownDoesNotBlockTheGuiThread:
    """The defect: "the application is not responding" when closing during playback.

    ``MediaPlayer.stop()`` joins libVLC's demuxer thread, which blocks for the network
    timeout on a stalled stream.  ``shutdown()`` is reached from ``closeEvent`` — the GUI
    thread — so the stop has to be delegated to the command thread.
    """

    def test_the_engine_stop_is_queued_rather_than_called_inline(self) -> None:
        import inspect

        from LiveStreamer.player.vlc_backend import VLCBackend

        source = inspect.getsource(VLCBackend.shutdown)
        # ``_stop_now`` is the queued counterpart of ``stop``; requesting it keeps the
        # demuxer join off the calling thread.
        assert "_stop_now" in source
        # The blocking call itself must not appear as a direct statement.
        assert "self._player.stop()" not in source, (
            "shutdown() calls MediaPlayer.stop() inline again, which blocks the GUI thread"
        )

    def test_shutdown_is_idempotent(self) -> None:
        import inspect

        from LiveStreamer.player.vlc_backend import VLCBackend

        source = inspect.getsource(VLCBackend.shutdown)
        assert "_shutdown_done" in source


# ======================================================================================
# Regression: the 10-second seek (Right / Left Arrow)
# ======================================================================================
#: A realistic duration.  The seek margin is expressed against it, so a boundary test needs a
#: number rather than the 3 000 000 the other stubs use.
_DURATION_MS = 7_817_674


class _SeekPlayer(_StubPlayer):
    """``_StubPlayer`` with a controllable *response* to a seek, and call accounting.

    ``_StubPlayer.set_time`` lands the seek synchronously, which is the local-file case.  A
    network stream is the opposite: the transport stays exactly where it was until the
    demuxer has fetched the new byte range.  ``landing`` selects between the two, and the
    play/stop/media counters exist so a test can prove a seek is a seek and never a teardown.
    """

    def __init__(
        self,
        *,
        landing: bool = True,
        playing: bool = True,
        seekable: bool = True,
        length: int = _DURATION_MS,
    ) -> None:
        super().__init__(seekable=seekable, length=length)
        self.landing = landing
        self.playing = playing
        self.positions: list[float] = []
        self.play_calls = 0
        self.stop_calls = 0
        self.media_set_calls = 0

    def set_time(self, value: int) -> None:
        self.set_time_calls.append(value)
        if self.landing:
            self.time = value

    def set_position(self, fraction: float) -> int:
        self.positions.append(fraction)
        return 0

    def is_playing(self) -> bool:
        return self.playing

    def play(self) -> int:
        self.play_calls += 1
        return 0

    def stop(self) -> None:
        self.stop_calls += 1

    def set_media(self, _media) -> None:
        self.media_set_calls += 1


def _seek_backend(player: _SeekPlayer, *, state: PlaybackState = PlaybackState.PLAYING):
    """A stub backend whose stream is live and ready to seek.

    The command queue is a real, *unconsumed* queue: the point of most of these tests is that
    ``seek()`` only posts work, so nothing may reach libVLC until a caller drives
    ``_apply_seek`` explicitly — exactly as the command thread would.
    """
    backend = _stub_backend(player)
    backend._command_queue = queue.Queue()
    backend._state = state
    backend._pending_seek_reached = 5_000
    backend._is_buffering = False
    return backend


class TestATenSecondSeekIsIssuedOncePerRequest:
    def test_the_keypress_never_touches_libvlc(self) -> None:
        """The GUI thread must only pay for a queue put, however slow the seek turns out to be."""
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)

        backend.seek(120_000)

        assert player.set_time_calls == [], "the keyboard handler waited on libVLC"
        func, _args, _kwargs, _on_error = backend._command_queue.get_nowait()
        assert func == backend._apply_seek

    def test_the_command_thread_and_the_poller_cannot_both_issue(self) -> None:
        """Two ``set_time`` calls for one target abort each other on a network stream.

        ``_seek_issued_at`` is reset by every new request, so the check-then-act that guarded
        the issue let both the command thread and the poller observe "nothing issued yet" and
        each hand libVLC a seek.  The second one drops the byte-range fetch the first had just
        started, which is why the same keystroke could be instant or never arrive.
        """
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)

        backend.seek(120_000)
        generation = backend._seek_generation
        backend._apply_seek(generation)  # the command thread
        backend._apply_seek(generation)  # the poller, one tick later
        backend._apply_seek(generation)

        assert player.set_time_calls == [120_000], player.set_time_calls
        assert player.positions == [], "the fractional API is not a second control"

    def test_a_second_thread_cannot_issue_while_the_first_is_inside(self) -> None:
        entered = threading.Event()
        release = threading.Event()

        class Slow(_SeekPlayer):
            def set_time(self, value: int) -> None:
                entered.set()
                release.wait(5.0)
                super().set_time(value)

        player = Slow(landing=False)
        backend = _seek_backend(player)
        backend.seek(120_000)
        generation = backend._seek_generation

        first = threading.Thread(target=backend._apply_seek, args=(generation,))
        first.start()
        try:
            assert entered.wait(5.0), "the first issuer never reached libVLC"
            # The poller fires while the command thread is still inside the issue.
            backend._apply_seek(generation)
        finally:
            release.set()
            first.join(5.0)

        assert player.set_time_calls == [120_000], player.set_time_calls

    def test_an_older_request_never_overrides_a_newer_one(self) -> None:
        """A queued command for a superseded generation must be a no-op."""
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        backend.seek(70_000)
        stale = backend._seek_generation
        backend.seek(80_000)
        backend._apply_seek(stale)

        assert player.set_time_calls == []
        backend._apply_seek(backend._seek_generation)
        assert player.set_time_calls == [80_000]

    def test_a_burst_reports_exactly_one_seek_completion(self) -> None:
        from LiveStreamer.player.events import SeekCompleted

        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000
        results: list[SeekCompleted] = []
        backend.events.subscribe(SeekCompleted, results.append)

        for _ in range(10):
            backend.seek_relative(10_000)
        backend._apply_seek(backend._seek_generation)
        backend._apply_seek(backend._seek_generation)
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [160_000]
        assert len(results) == 1, results


class TestARetryNeverCancelsTheSeekItIsRetrying:
    """The root cause of the intermittent 10-second seek.

    ``access_http`` answers a seek by aborting the current request and issuing a fresh
    ``Range``, and a fresh range on this CDN costs about 3 s (TTFB) while the retry cadence
    was 1 s.  So a slow seek was cancelled and restarted, over and over, until its whole
    15 s budget was spent — while an un-cached byte range could never win.  When the range was
    already cached the same keystroke landed inside the first second, which is why the same
    keypress was sometimes instant and sometimes never arrived.
    """

    @staticmethod
    def _issue_once(player: _SeekPlayer, backend) -> None:
        backend.seek(120_000)
        backend._apply_seek(backend._seek_generation)
        assert player.set_time_calls == [120_000]
        # Make the retry due, without waiting for it.
        backend._seek_issued_at = time.monotonic() - 2.0

    def test_a_buffering_input_is_left_alone(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        self._issue_once(player, backend)

        backend._is_buffering = True  # the reposition has told us it is filling its buffer
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [120_000], "an in-flight reposition was cancelled"

    def test_a_progressing_transport_is_left_alone(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        self._issue_once(player, backend)

        player.time = 60_500  # the clock moved after the request was made
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [120_000], "a seek being serviced was cancelled"

    def test_a_seek_the_input_ignored_is_still_retried(self) -> None:
        """Frozen and not buffering is the one case that really is a dropped request."""
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        self._issue_once(player, backend)

        assert player.time == 0 and backend._seek_issued_position == 0
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [120_000, 120_000]
        assert player.positions, "the retry offers the fractional fallback"

    def test_the_retry_cadence_is_still_respected(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)

        backend.seek(120_000)
        backend._apply_seek(backend._seek_generation)
        backend._apply_seek(backend._seek_generation)  # not yet due

        assert player.set_time_calls == [120_000]

    def test_the_request_is_abandoned_without_being_re_issued(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        self._issue_once(player, backend)

        backend._seek_deadline = time.monotonic() - 1.0
        backend._apply_seek(backend._seek_generation)

        assert backend._seek_target_ms is None
        assert player.set_time_calls == [120_000], "an impossible seek must not be hammered"


class TestSeekBoundariesAndAccumulation:
    def _pressed(self, backend, delta_ms: int) -> None:
        backend.seek_relative(delta_ms)

    def test_five_rapid_forward_presses_accumulate(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        for _ in range(5):
            self._pressed(backend, 10_000)

        assert backend._seek_target_ms == 110_000

    def test_ten_rapid_forward_presses_accumulate(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        for _ in range(10):
            self._pressed(backend, 10_000)

        assert backend._seek_target_ms == 160_000

    def test_ten_rapid_backward_presses_clamp_at_the_start(self) -> None:
        """Left × 10 from 60 s is 00:00 — and the request is still applied.

        ``0`` used to double as the "nothing outstanding" sentinel, so a burst that added up
        to the start of the media was silently dropped: no seek was issued and playback just
        carried on from where it was.
        """
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        for _ in range(10):
            self._pressed(backend, -10_000)

        assert backend._seek_target_ms == 0
        backend._apply_seek(backend._seek_generation)
        assert player.set_time_calls == [0]

    def test_a_mixed_burst_accumulates_in_order(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        for delta in (10_000, 10_000, 10_000, -10_000):
            self._pressed(backend, delta)

        assert backend._seek_target_ms == 80_000

    def test_a_seek_past_the_end_is_clamped_when_it_is_made(self) -> None:
        from LiveStreamer.player.vlc_backend import _SEEK_END_MARGIN_MS

        player = _SeekPlayer(landing=True, length=100_000)
        backend = _seek_backend(player)

        backend.seek(999_000)
        assert backend._seek_target_ms == 100_000 - _SEEK_END_MARGIN_MS

        backend._apply_seek(backend._seek_generation)
        assert player.set_time_calls == [100_000 - _SEEK_END_MARGIN_MS]
        assert backend._seek_target_ms is None, (
            "a target beyond the media can never be confirmed, and retrying it made libVLC "
            "report EndReached — which the UI reads as 'the film finished'"
        )

    def test_a_negative_target_never_reaches_libvlc_as_a_negative_timestamp(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        backend.seek(-5_000)
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [0]


class TestASeekIsAppliedWhateverTheTransportIsDoing:
    def test_a_seek_while_paused_is_issued(self) -> None:
        """libVLC reports ``is_playing() == False`` for a *paused* player.

        Requiring it unconditionally meant a paused seek was never issued: the request sat in
        ``_seek_target_ms`` until playback resumed, at which point the picture jumped then.
        """
        player = _SeekPlayer(landing=True, playing=False)
        backend = _seek_backend(player, state=PlaybackState.PAUSED)

        backend.seek(120_000)
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [120_000]
        assert backend._seek_target_ms is None

    def test_a_seek_before_the_stream_is_live_is_held_not_dropped(self) -> None:
        """Seeking a demuxer that has produced nothing wedges it (measured); the request
        therefore waits for the clock rather than being fired or thrown away."""
        player = _SeekPlayer(landing=True)
        backend = _seek_backend(player, state=PlaybackState.BUFFERING)

        backend.seek(120_000)
        backend._apply_seek(backend._seek_generation)
        assert player.set_time_calls == []
        assert backend._seek_target_ms == 120_000, "the target must be preserved"

        # The demuxer proves it is decoding, and the held request lands.
        backend._state = PlaybackState.PLAYING
        backend._apply_seek(backend._seek_generation)
        assert player.set_time_calls == [120_000]


class TestThePendingTargetIsTheReportedPosition:
    def test_the_target_replaces_the_stale_reading_while_outstanding(self) -> None:
        """The transport keeps reporting where the demuxer still is until a network
        reposition completes; republishing that reading is what dragged the timeline backwards
        after a forward seek and then forwards again."""
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)

        backend.seek(120_000)
        assert backend._reported_position_ms(0) == 0, "not issued yet — report the transport"

        backend._apply_seek(backend._seek_generation)
        assert player.time == 0, "the transport has not moved yet"
        assert backend._reported_position_ms(0) == 120_000

        player.time = 120_000
        backend._apply_seek(backend._seek_generation)
        assert backend._seek_target_ms is None
        assert backend._reported_position_ms(120_000) == 120_000

    def test_a_request_that_never_reached_libvlc_is_not_reported(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player, state=PlaybackState.OPENING)

        backend.seek(120_000)

        assert backend._reported_position_ms(0) == 0


class TestASeekIsNeverARestart:
    def test_seeking_never_plays_stops_or_recreates_the_media(self) -> None:
        player = _SeekPlayer(landing=False)
        backend = _seek_backend(player)
        player.time = 60_000

        for _ in range(10):
            backend.seek_relative(10_000)
        backend._apply_seek(backend._seek_generation)
        backend._apply_seek(backend._seek_generation)

        assert player.set_time_calls == [160_000]
        assert player.play_calls == 0
        assert player.stop_calls == 0
        assert player.media_set_calls == 0

