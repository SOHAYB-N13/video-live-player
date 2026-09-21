"""High-level playback command layer.

:class:`PlaybackController` is the seam between "what the user asked for" and "what the
engine does".  The UI never calls :class:`~LiveStreamer.player.engine.MediaEngine`
directly for anything that involves a decision: cycling playback speed, generating a
screenshot filename or restoring a subtitle offset.  All of that lives here.

Two properties make this layer worth its own module:

* **It is Qt-free.**  Every command is testable against a stub engine with no display.
* **It holds no playback state of its own.**  Position, duration and state always come from
  the engine; the controller only decides *what to ask of it*.  The one thing it does carry
  across a stream boundary is the current media's identity, which it hands to the optional
  resume tracker so a saved position can never be filed against the wrong media.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from LiveStreamer.i18n import t
from LiveStreamer.player.engine import MediaEngine, PlayerError
from LiveStreamer.player.state import (
    PlaybackState,
    StreamKind,
    TrackInfo,
    classify_stream,
)

__all__ = [
    "PlaybackController",
    "RATE_PRESETS",
    "SUBTITLE_DELAY_STEP_MS",
    "ResumeTracker",
]


@runtime_checkable
class ResumeTracker(Protocol):
    """The resume-history port the controller talks to.

    Declared here, on the consumer side, so the player layer keeps its single direction of
    dependency (services depend on the player, never the other way round).  The concrete
    implementation is
    :class:`~LiveStreamer.services.resume_service.ResumeService`; passing ``None`` means
    the feature is off, which is what happens when the database is unavailable.
    """

    def begin_session(self, uri: str, *, start_position_ms: int = 0) -> None:
        """Attach tracking to *uri*, flushing whatever media came before it."""

    def flush(self, reason: str = "") -> None:
        """Persist the current position now, if it is worth persisting."""


logger = logging.getLogger(__name__)

#: Playback speeds offered by the speed menu and by the cycle command.
RATE_PRESETS: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0)

#: Subtitle synchronisation step, matching the "+0.5 s / -0.5 s" buttons and the G/H keys.
SUBTITLE_DELAY_STEP_MS = 500

#: Bounds for the subtitle delay, so a stuck key cannot push it to absurdity.
_MAX_SUBTITLE_DELAY_MS = 60_000


# --------------------------------------------------------------------------------------
# Controller
# --------------------------------------------------------------------------------------
class PlaybackController:
    """Executes playback commands against a :class:`MediaEngine`.

    Parameters
    ----------
    engine:
        The playback backend.
    settings_provider:
        Zero-argument callable returning the live :class:`ApplicationSettings` tree.  A
        provider is used rather than a snapshot so that settings changed in the Settings
        dialog are picked up without restarting the application.
    screenshots_dir:
        Destination for :meth:`screenshot`.
    on_playlist_change:
        Invoked whenever the in-session playlist changes, so the UI can refresh.
    resume_tracker:
        Optional resume-history port (see :class:`ResumeTracker`).  ``None`` disables
        resume tracking; the controller then behaves exactly as it did before the feature
        existed.
    """

    def __init__(
        self,
        engine: MediaEngine,
        *,
        settings_provider: Callable[[], Any] | None = None,
        screenshots_dir: str | Path | None = None,
        on_playlist_change: Callable[[], None] | None = None,
        resume_tracker: ResumeTracker | None = None,
    ) -> None:
        self._engine = engine
        self._settings_provider = settings_provider
        self._screenshots_dir = Path(screenshots_dir) if screenshots_dir else Path.cwd()
        self._on_playlist_change = on_playlist_change
        self._resume = resume_tracker

        self._current_uri = ""
        self._current_name = ""
        self._playlist: list[tuple[str, str]] = []
        self._playlist_index = -1
        self._rate = 1.0
        self._volume = self._settings.playback.volume

    # ==================================================================================
    # Settings access
    # ==================================================================================
    @property
    def _settings(self) -> Any:
        """Live settings tree, or ``None`` when no provider was supplied."""
        return self._settings_provider() if self._settings_provider else None

    @property
    def engine(self) -> MediaEngine:
        """The underlying engine, exposed for read-only queries and diagnostics."""
        return self._engine

    # ==================================================================================
    # Current media
    # ==================================================================================
    @property
    def current_uri(self) -> str:
        return self._current_uri

    @property
    def current_name(self) -> str:
        return self._current_name

    @property
    def state(self) -> PlaybackState:
        return self._engine.state

    @property
    def is_playing(self) -> bool:
        return self._engine.state is PlaybackState.PLAYING

    @property
    def is_paused(self) -> bool:
        return self._engine.state is PlaybackState.PAUSED

    @property
    def rate(self) -> float:
        return self._rate

    @property
    def playlist(self) -> Sequence[tuple[str, str]]:
        """The in-session playlist as ``(uri, display name)`` pairs."""
        return tuple(self._playlist)

    @property
    def playlist_index(self) -> int:
        return self._playlist_index

    # ==================================================================================
    # Opening media
    # ==================================================================================
    def open(
        self,
        uri: str,
        *,
        name: str = "",
        add_to_playlist: bool = True,
        start_position_ms: int = 0,
    ) -> None:
        """Open *uri* and start playback according to the settings.

        *start_position_ms* is the resume point.  It is handed straight to the engine,
        which knows when libVLC is actually able to honour it (see the backend's pending
        seek) — the controller never seeks behind the engine's back.
        """
        uri = (uri or "").strip()
        if not uri:
            raise PlayerError(t("error.no_url"))

        settings = self._settings
        playback = settings.playback if settings else None
        display_name = name or self._derive_name(uri)

        target_volume = self._volume
        resume_at = max(0, int(start_position_ms))

        # Identity travels with the open *request*, before the engine is touched, so an
        # open that is still loading can never be attributed to the media requested after
        # it.  This also flushes the outgoing media's position.
        if self._resume is not None:
            self._resume.begin_session(uri, start_position_ms=resume_at)

        self._engine.open(
            uri,
            autoplay=bool(playback.autoplay) if playback else True,
            start_position_ms=resume_at,
        )
        self._engine.set_volume(target_volume)
        self._volume = target_volume

        self._current_uri = uri
        self._current_name = display_name

        if add_to_playlist:
            self._push_playlist(uri, display_name)

        logger.info("opened %s (%s)", uri, classify_stream(uri).label)

    @staticmethod
    def _derive_name(uri: str) -> str:
        """Produce a readable label from a URL or path."""
        kind = classify_stream(uri)
        if kind is StreamKind.LOCAL_FILE:
            return Path(uri).name or uri
        try:
            from urllib.parse import urlparse

            parsed = urlparse(uri)
            if parsed.hostname:
                path = parsed.path.rstrip("/")
                tail = Path(path).name if path else ""
                return f"{parsed.hostname}/{tail}" if tail else parsed.hostname
        except Exception:  # noqa: BLE001 - fall through to the raw URI
            pass
        return uri

    def reload(self) -> None:
        """Re-open the current stream from the beginning.

        This is the "Reload" button: for a live stream it re-establishes the connection,
        which is the standard way to recover from a stuck feed.  The outgoing position is
        flushed rather than discarded — reloading a stream is not a statement that the
        viewer wants to forget where they were.
        """
        if not self._current_uri:
            return
        logger.info("reloading %s", self._current_uri)
        self._engine.stop()
        if self._resume is not None:
            self._resume.begin_session(self._current_uri, start_position_ms=0)
        self._engine.open(self._current_uri, autoplay=True, start_position_ms=0)
        self._engine.set_volume(self._volume)
        if self._rate != 1.0:
            self.set_rate(self._rate)

    def recover(self) -> None:
        """Re-establish the current stream **at the position the viewer was watching**.

        This is the reconnect subsystem's recovery path, and it is deliberately not
        :meth:`reload`.  ``reload()`` is the user's Reload button: it means "start this stream
        over", which for a live feed is the only sensible reading.  A recovery triggered by a
        network fault means something quite different — the viewer was deep into a film and
        wants to still be there.  Driving both from one method is what made a transient error
        restart the film from the beginning: measured on the supplied URL, playback at
        7577 ms plus one transport error resumed at 1779 ms.

        The position comes from :attr:`MediaEngine.recovery_position_ms`, which remembers the
        last position libVLC genuinely produced, rather than from the live clock — which
        reports 0 once the input has failed.
        """
        if not self._current_uri:
            return
        position = int(self._engine.recovery_position_ms)
        logger.info("recovering %s at %d ms", self._current_uri, position)
        if self._resume is not None:
            # Keep the history row pinned to the position being restored, so the prompt after
            # a crash offers the place the viewer was actually watching.
            self._resume.begin_session(self._current_uri, start_position_ms=position)
        # ``reopen`` keeps the whole sequence on the backend's command thread, so a recovery
        # can never interleave with a seek the viewer issues while it is in flight.
        self._engine.reopen(start_position_ms=position)
        self._engine.set_volume(self._volume)
        if self._rate != 1.0:
            self.set_rate(self._rate)

    def open_external(self, uri: str) -> None:
        """Open a URL that should not become part of the playlist (e.g. drag-and-drop preview)."""
        self.open(uri, add_to_playlist=False)

    # ==================================================================================
    # Transport
    # ==================================================================================
    def play(self) -> None:
        self._engine.play()

    def pause(self) -> None:
        # Persist before pausing: once the transport stops, the poller stops publishing and
        # the position would only survive if it happened to be written by the throttle.
        if self._resume is not None:
            self._resume.flush("pause")
        self._engine.pause()

    def toggle_pause(self) -> None:
        self._engine.toggle_pause()

    def stop(self) -> None:
        # Same reasoning as pause(): stop() discards the session, so the position has to be
        # captured while the engine still knows it.
        if self._resume is not None:
            self._resume.flush("stop")
        self._engine.stop()

    def seek_to(self, position_ms: int) -> None:
        self._engine.seek(position_ms)

    def seek_relative(self, delta_ms: int) -> None:
        self._engine.seek_relative(delta_ms)

    def seek_to_percent(self, fraction: float) -> None:
        """Seek to a fraction (0.0-1.0) of the media duration."""
        duration = self._engine.duration_ms
        if duration <= 0:
            return
        self._engine.seek(int(max(0.0, min(1.0, fraction)) * duration))

    def skip_forward(self) -> None:
        """Seek forward by the configured short step."""
        settings = self._settings
        step = settings.playback.seek_step_seconds if settings else 10
        self.seek_relative(step * 1000)

    def skip_backward(self) -> None:
        """Seek backward by the configured short step."""
        settings = self._settings
        step = settings.playback.seek_step_seconds if settings else 10
        self.seek_relative(-step * 1000)

    def jump_forward(self) -> None:
        """Seek forward by the configured long step (usually 60 s)."""
        settings = self._settings
        step = settings.playback.seek_step_long_seconds if settings else 60
        self.seek_relative(step * 1000)

    def jump_backward(self) -> None:
        """Seek backward by the configured long step."""
        settings = self._settings
        step = settings.playback.seek_step_long_seconds if settings else 60
        self.seek_relative(-step * 1000)

    # ==================================================================================
    # Playlist navigation
    # ==================================================================================
    def _push_playlist(self, uri: str, name: str) -> None:
        """Add *uri* to the in-session playlist, moving to it when it already exists."""
        for index, (existing_uri, _) in enumerate(self._playlist):
            if existing_uri == uri:
                self._playlist_index = index
                self._notify_playlist()
                return
        self._playlist.append((uri, name))
        self._playlist_index = len(self._playlist) - 1
        self._notify_playlist()

    def _notify_playlist(self) -> None:
        if self._on_playlist_change is not None:
            try:
                self._on_playlist_change()
            except Exception:  # noqa: BLE001
                logger.exception("playlist change callback failed")

    def set_playlist(self, entries: Sequence[tuple[str, str]], index: int = -1) -> None:
        """Replace the in-session playlist (used when the library panel changes)."""
        self._playlist = list(entries)
        self._playlist_index = index if 0 <= index < len(self._playlist) else -1
        self._notify_playlist()

    def next_item(self) -> bool:
        """Play the next playlist entry.  Returns ``False`` when already at the end."""
        if not self._playlist:
            return False
        index = self._playlist_index + 1
        if index >= len(self._playlist):
            return False
        uri, name = self._playlist[index]
        self._playlist_index = index
        self.open(uri, name=name, add_to_playlist=False)
        return True

    def previous_item(self) -> bool:
        """Play the previous playlist entry.  Returns ``False`` when already at the start."""
        if not self._playlist:
            return False
        index = self._playlist_index - 1
        if index < 0:
            return False
        uri, name = self._playlist[index]
        self._playlist_index = index
        self.open(uri, name=name, add_to_playlist=False)
        return True

    # ==================================================================================
    # Audio
    # ==================================================================================
    @property
    def volume(self) -> int:
        return self._volume

    def set_volume(self, volume: int) -> None:
        value = max(0, min(100, int(volume)))
        self._volume = value
        self._engine.set_volume(value)
        # Raising the volume is an implicit unmute: leaving the user staring at a muted
        # player while the slider moves is a classic annoyance.
        if value > 0 and self._engine.muted:
            self._engine.set_muted(False)

    def volume_up(self, step: int = 5) -> None:
        self.set_volume(self._volume + step)

    def volume_down(self, step: int = 5) -> None:
        self.set_volume(self._volume - step)

    def toggle_mute(self) -> None:
        self._engine.set_muted(not self._engine.muted)

    @property
    def muted(self) -> bool:
        return self._engine.muted

    def audio_tracks(self) -> list[TrackInfo]:
        return self._engine.audio_tracks()

    def select_audio_track(self, track_id: int) -> None:
        try:
            self._engine.set_audio_track(track_id)
        except PlayerError:
            logger.exception("could not select audio track %s", track_id)

    # ==================================================================================
    # Subtitles
    # ==================================================================================
    def subtitle_tracks(self) -> list[TrackInfo]:
        return self._engine.subtitle_tracks()

    def select_subtitle_track(self, track_id: int) -> None:
        """Switch subtitle track without interrupting playback.

        The requirement that track switching must not require a restart is satisfied
        natively: libVLC swaps the SPU stream in place.
        """
        try:
            self._engine.set_subtitle_track(track_id)
        except PlayerError:
            logger.exception("could not select subtitle track %s", track_id)

    def disable_subtitles(self) -> None:
        self.select_subtitle_track(-1)

    def load_subtitle_file(self, path: str | Path) -> bool:
        """Attach an external subtitle file to the running session."""
        try:
            self._engine.add_subtitle_file(path, select=True)
            return True
        except PlayerError:
            logger.exception("could not load subtitle file %s", path)
            return False

    @property
    def subtitle_delay_ms(self) -> int:
        return self._engine.subtitle_delay_ms

    def set_subtitle_delay(self, delay_ms: int) -> None:
        clamped = max(-_MAX_SUBTITLE_DELAY_MS, min(_MAX_SUBTITLE_DELAY_MS, int(delay_ms)))
        self._engine.set_subtitle_delay(clamped)

    def adjust_subtitle_delay(self, delta_ms: int = SUBTITLE_DELAY_STEP_MS) -> None:
        """Nudge the subtitle offset — the ``+0.5 s`` / ``-0.5 s`` buttons and G/H keys."""
        self.set_subtitle_delay(self._engine.subtitle_delay_ms + delta_ms)

    def reset_subtitle_delay(self) -> None:
        self.set_subtitle_delay(0)

    # ==================================================================================
    # Speed
    # ==================================================================================
    def set_rate(self, rate: float) -> None:
        clamped = max(0.25, min(4.0, float(rate)))
        self._rate = clamped
        self._engine.set_rate(clamped)

    def reset_rate(self) -> None:
        self.set_rate(1.0)

    def step_rate(self, direction: int = 1) -> None:
        """Move to the next/previous preset speed."""
        presets = list(RATE_PRESETS)
        current = min(range(len(presets)), key=lambda i: abs(presets[i] - self._rate))
        index = max(0, min(len(presets) - 1, current + direction))
        self.set_rate(presets[index])

    # ==================================================================================
    # Screenshot
    # ==================================================================================
    def screenshot(self, destination: str | Path | None = None) -> Path | None:
        """Capture the current frame, returning the file that was written."""
        if destination is None:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            stem = _safe_filename(self._current_name) or "stream"
            destination = self._screenshots_dir / f"{stem}-{stamp}.png"
        path = Path(destination)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.exception("could not create screenshot directory %s", path.parent)
        if self._engine.take_snapshot(path):
            logger.info("screenshot written to %s", path)
            return path
        return None

    # ==================================================================================
    # Teardown
    # ==================================================================================
    def shutdown(self) -> None:
        """Release the engine, capturing the final position first."""
        if self._resume is not None:
            self._resume.flush("shutdown")
        self._engine.shutdown()


def _safe_filename(value: str) -> str:
    """Strip characters that are illegal in filenames on Windows."""
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid or ord(ch) < 32 else ch for ch in value)
    return cleaned.strip(" .")[:80]
