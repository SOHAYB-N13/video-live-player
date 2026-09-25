"""Regression tests for *loading* subtitle files (as opposed to styling them).

Two defects are pinned here, both found by driving the real application against a local
fixture with two sidecar files next to it:

1. **Every sidecar was attached twice.**  libVLC autodetects sidecar subtitle files next to
   a local media file by default (``vlcrc`` ships ``sub-autodetect-file=1``) and
   :meth:`SubtitleManager.auto_load_sidecars` also discovers and attaches them.  Measured
   on ``test720.mp4`` + ``test720.fa.srt`` + ``test720.en.srt``: libVLC reported tracks 1 & 2
   on its own, the manager then added tracks 3 & 4, and the subtitle menu offered four
   entries for two files.

2. **``add_slave(select=True)`` does not activate a track.**  It only marks the file as "the
   one to use when a track is *chosen*".  Measured: attaching a Persian sidecar with
   ``select=True`` left ``subtitle_track_id`` at ``-1``, so the file was attached but never
   rendered and loading a subtitle appeared to do nothing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from LiveStreamer.config.settings import ApplicationSettings
from LiveStreamer.player.state import PlaybackState, TrackInfo, TrackType
from LiveStreamer.subtitles.manager import SubtitleManager
from LiveStreamer.subtitles.renderer import SubtitleRenderer

_FA = (
    "1\n"
    "00:00:01,000 --> 00:00:03,000\n"
    "\u0633\u0644\u0627\u0645 \u062f\u0648\u0633\u062a\u0645\n"
)
_EN = (
    "1\n"
    "00:00:01,000 --> 00:00:03,000\n"
    "Hello there\n"
)


# --------------------------------------------------------------------------------------
# Doubles
# --------------------------------------------------------------------------------------
class _StubEngine:
    """Models libVLC's *asynchronous* track reporting, plus the ``add_slave`` semantics.

    ``add_slave(select=True)`` does **not** move the active track onto the new file, so the
    stub deliberately leaves ``track_id`` untouched when a file is attached.  A test that
    passes therefore proves the manager selects the track itself rather than relying on the
    engine's ``select`` flag.
    """

    def __init__(self) -> None:
        self.attached: list[tuple[str, bool]] = []
        self.tracks: list[TrackInfo] = []
        self.track_id = -1
        self.width = 1280
        self.height = 720
        self._next_id = 1

    @property
    def media_info(self):
        from LiveStreamer.player.state import MediaInfo

        return MediaInfo(width=self.width, height=self.height)

    # -- MediaEngine surface used by SubtitleManager -----------------------------------
    def subtitle_tracks(self) -> list[TrackInfo]:
        return list(self.tracks)

    def audio_tracks(self) -> list[TrackInfo]:
        return []

    def video_tracks(self) -> list[TrackInfo]:
        return []

    def add_subtitle_file(self, path, *, select: bool = True) -> int:
        """Attach a file and report its track, mirroring real libVLC.

        The track id is returned, but — as with the real ``add_slave`` — the *active* track
        is not changed by the ``select`` flag.
        """
        self.attached.append((str(path), select))
        new_id = self._next_id
        self._next_id += 1
        self.tracks.append(
            TrackInfo(new_id, TrackType.SUBTITLE, f"Track {new_id} - [external]")
        )
        return new_id

    def set_subtitle_track(self, track_id: int) -> None:
        self.track_id = int(track_id)

    def set_subtitle_delay(self, delay_ms: int) -> None:
        pass

    @property
    def subtitle_track_id(self) -> int:
        return self.track_id

    @property
    def subtitle_delay_ms(self) -> int:
        return 0


@pytest.fixture()
def renderer(tmp_path: Path) -> SubtitleRenderer:
    return SubtitleRenderer(cache_dir=tmp_path / "cache")


@pytest.fixture()
def manager(renderer: SubtitleRenderer, tmp_path: Path):
    container = ApplicationSettings()
    engine = _StubEngine()
    mgr = SubtitleManager(engine, renderer, settings_provider=lambda: container)
    return mgr, engine, container


@pytest.fixture()
def persian_file(tmp_path: Path) -> Path:
    path = tmp_path / "movie.fa.srt"
    path.write_text(_FA, encoding="utf-8")
    return path


# --------------------------------------------------------------------------------------
# Defect 1 — libVLC must not autodetect sidecars behind the manager's back
# --------------------------------------------------------------------------------------
class TestLibVLCDoesNotAutodetectSidecars:
    """The manager is the single owner of sidecar discovery.

    libVLC's own autodetection is not merely redundant: it cannot honour the
    ``auto_load_external`` / ``directory_scan_depth`` / ``preferred_languages`` settings,
    cannot repair a legacy encoding, and cannot apply styling.  Leaving it on produced a
    duplicate menu entry and a second, differently-styled copy of every sidecar.
    """

    def _options(self) -> list[str]:
        from LiveStreamer.player.vlc_backend import VLCBackend

        backend = VLCBackend.__new__(VLCBackend)
        backend._settings = ApplicationSettings()
        return backend._build_instance_options()

    def test_autodetection_is_explicitly_disabled(self) -> None:
        options = self._options()
        assert "--no-sub-autodetect-file" in options, options

    def test_the_enabling_form_is_absent(self) -> None:
        """``--sub-autodetect-file`` would re-enable it and reintroduce the duplicates."""
        options = self._options()
        assert "--sub-autodetect-file" not in options, options
        assert not any(o.startswith("--sub-autodetect-fuzzy") for o in options), options

    def test_utf8_is_still_forced(self) -> None:
        """The manager transcodes to UTF-8; libVLC must be told that is what it will read."""
        assert "--subsdec-encoding=UTF-8" in self._options()


# --------------------------------------------------------------------------------------
# Defect 2 — loading a file must actually activate its track
# --------------------------------------------------------------------------------------
class TestLoadingAnExternalFileSelectsIt:
    def test_select_true_activates_the_new_track(self, manager, persian_file: Path) -> None:
        """Reported symptom: "loading a subtitle file does nothing".

        The file was attached, but ``add_slave(select=True)`` does not move the active
        track, so nothing was rendered.  The manager must switch to the new track itself.
        """
        mgr, engine, _container = manager
        plan = mgr.load_external(persian_file, select=True)

        assert plan is not None
        assert engine.attached, "the file was never attached"
        assert engine.subtitle_track_id >= 0, "the new track was not activated"
        assert mgr.current_track_id >= 0
        assert mgr.current_track_id == engine.subtitle_track_id

    def test_select_false_leaves_the_active_track_alone(self, manager, persian_file: Path) -> None:
        """Loading a second file for the menu must not hijack playback."""
        mgr, engine, _container = manager
        mgr.load_external(persian_file, select=True)
        active = engine.subtitle_track_id

        second = persian_file.parent / "movie.en.srt"
        second.write_text(_EN, encoding="utf-8")
        mgr.load_external(second, select=False)

        assert engine.subtitle_track_id == active, "a non-selecting load changed the track"

    def test_the_active_track_is_the_file_that_was_loaded(
        self, manager, persian_file: Path
    ) -> None:
        """The selected track must be the external one, and the catalog must agree."""
        mgr, engine, _container = manager
        mgr.load_external(persian_file, select=True)

        track_id = mgr.current_track_id
        assert track_id in mgr.catalog.external_subtitle_ids
        assert persian_file.name in mgr.active_label()


# --------------------------------------------------------------------------------------
# Sidecar discovery must not double-attach
# --------------------------------------------------------------------------------------
class TestSidecarDiscoveryIsSingleSourced:
    def test_each_candidate_is_attached_exactly_once(self, manager, tmp_path: Path) -> None:
        mgr, engine, _container = manager
        media = tmp_path / "movie.mkv"
        media.write_bytes(b"not really a video")
        (tmp_path / "movie.fa.srt").write_text(_FA, encoding="utf-8")
        (tmp_path / "movie.en.srt").write_text(_EN, encoding="utf-8")

        loaded = mgr.auto_load_sidecars(media)

        assert loaded == 2
        assert len(engine.attached) == 2, engine.attached
        # One menu entry per file — no duplicates.  (A real libVLC also reports its own
        # "Disable" pseudo-track; the stub does not, so the count here is exactly the files.)
        menu = mgr.menu_entries()
        assert len(menu) == 2, menu
        labels = [label for _tid, label in menu]
        assert sum("fa.srt" in label for label in labels) == 1, labels
        assert sum("en.srt" in label for label in labels) == 1, labels

    def test_only_the_best_ranked_candidate_is_selected(self, manager, tmp_path: Path) -> None:
        """Persian is preferred, so the Persian sidecar becomes the active track."""
        mgr, engine, _container = manager
        media = tmp_path / "movie.mkv"
        media.write_bytes(b"not really a video")
        (tmp_path / "movie.en.srt").write_text(_EN, encoding="utf-8")
        (tmp_path / "movie.fa.srt").write_text(_FA, encoding="utf-8")

        mgr.auto_load_sidecars(media)

        assert mgr.current_track_id >= 0
        assert "fa.srt" in mgr.active_label(), mgr.active_label()


# --------------------------------------------------------------------------------------
# Defect 3 — the engine never published ``MediaOpened``, so the UI's open handler never ran
# --------------------------------------------------------------------------------------
class _StubPlayer:
    """The slice of the libVLC player API the ``Playing`` handler touches."""

    def __init__(self) -> None:
        self.volume = 0
        self.muted = False

    def is_playing(self) -> bool:
        return True

    def audio_set_volume(self, value: int) -> int:
        self.volume = value
        return 0

    def audio_set_mute(self, value: bool) -> None:
        self.muted = bool(value)

    def video_set_spu_delay(self, _microseconds: int) -> int:
        return 0


def _stub_backend(player):
    """A ``VLCBackend`` with libVLC replaced by *player*.

    Only the attributes the ``Playing`` path reads are set, each explicitly, so an added
    dependency fails loudly here rather than silently skipping.
    """
    import logging
    import threading

    from LiveStreamer.player.events import EventBus
    from LiveStreamer.player.vlc_backend import VLCBackend

    backend = VLCBackend.__new__(VLCBackend)
    backend._player = player
    backend._media = None
    backend._media_info = None
    backend._volume = 80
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
    # Seek confirmation/retry bookkeeping read by ``_handle_pending_seek``.
    backend._pending_seek_issued_at = 0.0
    backend._pending_seek_deadline = 0.0
    backend._seek_generation = 0
    backend._seek_target_ms = None
    backend._seek_served_generation = 0
    backend._seek_issued_at = 0.0
    backend._seek_deadline = 0.0
    backend._last_valid_position_ms = 0
    backend._last_clock_advance_at = 0.0
    backend._transient_errors = 0
    backend._observed_duration_ms = 0
    # An in-place re-fetch of a failed input; 0.0 means none outstanding.
    backend._error_nudge_at = 0.0
    backend._error_nudge_deadline = 0.0
    backend._media_opened_published = False
    backend._state = PlaybackState.IDLE
    backend._lock = threading.RLock()
    backend.events = EventBus(name="stub")
    backend._log = logging.getLogger("LiveStreamer.player.vlc_backend.stub")
    backend.refresh_tracks = lambda: None  # type: ignore[method-assign]
    backend._reapply_subtitle_delay = lambda: None  # type: ignore[method-assign]
    return backend


class TestMediaOpenedIsPublished:
    """``MediaOpened`` was imported but never published, so the window's handler was dead
    code: the URL bar kept its placeholder, the title never showed the media name, the
    watchdog never armed, and — because ``begin_session`` never ran — ``_current_media_path``
    stayed ``None`` so **sidecar subtitles were never auto-loaded**.
    """

    def _collect(self, backend) -> list:
        from LiveStreamer.player.events import MediaOpened

        seen: list = []
        backend.events.subscribe(MediaOpened, seen.append)
        return seen

    def test_playing_publishes_media_opened(self) -> None:
        backend = _stub_backend(_StubPlayer())
        seen = self._collect(backend)
        backend._on_playing(None)
        assert len(seen) == 1, seen
        assert seen[0].uri == backend._last_uri

    def test_it_is_published_once_per_open(self) -> None:
        """``Playing`` also fires when resuming from pause; the handler resets per-session
        state and re-attaches sidecars, so re-running it would duplicate subtitle tracks."""
        backend = _stub_backend(_StubPlayer())
        seen = self._collect(backend)
        backend._on_playing(None)
        backend._on_playing(None)
        backend._on_playing(None)
        assert len(seen) == 1, seen

    def test_a_new_open_re_arms_it(self) -> None:
        """Opening another media must report it, or the second file's sidecars never load."""
        from LiveStreamer.player.events import MediaOpened

        backend = _stub_backend(_StubPlayer())
        seen = self._collect(backend)
        backend._on_playing(None)
        assert len(seen) == 1

        # What ``_open_now`` does for a new media.
        backend._last_uri = "C:/Media/other.mkv"
        backend._media_opened_published = False

        backend._on_playing(None)
        assert len(seen) == 2, seen
        assert seen[1].uri == "C:/Media/other.mkv"


# --------------------------------------------------------------------------------------
# Defect 4 — "Disable subtitles" reported a failure when there was nothing to disable
# --------------------------------------------------------------------------------------
class _SpuPlayer:
    """A player whose ``video_set_spu`` mirrors real libVLC's return values.

    Measured on libVLC 3.0.23: ``video_set_spu(-1)`` returns ``-1`` when the media carries
    no subtitle track at all, and ``0`` when one is present.  Selecting a valid id returns
    ``0``; selecting a bogus positive id returns ``-1``.
    """

    def __init__(self, *, has_subtitles: bool, valid_ids: tuple[int, ...] = (1, 2)) -> None:
        self.has_subtitles = has_subtitles
        self.valid_ids = valid_ids
        self.calls: list[int] = []

    # -- track enumeration, so ``_find_track`` can build a TrackInfo -------------------
    def video_get_spu_description(self):
        if not self.has_subtitles:
            return []
        return [(-1, "Disable")] + [(tid, f"Track {tid}") for tid in self.valid_ids]

    def video_get_track_description(self):
        return []

    def audio_get_track_description(self):
        return []

    def video_set_spu(self, track_id: int) -> int:
        self.calls.append(track_id)
        if track_id < 0:
            # Nothing to turn off -> libVLC reports -1 even though the state is "off".
            return 0 if self.has_subtitles else -1
        return 0 if track_id in self.valid_ids else -1


class TestDisablingSubtitlesIsAlwaysValid:
    """Reported symptom (from the log audit): every "Disable" on media without subtitles
    logged a full traceback and raised the "could not select subtitle track" toast.
    """

    def _backend(self, player):
        backend = _stub_backend(player)
        backend._media_info = None
        return backend

    def test_disable_succeeds_when_there_are_no_subtitle_tracks(self) -> None:
        from LiveStreamer.player.vlc_backend import VLCBackend

        player = _SpuPlayer(has_subtitles=False)
        backend = self._backend(player)
        # No exception: the requested end state ("off") is already true.
        backend.set_subtitle_track(-1)
        assert backend._subtitle_track_id == -1
        assert player.calls == [-1]

    def test_disable_succeeds_when_a_track_is_present(self) -> None:
        player = _SpuPlayer(has_subtitles=True)
        backend = self._backend(player)
        backend.set_subtitle_track(-1)
        assert backend._subtitle_track_id == -1

    def test_selecting_a_valid_track_still_works(self) -> None:
        player = _SpuPlayer(has_subtitles=True)
        backend = self._backend(player)
        backend.set_subtitle_track(2)
        assert backend._subtitle_track_id == 2

    def test_selecting_an_invalid_track_still_raises(self) -> None:
        """Only *disable* is forgiving; a rejected positive id is a genuine failure."""
        from LiveStreamer.player.engine import TrackOperationError

        player = _SpuPlayer(has_subtitles=True, valid_ids=(1,))
        backend = self._backend(player)
        with pytest.raises(TrackOperationError):
            backend.set_subtitle_track(99)

    def test_disable_publishes_the_change(self) -> None:
        """The UI learns subtitles are off from the event, so it must still be published."""
        from LiveStreamer.player.events import SubtitleTrackChanged

        player = _SpuPlayer(has_subtitles=False)
        backend = self._backend(player)
        seen: list = []
        backend.events.subscribe(SubtitleTrackChanged, seen.append)
        backend.set_subtitle_track(-1)
        assert len(seen) == 1, seen
        assert seen[0].track_id == -1

    def test_assert_the_engine_class_is_the_real_one(self) -> None:
        """Guard: the stub must exercise ``VLCBackend.set_subtitle_track`` itself."""
        from LiveStreamer.player.vlc_backend import VLCBackend

        assert isinstance(self._backend(_SpuPlayer(has_subtitles=False)), VLCBackend)
