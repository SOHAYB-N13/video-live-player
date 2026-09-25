"""libVLC implementation of :class:`~LiveStreamer.player.engine.MediaEngine`.

This is the only module in the code base that imports :mod:`vlc`.  Everything libVLC
specific – instance options, event wiring, track enumeration, native subtitle control –
is contained here.

Three engineering problems dominate this file, and each is solved explicitly:

**1. Locating libVLC.**  ``python-vlc`` is only a ctypes binding; it needs the real
``libvlc.dll`` / ``libvlc.so``.  :func:`ensure_libvlc_available` probes every plausible
install location, registers the DLL search directory (required on Windows since Python
3.8 stopped honouring ``PATH`` for extension modules) and points ``VLC_PLUGIN_PATH`` at
the plugin tree.  Without this, a perfectly installed VLC still fails to load.

**2. Thread affinity.**  libVLC fires callbacks on its own threads.  Every callback in
this module does nothing but translate the native signal into an immutable event and
publish it on the :class:`~LiveStreamer.player.events.EventBus`.  No Qt object, no
widget and no lock held across a library call is ever touched from those threads.

**3. Keeping the UI smooth.**  A dedicated poller thread samples position, volume and
statistics at a fixed rate and publishes *only changed* values.  This decouples the
refresh rate of the seek bar from libVLC's own callback cadence and avoids flooding the
GUI thread with redundant work.
"""

from __future__ import annotations

import logging
import os
import platform
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Any

from LiveStreamer.app.paths import bundled_vlc_dir, is_frozen
from LiveStreamer.i18n import t
from LiveStreamer.player.engine import (
    EngineCapabilities,
    EngineUnavailableError,
    MediaEngine,
    MediaOpenError,
    TrackOperationError,
)
from LiveStreamer.player.events import (
    AudioTrackChanged,
    BufferingProgress,
    ConnectionStateChanged,
    ErrorSeverity,
    LengthChanged,
    MediaOpened,
    MuteChanged,
    PlaybackFinished,
    PlayerError,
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
from LiveStreamer.player.state import (
    MediaInfo,
    PlaybackState,
    StreamKind,
    TrackInfo,
    TrackType,
    classify_stream,
)

__all__ = ["VLCBackend", "ensure_libvlc_available", "libvlc_status"]

logger = logging.getLogger(__name__)

#: Candidate directories searched for a libVLC installation, most specific first.
_WINDOWS_VLC_DIRS = (
    r"C:\Program Files\VideoLAN\VLC",
    r"C:\Program Files (x86)\VideoLAN\VLC",
)

#: How often the poller thread samples transport state, in seconds.
_POLL_INTERVAL_S = 0.2

#: Rate limit for statistics collection (they are comparatively expensive).
_STATS_INTERVAL_S = 1.0

_LIB_NAMES = {
    "Windows": ("libvlc.dll",),
    "Darwin": ("libvlc.dylib",),
}.get(platform.system(), ("libvlc.so.5", "libvlc.so"))


# --------------------------------------------------------------------------------------
# libVLC discovery
# --------------------------------------------------------------------------------------
def _candidate_libvlc_dirs() -> list[Path]:
    """Return every directory that might contain a libVLC installation.

    Order matters, and the first entry that holds a ``libvlc.dll`` wins:

    1. an explicit ``LIVESTREAMER_VLC_DIR`` / ``PYTHON_VLC_LIB_PATH`` override;
    2. **the bundled distribution shipped inside the release build** — this is why an
       installed LiveStreamer neither needs nor uses a separately installed VLC.  The
       release ships the whole VLC runtime (``libvlc.dll``, ``libvlccore.dll`` and the
       complete ``plugins/`` tree) in a ``vlc/`` folder beside the executable, so the
       frozen build must prefer its own copy: falling through to a system installation
       would make the player depend on a third-party product that the installer never
       promised to provide, and would silently pick up whatever version happens to be
       there;
    3. an application-local ``vlc/`` in a source checkout;
    4. the standard per-platform VLC install locations (developer convenience only).
    """
    candidates: list[Path] = []

    # An explicit override always wins — that is the escape hatch for a developer pointing
    # the application at a different libVLC build.
    override = os.environ.get("LIVESTREAMER_VLC_DIR")
    if not override and not is_frozen():
        # ``PYTHON_VLC_LIB_PATH`` is how python-vlc itself is told where to look, and it is
        # honoured only in a source checkout.  In a frozen build the application sets this
        # variable *itself* (below, in ensure_libvlc_available) to point at its own bundled
        # copy, so treating a value that happens to be inherited from the user's environment
        # as an override would let a leftover developer setting silently redirect a released
        # build away from the libVLC it shipped with — and back onto a system VLC that the
        # installer never promised to provide.
        override = os.environ.get("PYTHON_VLC_LIB_PATH")
    if override:
        path = Path(override)
        candidates.append(path if path.is_dir() else path.parent)

    # The bundled distribution of a release build.  ``bundled_vlc_dir()`` resolves against
    # ``sys._MEIPASS`` when frozen and against the project directory otherwise, so this one
    # expression is correct in both environments (see LiveStreamer.app.paths).
    candidates.append(bundled_vlc_dir())

    # Bundled alongside the application in a source checkout.
    app_root = Path(__file__).resolve().parents[1]
    candidates.extend(
        [
            app_root / "vlc",
            app_root / "resources" / "vlc",
            app_root.parent / "vlc",
        ]
    )

    system = platform.system()
    if system == "Windows":
        candidates.extend(Path(p) for p in _WINDOWS_VLC_DIRS)
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            candidates.append(Path(local_appdata) / "Programs" / "VideoLAN" / "VLC")
        program_files = os.environ.get("ProgramFiles")
        if program_files:
            candidates.append(Path(program_files) / "VideoLAN" / "VLC")
    elif system == "Darwin":
        candidates.extend(
            [
                Path("/Applications/VLC.app/Contents/MacOS/lib"),
                Path("/Applications/VLC.app/Contents/MacOS"),
                Path("/opt/homebrew/lib"),
                Path("/usr/local/lib"),
            ]
        )
    else:
        candidates.extend(
            [
                Path("/usr/lib/x86_64-linux-gnu"),
                Path("/usr/lib64"),
                Path("/usr/lib"),
                Path("/usr/local/lib"),
                Path("/snap/vlc/current/usr/lib"),
            ]
        )

    seen: set[Path] = set()
    unique: list[Path] = []
    for candidate in candidates:
        resolved = candidate.expanduser()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(resolved)
    return unique


def _find_libvlc() -> Path | None:
    """Return the path of a loadable libVLC shared library, or ``None``."""
    for directory in _candidate_libvlc_dirs():
        if not directory.is_dir():
            continue
        for name in _LIB_NAMES:
            library = directory / name
            if library.is_file():
                return library
    return None


def libvlc_status() -> dict[str, Any]:
    """Diagnostic snapshot of libVLC availability, used by the About dialog and logs.

    ``plugin_count`` is reported because a libVLC that loads with an empty plugin tree is
    the failure mode that looks like success: the shared library resolves, the instance is
    created, and then nothing plays because no access, demux or decoder module exists.  A
    number here is the difference between "libVLC was found" and "libVLC can play media".
    """
    library = _find_libvlc()
    status: dict[str, Any] = {
        "found": library is not None,
        "library": str(library) if library else "",
        "python_vlc": _python_vlc_version(),
        "frozen": is_frozen(),
        "searched": [str(p) for p in _candidate_libvlc_dirs()],
    }
    if library is not None:
        plugins = library.parent / "plugins"
        status["plugins"] = str(plugins) if plugins.is_dir() else ""
        status["plugin_count"] = (
            sum(1 for p in plugins.rglob("*.dll")) if plugins.is_dir() else 0
        )
    return status


def _python_vlc_version() -> str:
    """Return the ``python-vlc`` binding version, or ``""`` when not installed."""
    try:
        import vlc  # noqa: PLC0415 - deliberate lazy import

        return getattr(vlc, "__version__", "") or "unknown"
    except Exception:  # noqa: BLE001 - any import failure means "not usable"
        return ""


def ensure_libvlc_available() -> Any:
    """Import :mod:`vlc`, making libVLC loadable first.

    Returns
    -------
    module
        The imported :mod:`vlc` module.

    Raises
    ------
    EngineUnavailableError
        When the binding is missing or the native library cannot be located.  The message
        is user-facing and explains exactly what to install.
    """
    library = _find_libvlc()
    if library is not None:
        directory = str(library.parent)
        # Windows: since Python 3.8 the DLL search path is no longer taken from PATH for
        # extension modules, so the directory must be registered explicitly.  This is what
        # lets ``libvlc.dll`` find ``libvlccore.dll`` and the plugin DLLs beside it.
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(directory)
            except OSError:  # pragma: no cover - already registered
                pass
        # Some libVLC builds resolve their plugins through the environment.
        if directory not in os.environ.get("PATH", ""):
            os.environ["PATH"] = directory + os.pathsep + os.environ.get("PATH", "")

        plugins = library.parent / "plugins"
        if plugins.is_dir():
            # **Assignment, not setdefault, in a frozen build.**  libvlccore discovers its
            # plugin tree relative to its own location, but ``VLC_PLUGIN_PATH`` takes
            # precedence — so an inherited value (a developer's VLC install, a CI image)
            # would point a released build at a plugin tree that does not exist on the
            # user's machine.  The symptom is not a load failure but silent degradation:
            # libVLC starts, the demuxers happen to resolve, and the subtitle renderer or
            # the HTTP access module is simply missing.  Overriding it unconditionally in a
            # frozen build is what guarantees the packaged plugins are the ones loaded.
            if is_frozen() or "VLC_PLUGIN_PATH" not in os.environ:
                os.environ["VLC_PLUGIN_PATH"] = str(plugins)

        # Same reasoning for the binding's own pointer to the shared library.
        if is_frozen() or "PYTHON_VLC_LIB_PATH" not in os.environ:
            os.environ["PYTHON_VLC_LIB_PATH"] = str(library)

        logger.info(
            "using libVLC at %s (plugins: %s, bundled: %s)",
            library,
            plugins if plugins.is_dir() else "not found",
            is_frozen(),
        )
    else:
        logger.warning(
            "no libVLC found; searched %s",
            ", ".join(str(p) for p in _candidate_libvlc_dirs()),
        )

    try:
        import vlc  # noqa: PLC0415 - deliberate lazy import
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise EngineUnavailableError(
            t("engine.unavailable.python_vlc"),
            detail=t("engine.unavailable.python_vlc_detail"),
        ) from exc

    if library is None:
        raise EngineUnavailableError(
            t("engine.unavailable.libvlc_missing"),
            detail=t(
                "engine.unavailable.libvlc_detail",
                paths=", ".join(str(p) for p in _candidate_libvlc_dirs()),
            ),
        )

    return vlc


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------
def _decode(value: Any) -> str:
    """Decode a libVLC string, which arrives as ``bytes`` or ``str`` depending on platform."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        for encoding in ("utf-8", "latin-1"):
            try:
                return value.decode(encoding).strip()
            except UnicodeDecodeError:
                continue
        return value.decode("utf-8", errors="replace").strip()
    return str(value).strip()


def _hex_to_rgb_int(value: str) -> int:
    """Convert ``"#RRGGBB"`` to the decimal integer libVLC's freetype module expects."""
    text = value.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    try:
        return int(text, 16)
    except ValueError:
        return 0


def _normalise_track_type(raw: Any) -> TrackType | None:
    """Map libVLC's track type indicator onto :class:`TrackType`.

    ``Media.get_tracks()`` has returned both strings and integers across python-vlc
    releases, so both are accepted.
    """
    if isinstance(raw, str):
        lowered = raw.lower()
        if lowered.startswith("vid"):
            return TrackType.VIDEO
        if lowered.startswith("aud"):
            return TrackType.AUDIO
        if lowered.startswith(("tex", "sub")):
            return TrackType.SUBTITLE
        return None
    # Integer form: libvlc_track_video = 0, audio = 1, text = 2.
    return {0: TrackType.VIDEO, 1: TrackType.AUDIO, 2: TrackType.SUBTITLE}.get(raw)


#: Transports for which ``start-time`` is safe.  **Local files and progressive HTTP.**
#:
#: ``start-time`` is read by libVLC's input thread in ``StartTitle`` and queued as an
#: ``INPUT_CONTROL_SET_TIME``, serviced once the demuxer is up (``DEMUX_SET_TIME``, falling
#: back to ``DEMUX_SET_POSITION``).  It is therefore the only resume mechanism with **no
#: window at 00:00**: the demuxer opens at the requested byte range instead of opening at the
#: start and being yanked forward afterwards.
#:
#: This was measured on the URL the user actually uses, four runs per variant:
#:
#: ==================  ============  ===================  ====================
#: variant             to playing    first clock reading  opened at target
#: ==================  ============  ===================  ====================
#: no ``start-time``   8.02-11.52 s  152-153 ms           n/a
#: ``start-time=300``  6.52-7.50 s   299 990-300 197 ms   **4/4**
#: ==================  ============  ===================  ====================
#:
#: No run entered ``Buffering`` at all, and the whole open is spent in ``Opening`` waiting
#: for the CDN's response headers — the same 6-11 s either way.  Opening *at* the target is
#: therefore both free and strictly better than opening at zero and seeking.
#:
#: **This contradicts an earlier note in this project**, which recorded ``start-time``
#: wedging a network open (input stuck in ``buffering`` at position 0 for 160 s).  That
#: measurement was of a different file on a different CDN and does not generalise to a
#: progressive HTTP resource.  Do not reinstate the blanket ban on the strength of it.
#:
#: What the note *does* correctly rule out is ``start-time`` for a manifest-based or live
#: transport: for HLS/DASH the option addresses a playlist rather than a byte range, and for
#: a live feed there is no position to restore.  :func:`_supports_start_time` encodes that.
_START_TIME_KINDS = frozenset({StreamKind.LOCAL_FILE, StreamKind.HTTP})


def _supports_start_time(kind: StreamKind, *, resource_is_finite: bool) -> bool:
    """Whether ``start-time`` is worth adding for *kind*.

    Kept as a named predicate rather than an inline ``in`` test so the measurements above
    have one home: this is the single place that decides where ``start-time`` may be used.

    *resource_is_finite* is the caller's evidence that the stream is a finite, seekable
    resource rather than a live feed — see :meth:`VLCBackend._resource_is_finite`.  It is
    required for HTTP and ignored for local files, whose length libVLC always knows.
    """
    if kind not in _START_TIME_KINDS:
        return False
    if kind is StreamKind.HTTP:
        return resource_is_finite
    return True


# --------------------------------------------------------------------------------------
# Seek confirmation
# --------------------------------------------------------------------------------------
#: A seek counts as served once the transport clock is within this distance of the
#: requested position.  Measured on the user's CDN: a seek that lands reads back within
#: ~20 ms of its target, so this only has to absorb the poller's own 200 ms tick plus the
#: media time that passes while the decision is made.
_SEEK_CONFIRM_TOLERANCE_MS = 2_000

#: How close to the end of the media a seek may be placed.  Asking for exactly ``duration``
#: makes libVLC report ``EndReached`` instead of a position — the UI correctly reads that as
#: "the film finished" — so a boundary seek could never be confirmed, was retried for its
#: whole budget, and then advanced the playlist, which reads as "the player restarted".
#: The margin leaves the last few hundred milliseconds of the media unreachable.
_SEEK_END_MARGIN_MS = 200

#: How often an unconfirmed seek is handed to libVLC again.
_SEEK_RETRY_INTERVAL_S = 1.0

#: How long an unconfirmed seek is retried before it is abandoned.  Bounded on purpose: a
#: transport that genuinely cannot seek must not be hammered, and a viewer who seeks on one
#: must not be left with a request that never resolves.
_SEEK_GIVE_UP_S = 15.0

#: How recently the transport clock must have moved for an input to count as alive.  Two
#: poller ticks, so one dropped tick cannot be mistaken for a dead stream.
_CLOCK_LIVENESS_WINDOW_S = 2.0

#: How long a libVLC transport error is given to clear after an in-place re-fetch before the
#: session is torn down.  The same order as the watchdog's own nudge grace, and for the same
#: reason: a fresh ``Range`` request either produces bytes within a few seconds or the
#: connection is genuinely gone.  It is deliberately far shorter than the watchdog's 12 s
#: stall threshold, because here we already *know* the input failed — we are only asking
#: whether a new connection to the same byte range is enough to fix it.
_ERROR_NUDGE_GRACE_S = 5.0


# --------------------------------------------------------------------------------------
# Backend
# --------------------------------------------------------------------------------------
class VLCBackend(MediaEngine):
    """Concrete :class:`MediaEngine` powered by libVLC.

    Parameters
    ----------
    settings:
        Optional :class:`~LiveStreamer.config.settings.ApplicationSettings`.  Playback,
        network and subtitle sections are translated into libVLC options.
    subtitle_options:
        Extra instance-level subtitle options (``--sub-margin=…``).  Supplied by the
        subtitle subsystem so that this module stays free of styling knowledge.
    extra_instance_options:
        Escape hatch for protocol tuning injected by the application container.
    """

    def __init__(
        self,
        settings: Any | None = None,
        *,
        subtitle_options: list[str] | None = None,
        extra_instance_options: list[str] | None = None,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._log = logger.getChild("vlc")

        self._vlc = ensure_libvlc_available()
        self._instance = self._create_instance(
            subtitle_options=subtitle_options or [],
            extra_instance_options=extra_instance_options or [],
        )
        self._player = self._instance.media_player_new()

        # --- Runtime state -----------------------------------------------------------
        self._state = PlaybackState.IDLE
        self._media: Any | None = None
        self._media_info = MediaInfo()
        self._volume = self._initial_volume()
        self._muted = bool(getattr(settings.playback, "muted", False)) if settings else False
        self._rate = 1.0
        self._subtitle_delay_ms = 0
        self._audio_track_id = -1
        self._subtitle_track_id = -1
        self._video_handle = 0
        self._embedded = False
        self._last_uri = ""
        self._last_start_position_ms = 0
        #: Resume position requested at open time, applied once the stream is live.
        self._pending_seek_ms = 0
        #: When the pending resume seek was first issued, and when it gives up.  Armed on
        #: the *first issue*, not on the open: waiting for the input to become live is
        #: unbounded by design (a slow CDN may take 10 s to produce its first frame).
        self._pending_seek_issued_at = 0.0
        self._pending_seek_deadline = 0.0
        #: How far the transport clock has advanced since a pending seek was registered.
        #: Used to defer a network resume seek until the demuxer is demonstrably decoding.
        self._pending_seek_reached = 0
        #: Monotonic time of the last tick at which the transport clock moved.  This is the
        #: only honest evidence that the input is alive, and it is what decides whether a
        #: libVLC error is transient or fatal — see :meth:`_input_is_still_producing`.
        self._last_clock_advance_at = 0.0
        #: How many ``MediaPlayerEncounteredError`` callbacks were classified as transient.
        #: Counted rather than published, so a flaky link does not spam the user with
        #: notifications for something that is not affecting playback.
        self._transient_errors = 0
        #: The newest *user* seek request, as ``(generation, target_ms)``.
        #:
        #: A user seek is deliberately kept in its own slot rather than reusing
        #: ``_pending_seek_ms``.  Both intents used to share that one field, which made the
        #: resume retry logic re-issue the viewer's last seek (see ``_apply_seek``).
        self._seek_generation = 0
        #: The newest viewer seek, or ``None`` when none is outstanding.  ``None`` and not
        #: ``0`` is the sentinel on purpose: seeking to the start of the media is a legitimate
        #: request (it is where a burst of Left Arrow presses ends up), and with ``0`` doubling
        #: as "nothing outstanding" such a burst could neither be accumulated nor applied —
        #: the request was silently dropped and playback simply continued.
        self._seek_target_ms: int | None = None
        #: When the outstanding user seek was last handed to libVLC, and when it gives up.
        #: An unconfirmed request is retried on this cadence and then abandoned, so a
        #: transport that cannot seek is not hammered and a request is never silently lost.
        self._seek_issued_at = 0.0
        self._seek_deadline = 0.0
        #: The transport position observed when the outstanding seek was last handed to
        #: libVLC, and a flag proving that a decision-and-issue is already running.
        #: Together they make "issue this seek" atomic and non-repeating: several threads
        #: (the command thread, the poller and libVLC's own event threads) all retry an
        #: outstanding request, and each one that reached ``set_time`` used to abort the
        #: byte-range fetch the previous one had just started.
        self._seek_issued_position = 0
        self._seek_issuing = False
        #: Whether libVLC has reported that it is filling its buffer.  A seek on a network
        #: stream *is* a re-buffer — the demuxer aborts the current HTTP request and issues a
        #: fresh ``Range`` — so while this is true the reposition is in progress and must not
        #: be interrupted by a retry.
        self._is_buffering = False
        #: The generation the command thread has already acted on, so a burst of presses
        #: cannot turn into a burst of competing network seeks.
        self._seek_served_generation = 0
        #: The last position libVLC reported while it was genuinely decoding.  This, and
        #: not a live ``get_time()`` call, is what a recovery restores: after an input
        #: error ``get_time()`` legitimately reads 0, and trusting it is what restarted
        #: films from the beginning.
        self._last_valid_position_ms = 0
        #: The last non-zero duration libVLC reported for :attr:`_last_uri`, **kept across a
        #: stop**.  A recovery stops the session *before* it rebuilds the media options, and
        #: ``stop()`` clears the player's own length — so ``duration_ms`` reads 0 at exactly
        #: the moment ``_build_media_options`` needs it.  This field is that evidence
        #: preserved, and it is what tells a finite HTTP resource (which may be opened with
        #: ``start-time``) from a live feed (which may not) — see
        #: :meth:`_resource_is_finite`.  Reset only when a *different* media is opened.
        self._observed_duration_ms = 0
        #: When a transport error was answered with an in-place re-fetch, and the point after
        #: which that attempt is judged to have failed.  Both 0.0 when none is outstanding.
        #: See :meth:`_on_encountered_error`.
        self._error_nudge_at = 0.0
        self._error_nudge_deadline = 0.0
        #: Consecutive failed in-place recovery attempts, used to bound the retries.
        self._recovery_attempts = 0
        #: Whether ``MediaOpened`` has been published for the current media.  One-shot per
        #: open — see :meth:`_on_playing`.
        self._media_opened_published = False
        self._lock = threading.RLock()

        # --- Command serialisation ---------------------------------------------------
        # Media-manipulating calls (open/stop/seek/reopen) can block inside libVLC on a
        # stalled network stream — libVLC joins the demuxer while it aborts.  Callers on
        # the GUI thread must therefore never run them inline: they are posted to this
        # single worker, which executes them strictly in order.  This also guarantees the
        # watchdog thread and the GUI thread can never interleave VLC calls.
        self._command_queue: queue.Queue[Any] = queue.Queue()
        self._command_thread = threading.Thread(
            target=self._command_loop, name="vlc-commands", daemon=True
        )
        self._command_thread.start()

        # --- Event plumbing ----------------------------------------------------------
        self._event_manager = self._player.event_manager()
        # libVLC keeps only a weak reference to the callbacks; holding them here prevents
        # the garbage collector from collecting them mid-playback.
        self._callback_refs: list[Any] = []
        self._attach_events()

        # --- Poller ------------------------------------------------------------------
        self._poller_stop = threading.Event()
        self._poller = threading.Thread(
            target=self._poll_loop, name="vlc-poller", daemon=True
        )
        self._poller.start()

        self._capabilities = self._detect_capabilities()
        self._log.info(
            "libVLC initialised: %s (hardware decoding: %s)",
            self._capabilities.describe(),
            self._capabilities.hardware_decoding_mode,
        )

    # ==================================================================================
    # Construction helpers
    # ==================================================================================
    def _initial_volume(self) -> int:
        if self._settings is not None:
            return int(getattr(self._settings.playback, "volume", 80))
        return 80

    def _create_instance(
        self, *, subtitle_options: list[str], extra_instance_options: list[str]
    ) -> Any:
        """Build the libVLC instance with the full option set."""
        options = self._build_instance_options()
        options.extend(subtitle_options)
        options.extend(extra_instance_options)
        # De-duplicate while preserving order: later duplicates would override the caller's
        # explicit choice, which is the opposite of what the caller intends.
        seen: set[str] = set()
        unique: list[str] = []
        for option in options:
            key = option.split("=", 1)[0]
            if key in seen:
                continue
            seen.add(key)
            unique.append(option)

        self._log.debug("libVLC instance options: %s", " ".join(unique))
        try:
            return self._vlc.Instance(unique)
        except Exception as exc:  # noqa: BLE001 - ctypes surfaces many error types
            raise EngineUnavailableError(
                t("engine.unavailable.init_failed"),
                detail=f"{exc}\n\nOptions: {' '.join(unique)}",
            ) from exc

    def _build_instance_options(self) -> list[str]:
        """Translate the configuration tree into libVLC instance options."""
        options: list[str] = [
            "--no-video-title-show",   # the UI draws its own, prettier, OSD
            "--no-snapshot-preview",   # keep the video surface clean after a screenshot
        ]

        logging_settings = getattr(self._settings, "logging", None)
        if logging_settings is not None and getattr(logging_settings, "capture_vlc_logs", False):
            options.append("--verbose=2")
        else:
            options.append("--quiet")

        if self._settings is None:
            return options

        playback = self._settings.playback
        network = self._settings.network

        # -- Hardware decoding ---------------------------------------------------------
        mode = str(getattr(playback.hardware_acceleration, "value", playback.hardware_acceleration))
        hw_value = {"disabled": "none"}.get(mode, mode)
        options.append(f"--avcodec-hw={hw_value}")

        # -- Caching -------------------------------------------------------------------
        # libVLC expresses every cache in milliseconds.  Live streams need a much larger
        # cache than local files to absorb jitter without stalling.
        options.append(f"--network-caching={playback.network_caching_ms}")
        options.append(f"--file-caching={playback.file_caching_ms}")
        options.append(f"--disc-caching={playback.file_caching_ms}")
        options.append(f"--live-caching={playback.network_caching_ms}")
        if playback.buffer_size_ms:
            options.append(f"--sout-mux-caching={playback.buffer_size_ms}")

        # -- Latency -------------------------------------------------------------------
        if playback.low_latency:
            # Zero jitter compensation and no clock drift correction is what turns a
            # 2-second HLS delay into a sub-second one.
            options.extend(["--clock-jitter=0", "--clock-synchro=0", "--no-audio-time-stretch"])

        options.append("--drop-late-frames" if playback.drop_late_frames else "--no-drop-late-frames")

        if playback.audio_output_gain != 1.0:
            options.append(f"--gain={playback.audio_output_gain:.2f}")

        # -- Protocol behaviour --------------------------------------------------------
        if str(getattr(playback.rtsp_transport, "value", "")) == "tcp":
            options.append("--rtsp-tcp")

        if network.user_agent:
            options.append(f"--http-user-agent={network.user_agent}")
        if network.http_referrer:
            options.append(f"--http-referrer={network.http_referrer}")
        if network.proxy_url:
            options.append(f"--http-proxy={network.proxy_url}")
        if not network.verify_ssl:
            options.append("--no-http-ssl-verify")

        # UTF-8 is the canonical encoding: external subtitle files are transcoded to UTF-8
        # by the subtitle subsystem before libVLC ever sees them, which is precisely what
        # makes Persian text render correctly instead of as mojibake.
        #
        # ``--no-sub-autodetect-file`` is **required**, not cosmetic.  libVLC autodetects
        # sidecar subtitle files next to a local media file *by default* (``vlcrc`` ships
        # ``sub-autodetect-file=1``), and :class:`SubtitleManager.auto_load_sidecars` also
        # discovers and attaches them.  Leaving both on means every sidecar is attached
        # twice — measured on ``test720.mp4`` with two sidecars: libVLC reported tracks
        # 1 & 2 by itself, the manager then added tracks 3 & 4, and the subtitle menu
        # listed four entries for two files.  The two paths also disagree: libVLC reads
        # the *original* file with instance options, while the manager attaches a
        # transcoded/styled copy from the cache.
        #
        # The manager is the single owner because it is the only path that can honour the
        # ``auto_load_external`` / ``directory_scan_depth`` / ``preferred_languages``
        # settings, repair a legacy encoding, and apply per-file styling.  Measured with
        # the option present: `['Disable', 'Track 1 - [Persian]', 'Track 2 - [English]',
        # 'test720.fa.srt · external', 'test720.en.srt · external']`; with it removed:
        # `['Disable', 'test720.fa.srt · external', 'test720.en.srt · external']`.
        options.extend(
            [
                "--subsdec-encoding=UTF-8",
                "--no-sub-autodetect-file",
            ]
        )
        return options

    def _detect_capabilities(self) -> EngineCapabilities:
        version = ""
        try:
            version = _decode(self._vlc.libvlc_get_version())
        except Exception:  # noqa: BLE001 - purely informational
            version = "unknown"

        mode = "auto"
        if self._settings is not None:
            raw = self._settings.playback.hardware_acceleration
            mode = str(getattr(raw, "value", raw))

        return EngineCapabilities(
            name="libVLC",
            version=version,
            can_seek=True,
            can_set_rate=True,
            can_snapshot=True,
            can_select_audio_track=True,
            can_select_subtitle_track=True,
            can_set_subtitle_delay=True,
            can_load_external_subtitles=True,
            supports_hardware_decoding=True,
            supports_fullscreen=True,
            supported_schemes=(
                "http", "https", "rtsp", "rtmp", "mms", "udp", "rtp", "file", "hls", "dash",
            ),
            hardware_decoding_mode=mode,
        )

    # ==================================================================================
    # Capabilities & state
    # ==================================================================================
    @property
    def capabilities(self) -> EngineCapabilities:
        return self._capabilities

    @property
    def state(self) -> PlaybackState:
        return self._state

    @property
    def position_ms(self) -> int:
        try:
            value = self._player.get_time()
        except Exception:  # noqa: BLE001 - player may already be released
            return 0
        return max(0, int(value)) if value is not None else 0

    @property
    def duration_ms(self) -> int:
        try:
            value = self._player.get_length()
        except Exception:  # noqa: BLE001
            return 0
        return max(0, int(value)) if value is not None else 0

    @property
    def volume(self) -> int:
        """The user's chosen volume, 0-100.

        Deliberately **not** read back from libVLC on every access: before an audio output
        exists libVLC reports its own default (100) rather than an error, which would
        silently discard the volume the user had just set.  ``self._volume`` is therefore
        the authoritative value, and genuine external changes (VLC's own media keys) are
        picked up through the ``MediaPlayerAudioVolume`` event.
        """
        return self._volume

    @property
    def muted(self) -> bool:
        """The user's chosen mute state.  See :attr:`volume` for the rationale."""
        return self._muted

    @property
    def rate(self) -> float:
        try:
            value = self._player.get_rate()
            if value:
                self._rate = float(value)
        except Exception:  # noqa: BLE001
            pass
        return self._rate

    @property
    def subtitle_delay_ms(self) -> int:
        return self._subtitle_delay_ms

    @property
    def media_info(self) -> MediaInfo:
        return self._media_info

    @property
    def audio_track_id(self) -> int:
        return self._audio_track_id

    @property
    def subtitle_track_id(self) -> int:
        return self._subtitle_track_id

    # ==================================================================================
    # State machine
    # ==================================================================================
    def _set_state(self, state: PlaybackState, reason: str = "") -> None:
        """Transition the state machine and publish the change."""
        with self._lock:
            previous = self._state
            if previous is state:
                return
            self._state = state
        self._log.debug("state %s -> %s (%s)", previous.value, state.value, reason or "-")
        self.events.publish(StateChanged(state=state, previous=previous, reason=reason))

    # ==================================================================================
    # Transport
    # ==================================================================================
    # ==================================================================================
    # Command serialisation
    # ==================================================================================
    def _command_loop(self) -> None:
        """Execute posted media commands strictly in order on a dedicated thread.

        One command at a time, in submission order — never concurrently with another
        command and never on the GUI thread.  A command that blocks inside libVLC (e.g.
        stopping a stalled network stream) delays the queue but cannot freeze the GUI.
        """
        while True:
            item = self._command_queue.get()
            if item is None:  # shutdown sentinel
                break
            func, args, kwargs, on_error = item
            try:
                func(*args, **kwargs)
            except Exception:
                logger.exception("player command %s failed", getattr(func, "__name__", func))
                if on_error is not None:
                    try:
                        on_error()
                    except Exception:  # noqa: BLE001
                        pass

    def _post_command(
        self,
        func: Any,
        *args: Any,
        on_error: Any = None,
        **kwargs: Any,
    ) -> None:
        """Queue *func* for execution on the command thread."""
        self._command_queue.put((func, args, kwargs, on_error))

    def open(
        self,
        uri: str,
        *,
        autoplay: bool = True,
        start_position_ms: int = 0,
        extra_options: list[str] | None = None,
    ) -> None:
        if not uri:
            raise MediaOpenError(t("error.no_url"))
        # Never run inline: media creation and playback start can block inside libVLC on
        # a slow or stalled source.  The GUI thread only pays the cost of a queue put.
        self._post_command(
            self._open_now,
            uri,
            autoplay=autoplay,
            start_position_ms=start_position_ms,
            extra_options=extra_options,
        )

    def _open_now(
        self,
        uri: str,
        *,
        autoplay: bool = True,
        start_position_ms: int = 0,
        extra_options: list[str] | None = None,
        subtitle_delay_ms: int | None = None,
    ) -> None:
        """Perform the actual open.  Runs on the command thread.

        *subtitle_delay_ms* is ``None`` for a user-initiated open, which starts from a clean
        slate.  A recovery passes the viewer's current offset instead, because a network
        fault is not a reason to forget their subtitle synchronisation — and the offset was
        previously restored by :meth:`_reopen_now` *before* this queued method ran, so the
        reset below silently discarded it.
        """
        self._log.info("Opening media: %s", uri)
        self._last_uri = uri
        self._last_start_position_ms = max(0, start_position_ms)
        self._pending_seek_ms = self._last_start_position_ms
        self._pending_seek_issued_at = 0.0
        self._pending_seek_deadline = 0.0
        self._pending_seek_reached = 0
        self._last_clock_advance_at = time.monotonic()
        self._clear_error_nudge()
        with self._lock:
            # A new media invalidates every outstanding seek.  Bumping the generation makes a
            # request that is still queued for the *previous* media a no-op, so a keystroke
            # cannot arrive just after a reload and jump the new stream somewhere arbitrary.
            self._seek_generation += 1
            self._seek_target_ms = None
            self._seek_served_generation = 0
            self._seek_issued_at = 0.0
            self._seek_deadline = 0.0
            # If this open is itself a recovery, its start position is the position to keep
            # restoring should this attempt fail before producing data.
            self._last_valid_position_ms = self._last_start_position_ms

        try:
            media = self._vlc.Media(self._instance, uri)
        except Exception as exc:  # noqa: BLE001
            message = t("error.media_create", uri=uri)
            self.events.publish(
                PlayerError(message=message, severity=ErrorSeverity.ERROR, category="media",
                            detail=str(exc), recoverable=True)
            )
            self._set_state(PlaybackState.ERROR, "media creation failed")
            raise MediaOpenError(message, detail=str(exc)) from exc

        for option in self._build_media_options(uri, extra_options):
            try:
                media.add_option(option)
            except Exception:  # noqa: BLE001 - an unsupported option must not abort opening
                self._log.debug("libVLC rejected media option %r", option)

        with self._lock:
            self._media = media
            self._media_info = MediaInfo(uri=uri, kind=classify_stream(uri))
            self._audio_track_id = -1
            self._subtitle_track_id = -1
            self._subtitle_delay_ms = 0 if subtitle_delay_ms is None else int(subtitle_delay_ms)
            # The options above were built while ``_observed_duration_ms`` still described the
            # media being replaced — which is what a recovery needs.  Now that the new media
            # is in place, the old duration says nothing about it, so it is forgotten until
            # this one reports its own.
            self._observed_duration_ms = 0

        self._set_state(PlaybackState.OPENING, "open()")
        self._player.set_media(media)
        # A new media means a new session: the previous media's slaves (external subtitle
        # files) belong to the *old* media object and are gone.  Re-arm the one-shot
        # ``MediaOpened`` publication so the UI learns about this open exactly once.
        self._media_opened_published = False

        if self._embedded and self._video_handle:
            # Re-assert the render target: some libVLC builds forget it when the media
            # changes, which manifests as a black window on the second stream.
            self._apply_video_handle()

        if autoplay:
            self.play()

    def _resource_is_finite(self, uri: str) -> bool:
        """Whether *uri* is known to be a finite, seekable resource rather than a live feed.

        Two independent pieces of evidence, and the distinction between them matters because
        this runs *before* the new media replaces the old one — and, on a recovery, *after*
        ``stop()`` has cleared the player's own length:

        * **The same URI is already loaded** — a recovery.  :attr:`_observed_duration_ms` is
          the evidence, and it deliberately survives the ``stop()`` that precedes the reopen.
          A live feed never reports a duration, so this is what refuses ``start-time`` for a
          recovery on a live HTTP stream, where restoring a position is meaningless and the
          option has been measured to wedge an open.
        * **A different URI** — a fresh open.  The only way a non-zero start position reaches
          this point is a resume offer, and :class:`~LiveStreamer.services.resume_service.
          ResumeService` refuses to offer one for a stream without a duration (see its
          ``_tracked_duration <= 0`` and ``record.duration_ms <= 0`` guards).  The offer is
          therefore itself the proof of finiteness, and re-deriving it here would wrongly
          refuse the first open after a restart — which is the headline resume case.
        """
        info = self._media_info
        if info is None or info.uri != uri:
            return True
        return self._observed_duration_ms > 0

    def _build_media_options(self, uri: str, extra_options: list[str] | None) -> list[str]:
        """Per-media options, which take precedence over the instance defaults."""
        options: list[str] = []
        kind = classify_stream(uri)

        if self._settings is not None:
            playback = self._settings.playback
            network = self._settings.network

            if self._last_start_position_ms > 0 and _supports_start_time(
                kind, resource_is_finite=self._resource_is_finite(uri)
            ):
                # ``start-time`` is the only resume mechanism that survives a slow open: it
                # is read by libVLC's input thread in ``StartTitle`` and queued as an
                # ``INPUT_CONTROL_SET_TIME``, which is then serviced once the demuxer is up
                # (``DEMUX_SET_TIME``, falling back to ``DEMUX_SET_POSITION``).  A
                # ``set_time`` issued from the PLAYING callback cannot do this: it is
                # dropped whenever the demuxer is not seekable yet, which for a network
                # stream is exactly the moment ``Playing`` is announced.
                #
                # Measured on the user's CDN, four runs per variant: this opens at
                # 299 990-300 197 ms when asked for 300 s, in 6.5-7.5 s, against 8.0-11.5 s
                # for the same open *without* it — because it skips the preceding byte range
                # instead of reading past it.  The important part is not the speed but that
                # the viewer never sees the film at 00:00, which is what makes this the right
                # mechanism for both "Continue watching" and a recovery.
                #
                # See ``_START_TIME_KINDS`` for why HLS/DASH/RTSP/live are excluded.
                options.append(f":start-time={self._last_start_position_ms / 1000:.3f}")

            if kind is StreamKind.HTTP:
                # Ask libVLC to re-establish a dropped HTTP connection itself instead of
                # surfacing it as ``EncounteredError``.  That event is what starts the fatal
                # path (watchdog -> stop + reopen), so without this a momentary read failure
                # becomes a visible restart.  Taken from the reference player
                # (``D:\N13\live``), which sends it with every request.
                options.append(":http-reconnect")

            options.append(f":network-caching={playback.network_caching_ms}")
            if playback.low_latency:
                options.extend([":clock-jitter=0", ":clock-synchro=0"])

            if network.http_referrer:
                options.append(f":http-referrer={network.http_referrer}")
            if network.user_agent:
                options.append(f":http-user-agent={network.user_agent}")

            mode = str(getattr(playback.hardware_acceleration, "value", "auto"))
            options.append(f":avcodec-hw={'none' if mode == 'disabled' else mode}")

            if playback.loop_single:
                options.append(":input-repeat=65535")

        if kind is StreamKind.RTSP:
            transport = "auto"
            if self._settings is not None:
                transport = str(getattr(self._settings.playback.rtsp_transport, "value", "auto"))
            if transport == "tcp":
                options.append(":rtsp-tcp")

        if extra_options:
            options.extend(extra_options)
        return options

    def play(self) -> None:
        if self._media is None:
            self._log.debug("play() ignored: no media loaded")
            return
        result = self._player.play()
        if result == -1:
            self.events.publish(
                PlayerError(
                    message=t("error.play_refused"),
                    severity=ErrorSeverity.ERROR,
                    category="playback",
                    recoverable=True,
                )
            )
            self._set_state(PlaybackState.ERROR, "play() returned -1")

    def pause(self) -> None:
        if self._state in (PlaybackState.PLAYING, PlaybackState.BUFFERING):
            self._player.pause()
            # The state transition is confirmed by libVLC's Paused event, but publishing
            # optimistically keeps the UI responsive on backends that do not emit it.
            self._set_state(PlaybackState.PAUSED, "pause()")

    def stop(self) -> None:
        """Stop playback.  Queued: ``stop`` joins libVLC's demuxer thread and can block
        for the full network timeout on a stalled stream — the classic GUI freeze."""
        self._post_command(self._stop_now)

    def _stop_now(self) -> None:
        self._player.stop()
        with self._lock:
            self._media_info = MediaInfo(uri=self._last_uri)
            self._audio_track_id = -1
            self._subtitle_track_id = -1
            self._pending_seek_ms = 0
            self._pending_seek_issued_at = 0.0
            self._pending_seek_deadline = 0.0
            # A stop cancels outstanding seeks: applying one afterwards would move a stream
            # that is no longer playing, and a queued stale request must not survive it.
            self._seek_generation += 1
            self._seek_target_ms = None
            self._seek_issued_at = 0.0
            self._seek_deadline = 0.0
        self._set_state(PlaybackState.STOPPED, "stop()")

    def relative_target_ms(self, delta_ms: int) -> int:
        """Resolve a relative skip against the position the viewer *intends* to be at.

        ``position_ms`` is libVLC's live reading, and a seek takes a moment to land, so four
        quick Right presses all observe the same stale reading and request the same target:
        the film advances once instead of four times.  Basing the step on the newest
        outstanding target makes the presses accumulate, and the clamp keeps the result
        inside the media.
        """
        outstanding = self._seek_target_ms
        base = outstanding if outstanding is not None else self.position_ms
        return self._clamp_seek_target(base + int(delta_ms))

    def _clamp_seek_target(self, position_ms: int) -> int:
        """Clamp a requested position to the media's seekable range.

        Applied where the request is *made*, so the value ``_seek_landed`` compares against is
        the value libVLC was actually given.  Clamping only inside the issue path left the
        stored target past the end of the media, which made a boundary seek impossible to
        confirm — and when it did land, libVLC reported ``EndReached`` and the UI advanced to
        the next playlist item, which reads as "the player restarted".
        """
        target = max(0, int(position_ms))
        duration = self.duration_ms
        if duration > 0:
            target = min(target, max(0, duration - _SEEK_END_MARGIN_MS))
        return target

    def seek(self, position_ms: int) -> None:
        """Request an absolute seek.

        Non-blocking: the request is recorded here and executed on the command thread, so the
        keyboard handler never waits on libVLC.  Every request supersedes the previous one,
        which is what stops a held-down Right Arrow from turning into a queue of competing
        network seeks.
        """
        with self._lock:
            self._seek_generation += 1
            self._seek_target_ms = self._clamp_seek_target(position_ms)
            self._seek_issued_at = 0.0
            self._seek_deadline = 0.0
            self._seek_issued_position = 0
            generation = self._seek_generation
        self._post_command(self._apply_seek, generation)

    def _apply_seek(self, generation: int) -> None:
        """Execute the newest seek request.

        Reached from the command thread (the usual path), from the poller, and from libVLC's
        own event threads — every one of which retries an outstanding request.  The decision
        to hand the request to libVLC is therefore **claimed atomically**: exactly one caller
        may be inside :meth:`_run_seek_attempt` at a time.  Without the claim, the
        check-then-act on ``_seek_issued_at`` let two callers each read "nothing issued yet"
        and each call ``set_time``; on a network stream the second call aborts the byte-range
        fetch the first had just started, so neither deigned to land.

        The request itself keeps three rules, each the answer to a measured failure:

        **Latest wins.**  A request a newer one has already superseded is dropped rather than
        executed, so a burst of presses coalesces into the newest target instead of a queue of
        competing network seeks.  One ``set_time`` per keypress means each seek tears down the
        demuxer position the previous one had just established.

        **Never seek a demuxer that has produced nothing.**  ``is_seekable()`` is not a usable
        guard: measured against the user's CDN it reports ``True`` with ``duration=0``,
        ``position=0`` and ``state=buffering`` — before a single frame has been demuxed.
        Issuing ``set_time`` at that moment is precisely what wedges the input (this module
        already measured a 160 s stall from a seek issued too early), and a wedged input is
        what eventually surfaces as a transport error, which the watchdog used to answer by
        reloading the URL from the beginning.

        **An unconfirmed request is retried, never dropped — but a retry must not cancel the
        seek it is retrying.**  The request stays in ``_seek_target_ms`` until the transport is
        *observed* to be at the target.  Clearing it as soon as ``set_time`` had been called is
        what once left a seek that libVLC accepted but did not honour with nothing outstanding
        to try again (and because ``set_time`` returns ``None`` in python-vlc — see
        :meth:`_request_seek` — that path was taken on *every* seek).  The opposite mistake is
        just as costly: handing libVLC ``set_time`` twice for the same target restarts the
        reposition, because ``access_http`` answers a seek by aborting the current request and
        issuing a fresh ``Range`` — and a fresh range costs seconds.  So a request that is
        still being serviced is left alone, and only one the input demonstrably ignored is
        re-issued (see :meth:`_seek_response_pending`).
        """
        with self._lock:
            if generation != self._seek_generation:
                self._log.debug(
                    "seek generation %d superseded by %d; dropping the stale request",
                    generation,
                    self._seek_generation,
                )
                return
            target = self._seek_target_ms
            if target is None:
                return
            if self._seek_issuing:
                # Another caller is already executing this request (or a newer one).  Bailing
                # out here is what keeps the network from being handed two seeks at once; the
                # poller re-enters on its next tick if the request is still outstanding.
                return
            self._seek_issuing = True
        try:
            self._run_seek_attempt(generation, target)
        finally:
            with self._lock:
                self._seek_issuing = False

    def _run_seek_attempt(self, generation: int, target: int) -> None:
        """Decide whether *target* may be handed to libVLC now, and do it exactly once."""
        if not self._input_is_live():
            self._log.debug("seek to %d ms deferred: the input is not decoding yet", target)
            return  # left outstanding on purpose; a later event retries it

        if self._seek_landed(target):
            self._complete_seek(generation, target)
            return

        now = time.monotonic()
        expired = False
        retry = False
        with self._lock:
            if generation != self._seek_generation:
                return  # superseded while this attempt was being decided
            if self._seek_deadline and now >= self._seek_deadline:
                expired = True
            else:
                retry = bool(self._seek_issued_at)
                if retry:
                    if now - self._seek_issued_at < _SEEK_RETRY_INTERVAL_S:
                        return
                    if self._seek_response_pending():
                        # The demuxer is still working on the request it was already given.
                        # Re-issuing it here would abort that work — this is the bug that made
                        # a slow seek into a seek that never completed.
                        return
                else:
                    self._seek_deadline = now + _SEEK_GIVE_UP_S
                self._seek_issued_at = now
                self._seek_issued_position = self.position_ms

        if expired:
            self._log.warning(
                "gave up restoring the seek to %d ms after %.0f s; the transport is at %d ms",
                target,
                _SEEK_GIVE_UP_S,
                self.position_ms,
            )
            self._complete_seek(generation, target)
            return

        # Only a *second* attempt is allowed the fractional API as a fallback, which is what
        # rescues the few demuxers that ignore ``set_time`` (certain HLS implementations).
        # Sending both back to back on every attempt doubles the number of seek controls
        # libVLC must service for a single keystroke, so the first attempt uses ``set_time``
        # alone.
        self._issue_seek(target, allow_position_fallback=retry)
        if self._seek_landed(target):
            # Serviced synchronously; retire the request now rather than on the next tick.
            self._complete_seek(generation, target)

    def _seek_response_pending(self) -> bool:
        """Whether libVLC is still working on the seek it was last asked for.

        A seek on a progressive HTTP stream is not instant: the demuxer aborts the current
        request, issues a fresh ``Range`` and waits for the CDN to answer.  Interrupting that
        with a second ``set_time`` for the same target throws the work away and starts over.
        Any one of three independent pieces of evidence says the work is still in flight:

        * libVLC reported it is buffering — a reposition *is* a re-buffer;
        * the transport clock has moved since the request was made, so the input is producing
          and the seek is being serviced;
        * playback is paused, where the clock cannot move and there is therefore no evidence
          either way — so a request that cannot be observed is not interrupted either.
        """
        if self._is_buffering:
            return True
        if self._state is PlaybackState.PAUSED:
            return True
        return self.position_ms != self._seek_issued_position

    def _complete_seek(self, generation: int, target: int) -> None:
        """Retire an outstanding seek request, if it is still the current one."""
        with self._lock:
            if generation != self._seek_generation:
                return
            self._seek_target_ms = None
            self._seek_served_generation = generation
            self._seek_issued_at = 0.0
            self._seek_deadline = 0.0
            self._seek_issued_position = 0
        self._log.debug("seek to %d ms served", target)

    def _seek_landed(self, target: int) -> bool:
        """Whether the transport is at (or has passed) *target*.

        This, and not the return value of a libVLC setter, is the definition of a successful
        seek — see :meth:`_request_seek`.
        """
        return abs(self.position_ms - target) <= _SEEK_CONFIRM_TOLERANCE_MS

    def _request_seek(self, target: int, *, allow_position_fallback: bool = False) -> None:
        """Hand *target* to libVLC.

        The return value is deliberately discarded.  python-vlc declares
        ``libvlc_media_player_set_time`` and ``libvlc_media_player_set_position`` with a
        ``None`` restype (verified on python-vlc 3.0.21203), so both return ``None`` and the
        historical ``set_time(target) == 0`` test was **always false**.  That single detail
        produced three visible defects at once: a WARNING claiming libVLC had refused every
        seek (16 refusals logged for 16 seeks that all landed), ``_last_valid_position_ms``
        never being advanced by a seek — so a recovery returned the viewer to the position
        *before* their last seek — and ``SeekCompleted(success=False)`` on every seek.

        ``set_position`` is the fractional equivalent and is issued only as a *fallback*, on a
        second attempt at a target ``set_time`` did not move the transport to.  It used to be
        sent immediately after every ``set_time`` whenever the clock had not already moved —
        which, on a network stream, is always — so a single keystroke handed libVLC two seek
        controls for the same instant.  ``access_http`` answers a seek by aborting the current
        request and issuing a fresh ``Range``, so the second control cancelled the fetch the
        first had just started.  Some demuxers (certain HLS implementations) honour only the
        fractional form, which is why it is kept at all.
        """
        try:
            self._player.set_time(target)
        except Exception:  # noqa: BLE001 - a refused seek must not raise into the caller
            self._log.debug("set_time(%d) raised", target, exc_info=True)
        if not allow_position_fallback:
            return
        duration = self.duration_ms
        if duration > 0:
            try:
                self._player.set_position(max(0.0, min(1.0, target / duration)))
            except Exception:  # noqa: BLE001
                self._log.debug("set_position(%d/%d) raised", target, duration, exc_info=True)

    def _issue_seek(self, target: int, *, allow_position_fallback: bool = False) -> None:
        """Hand *target* to libVLC and publish the measured outcome.

        A refused seek is reported, not swallowed, and never triggers a reload: the media is
        still loaded and still playable, so the correct response is to stay where the stream
        actually is and let the outstanding request try again.
        """
        target = self._clamp_seek_target(target)

        self._request_seek(target, allow_position_fallback=allow_position_fallback)

        # The viewer's *intent* is what a recovery must return to, not wherever the stream
        # happened to be before the seek.  Recorded here, before the outcome is known, so a
        # network fault during the reposition still restores the right place.
        self._last_valid_position_ms = target

        landed = self._seek_landed(target)
        self.events.publish(
            SeekCompleted(requested_ms=target, actual_ms=self.position_ms, success=landed)
        )

    def _apply_deferred_seek(self) -> None:
        """Issue a viewer seek that is still outstanding because the input was not ready.

        This is what makes "seek while buffering" safe *and* lossless: the request waits in
        ``_seek_target_ms`` instead of being fired at a demuxer with no data, and lands at
        the first moment the transport clock proves frames are flowing.
        """
        with self._lock:
            if self._seek_target_ms is None:
                return
            generation = self._seek_generation
        self._apply_seek(generation)

    def _flush_pending_seeks(self) -> None:
        """Apply whichever seek is waiting, if the stream is ready for it.

        Both intents share the same readiness rule and differ only in ownership:
        ``_pending_seek_ms`` is the position requested when the media was opened, and
        ``_seek_target_ms`` is the viewer's newest request.  Retrying both from every event
        that can prove readiness is what makes a seek issued during buffering land once the
        demuxer catches up.
        """
        self._handle_pending_seek()
        self._apply_deferred_seek()

    def is_seekable(self) -> bool:
        """Whether the current media supports seeking."""
        try:
            return bool(self._player.is_seekable())
        except Exception:  # noqa: BLE001
            return self.duration_ms > 0

    # ==================================================================================
    # Audio
    # ==================================================================================
    def set_volume(self, volume: int) -> None:
        value = max(0, min(100, int(volume)))
        self._volume = value
        result = self._player.audio_set_volume(value)
        if result == -1:
            # No audio output yet (video still opening).  The value is remembered and
            # re-applied by the poller once an output appears.
            self._log.debug("volume deferred: no audio output yet")
        self.events.publish(VolumeChanged(volume=value))

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self._player.audio_set_mute(self._muted)
        self.events.publish(MuteChanged(muted=self._muted))

    # ==================================================================================
    # Video
    # ==================================================================================
    def set_rate(self, rate: float) -> None:
        value = max(0.25, min(4.0, float(rate)))
        if self._player.set_rate(value) == -1:
            self._log.warning("libVLC rejected playback rate %.3f", value)
            return
        self._rate = value
        self.events.publish(RateChanged(rate=value))

    def attach_video_window(self, handle: int) -> None:
        self._video_handle = int(handle)
        self._embedded = self._video_handle != 0
        self._apply_video_handle()

    def _apply_video_handle(self) -> None:
        """Point libVLC's video output at the Qt surface.

        The correct setter is platform specific, so it is chosen explicitly rather than by
        trial and error — calling the wrong one on the wrong platform either raises or, far
        worse, silently does nothing and leaves a black window.

        Input handling is then explicitly disabled: Qt owns the keyboard and mouse so that
        the application's own shortcuts and the control bar keep working.  Letting libVLC
        grab input is the usual cause of "my keyboard shortcuts stopped working after I
        went fullscreen".
        """
        if not self._video_handle:
            return

        system = platform.system()
        try:
            if system == "Windows":
                self._player.set_hwnd(self._video_handle)
            elif system == "Darwin":
                self._player.set_nsobject(self._video_handle)
            else:
                self._player.set_xwindow(self._video_handle)
        except Exception:  # noqa: BLE001 - log, then try the X11 fallback
            self._log.exception("failed to bind the video output to the Qt surface")
            try:
                self._player.set_xwindow(self._video_handle)
            except Exception:  # noqa: BLE001
                self._log.exception("X11 fallback also failed")

        for setter in ("video_set_mouse_input", "video_set_key_input"):
            try:
                getattr(self._player, setter)(False)
            except Exception:  # noqa: BLE001 - purely a convenience
                pass

    def set_fullscreen(self, fullscreen: bool) -> None:
        """Record the fullscreen request.

        Deliberately does **not** call ``libvlc_media_player_set_fullscreen``: when video is
        embedded into a Qt surface that call makes libVLC create a *second*, native
        fullscreen window, which detaches the video from the application and breaks the
        control bar.  Fullscreen is therefore implemented at the window level by the UI,
        and this flag only mirrors the state for diagnostics.
        """
        self._log.debug("fullscreen flag set to %s (handled by the UI layer)", fullscreen)

    def take_snapshot(self, destination: str | Path, width: int = 0, height: int = 0) -> bool:
        path = Path(destination)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        result = self._player.video_take_snapshot(0, str(path), int(width), int(height))
        success = result == 0
        if not success:
            self.events.publish(
                PlayerError(
                    message=t("error.screenshot_capture"),
                    severity=ErrorSeverity.WARNING,
                    category="snapshot",
                    detail=t("error.screenshot_detail"),
                )
            )
        self.events.publish(SnapshotTaken(path=str(path), success=success))
        return success

    # ==================================================================================
    # Tracks
    # ==================================================================================
    def _track_description(self, kind: TrackType) -> list[TrackInfo]:
        """Enumerate tracks of one category from libVLC's description lists."""
        getter = {
            TrackType.AUDIO: self._player.audio_get_track_description,
            TrackType.SUBTITLE: self._player.video_get_spu_description,
            TrackType.VIDEO: self._player.video_get_track_description,
        }[kind]

        tracks: list[TrackInfo] = []
        try:
            raw = getter()
        except Exception:  # noqa: BLE001 - no media loaded yet
            return tracks
        if not raw:
            return tracks

        for entry in raw:
            try:
                track_id, name = entry[0], entry[1]
            except (TypeError, IndexError):
                continue
            tracks.append(TrackInfo(track_id=int(track_id), type=kind, name=_decode(name)))
        return tracks

    def _rich_tracks(self, kind: TrackType) -> list[TrackInfo]:
        """Tracks from ``Media.get_tracks()``, which carries codec/language metadata."""
        media = self._media
        if media is None:
            return []
        try:
            raw_tracks = media.get_tracks()
        except Exception:  # noqa: BLE001
            return []
        if not raw_tracks:
            return []

        tracks: list[TrackInfo] = []
        for entry in raw_tracks:
            if not isinstance(entry, dict):
                continue
            track_type = _normalise_track_type(entry.get("type"))
            if track_type is not kind:
                continue
            frame_rate = entry.get("frame_rate")
            if not frame_rate:
                numerator = entry.get("frame_rate_num") or 0
                denominator = entry.get("frame_rate_den") or 0
                frame_rate = (numerator / denominator) if denominator else 0.0
            tracks.append(
                TrackInfo(
                    track_id=int(entry.get("id", -1)),
                    type=kind,
                    name=_decode(entry.get("description")) or _decode(entry.get("language")),
                    language=_decode(entry.get("language")),
                    codec=_decode(entry.get("codec")),
                    channels=int(entry.get("channels") or 0),
                    sample_rate=int(entry.get("rate") or 0),
                    bitrate=int(entry.get("bitrate") or 0),
                    width=int(entry.get("width") or 0),
                    height=int(entry.get("height") or 0),
                    frame_rate=float(frame_rate or 0.0),
                )
            )
        return tracks

    def _merge_tracks(self, kind: TrackType) -> list[TrackInfo]:
        """Combine both metadata sources into one authoritative, de-duplicated list.

        Neither source is complete on its own: the description list knows about the
        "Disable" pseudo-track and the currently selected id, while ``get_tracks()`` knows
        languages and codecs.  Merging them is what lets the subtitle menu show
        ``"Persian"`` instead of ``"Track 3"``.
        """
        described = self._track_description(kind)
        rich_by_id = {t.track_id: t for t in self._rich_tracks(kind)}

        merged: list[TrackInfo] = []
        for track in described:
            if track.is_disabled:
                merged.append(track)
                continue
            rich = rich_by_id.get(track.track_id)
            merged.append(track.merged_with(rich) if rich else track)

        known = {t.track_id for t in merged}
        for track in rich_by_id.values():
            if track.track_id not in known:
                merged.append(track)

        # Give unnamed tracks a stable, human-friendly label.
        counters: dict[TrackType, int] = {}
        labelled: list[TrackInfo] = []
        for track in merged:
            if not track.is_disabled:
                counters[kind] = counters.get(kind, 0) + 1
            labelled.append(
                track
                if track.is_disabled or track.name or track.language or track.codec
                else track.merged_with(
                    TrackInfo(track_id=track.track_id, type=kind, name=t("track.n", id=counters[kind]))
                )
            )
        return labelled

    def audio_tracks(self) -> list[TrackInfo]:
        return self._merge_tracks(TrackType.AUDIO)

    def video_tracks(self) -> list[TrackInfo]:
        return self._merge_tracks(TrackType.VIDEO)

    def subtitle_tracks(self) -> list[TrackInfo]:
        return self._merge_tracks(TrackType.SUBTITLE)

    def set_audio_track(self, track_id: int) -> None:
        if self._player.audio_set_track(int(track_id)) == -1:
            raise TrackOperationError(t("error.select_audio_track", id=track_id))
        self._audio_track_id = int(track_id)
        self.events.publish(
            AudioTrackChanged(track_id=self._audio_track_id, track=self._find_track(TrackType.AUDIO, track_id))
        )

    def set_subtitle_track(self, track_id: int) -> None:
        """Select a subtitle track, or disable subtitles with a negative *track_id*.

        Disabling is **idempotent and always valid**.  ``video_set_spu(-1)`` returns ``-1``
        when the media has no subtitle track at all — measured on a file with none — but the
        requested end state ("no subtitles") is already true, so that is success, not failure.
        Treating it as an error made every "Disable subtitles" on such media log a full
        traceback and raise the user-visible "could not select subtitle track" toast, which is
        both wrong and alarming.  A *positive* id that libVLC rejects is still a real failure.
        """
        requested = int(track_id)
        result = self._player.video_set_spu(requested)
        if result == -1:
            if requested >= 0:
                raise TrackOperationError(t("error.select_subtitle_track", id=track_id))
            self._log.debug(
                "subtitle disable requested with no track present; already off"
            )
        self._subtitle_track_id = requested
        self.events.publish(
            SubtitleTrackChanged(
                track_id=self._subtitle_track_id,
                track=self._find_track(TrackType.SUBTITLE, requested),
            )
        )

    def _find_track(self, kind: TrackType, track_id: int) -> TrackInfo | None:
        getter = {
            TrackType.AUDIO: self.audio_tracks,
            TrackType.SUBTITLE: self.subtitle_tracks,
            TrackType.VIDEO: self.video_tracks,
        }[kind]
        for track in getter():
            if track.track_id == track_id:
                return track
        return None

    # ==================================================================================
    # Subtitles
    # ==================================================================================
    def add_subtitle_file(self, path: str | Path, *, select: bool = True) -> int:
        """Attach an external subtitle file through libVLC's slave mechanism.

        libVLC is used rather than any custom overlay so that the subtitles are composited
        by the same code path as embedded ones — which is what makes them survive seeking,
        fullscreen transitions and hardware-accelerated rendering.

        Returns the identifier of the **newly created** track, or ``-1`` when it cannot be
        determined yet.  libVLC parses a slave asynchronously, so the track does not exist at
        the moment this returns; the identifier is resolved by comparing the track list before
        and after the attach.  Returning the *previously active* track — which is what a naive
        ``return self._subtitle_track_id`` does — is wrong in a way that is hard to notice: the
        caller believes it has the new track and selects it, so nothing appears to change.
        """
        subtitle_path = Path(path).expanduser()
        if not subtitle_path.is_file():
            raise TrackOperationError(t("error.subtitle_file_missing", path=subtitle_path))

        try:
            uri = subtitle_path.resolve().as_uri()
        except ValueError as exc:  # pragma: no cover - non-absolute path
            raise TrackOperationError(t("error.subtitle_path_invalid", path=subtitle_path)) from exc

        try:
            slave_type = self._vlc.MediaSlaveType.subtitle
        except AttributeError:  # pragma: no cover - very old bindings
            slave_type = 0

        before = {track.track_id for track in self.subtitle_tracks()}

        result = self._player.add_slave(slave_type, uri, bool(select))
        if result == -1:
            raise TrackOperationError(
                t("error.subtitle_rejected"), detail=str(subtitle_path)
            )

        self._log.info("external subtitle attached: %s", subtitle_path)

        # The new track is not reported synchronously.  Poll briefly so the identifier can be
        # returned; a caller that needs a definite answer (re-styling an active track) then does
        # not have to guess or wait on an event that may already have fired.
        new_id = self._await_new_subtitle_track(before)
        if new_id < 0:
            # Fall back to the asynchronous path: re-enumerate shortly so the track still shows
            # up in the menu even when this call could not identify it in time.
            timer = threading.Timer(0.7, self._refresh_tracks_safely)
            timer.daemon = True
            timer.start()
        else:
            self.refresh_tracks()
        return new_id

    #: How long to wait for libVLC to report a freshly attached subtitle track.
    _SLAVE_TRACK_TIMEOUT_S = 1.5
    #: Interval between polls while waiting for it.
    _SLAVE_TRACK_POLL_S = 0.05

    def _await_new_subtitle_track(self, before: set[int]) -> int:
        """Wait for a subtitle track that was not in *before* to appear, and return its id.

        Returns ``-1`` when nothing new shows up within the timeout, or when more than one new
        track appears (in which case there is no single defensible answer).
        """
        deadline = time.monotonic() + self._SLAVE_TRACK_TIMEOUT_S
        while True:
            new_ids = [
                track.track_id
                for track in self.subtitle_tracks()
                if not track.is_disabled and track.track_id not in before
            ]
            if len(new_ids) == 1:
                return new_ids[0]
            if len(new_ids) > 1:
                self._log.warning(
                    "several subtitle tracks appeared at once (%s); cannot pick one", new_ids
                )
                return -1
            if time.monotonic() >= deadline:
                return -1
            time.sleep(self._SLAVE_TRACK_POLL_S)

    def set_subtitle_delay(self, delay_ms: int) -> None:
        """Apply a subtitle synchronisation offset.

        libVLC works in microseconds.  The offset is stored even when the call fails, so
        that it can be re-applied after a seek or a reconnect — the requirement that
        subtitle sync must survive seeking, pausing and resuming.
        """
        delay_us = int(delay_ms) * 1000
        if self._player.video_set_spu_delay(delay_us) == -1:
            self._log.debug("subtitle delay not applied yet (no SPU track active)")
        self._subtitle_delay_ms = int(delay_ms)
        self.events.publish(SubtitleDelayChanged(delay_ms=self._subtitle_delay_ms))

    def _reapply_subtitle_delay(self) -> None:
        """Re-assert the stored subtitle delay after an event that resets it."""
        if self._subtitle_delay_ms:
            self._player.video_set_spu_delay(self._subtitle_delay_ms * 1000)

    # ==================================================================================
    # Metadata
    # ==================================================================================
    def refresh_media_info(self) -> MediaInfo:
        """Rebuild the metadata snapshot from libVLC."""
        info = self._media_info
        info.uri = self._last_uri

        duration = self.duration_ms
        info.duration_ms = duration
        kind = classify_stream(self._last_uri)
        info.kind = kind
        # A network source with no duration is live.  A local file with no duration simply
        # has not been parsed yet and must not be mislabelled as live.
        info.is_live = duration <= 0 and kind is not StreamKind.LOCAL_FILE
        info.is_seekable = self.is_seekable()

        audio = self.audio_tracks()
        video = self.video_tracks()
        subtitles = self.subtitle_tracks()
        info.audio_tracks = audio
        info.video_tracks = video
        info.subtitle_tracks = subtitles

        # -- Video ---------------------------------------------------------------------
        try:
            info.width = int(self._player.video_get_width() or 0)
            info.height = int(self._player.video_get_height() or 0)
        except Exception:  # noqa: BLE001 - no video output yet
            pass
        try:
            fps = self._player.video_get_fps()
            if fps:
                info.frame_rate = float(fps)
        except Exception:  # noqa: BLE001
            pass

        primary_video = next((t for t in video if not t.is_disabled), None)
        if primary_video is not None:
            info.video_codec = primary_video.codec or info.video_codec
            info.width = info.width or primary_video.width
            info.height = info.height or primary_video.height
            info.frame_rate = info.frame_rate or primary_video.frame_rate
            info.bitrate = info.bitrate or primary_video.bitrate

        # -- Audio ---------------------------------------------------------------------
        primary_audio = next((t for t in audio if not t.is_disabled), None)
        if primary_audio is not None:
            info.audio_codec = primary_audio.codec or info.audio_codec
            info.audio_channels = primary_audio.channels or info.audio_channels
            info.audio_sample_rate = primary_audio.sample_rate or info.audio_sample_rate

        # -- Container / title ---------------------------------------------------------
        try:
            media = self._player.get_media()
            if media is not None:
                title = media.get_meta(self._vlc.Meta.Title)
                if title:
                    info.title = _decode(title)
                elif not info.title:
                    info.title = Path(self._last_uri).name if self._last_uri else ""
        except Exception:  # noqa: BLE001
            pass

        info.hardware_decoding = self._capabilities.hardware_decoding_mode
        self._collect_stats(info)
        return info

    def _collect_stats(self, info: MediaInfo) -> None:
        """Read libVLC's internal statistics, tolerating older bindings."""
        try:
            media = self._player.get_media()
            if media is None or not hasattr(media, "get_stats"):
                return
            stats = media.get_stats()
            if not stats:
                return
            info.read_bytes = int(getattr(stats, "read_bytes", 0) or 0)
            info.input_bitrate = float(getattr(stats, "input_bitrate", 0.0) or 0.0)
            info.demux_read_bytes = int(getattr(stats, "demux_read_bytes", 0) or 0)
            info.demux_bitrate = float(getattr(stats, "demux_bitrate", 0.0) or 0.0)
            info.decoded_video = int(getattr(stats, "decoded_video", 0) or 0)
            info.decoded_audio = int(getattr(stats, "decoded_audio", 0) or 0)
            info.dropped_frames = int(getattr(stats, "lost_pictures", 0) or 0)
            if not info.bitrate and info.input_bitrate:
                info.bitrate = int(info.input_bitrate * 1_000_000)
        except Exception:  # noqa: BLE001 - statistics are optional
            pass

    def refresh_tracks(self) -> None:
        """Re-enumerate tracks and publish the result.

        Called after events that can change the track list: the video output appearing,
        elementary streams being added or removed, and external subtitles being attached.
        """
        info = self.refresh_media_info()
        self.events.publish(
            TracksDiscovered(
                audio=tuple(info.audio_tracks),
                video=tuple(info.video_tracks),
                subtitles=tuple(info.subtitle_tracks),
                media_info=info,
            )
        )

    def _refresh_tracks_safely(self) -> None:
        """Publish tracks from a timer thread, never raising into the timer."""
        try:
            self.refresh_tracks()
        except Exception:  # noqa: BLE001
            self._log.exception("track refresh failed")

    # ==================================================================================
    # libVLC event wiring
    # ==================================================================================
    def _attach_events(self) -> None:
        """Subscribe to every libVLC event the application cares about."""
        events = self._vlc.EventType
        bindings = (
            (events.MediaPlayerOpening, self._on_opening),
            (events.MediaPlayerBuffering, self._on_buffering),
            (events.MediaPlayerPlaying, self._on_playing),
            (events.MediaPlayerPaused, self._on_paused),
            (events.MediaPlayerStopped, self._on_stopped),
            (events.MediaPlayerEndReached, self._on_end_reached),
            (events.MediaPlayerEncounteredError, self._on_encountered_error),
            (events.MediaPlayerLengthChanged, self._on_length_changed),
            (events.MediaPlayerVout, self._on_vout),
            (events.MediaPlayerESAdded, self._on_es_changed),
            (events.MediaPlayerESDeleted, self._on_es_changed),
            (events.MediaPlayerESSelected, self._on_es_selected),
            (events.MediaPlayerAudioVolume, self._on_audio_volume),
            (events.MediaPlayerMuted, self._on_muted),
            (events.MediaPlayerUnmuted, self._on_unmuted),
        )
        for event_type, handler in bindings:
            try:
                self._event_manager.event_attach(event_type, handler)
                self._callback_refs.append(handler)
            except Exception:  # noqa: BLE001 - older libVLC lacks some events
                self._log.debug("libVLC event %s is not available", event_type)

    def _detach_events(self) -> None:
        for handler in list(self._callback_refs):
            try:
                self._event_manager.event_detach(handler)
            except Exception:  # noqa: BLE001
                pass
        self._callback_refs.clear()

    # -- Individual handlers -----------------------------------------------------------
    def _on_opening(self, _event: Any) -> None:
        self._set_state(PlaybackState.OPENING, "libvlc opening")

    def _on_buffering(self, event: Any) -> None:
        percent = 100
        try:
            percent = int(event.u.new_cache)
        except Exception:  # noqa: BLE001 - attribute name varies between versions
            try:
                percent = int(event.u.buffering.new_cache)
            except Exception:  # noqa: BLE001
                percent = 100
        percent = max(0, min(100, percent))
        # libVLC reports the fill level as it goes and finishes with 100.  This flag is what
        # tells the seek path that the demuxer is mid-reposition, so a retry must not abort
        # the byte-range fetch it has already started — see ``_seek_response_pending``.
        self._is_buffering = percent < 100
        if self._state not in (PlaybackState.PLAYING, PlaybackState.PAUSED):
            self._set_state(PlaybackState.BUFFERING, "libvlc buffering")
        self.events.publish(BufferingProgress(percent=percent))

    def _on_playing(self, _event: Any) -> None:
        self._set_state(PlaybackState.PLAYING, "libvlc playing")
        # Frames are flowing again, so whatever buffer was being filled has been filled.
        self._is_buffering = False
        self.events.publish(
            ConnectionStateChanged(connected=True, detail="stream connected")
        )
        # ``MediaOpened`` is published here, not in ``_open_now``, because this is the first
        # moment the media is genuinely decoding and its metadata (dimensions, duration) is
        # readable.  It is **one-shot per open**: ``MediaPlayerPlaying`` also fires when
        # resuming from pause, and the UI's handler resets per-session state and re-loads
        # sidecar subtitles — re-running it on every unpause would clear the catalog and
        # re-attach the same sidecars over and over.
        #
        # Without this publication the UI's ``_on_media_opened`` never ran at all: the URL
        # bar stayed on its placeholder, the window title never showed the media name, the
        # reconnect watchdog never armed for the new stream, and — most visibly —
        # ``SubtitleManager.begin_session`` was never called, so ``_current_media_path``
        # stayed ``None`` and **sidecar subtitles were never auto-loaded**.
        if not self._media_opened_published:
            self._media_opened_published = True
            self.events.publish(
                MediaOpened(uri=self._last_uri, media_info=self.media_info)
            )
        # Apply the volume/mute the user chose before an audio output existed, then
        # restore the subtitle delay so synchronisation survives reconnects.
        self._player.audio_set_volume(self._volume)
        if self._muted:
            self._player.audio_set_mute(True)
        self._reapply_subtitle_delay()
        self._flush_pending_seeks()
        self.refresh_tracks()

    def _handle_pending_seek(self) -> None:
        """Apply a resume position once the stream can actually sustain a seek.

        Applying it too early is worse than not applying it.  Measured on the user's CDN (a
        594 MB MKV behind a 302 redirect, ``Accept-Ranges: bytes``): issuing ``set_time``
        the instant the input reported itself seekable — with an empty cache — left the
        player in ``buffering`` at position 0 for over 160 s, i.e. the "Playing" label with
        no picture.  The identical seek issued once playback was established landed in
        5.8 s and the transport advanced past the resume point normally.

        So the gate is not ``is_seekable()`` (true far too early to be trusted) and not the
        ``Playing`` event either (it fires before a network demuxer has any data): the seek
        is deferred until the transport clock has actually advanced, which is the first
        honest evidence that frames are flowing.

        The request is then **kept until the position is observed to have arrived**.  The
        previous version cleared it the moment it had called ``set_time`` and ignored the
        outcome, so a resume seek that did not land left the film running from 00:00 for
        the rest of the session — the reported "playback starts again from 00:00" defect,
        reproduced at 5214 ms of playback: the reopen restored the media but the position
        never came back.
        """
        target = self._pending_seek_ms
        if target <= 0:
            return
        if not self._input_is_live():
            return  # left pending on purpose; a later event retries
        if not self.is_seekable():
            return

        if self._seek_landed(target):
            self._clear_pending_seek()
            self._log.debug("resume position %d ms reached", target)
            return

        now = time.monotonic()
        if self._pending_seek_deadline and now >= self._pending_seek_deadline:
            self._log.warning(
                "could not restore the resume position %d ms within %.0f s; "
                "continuing from the transport position %d ms",
                target,
                _SEEK_GIVE_UP_S,
                self.position_ms,
            )
            self._clear_pending_seek()
            return
        if self._pending_seek_issued_at and now - self._pending_seek_issued_at < _SEEK_RETRY_INTERVAL_S:
            return

        first_attempt = not self._pending_seek_issued_at
        if first_attempt:
            self._pending_seek_deadline = now + _SEEK_GIVE_UP_S
        self._pending_seek_issued_at = now
        # The fractional API is the fallback for a demuxer that ignored ``set_time``, so it is
        # offered on a retry rather than alongside the first attempt.
        self._request_seek(target, allow_position_fallback=not first_attempt)
        # The intent is recorded even before it is confirmed, so a fault during the
        # reposition still recovers to the position the viewer asked for.
        self._last_valid_position_ms = target
        self._reapply_subtitle_delay()
        if self._seek_landed(target):
            # libVLC serviced it synchronously — measured at ~20 ms on the user's CDN — so
            # the request is retired here instead of waiting for the next poller tick.
            self._clear_pending_seek()

    def _clear_pending_seek(self) -> None:
        """Retire the open-time resume request."""
        self._pending_seek_ms = 0
        self._pending_seek_issued_at = 0.0
        self._pending_seek_deadline = 0.0

    def _input_is_live(self) -> bool:
        """Whether the input is genuinely playing — frames flowing, clock advancing.

        The pending seek is held until this is true, because seeking a network stream that
        has not yet produced data wedges it into endless buffering (measured).  The transport
        clock having moved past zero is the one signal that cannot be true too early: the
        demuxer only reports progress once it is decoding, whereas ``is_playing()`` is true
        from the moment libVLC intends to play.

        ``PAUSED`` counts as live.  The arm flag is a running maximum, so it can only be set
        by a stream that has already decoded; a viewer who pauses and then presses Right
        Arrow is asking for a normal seek, and refusing it until they unpause is not a
        behaviour any desktop player has.  ``is_playing()`` is therefore only consulted in the
        PLAYING state — libVLC reports ``False`` for a *paused* player, so requiring it
        unconditionally is what made a seek issued while paused sit in ``_seek_target_ms``
        until playback resumed, at which point the picture jumped.
        """
        if self._state not in (PlaybackState.PLAYING, PlaybackState.PAUSED):
            return False
        if self._state is PlaybackState.PLAYING:
            try:
                if not self._player.is_playing():
                    return False
            except Exception:  # noqa: BLE001 - a backend quirk must not block the seek
                pass
        return self._pending_seek_reached >= self._PENDING_SEEK_ARM_MS

    def _clear_error_nudge(self) -> None:
        """Forget an outstanding in-place re-fetch of a failed input.

        Called when the transport is observed to be producing again (so the attempt worked)
        and when a new media is opened (so the next failure earns a fresh attempt).  Without
        the first, a stream that recovered would leave a stale deadline behind and the *next*
        unrelated error would escalate instantly instead of being given its grace.
        """
        self._error_nudge_at = 0.0
        self._error_nudge_deadline = 0.0

    def _input_is_still_producing(self) -> bool:
        """Whether the transport has demonstrably advanced recently.

        ``MediaPlayerEncounteredError`` is **not** evidence that the input died.  libVLC
        raises it for conditions it then recovers from — a read that failed, a connection
        that ``:http-reconnect`` restored, a demuxer that resynchronised — and the app used
        to answer every one of them by destroying the media and starting the film again.

        Measured on the supplied URL: after the error callback fired at 6034 ms the transport
        clock kept advancing (6034 -> 6868 ms over one second), yet the application tore the
        stream down, spent 6.3 s re-buffering and 2.0 s playing from zero, and only restored
        the position 10.6 s after the error — with the film visibly restarting from 00:00.

        So the clock decides, not the callback.  ``is_playing()`` is a second, cheaper
        signal; note that python-vlc returns ``c_int`` here, which is why the previous
        ``is False`` comparison never fired.
        """
        if time.monotonic() - self._last_clock_advance_at > _CLOCK_LIVENESS_WINDOW_S:
            return False
        try:
            return bool(self._player.is_playing())
        except Exception:  # noqa: BLE001
            return True

    def nudge(self) -> bool:
        """Re-fetch the current byte range without recreating anything.

        The recovery path of last resort used to be a full teardown and reopen, which costs
        a new connection, a full re-buffer and — before the position could be restored —
        several seconds of the film playing from 00:00.  For a progressive HTTP file the
        same effect can be had *in place*: re-issuing ``set_time`` at the current position
        makes the demuxer seek, and ``access_http`` answers a seek by aborting the stalled
        request and issuing a fresh ``Range`` request.  The media, the player, the track
        selection and the subtitle state are all untouched.

        Returns ``True`` when a nudge was issued, so the caller can wait for it instead of
        escalating straight to a destructive recovery.
        """
        if not self._last_uri:
            return False
        if self._state not in (PlaybackState.PLAYING, PlaybackState.BUFFERING):
            return False
        position = self.position_ms
        if position <= 0:
            # Nothing has been produced yet, so there is no byte range to re-fetch — seeking
            # to 0 on a stream that never opened is not a remedy, it is a second way of
            # failing.  A stream that never produced data needs a fresh open, and refusing
            # here is what lets ``_on_encountered_error`` reach the fatal path immediately
            # instead of spending its grace on a no-op.
            self._log.debug("not nudging: the input has not produced a position yet")
            return False
        self._log.info("nudging the input at %d ms instead of reopening", position)
        self._request_seek(position)
        return True

    #: How far the transport clock must have advanced before a deferred resume seek is
    #: considered safe to issue.  Reaching this proves the demuxer is decoding; it is short
    #: enough that the viewer still perceives the resume as immediate.
    _PENDING_SEEK_ARM_MS = 1_500

    def _on_paused(self, _event: Any) -> None:
        self._set_state(PlaybackState.PAUSED, "libvlc paused")

    def _on_stopped(self, _event: Any) -> None:
        self._set_state(PlaybackState.STOPPED, "libvlc stopped")

    def _on_end_reached(self, _event: Any) -> None:
        self._set_state(PlaybackState.ENDED, "libvlc end reached")
        self.events.publish(PlaybackFinished(uri=self._last_uri))

    def _on_encountered_error(self, _event: Any) -> None:
        """Decide whether libVLC's error is actually fatal before declaring one.

        This callback fires for conditions libVLC then recovers from on its own.  Treating
        every one of them as fatal is what produced the reported defect: the state machine
        went to ``ERROR``, the reconnect watchdog destroyed the media and reopened the URL,
        and the viewer watched the film start again from 00:00 for ten seconds.

        Two questions, in order, and each has a cheap answer before the destructive one:

        1. **Is the input still producing?**  If the transport clock has advanced within the
           liveness window and libVLC still considers itself playing, the fault is already
           handled.  Count it, log it, and say nothing to the viewer.
        2. **If not — has an in-place re-fetch been tried?**  libVLC raises this after its own
           ``:http-reconnect`` has already failed, so the session really is in trouble; but
           "in trouble" is not "must be destroyed".  ``nudge()`` re-issues the byte-range
           request, which is the exact remedy for a failed HTTP read and costs no media, no
           player and no re-buffer.  Only when that also fails inside
           ``_ERROR_NUDGE_GRACE_S`` does the session get torn down.

        Measured: without step 2, a CDN refill pause of ~3 s followed by this callback cost
        the whole session — the film was reopened from 00:00 even though the stream was about
        to resume on its own.  With it, the clock came back and nothing was rebuilt.
        """
        now = time.monotonic()
        if self._input_is_still_producing():
            self._transient_errors += 1
            self._clear_error_nudge()
            self._log.warning(
                "libVLC reported a transient error for %s (#%d); the transport is still "
                "advancing at %d ms, so playback continues",
                self._last_uri,
                self._transient_errors,
                self.position_ms,
            )
            return

        if self._error_nudge_deadline:
            if now < self._error_nudge_deadline:
                # The in-place attempt is still inside its grace.
                return
            self._log.warning(
                "the input did not resume within %.0f s of an in-place re-fetch; escalating",
                _ERROR_NUDGE_GRACE_S,
            )
            self._clear_error_nudge()
        elif self.nudge():
            self._error_nudge_at = now
            self._error_nudge_deadline = now + _ERROR_NUDGE_GRACE_S
            self._log.warning(
                "libVLC reported a transport error for %s at %d ms; re-fetching the byte "
                "range in place before reconnecting",
                self._last_uri,
                self.position_ms,
            )
            return

        message = t("error.stream_failed")
        if self._last_uri:
            message = t("error.could_not_play", uri=self._last_uri)
        self._log.error("libVLC encountered an error for %s", self._last_uri)
        self.events.publish(
            PlayerError(
                message=message,
                severity=ErrorSeverity.ERROR,
                category="network",
                detail=t("error.stream_failed_detail"),
                recoverable=True,
            )
        )
        self.events.publish(
            ConnectionStateChanged(connected=False, detail="playback error")
        )
        self._set_state(PlaybackState.ERROR, "libvlc error")

    def _on_length_changed(self, _event: Any) -> None:
        duration = self.duration_ms
        if duration > 0:
            # Recorded here as well as in the poller: this event is the earliest the length
            # is known, and a recovery may follow before the next poll tick.
            self._observed_duration_ms = duration
        self.events.publish(LengthChanged(duration_ms=duration))
        # A resume position is applied by ``_handle_pending_seek``, which needs a seekable
        # stream — and ``is_seekable()`` is false until the demuxer has reported a duration.
        # libVLC announces ``Playing`` as soon as the first frame is decoded, which on a
        # network stream happens *before* that, so the PLAYING callback's attempt is skipped
        # and the saved position would sit in ``_pending_seek_ms`` forever: playback would
        # run from zero while a later ``set_time`` was never issued.  The duration becoming
        # known is exactly the moment the seek becomes possible, so retry here.  This is a
        # no-op for local files (``start-time`` already positioned them and cleared this).
        self._flush_pending_seeks()

    def _on_vout(self, _event: Any) -> None:
        # The video output now exists: dimensions, frame rate and the full track list
        # become readable, and the video handle may need re-binding.
        self._apply_video_handle()
        # The video output appearing proves the active decoder is producing frames, which is
        # a stronger guarantee of a seekable input than the PLAYING event alone (that one
        # can arrive before the demuxer has a duration).  Retrying here is what makes a
        # resume position land on a network stream whose duration is announced late.
        self._flush_pending_seeks()
        self.refresh_tracks()

    def _on_es_changed(self, _event: Any) -> None:
        # A new elementary stream appeared (HLS subtitle playlists announce theirs late).
        self._refresh_tracks_safely()

    def _on_es_selected(self, event: Any) -> None:
        try:
            track_id = int(event.u.es.selected.id)
            track_type = _normalise_track_type(event.u.es.selected.i_type)
        except Exception:  # noqa: BLE001
            return
        if track_type is TrackType.AUDIO:
            self._audio_track_id = track_id
            self.events.publish(AudioTrackChanged(track_id=track_id))
        elif track_type is TrackType.SUBTITLE:
            self._subtitle_track_id = track_id
            self.events.publish(SubtitleTrackChanged(track_id=track_id))

    def _on_audio_volume(self, event: Any) -> None:
        try:
            self._volume = int(event.u.volume)
        except Exception:  # noqa: BLE001
            return
        self.events.publish(VolumeChanged(volume=self._volume))

    def _on_muted(self, _event: Any) -> None:
        self._muted = True
        self.events.publish(MuteChanged(muted=True))

    def _on_unmuted(self, _event: Any) -> None:
        self._muted = False
        self.events.publish(MuteChanged(muted=False))

    # ==================================================================================
    # Poller
    # ==================================================================================
    def _reported_position_ms(self, position_ms: int) -> int:
        """The position the UI should be shown for a transport reading of *position_ms*.

        Normally that is the reading itself.  While a viewer seek is outstanding *and has
        been handed to libVLC*, it is the requested target instead: the transport keeps
        reporting where the demuxer still is until the reposition completes, and republishing
        that reading is what made the timeline jump backwards after a forward seek and then
        forwards again once the new byte range arrived.  The target is the viewer's intent,
        and it is the only value that cannot be stale.

        The target stops being reported the moment the request is retired — on landing, on
        giving up, or on a superseding request (all of which go through ``_complete_seek`` or
        reset ``_seek_issued_at``) — so the real reading takes over again and a seek that
        never lands is corrected rather than papered over.
        """
        target = self._seek_target_ms
        if target is not None and self._seek_issued_at:
            return target
        return position_ms

    def _poll_loop(self) -> None:
        """Sample transport state at a steady rate and publish only changes.

        This exists so the UI's seek bar advances smoothly regardless of libVLC's callback
        cadence, and so statistics (which are comparatively expensive) are refreshed on a
        slower schedule than the position.
        """
        last_position = -1
        last_reported = -1
        last_duration = -1
        last_stats = 0.0

        while not self._poller_stop.wait(_POLL_INTERVAL_S):
            try:
                if self._state in (
                    PlaybackState.IDLE,
                    PlaybackState.STOPPED,
                    PlaybackState.ENDED,
                    PlaybackState.ERROR,
                ):
                    continue

                duration = self.duration_ms
                position = self.position_ms
                if duration > 0:
                    # Remembered across the stop that a recovery performs, so the reopen can
                    # still tell a finite resource from a live feed — see
                    # ``_resource_is_finite``.
                    self._observed_duration_ms = duration

                # A deferred seek waits for the transport clock to advance, and this loop is
                # the only thing that observes it.  Retrying here is what lands the position
                # on a network stream: it is issued at the first tick where the demuxer has
                # demonstrably produced data, instead of being fired at open time (when it
                # wedges the input into permanent buffering — measured).
                #
                # The clock is recorded on *every* tick rather than only while a resume is
                # outstanding, because a viewer's seek needs the same evidence of decoding
                # before it may be issued.  ``_last_valid_position_ms`` keeps the newest
                # position libVLC has genuinely produced; it is what a recovery restores when
                # the input dies and ``get_time()`` starts reporting 0.
                self._pending_seek_reached = max(self._pending_seek_reached, position)
                if position != last_position:
                    last_position = position
                    # The transport moved: the input is alive.  This timestamp is the
                    # evidence ``_input_is_still_producing`` uses to tell a transient libVLC
                    # error from a fatal one.  Any change counts, including the jump a
                    # backward seek produces.
                    self._last_clock_advance_at = time.monotonic()
                    # The input is producing again, so any in-place re-fetch of a failed
                    # input has done its job and the next failure earns a fresh attempt — and
                    # nothing is still waiting on a buffer.
                    self._clear_error_nudge()
                    self._is_buffering = False
                if (
                    position > 0
                    and self._state is PlaybackState.PLAYING
                    and self._seek_target_ms is None
                ):
                    # Not while a viewer seek is outstanding: ``_issue_seek`` has already
                    # pinned this to the requested position, and the transport keeps reporting
                    # where the demuxer still *is* until the reposition completes.  Trusting
                    # that reading would make a recovery restore the position the viewer
                    # seeked away from.
                    self._last_valid_position_ms = position
                if self._pending_seek_ms > 0 or self._seek_target_ms is not None:
                    self._flush_pending_seeks()

                if duration != last_duration:
                    last_duration = duration
                    self.events.publish(LengthChanged(duration_ms=duration))

                reported = self._reported_position_ms(position)
                if reported != last_reported:
                    last_reported = reported
                    progress = (reported / duration) if duration > 0 else 0.0
                    self.events.publish(
                        PositionChanged(
                            position_ms=reported,
                            duration_ms=duration,
                            progress=max(0.0, min(1.0, progress)),
                        )
                    )

                # Volume and mute are not polled: libVLC reports its own default before an
                # audio output exists, which would fight the user's setting.  The
                # MediaPlayerAudioVolume / Muted / Unmuted events carry external changes.
                now = time.monotonic()
                if now - last_stats >= _STATS_INTERVAL_S and self._state is PlaybackState.PLAYING:
                    last_stats = now
                    self._collect_stats(self._media_info)
            except Exception:  # noqa: BLE001 - the poller must never die
                self._log.exception("poller iteration failed")

    # ==================================================================================
    # Reconnect support
    # ==================================================================================
    @property
    def last_uri(self) -> str:
        """The most recently opened URI, used by the reconnect watchdog."""
        return self._last_uri

    @property
    def last_start_position_ms(self) -> int:
        """The resume position requested when the current media was opened."""
        return self._last_start_position_ms

    @property
    def recovery_position_ms(self) -> int:
        """The position a recovery restores: where the viewer actually was.

        ``position_ms`` is the wrong answer here.  After an input failure libVLC reports the
        position of the stream it has just dropped — ``0`` — so reading the live clock is
        exactly how a recoverable fault became "the film starts again from the beginning".
        :attr:`_last_valid_position_ms` is the newest position the transport clock genuinely
        produced, so it survives the failure.

        Liveness is decided by the *transport kind*, never by the duration: a duration of 0
        is also what a stream reports while it is in trouble, and the old check treated that
        as "live" and therefore "start from 0".
        """
        if not self._last_uri or classify_stream(self._last_uri).is_streaming:
            return 0
        return max(0, self._last_valid_position_ms or self._last_start_position_ms)

    def reopen(self, *, start_position_ms: int | None = None) -> None:
        """Re-open the last URI, preserving position, volume, mute and subtitle delay.

        Used by the reconnect watchdog.  Position is deliberately *not* preserved for live
        streams — resuming a live stream at an old timestamp is meaningless and would show
        stale content.
        """
        if not self._last_uri:
            return
        # Queued like every other media command, so a watchdog-initiated reopen can never
        # interleave with a GUI-initiated open/stop/seek inside libVLC.
        self._post_command(self._reopen_now, start_position_ms)

    def _reopen_now(self, start_position_ms: int | None) -> None:
        """Re-open the last URI at a position worth returning to.

        ``start_position_ms=None`` means "restore where the viewer was", resolved through
        :attr:`recovery_position_ms` rather than through the live transport clock.  The
        previous implementation asked two questions that both answer ``0`` during a failure
        — ``is_live`` (``duration_ms <= 0``, and the duration reads 0 when the input is in
        trouble) and ``position_ms`` (likewise) — and that is how a recoverable fault became a
        restart from the beginning.
        """
        resume = (
            self.recovery_position_ms
            if start_position_ms is None
            else max(0, int(start_position_ms))
        )

        saved_delay = self._subtitle_delay_ms
        self._log.info("reopening %s at %d ms", self._last_uri, resume)
        self._player.stop()
        # Posted directly rather than through ``open()`` so the viewer's subtitle offset can
        # travel *with* the open.  Restoring it after this call is too late: ``_open_now``
        # runs later on this same thread and would reset it to zero.
        self._post_command(
            self._open_now,
            self._last_uri,
            autoplay=True,
            start_position_ms=resume,
            subtitle_delay_ms=saved_delay,
        )

    def mark_reconnecting(self, attempt: int, max_attempts: int, detail: str = "") -> None:
        """Publish a reconnect notification so the UI can show it."""
        self._set_state(PlaybackState.RECONNECTING, f"attempt {attempt}")
        self.events.publish(
            ConnectionStateChanged(
                connected=False,
                reconnecting=True,
                attempt=attempt,
                max_attempts=max_attempts,
                detail=detail,
            )
        )

    def mark_connection_failed(self, detail: str = "") -> None:
        """Publish a terminal connection failure."""
        self.events.publish(
            ConnectionStateChanged(connected=False, reconnecting=False, detail=detail)
        )

    # ==================================================================================
    # Teardown
    # ==================================================================================
    def shutdown(self) -> None:
        """Release every native resource.  Safe to call more than once.

        Every blocking libVLC call happens on the command thread, never on the caller's:
        this method is reached from ``MainWindow.closeEvent``, i.e. the GUI thread, and
        ``MediaPlayer.stop()`` joins libVLC's demuxer thread — which on a stalled network
        stream blocks for the full network timeout.  Doing that inline is the "application
        is not responding" dialog the user sees when closing the window during playback.
        ``_stop_now`` is the queued counterpart, so the stop is *requested* here and only
        awaited with a bound.
        """
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        self._log.info("shutting down libVLC backend")

        self._poller_stop.set()
        if self._poller.is_alive():
            self._poller.join(timeout=2.0)

        # Ask the command thread to stop the player, then drain the queue.  The sentinel is
        # queued *after* the stop request, so the worker performs the stop before exiting.
        # A stalled stream can still exceed the join budget; the window must not wait for it,
        # so this is bounded and the native release below proceeds regardless.
        try:
            self._command_queue.put_nowait((self._stop_now, (), {}, None))
            self._command_queue.put_nowait(None)
            if self._command_thread.is_alive():
                self._command_thread.join(timeout=3.0)
        except Exception:  # noqa: BLE001
            pass

        # Stop publishing before tearing the native objects down, so a callback firing
        # mid-teardown cannot reach a half-destroyed subscriber.
        self.events.enabled = False
        self._detach_events()
        # ``release`` interrupts whatever the input thread is still doing, so a stop that
        # outlived the join budget is still cleaned up here.
        try:
            self._player.release()
        except Exception:  # noqa: BLE001
            pass
        if self._media is not None:
            try:
                self._media.release()
            except Exception:  # noqa: BLE001
                pass
            self._media = None
        try:
            self._instance.release()
        except Exception:  # noqa: BLE001
            pass
        self.events.clear()
        self._state = PlaybackState.IDLE
