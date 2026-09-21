"""The main window: central orchestrator that wires every widget to the player layer."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QAbstractNativeEventFilter,
    QEvent,
    QPoint,
    QRect,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QPalette,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QVBoxLayout,
    QWidget,
    QDialog,
)

from LiveStreamer.config.manager import ConfigManager
from LiveStreamer.player.controls import PlaybackController
from LiveStreamer.player.engine import PlayerError
from LiveStreamer.player.qt_bridge import QtEventBridge
from LiveStreamer.player.state import PlaybackState
from LiveStreamer.player.watchdog import ReconnectWatchdog
from LiveStreamer.services.resume_service import ResumePoint, ResumeService
from LiveStreamer.subtitles.manager import SubtitleManager
from LiveStreamer.ui.dialogs.about_dialog import AboutDialog
from LiveStreamer.ui.dialogs.error_dialog import ErrorDialog
from LiveStreamer.i18n import language_label, normalise_language, set_language, t
from LiveStreamer.i18n import get_language
from LiveStreamer.ui.dialogs.settings_dialog import SettingsDialog
from LiveStreamer.ui.themes.theme_manager import ThemeManager
from LiveStreamer.ui.widgets.common import (
    apply_layout_direction,
    refresh_language,
    refresh_theme,
)
from LiveStreamer.ui.widgets.control_bar import ControlBar
from LiveStreamer.ui.widgets.empty_state import EmptyStateOverlay
from LiveStreamer.ui.widgets.info_panel import InfoPanel
from LiveStreamer.ui.widgets.resume_prompt import ResumePrompt
from LiveStreamer.ui.widgets.status_bar import StatusBar
from LiveStreamer.ui.widgets.toast import ToastManager
from LiveStreamer.ui.widgets.url_bar import UrlBar
from LiveStreamer.ui.widgets.video_card import VideoCard
from LiveStreamer.ui.widgets.video_surface import VideoContainer
from LiveStreamer.ui import icons
from LiveStreamer.ui import win32_window
from LiveStreamer.ui.workers import TaskRunner

__all__ = ["MainWindow"]

logger = logging.getLogger(__name__)

#: Inset between the controller overlay and the video container's edges.
#: Must match VideoContainer._position_overlays.
_OVERLAY_INSET = 8

#: Physical-pixel width of the resize zones Windows sees via ``WM_NCHITTEST``.
#: Generous enough to grab comfortably at any DPI scale.
_RESIZE_BORDER_PX = 8

#: How long the fullscreen controller stays up after the last user interaction.
_CONTROLLER_IDLE_MS = 3_000

#: Fullscreen cursor-watchdog cadence, in milliseconds.  Sampling the physical cursor
#: position is the only reveal trigger that works no matter which HWND consumed the
#: mouse move; 80 ms is imperceptibly responsive and costs one ``GetCursorPos`` call.
_CURSOR_WATCH_MS = 80


class _FramelessResizeFilter(QAbstractNativeEventFilter):
    """Thread-level native filter that answers ``WM_NCHITTEST`` for the border strip.

    Diagnosed on the real HWND: Qt's window proc answers ``WM_NCHITTEST`` itself and
    never forwards it to ``QWidget.nativeEvent`` — and the native child HWNDs (video
    surface, container bars) cover the entire window, so the top level was never
    consulted at all.  This filter sees **every** message of the thread before Qt's
    handling, for every HWND, which is the only reliable interception point.

    For the top-level HWND it returns the computed ``HT*`` code (Windows then shows
    the resize cursor and drives the whole drag).  For a native child HWND over the
    strip it returns ``HTTRANSPARENT`` so Windows re-runs the hit test against the
    window underneath — the top level — which this filter then answers.
    """

    def __init__(self, window: "MainWindow") -> None:
        super().__init__()
        self._window = window

    def nativeEventFilter(
        self, eventType: Any, message: Any
    ) -> tuple[bool, int]:  # noqa: N802 - Qt naming
        window = self._window
        if (
            not win32_window.is_windows
            or eventType != b"windows_generic_MSG"
            or message is None
            or window._hwnd == 0
        ):
            return False, 0
        try:
            msg = ctypes.cast(
                int(message), ctypes.POINTER(ctypes.wintypes.MSG)
            ).contents
        except (ValueError, OSError, TypeError):  # pragma: no cover - defensive
            return False, 0
        if msg.message != win32_window.WM_NCHITTEST:
            return False, 0

        msg_hwnd = (
            msg.hWnd.value
            if isinstance(msg.hWnd, ctypes._SimpleCData)
            else int(msg.hWnd or 0)
        )
        # Only messages inside our top-level window's HWND tree; anything else
        # (other windows, tooltips, menus) passes through untouched.
        if win32_window.root_hwnd(msg_hwnd) != window._hwnd:
            return False, 0

        x = ctypes.c_long(msg.lParam & 0xFFFF).value
        y = ctypes.c_long((msg.lParam >> 16) & 0xFFFF).value
        # Sign-extend 16-bit fields (multi-monitor negative coordinates).
        if x >= 32768:
            x -= 65536
        if y >= 32768:
            y -= 65536
        result = window._hit_test(x, y)
        if result is None:
            return False, 0  # not on the strip: default HTCLIENT behaviour
        if msg_hwnd == window._hwnd:
            return True, result
        # A native child covers the strip: fall through to the top level.
        return True, win32_window.HTTRANSPARENT


class MainWindow(QMainWindow):
    """The primary application window.

    Parameters
    ----------
    controller:
        The playback controller that owns the engine.
    subtitle_manager:
        Subtitle orchestration for the current session.
    theme_manager:
        Applies themes and notifies widgets of palette changes.
    config_manager:
        The process-wide configuration manager.
    task_runner:
        Background task runner for I/O operations.
    bridge:
        Qt event bridge that forwards player events to the GUI thread.
    watchdog:
        Automatic reconnect watchdog for unreliable streams.
    """

    #: ``(level, message)`` posted from **any** thread and shown as a toast on the GUI thread.
    #:
    #: This exists because notification callbacks reach the window from background workers:
    #: ``SubtitleManager.auto_load_sidecars`` runs on the task runner and reports success or
    #: failure through its ``on_notice`` callback, and the reconnect watchdog runs on its own
    #: thread.  A toast is a ``QWidget``, so touching it off the GUI thread is undefined
    #: behaviour — measured as a hard deadlock inside ``Toast.dismiss_now`` on the third
    #: consecutive open of the same media, which left the application frozen.
    #:
    #: Emitting a signal is the thread-safe way to cross that boundary: the receiver lives on
    #: the GUI thread, so Qt delivers the call through the GUI event loop (queued connection)
    #: no matter which thread emitted it.
    notice_posted = Signal(str, str)

    def __init__(
        self,
        controller: PlaybackController,
        subtitle_manager: SubtitleManager,
        theme_manager: ThemeManager,
        config_manager: ConfigManager,
        task_runner: TaskRunner,
        bridge: QtEventBridge,
        watchdog: ReconnectWatchdog,
        resume_service: ResumeService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        # Adopt the remembered language *before* the first widget exists, so the opening
        # frame is already correct instead of being built in English and translated a
        # moment later.  The direction is applied after ``_build_ui`` because there is
        # nothing to mirror until the tree exists.
        set_language(config_manager.application.ui.language)
        self.setWindowTitle(t("window.title"))
        self.setMinimumSize(900, 600)
        self.resize(1280, 720)
        # Frameless by design: the app header is the title bar (drag, window controls),
        # edges/corners resize natively via the thread-level hit-test filter.
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)

        self._controller = controller
        self._subtitle_manager = subtitle_manager
        self._theme_manager = theme_manager
        self._config = config_manager
        self._task_runner = task_runner
        self._bridge = bridge
        self._watchdog = watchdog
        self._resume = resume_service

        self._is_fullscreen = False
        self._controls_visible = True
        self._was_maximized = False
        self._scrubbing = False
        self._awaiting_open_uri: str | None = None
        self._cursor_idle = False
        #: The open request whose resume prompt is currently on screen, or ``None``.
        #: Holding the URI (or a ``None`` start position) is what makes "Continue" and
        #: "Restart" unambiguous: the answer always belongs to the media the prompt named.
        self._resume_pending: str | None = None

        # Wire the playlist change callback so navigation buttons stay accurate.
        self._controller._on_playlist_change = self._update_navigation_buttons

        self._build_ui()
        self._wire_events()
        self._setup_shortcuts()
        self._apply_theme()
        # Persian and Arabic read right-to-left: mirror the whole layout once the widget
        # tree exists.  Widgets that must stay left-to-right (URLs, timecodes, numeric
        # readouts) have already opted out with ``pin_left_to_right``.
        apply_layout_direction(self)

        # Fullscreen cursor auto-hide: one simple 4-second inactivity timer.  It owns
        # ONLY the cursor shape and never touches video geometry.
        self._cursor_idle_timer = QTimer(self)
        self._cursor_idle_timer.setSingleShot(True)
        self._cursor_idle_timer.setInterval(4_000)
        self._cursor_idle_timer.timeout.connect(self._hide_cursor_if_fullscreen)

        # Fullscreen controller auto-hide: a single-shot countdown re-armed by every user
        # interaction.  On expiry the controller hides *only* if the cursor is off it, so
        # hovering the controller or having a menu open can never yank it away.
        self._controller_hide_timer = QTimer(self)
        self._controller_hide_timer.setSingleShot(True)
        self._controller_hide_timer.setInterval(_CONTROLLER_IDLE_MS)
        self._controller_hide_timer.timeout.connect(self._auto_hide_controls)

        # Fullscreen cursor watchdog.  Revealing the controller must NOT depend on a Qt
        # mouse-move reaching a widget, because over the video the event is consumed by
        # libVLC's native child HWND, over the controller by the overlay's own HWND, and
        # over the letterbox bars by the container (which has no mouse tracking) — so the
        # move never arrives.  Reading the *physical* cursor position is immune to all of
        # it.  The poll only reads one value and toggles overlay visibility; it never
        # touches window or video geometry.
        self._cursor_watch_timer = QTimer(self)
        self._cursor_watch_timer.setInterval(_CURSOR_WATCH_MS)
        self._cursor_watch_timer.timeout.connect(self._poll_fullscreen_cursor)
        self._last_cursor_pos = QCursor.pos()

        QApplication.instance().installEventFilter(self)
        # The resize hit-test filter must be installed *before* the window is shown
        # so WM_NCHITTEST is answered from the first painted frame.
        self._resize_filter = _FramelessResizeFilter(self)
        QApplication.instance().installNativeEventFilter(self._resize_filter)

        self._update_navigation_buttons()
        self.setAcceptDrops(True)
        self._resize_frame_applied = False
        self._initial_focus_applied = False
        # Cached top-level HWND.  ``nativeEvent`` must NEVER call ``winId()``:
        # ``WM_NCCALCSIZE`` arrives *during* ``CreateWindowEx``, and ``winId()``
        # re-enters Qt's window-creation code at that moment, which makes
        # ``CreateWindowEx`` fail with "The parameter is incorrect." in a loop.
        self._hwnd: int = 0

        # Empty state over the video area until the first stream loads.
        self.video_container.set_empty_state(self._empty_state)
        self.video_container.set_empty(True)

    # -------------------------------------------------------------------------
    # UI construction
    # -------------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.url_bar = UrlBar(self)
        self.video_container = VideoContainer(self)
        self.control_bar = ControlBar(self)
        self.status_bar = StatusBar(self)
        self.info_panel = InfoPanel(self)
        self.toast_manager = ToastManager(self, duration_ms=3200)
        # Keep notifications clear of the control bar whenever it is visible, in windowed
        # and in fullscreen mode alike.
        self.toast_manager.bottom_inset = self._toast_bottom_inset
        # Route every posted notice through the GUI thread.  See ``notice_posted`` for why
        # this indirection is mandatory rather than stylistic.
        self.notice_posted.connect(self._show_notice)

        # The "continue watching?" card.  A top-level Tool window rather than a child of
        # the video container, for the same reason the toasts are: a Qt child widget placed
        # over libVLC's native render surface is painted *behind* it.  Being a top-level
        # window also means it takes part in no layout, so showing or hiding it cannot
        # resize, move or re-fit the video, and it composites its translucent glass
        # background correctly.
        self.resume_prompt = ResumePrompt(self)
        self.resume_prompt.continue_clicked.connect(self._on_resume_continue)
        self.resume_prompt.restart_clicked.connect(self._on_resume_restart)

        # The empty state paints on the video container's letterbox area (see the module
        # docstring of empty_state.py for why it must paint, not be a child widget).
        self._empty_state = EmptyStateOverlay(self.video_container)

        # Right side: url bar, video + info, status bar.  The control bar is NOT in this
        # layout — it is a floating overlay child of the video container (see below), so
        # its visibility can never change the video's geometry.
        right = QWidget(self)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        right_layout.addWidget(self.url_bar)

        video_row = QWidget(right)
        video_layout = QHBoxLayout(video_row)
        video_layout.setContentsMargins(0, 0, 0, 0)
        video_layout.setSpacing(0)
        # The video sits inside a rounded card so the player area reads as a deliberate
        # component instead of a bare rectangle butted against the window edges.  The card
        # is pure chrome: it adds a frame *around* the container and never participates in
        # the aspect-ratio or resize arithmetic, which stays entirely inside VideoContainer.
        self.video_card = VideoCard(self.video_container, video_row)
        video_layout.addWidget(self.video_card, 1)
        video_layout.addWidget(self.info_panel)
        right_layout.addWidget(video_row, 1)
        right_layout.addWidget(self.status_bar)

        self.setCentralWidget(right)

        # The media controller floats ON TOP of the video.  It is a child of the video
        # container, positioned manually — never a layout member of anything that
        # determines the video's available area.
        self.video_container.add_overlay(self.control_bar)
        # …and the controller is smoked glass: a translucent native backdrop window behind
        # it supplies the tint the video shows through, because a Qt child window cannot
        # composite over libVLC's own surface.
        self.video_container.add_glass_backdrop(
            self.control_bar,
            colour=self._theme_manager.palette.control_glass,
            opacity=self._theme_manager.palette.control_glass_opacity,
            radius=self._theme_manager.palette.radius_large,
        )

        # Initial visibility
        self.info_panel.setVisible(False)
        self.control_bar.set_media_loaded(False)
        self.url_bar.set_media_loaded(False)
        self.url_bar.set_language(self._config.application.ui.language)
        self._controls_visible = True
        self._sync_maximize_button()   # config may restore a maximized window

    # -------------------------------------------------------------------------
    # Event wiring
    # -------------------------------------------------------------------------
    def _wire_events(self) -> None:
        # Bridge -> UI
        self._bridge.state_changed.connect(self._on_state_changed)
        self._bridge.position_changed.connect(self._on_position_changed)
        self._bridge.length_changed.connect(self._on_length_changed)
        self._bridge.tracks_discovered.connect(self._on_tracks_discovered)
        self._bridge.buffering.connect(self._on_buffering)
        self._bridge.media_opened.connect(self._on_media_opened)
        self._bridge.playback_finished.connect(self._on_playback_finished)
        self._bridge.player_error.connect(self._on_player_error)
        self._bridge.connection_state_changed.connect(self._on_connection_state_changed)
        self._bridge.volume_changed.connect(self._on_volume_changed)
        self._bridge.mute_changed.connect(self._on_mute_changed)
        self._bridge.rate_changed.connect(self._on_rate_changed)
        self._bridge.subtitle_track_changed.connect(self._on_subtitle_track_changed)
        self._bridge.subtitle_delay_changed.connect(self._on_subtitle_delay_changed)
        self._bridge.snapshot_taken.connect(self._on_snapshot_taken)

        # Widget -> actions
        self.url_bar.load_requested.connect(self._load_url)
        self.url_bar.stop_requested.connect(self._stop)
        self.url_bar.browse_requested.connect(self._browse_file)
        self.url_bar.settings_requested.connect(self._open_settings)
        self.url_bar.language_changed.connect(self._set_language)
        self.url_bar.minimize_requested.connect(self.showMinimized)
        self.url_bar.toggle_maximize_requested.connect(self._toggle_maximized)
        self.url_bar.close_requested.connect(self.close)

        self.control_bar.play_pause_clicked.connect(self._controller.toggle_pause)
        self.control_bar.stop_clicked.connect(self._stop)
        self.control_bar.previous_clicked.connect(self._play_previous)
        self.control_bar.next_clicked.connect(self._play_next)
        self.control_bar.reload_clicked.connect(self._controller.reload)
        self.control_bar.seek_requested.connect(self._controller.seek_to)
        self.control_bar.skip_backward_clicked.connect(self._controller.skip_backward)
        self.control_bar.skip_forward_clicked.connect(self._controller.skip_forward)
        self.control_bar.volume_changed.connect(self._controller.set_volume)
        self.control_bar.mute_toggled.connect(self._controller.toggle_mute)
        self.control_bar.audio_menu_requested.connect(self._show_audio_menu)
        self.control_bar.subtitle_menu_requested.connect(self._show_subtitle_menu)
        self.control_bar.speed_menu_requested.connect(self._show_speed_menu)
        self.control_bar.aspect_menu_requested.connect(self._show_aspect_menu)
        self.control_bar.screenshot_clicked.connect(self._take_screenshot)
        self.control_bar.info_toggled.connect(self._toggle_info_panel)
        self.control_bar.fullscreen_toggled.connect(self._toggle_fullscreen)

        # Clicking the picture dismisses a pending resume offer rather than toggling pause:
        # nothing is playing yet while the card is up, so a stray pause-toggle would just
        # race the answer the viewer is about to give.
        self.video_container.surface.clicked.connect(self._on_video_clicked)
        self.video_container.surface.double_clicked.connect(self._toggle_fullscreen)
        self.video_container.surface.wheel_scrolled.connect(self._on_video_wheel)
        self.video_container.surface.mouse_moved.connect(self._on_video_mouse_move)
        self.video_container.resized.connect(self._on_video_resized)

        # While the user drags the timeline, engine position updates would fight the
        # handle; suppression makes the drag feel directly manipulable.
        self.control_bar.seek_slider.scrub_started.connect(self._on_scrub_started)
        self.control_bar.seek_slider.scrub_finished.connect(self._on_scrub_finished)

        self._theme_manager.theme_changed.connect(self._on_theme_changed)

    # -------------------------------------------------------------------------
    # Shortcuts
    # -------------------------------------------------------------------------
    def _setup_shortcuts(self) -> None:
        """Install the global shortcuts.

        ``Space`` deserves a comment: the obvious ``QShortcut("Space")`` fires *in addition
        to* a focused button consuming the same key, so pressing Space with the play button
        focused would toggle pause twice.  Grabbing the key with a shortcut context on the
        window, and having the play button itself not take ``StrongFocus`` on Space, avoids
        the double-fire while keeping the button clickable.
        """
        bindings: list[tuple[QKeySequence, Any]] = [
            (QKeySequence.StandardKey.Open, self._browse_file),
            (QKeySequence("Space"), self._controller.toggle_pause),
            (QKeySequence("F"), self._toggle_fullscreen),
            (QKeySequence("Escape"), self._escape_pressed),
            (QKeySequence("M"), self._controller.toggle_mute),
            (QKeySequence("S"), self._take_screenshot),
            (QKeySequence("V"), self._subtitle_manager.toggle),
            (QKeySequence("G"), lambda: self._subtitle_manager.nudge_delay(-500)),
            (QKeySequence("H"), lambda: self._subtitle_manager.nudge_delay(500)),
            (QKeySequence("Ctrl+,"), self._open_settings),
            (QKeySequence("Ctrl+O"), self._browse_file),
            (QKeySequence("Ctrl+L"), self.url_bar.focus_input),
            (QKeySequence("Up"), lambda: self._controller.volume_up(5)),
            (QKeySequence("Down"), lambda: self._controller.volume_down(5)),
            (QKeySequence("Left"), lambda: self._controller.seek_relative(-10_000)),
            (QKeySequence("Right"), lambda: self._controller.seek_relative(10_000)),
            (QKeySequence("Shift+Left"), lambda: self._controller.jump_backward()),
            (QKeySequence("Shift+Right"), lambda: self._controller.jump_forward()),
            (QKeySequence("Ctrl+Q"), self.close),
        ]
        for seq, slot in bindings:
            sc = QShortcut(seq, self)
            sc.activated.connect(slot)

    # -------------------------------------------------------------------------
    # Theme
    # -------------------------------------------------------------------------
    def _apply_theme(self) -> None:
        theme = self._config.application.ui.theme
        accent = self._config.application.ui.accent_color or None
        palette = self._theme_manager.apply(theme, accent=accent)
        # The main window is frameless, so this is not a title-bar icon — but the taskbar,
        # the Alt-Tab switcher and every dialog inherit it, and without it they fall back
        # to the generic Windows placeholder glyph.
        window_icon = icons.app_icon(palette.accent)
        self.setWindowIcon(window_icon)
        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(window_icon)

    def _on_theme_changed(self, palette: Any) -> None:
        """Push the newly active palette down to every custom-painted widget.

        The palette has to be forwarded: icons, the timeline, the empty state and the video
        frame are rendered pixmaps and hand-drawn pixels, none of which follow a stylesheet.
        """
        refresh_theme(self, palette)

    # -------------------------------------------------------------------------
    # Playback actions
    # -------------------------------------------------------------------------
    def _load_url(self, url: str) -> None:
        """Open a stream, showing a connecting state and a friendly error on failure.

        ``controller.open`` is non-blocking (the engine hands the URI to libVLC and returns),
        so it is safe on the GUI thread; the "Connecting…" state is cleared by the engine's
        own state events rather than a timer guess.

        Before opening, the resume history is consulted.  When the media has a position
        worth resuming from, the request is *held* and the "continue watching?" card is
        shown instead: nothing is opened, nothing is played, and the answer decides whether
        that open starts at the remembered position or at zero.
        """
        # A new request supersedes whatever offer was on screen.  Clearing first also
        # means the card can never end up pointing at the media of an earlier request.
        self._dismiss_resume_prompt()

        if self._offer_resume(url):
            return

        self._start_open(url)

    def _open_now(self, url: str) -> None:
        """Open *url* immediately, with no resume offer — for playlist navigation.

        Advancing through a playlist is a deliberate "keep going" action; interrupting
        every item with a prompt would make it unusable.
        """
        self._dismiss_resume_prompt()
        self._start_open(url, start_position_ms=0)

    def _start_open(self, url: str, *, start_position_ms: int = 0) -> None:
        """Hand *url* to the controller and enter the connecting state."""
        self.url_bar.set_loading(True)
        self.status_bar.set_message(t("message.connecting"))
        # ``open`` is now fire-and-forget on the player's command thread (a GUI-thread
        # open can block inside libVLC on a stalled source).  Failures surface as
        # PlayerError events; mark the pending open so the error handler knows to show
        # the friendly dialog for a *user-initiated* open.
        self._awaiting_open_uri = url
        try:
            if start_position_ms > 0:
                self._controller.open(url, start_position_ms=start_position_ms)
            else:
                self._controller.open(url)
        except PlayerError as exc:
            self._show_playback_error(exc.message, exc.detail)
            self._awaiting_open_uri = None
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to the user
            logger.exception("unexpected failure opening %s", url)
            self._show_playback_error(
                t("message.unable_to_play"), f"{type(exc).__name__}: {exc}"
            )
            self._awaiting_open_uri = None
        finally:
            # Reset unconditionally: a failed open must never leave the button stuck on
            # "Loading…".  The engine's MediaOpened event re-enters the playing flow.
            self.url_bar.set_loading(False)

    # -------------------------------------------------------------------------
    # Resume playback ("continue watching?")
    # -------------------------------------------------------------------------
    def _offer_resume(self, url: str) -> bool:
        """Show the resume card for *url* if it has a position worth resuming from.

        Returns ``True`` when the open was *deferred* to the card, in which case the caller
        must do nothing else.  Returning ``False`` means the media has no usable history
        (never watched, already finished, barely started, storage unavailable) and the open
        should proceed normally — which is also the behaviour when the feature is disabled.
        """
        service = self._resume
        if service is None or not service.enabled:
            return False

        point: ResumePoint | None = service.resume_point_for(url)
        if point is None:
            return False

        self._resume_pending = url
        self.resume_prompt.apply_palette(self._active_palette())
        self.resume_prompt.show_for(
            point.position_ms, point.duration_ms, self._resume_anchor_rect()
        )
        logger.debug(
            "offering to resume %s from %d ms", url, point.position_ms
        )
        return True

    def _active_palette(self):
        """The palette the chrome is currently painted with."""
        from LiveStreamer.ui.widgets.common import palette as _palette

        return _palette()

    def _resume_anchor_rect(self) -> QRect:
        """The video area, in global coordinates, for the card to centre itself over.

        Deliberately derived from the *container* (which exists before any media does)
        rather than from the video surface's letterboxed viewport: on the very first open
        the source resolution is not known yet, so a viewport-based rectangle would collapse
        to an arbitrary box.  Nothing here is written back into any geometry — the value is
        only used to place a top-level window.
        """
        container = self.video_container
        top_left = container.mapToGlobal(QPoint(0, 0))
        return QRect(top_left, container.size())

    def _on_resume_continue(self) -> None:
        """Resume at the remembered position."""
        self._consume_resume_prompt()
        url = self._resume_pending
        if not url:
            return
        self._resume_pending = None
        # No toast: the picture jumping to the remembered position *is* the confirmation,
        # and a notification over the opening frames would only be in the way.
        self._start_open(url, start_position_ms=self.resume_prompt.position_ms)

    def _on_resume_restart(self) -> None:
        """Start from the beginning and forget the old position."""
        self._consume_resume_prompt()
        url = self._resume_pending
        if not url:
            return
        self._resume_pending = None
        if self._resume is not None:
            # The viewer has explicitly said "not that position": drop it, or the very
            # next open would offer the same stale point again.
            self._resume.discard(url)
        self._start_open(url, start_position_ms=0)

    def _consume_resume_prompt(self) -> None:
        """Record the answer for the prompt that is on screen, if any."""
        if self.resume_prompt.isVisible():
            self.resume_prompt.dismiss_now()

    def _dismiss_resume_prompt(self) -> None:
        """Cancel a deferred open (Esc, a new URL, closing the media)."""
        if self._resume_pending is not None:
            logger.debug("resume offer for %s dismissed without an answer", self._resume_pending)
            self._resume_pending = None
        self.resume_prompt.dismiss_now()

    def _show_playback_error(self, message: str, detail: str = "") -> None:
        """Present a playback failure through the friendly error dialog.

        Raw exception text never reaches the user; the technical detail stays one
        "Copy error details" click away for a bug report, and the log always has the rest.
        """
        logger.error("playback error surfaced to the UI: %s (%s)", message, detail)
        dialog = ErrorDialog(
            title="error_dialog.title",
            message=message,
            detail=detail,
            on_retry=lambda: self._retry_last_uri(),
            parent=self,
        )
        dialog.exec()

    def _retry_last_uri(self) -> None:
        """Reload the most recent stream, used by the error dialog's Retry button."""
        uri = self._controller.current_uri or self.url_bar.current_url()
        if uri:
            self._load_url(uri)
        else:
            self.toast_manager.info(t("message.nothing_to_retry"))

    def _play_previous(self) -> None:
        if not self._controller.previous_item():
            self.toast_manager.info(t("message.playlist_start"))

    def _play_next(self) -> None:
        if not self._controller.next_item():
            self.toast_manager.info(t("message.playlist_end"))

    def _stop(self) -> None:
        self._controller.stop()

    def _set_language(self, code: str) -> None:
        """Switch the interface language at runtime.

        The header selector and the settings dialog both funnel through here.  The choice
        is applied to the live window immediately — no restart, no dialog rebuild — and
        remembered in the configuration so it survives one.  A failed preference write is
        logged but must never block the switch: the user asked for a different language,
        and refusing to show it because a file could not be written would be worse than
        forgetting the choice next launch.
        """
        language = normalise_language(code)
        if not language:
            return
        if language == get_language():
            # Already active: re-assert the direction (the settings dialog may have been
            # opened before the switch) but do not spam a toast for a no-op pick.
            apply_layout_direction(self, language)
            return
        try:
            self._config.application.ui.language = language
            self._config.save()
        except Exception:  # noqa: BLE001 - a failed preference write must not break the UI
            logger.exception("could not persist the language preference")

        was_rtl = self._theme_manager.rtl
        set_language(language)
        apply_layout_direction(self, language)
        refresh_language(self)
        if self._theme_manager.rtl != was_rtl:
            # A stylesheet cannot express a direction-dependent value, so the right-to-left
            # overrides are appended only when one is in force.  Re-installing the sheet is
            # the same path a theme change already takes.
            ui = self._config.application.ui
            self._theme_manager.apply(ui.theme, accent=ui.accent_color or None)
        self.toast_manager.info(
            t("message.language_changed", language=language_label(language))
        )

    def retranslate(self) -> None:
        """Re-word the strings that belong to the window itself.

        Every child widget re-words itself through :func:`refresh_language`; the window
        title is the only string the window owns, and it depends on what is currently
        open, so it is recomputed from the controller rather than cached.
        """
        self._update_window_title()

    def _update_window_title(self, media: str | None = None) -> None:
        """Show the media name alongside the application name, or just the latter."""
        name = media
        if name is None:
            name = self._controller.current_name or self._controller.current_uri or ""
        if name:
            self.setWindowTitle(t("window.title_with_media", name=name))
        else:
            self.setWindowTitle(t("window.title"))

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            t("dialog.open_media.title"),
            "",
            t("dialog.open_media.filter"),
        )
        if path:
            self._controller.open(path)

    def _take_screenshot(self) -> None:
        path = self._controller.screenshot()
        if path:
            self.toast_manager.success(t("message.screenshot_saved", name=path.name))
        else:
            self.toast_manager.warning(t("message.screenshot_failed"))

    # -------------------------------------------------------------------------
    # Fullscreen
    # -------------------------------------------------------------------------
    def _toggle_fullscreen(self) -> None:
        """Enter or leave fullscreen, remembering whether the window was maximised.

        Leaving fullscreen restores the *previous* window state — normal or maximised —
        rather than always dropping back to a small window, which is the behaviour every
        commercial player has and every naive implementation gets wrong.
        """
        if self._is_fullscreen:
            self._exit_fullscreen()
        else:
            self._enter_fullscreen()

    def _enter_fullscreen(self) -> None:
        """Enter true borderless fullscreen with no white edges.

        The white-border bug has three contributing causes, all addressed here:

        1. ``showFullScreen()`` on Windows leaves the legacy window frame geometry
           (non-client borders) composited during the transition, and Qt's default
           ``WA_TranslucentBackground``-less window paints its styled background in the
           gaps.  Raising the window above everything and forcing the window-level palette
           to black removes the visible artifact.
        2. Any non-black styled surface behind the video container (the default
           ``bg_window``) would show around the letterbox.  Every ancestor between the
           window and the video container is forced to a black palette for the duration.
        3. libVLC's native child window must be re-sized *after* the container settles, or
           the first frames render into a stale rectangle — which reads as a border.
        """
        if self._is_fullscreen:
            return
        self._was_maximized = self.isMaximized()
        # Toggling window flags below recreates the native window and Qt forgets the
        # pre-fullscreen normal geometry — the window would come back a random smaller
        # size.  Save it and restore explicitly on exit.
        self._saved_geometry = self.geometry()
        self._is_fullscreen = True

        # Hide chrome: video fills the screen; the control bar stays for now and is
        # auto-hidden by the timer, so the user always sees it at least once.
        self.url_bar.setVisible(False)
        self.status_bar.setVisible(False)
        self.info_panel.setVisible(False)
        self.menuBar().setVisible(False)

        # Force every chrome surface the window owns onto black for the transition, so
        # nothing theme-coloured (or white in light mode) can flash around the video.
        self._push_black_chrome()

        # The window is frameless at all times now, so fullscreen only needs the
        # state switch; no flag toggling (which recreated the native window).
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.show()
        self.showFullScreen()
        self.raise_()
        self.activateWindow()

        # libVLC's HWND is parented to the video surface; after the surface moves and
        # resizes, the native child window must catch up.  A zero-delay pass plus a
        # settled pass covers both the immediate relayout and any deferred geometry.
        self._sync_video_surface()
        QTimer.singleShot(60, self._sync_video_surface)

        self._show_controls()
        self.control_bar.set_fullscreen(True)
        self._cursor_idle_timer.start()      # begin the 4 s cursor-idle countdown
        self._last_cursor_pos = QCursor.pos()
        self._cursor_watch_timer.start()     # watch the physical cursor for reveals
        self._controller_hide_timer.start()  # arm the controller auto-hide countdown

    def _exit_fullscreen(self) -> None:
        if not self._is_fullscreen:
            return
        self._is_fullscreen = False

        # Drop the transient always-on-top flag; the window stays frameless, so no
        # native-window recreation happens and the previous geometry is preserved.
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
            self.setGeometry(self._saved_geometry)
        self.activateWindow()

        self.url_bar.setVisible(True)
        self.status_bar.setVisible(self._config.application.ui.show_status_bar)
        self.menuBar().setVisible(True)
        self._pop_black_chrome()
        # Fullscreen-specific visibility logic must not run before is_fullscreen=False.
        self._is_fullscreen = False
        self._cursor_idle_timer.stop()      # cursor auto-hide is a fullscreen-only feature
        self._cursor_watch_timer.stop()     # ... and so is the cursor watchdog
        self._controller_hide_timer.stop()  # ... and the controller auto-hide countdown
        self._restore_cursor()
        self._show_controls()
        self.control_bar.set_fullscreen(False)
        self._sync_video_surface()
        QTimer.singleShot(60, self._sync_video_surface)

    # -- Black-chrome palette handling -------------------------------------------------
    def _push_black_chrome(self) -> None:
        """Force the window and its chrome containers onto a black palette."""
        self._saved_central_palette = QPalette(self.centralWidget().palette())
        central = self.centralWidget()
        palette = QPalette(central.palette())
        for role in (
            QPalette.ColorRole.Window,
            QPalette.ColorRole.Base,
            QPalette.ColorRole.Button,
        ):
            palette.setColor(role, QColor("#000000"))
        central.setPalette(palette)
        central.setAutoFillBackground(True)
        for child in central.findChildren(QWidget):
            name = child.objectName()
            if name in ("TopBar", "StatusBar", "ControlBar") and child.isVisible():
                palette = QPalette(child.palette())
                for role in (
                    QPalette.ColorRole.Window,
                    QPalette.ColorRole.Base,
                ):
                    palette.setColor(role, QColor("#000000"))
                child.setPalette(palette)
                child.setAutoFillBackground(True)

    def _pop_black_chrome(self) -> None:
        """Restore the palettes saved by :meth:`_push_black_chrome`."""
        saved = getattr(self, "_saved_central_palette", None)
        central = self.centralWidget()
        if saved is not None and central is not None:
            central.setPalette(saved)
            central.setAutoFillBackground(False)
        # The themed children pick their colours back up from the stylesheet on the next
        # polish, which the palette change below triggers.
        for child in (getattr(self, "url_bar", None), getattr(self, "status_bar", None)):
            if child is not None:
                child.style().unpolish(child)
                child.style().polish(child)

    def _sync_video_surface(self) -> None:
        """Force the video container's layout and re-assert the libVLC render rectangle.

        Called after fullscreen transitions so the native child window libVLC owns is
        resized to the exact client rectangle of its parent — the defensive re-assert that
        prevents one-frame-stale geometry from showing as a border or a black bar.
        """
        container = getattr(self, "video_container", None)
        if container is None:
            return
        container._relayout()
        surface = container.surface
        if surface.isVisible() and surface.is_attached:
            # Poke the native window so its geometry is committed before the next frame.
            surface.clearFocus()
            container.setFocus()

    def _escape_pressed(self) -> None:
        """Escape dismisses a pending resume offer, then exits fullscreen.

        The card is the innermost thing on screen, so it answers Escape first — the same
        order a menu or a dialog would take.
        """
        if self.resume_prompt.isVisible():
            self._dismiss_resume_prompt()
            return
        if self._is_fullscreen:
            self._exit_fullscreen()
        else:
            self.video_container.surface.setFocus()

    def _on_video_clicked(self) -> None:
        """A click on the picture: answer a pending resume offer, else toggle pause."""
        if self.resume_prompt.isVisible():
            self._dismiss_resume_prompt()
            return
        self._controller.toggle_pause()

    def _on_video_mouse_move(self, pos: Any) -> None:
        """Fullscreen: a move over the picture reveals the controller and re-arms it."""
        if self._is_fullscreen:
            self._update_fullscreen_controller_visibility()


    def _on_video_resized(self, size: Any) -> None:
        self.toast_manager.reposition()
        self._reposition_resume_prompt()

    def _reposition_resume_prompt(self) -> None:
        """Re-anchor the resume card over the current video area.

        Only ever called while the card is *visible*: repositioning is a consequence of the
        video area changing, never a cause of it.  The card is a top-level window, so this
        moves a window and touches no geometry that belongs to the player.
        """
        if not self.resume_prompt.isVisible():
            return
        self.resume_prompt.set_anchor(self._resume_anchor_rect())

    def moveEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        """Keep the toasts and the resume card anchored as the window moves."""
        super().moveEvent(event)
        if hasattr(self, "toast_manager"):
            self.toast_manager.reposition()
        if hasattr(self, "resume_prompt"):
            self._reposition_resume_prompt()

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        """Keep the toasts and the resume card anchored while the window resizes."""
        super().resizeEvent(event)
        if hasattr(self, "toast_manager"):
            self.toast_manager.reposition()
        if hasattr(self, "resume_prompt"):
            self._reposition_resume_prompt()

    def showEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        """Apply the native resize styles once the real HWND exists.

        ``FramelessWindowHint`` creates a ``WS_POPUP`` window without ``WS_THICKFRAME``;
        without that style bit Windows ignores every HT* resize code — the reason the
        edge hit-testing alone never produced a resize cursor.  Enabling the sizeable
        styles here (and eating the visible frame in ``WM_NCCALCSIZE``) makes the window
        natively resizable while staying visually frameless.
        """
        super().showEvent(event)
        if not self._resize_frame_applied:
            self._resize_frame_applied = True
            # Cache the HWND now (the window exists) so nativeEvent can compare
            # message HWNDs without ever touching winId() during creation.
            self._hwnd = int(self.winId())
            win32_window.enable_native_resize_frame(self._hwnd)
        if not self._initial_focus_applied:
            self._initial_focus_applied = True
            # The whole point of the application is "paste a link and play", so the URL
            # field takes focus on the first show and the user can paste immediately.
            # Deferred by one turn: focus set while the window is still being realised is
            # handed straight back to the first focusable child by the platform.
            QTimer.singleShot(0, self.url_bar.focus_input)

    def changeEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        """Reflect maximise state changes in the header's window-control glyph."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_maximize_button()

    def _toast_bottom_inset(self) -> int:
        """Vertical clearance toasts must keep above the window's bottom edge."""
        if self.control_bar.isVisible():
            return self.control_bar.height() + 6
        return 0

    # -------------------------------------------------------------------------
    # Notifications (thread-safe entry point)
    # -------------------------------------------------------------------------
    def post_notice(self, level: str, message: str) -> None:
        """Show a notification.  **Safe to call from any thread.**

        Background workers report their outcome through this port: the sidecar subtitle
        loader runs on the task runner, and the reconnect watchdog runs on its own thread.
        A toast is a ``QWidget``, so it may only be built on the GUI thread; emitting the
        signal is what moves the work there.
        """
        self.notice_posted.emit(str(level), str(message))

    @Slot(str, str)
    def _show_notice(self, level: str, message: str) -> None:
        """Deliver a posted notice as a toast.  Always runs on the GUI thread."""
        manager = self.toast_manager
        if level == "error":
            manager.error(message)
        elif level == "warning":
            manager.warning(message)
        elif level == "success":
            manager.success(message)
        else:
            manager.info(message)

    # -------------------------------------------------------------------------
    # Fullscreen controller visibility — reveal on movement, hide on idle
    # -------------------------------------------------------------------------
    def _controller_screen_rect(self) -> QRect:
        """The controller's rectangle in global coordinates, from its *geometry*.

        Computed even while the controller is hidden (a hidden widget still has valid
        geometry), so the hit test works both before showing and while visible.
        """
        bar = self.control_bar
        return QRect(bar.mapToGlobal(QPoint(0, 0)), bar.size())

    def _cursor_over_controller(self) -> bool:
        """Whether the physical cursor is inside the controller's rectangle.

        Global-cursor hit testing is used instead of ``underMouse()`` because a hidden or
        freshly-shown widget does not reliably report hover state; the physical cursor
        position is the single source of truth.
        """
        return self._controller_screen_rect().contains(QCursor.pos())

    def _update_fullscreen_controller_visibility(self) -> None:
        """THE rule, in full: any user movement → show the controller; the countdown hides it.

        Called from every reveal trigger (the video surface's ``mouse_moved`` signal and
        the physical-cursor watchdog).  Showing is unconditional so that moving the mouse
        *anywhere* — over the picture, over the letterbox bars, over the controller —
        brings the controller back; hiding is deferred to :meth:`_auto_hide_controls`,
        which fires only after :data:`_CONTROLLER_IDLE_MS` of no interaction and only
        while the cursor is off the controller.
        """
        if not self._is_fullscreen:
            return
        if self._popup_or_modal_open():
            return  # a menu/dialog is open; never yank the controller out from under it
        if not self._controls_visible:
            self._show_controls()
        self._controller_hide_timer.start()

    def _poll_fullscreen_cursor(self) -> None:
        """Fullscreen-only watchdog: notice physical cursor movement the widget tree missed.

        This is what makes the reveal robust.  When the pointer is over the letterbox
        bars, over the controller overlay, or over libVLC's native child window, no Qt
        mouse-move event is ever generated — so relying on ``mouse_moved`` alone silently
        stopped revealing the controller.  Comparing ``QCursor.pos()`` between ticks sees
        the movement regardless of which HWND consumed the underlying message.
        """
        if not self._is_fullscreen:
            return
        pos = QCursor.pos()
        if pos == self._last_cursor_pos:
            return
        self._last_cursor_pos = pos
        self._update_fullscreen_controller_visibility()

    def _auto_hide_controls(self) -> None:
        """Countdown expiry: hide the controller, but only when it is safe to do so.

        A menu or modal dialog re-arms the countdown instead of hiding, the cursor resting
        on the controller keeps it up, and a held mouse button (an in-progress drag of the
        seek or volume handle) postpones the hide until the drag ends.
        """
        if not self._is_fullscreen:
            return
        if self._popup_or_modal_open() or self._cursor_over_controller() or self._mouse_button_held():
            self._controller_hide_timer.start()
            return
        self._hide_controls()

    @staticmethod
    def _popup_or_modal_open() -> bool:
        """Whether a popup menu or modal dialog currently owns the interaction."""
        return (
            QApplication.activePopupWidget() is not None
            or QApplication.activeModalWidget() is not None
        )

    @staticmethod
    def _mouse_button_held() -> bool:
        """Whether any mouse button is currently pressed."""
        return QApplication.mouseButtons() != Qt.MouseButton.NoButton

    def _show_controls(self) -> None:
        self._controls_visible = True
        self.control_bar.setVisible(True)
        self.control_bar.raise_()
        self._restore_cursor()

    def _hide_controls(self) -> None:
        self._controls_visible = False
        self.control_bar.setVisible(False)
        # The cursor idle timer decides the cursor shape; hiding the controller does
        # not by itself hide the cursor.

    # -------------------------------------------------------------------------
    # Fullscreen cursor auto-hide (one simple timer)
    # -------------------------------------------------------------------------
    _CURSOR_IDLE_MS = 4_000

    #: Width of the edge/corner resize zones, in logical pixels.
    _RESIZE_MARGIN = 6

    def eventFilter(self, obj: Any, event: Any) -> bool:  # noqa: N802 - Qt naming
        """Cursor-idle tracking, installed application-wide.

        Mouse/keyboard activity feeds the 4 s cursor timer; everything else passes
        straight through.  Window resizing is handled natively in
        :class:`_FramelessResizeFilter` (a thread-level native filter), which is the
        only place ``WM_NCHITTEST`` can actually be intercepted on Windows.
        """
        etype = event.type()
        if etype in (
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.Wheel,
            QEvent.Type.KeyPress,
        ):
            self._on_user_activity()
        return super().eventFilter(obj, event)

    # ==================================================================================
    # Native resize hit-testing (the ONE authoritative resize implementation)
    # ==================================================================================
    def nativeEvent(self, eventType: Any, message: Any) -> tuple[bool, int]:  # noqa: N802 - Qt naming
        """Handle ``WM_NCCALCSIZE`` for the visually-frameless sizeable window.

        Returns 0 so the client area fills the entire window rectangle.  This removes
        the frame that ``WS_THICKFRAME`` would otherwise paint, keeping the window
        visually frameless while remaining natively sizeable.  (``WM_NCHITTEST`` for
        the resize strip is answered by :class:`_FramelessResizeFilter`, a thread-level
        native filter — the per-widget ``nativeEvent`` is never consulted for it on
        Windows.)

        ctypes usage is confined to *reading* the ``MSG`` structure pointer Qt
        passes in; all Win32 access lives in :mod:`LiveStreamer.ui.win32_window`.
        """
        if win32_window.is_windows and eventType == b"windows_generic_MSG" and message is not None:
            try:
                msg = ctypes.cast(
                    int(message), ctypes.POINTER(ctypes.wintypes.MSG)
                ).contents
            except (ValueError, OSError, TypeError):  # pragma: no cover - defensive
                return False, 0

            if msg.message == win32_window.WM_NCCALCSIZE:
                # ``MSG.hWnd`` is a ``c_void_p`` — never equal to a plain ``int`` —
                # so normalise both sides before comparing.  ``_hwnd`` is cached in
                # ``showEvent``; a value of 0 means the window is still being
                # created — the message is then necessarily for it.
                msg_hwnd = msg.hWnd.value if isinstance(msg.hWnd, ctypes._SimpleCData) else int(msg.hWnd or 0)
                if msg_hwnd == self._hwnd or self._hwnd == 0:
                    if self.isMaximized() and not self._is_fullscreen:
                        # A maximised window is sized to the work area PLUS the (now
                        # invisible) frame on every side; inset the client rect by the
                        # frame thickness or the edges hang off-screen.
                        try:
                            params = ctypes.cast(
                                int(msg.lParam), ctypes.POINTER(ctypes.wintypes.RECT)
                            ).contents
                            border = win32_window.frame_border_thickness(msg_hwnd)
                            params.left += border
                            params.top += border
                            params.right -= border
                            params.bottom -= border
                        except (ValueError, OSError):  # pragma: no cover
                            pass
                    # 0 = client rect = the (possibly adjusted) window rect: no visible
                    # frame, but the sizeable style remains and resizing still works.
                    return True, 0
            return False, 0

        # Unhandled: let Qt/Windows continue default processing.  (PySide6 does not
        # support calling QWidget.nativeEvent via super() — the documented contract is
        # (False, 0) meaning "not handled".)
        return False, 0

    def _hit_test(self, x: int, y: int) -> int | None:
        """Map a physical screen point to a Windows HT* code, or ``None`` for HTCLIENT."""
        if self.isMaximized() or self.isFullScreen() or self._is_fullscreen:
            return None
        if not self.isVisible():
            return None
        rect = win32_window.physical_screen_rect(self._hwnd)
        if rect is None:
            # Non-Windows (or a failed query): fall back to Qt logical geometry.
            frame = self.frameGeometry()
            rect = (frame.left(), frame.top(), frame.right() + 1, frame.bottom() + 1)
        left, top, right, bottom = rect
        m = _RESIZE_BORDER_PX
        on_left = left <= x < left + m
        on_right = right - m < x <= right
        on_top = top <= y < top + m
        on_bottom = bottom - m < y <= bottom
        if on_top and on_left:
            return win32_window.HTTOPLEFT
        if on_top and on_right:
            return win32_window.HTTOPRIGHT
        if on_bottom and on_left:
            return win32_window.HTBOTTOMLEFT
        if on_bottom and on_right:
            return win32_window.HTBOTTOMRIGHT
        if on_left:
            return win32_window.HTLEFT
        if on_right:
            return win32_window.HTRIGHT
        if on_top:
            return win32_window.HTTOP
        if on_bottom:
            return win32_window.HTBOTTOM
        return None

    def _toggle_maximized(self) -> None:
        """Maximise, or restore the exact previous normal geometry."""
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _sync_maximize_button(self) -> None:
        """Keep the header's maximise/restore glyph in step with the window state."""
        if hasattr(self, "url_bar"):
            self.url_bar.set_maximized(self.isMaximized())

    def _on_user_activity(self) -> None:
        """Any input: cursor becomes visible immediately and the countdowns restart."""
        if not self._is_fullscreen:
            return
        if self._cursor_idle:
            self._cursor_idle = False
            self._restore_cursor()
        self._cursor_idle_timer.start()
        # Clicks, wheel and keys count as interaction too: they postpone the controller
        # auto-hide exactly like a mouse move does.
        self._controller_hide_timer.start()

    def _hide_cursor_if_fullscreen(self) -> None:
        """Timer fired: blank the cursor — in fullscreen only, cursor only."""
        if self._is_fullscreen and not self._cursor_idle:
            self._cursor_idle = True
            self.setCursor(Qt.CursorShape.BlankCursor)

    def _restore_cursor(self) -> None:
        """Make the cursor visible again."""
        self.setCursor(Qt.CursorShape.ArrowCursor)

    # -------------------------------------------------------------------------
    # Widget menus
    # -------------------------------------------------------------------------
    def _show_audio_menu(self) -> None:
        """Build the audio-track menu from the engine's current track list."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QActionGroup

        menu = QMenu(self)
        tracks = self._controller.audio_tracks()
        if not tracks:
            hint = menu.addAction(t("control.no_audio_tracks"))
            hint.setEnabled(False)
        else:
            group = QActionGroup(menu)
            group.setExclusive(True)
            current = self._controller.engine.audio_track_id
            for track in tracks:
                label = track.name or t("track.n", id=track.track_id)
                if track.language:
                    label += f"  ({track.language})"
                action = menu.addAction(label)
                action.setCheckable(True)
                action.setChecked(track.track_id == current)
                action.triggered.connect(
                    lambda _checked=False, tid=track.track_id: (
                        self._controller.select_audio_track(tid),
                        self.toast_manager.info(t("message.audio_track", label=label)),
                    )
                )
                group.addAction(action)
        self.control_bar.attach_menu("audio", menu)

    def _show_subtitle_menu(self) -> None:
        """Build the full subtitle menu (tracks, sync, style, load) from the catalog."""
        from LiveStreamer.ui.widgets.subtitle_menu import SubtitleMenuBuilder
        from LiveStreamer.subtitles.styles import StylePreset

        builder = SubtitleMenuBuilder(
            on_select_track=self._subtitle_manager.select,
            on_adjust_delay=self._subtitle_manager.nudge_delay,
            on_reset_delay=self._subtitle_manager.reset_delay,
            on_apply_preset=self._apply_subtitle_preset,
            on_load_file=self._load_subtitle_file,
            on_open_settings=self._open_settings,
        )
        settings = self._config.application.subtitles
        menu = builder.build(
            self,
            self._subtitle_manager.catalog,
            current_track_id=self._subtitle_manager.current_track_id,
            delay_ms=self._subtitle_manager.delay_ms,
            preferred_languages=list(settings.preferred_languages),
            palette=self._theme_manager.palette,
        )
        self.control_bar.attach_menu("subtitle", menu)

    def _apply_subtitle_preset(self, preset) -> None:
        """Apply a subtitle style preset to the running session, with feedback."""
        try:
            self._subtitle_manager.apply_preset(preset)
            self.toast_manager.success(t("message.subtitle_style", label=preset.label))
        except Exception:  # noqa: BLE001 - styling must never break playback
            logger.exception("failed to apply subtitle preset %s", preset)
            self.toast_manager.error(t("message.subtitle_style_failed"))

    def _load_subtitle_file(self) -> None:
        """Ask for an external subtitle file and attach it to the current session."""
        if not self._controller.current_uri:
            self.toast_manager.warning(t("message.load_stream_first"))
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            t("dialog.load_subtitle.title"),
            "",
            t("dialog.load_subtitle.filter"),
        )
        if path:
            self._task_runner.submit(
                self._subtitle_manager.load_external,
                path,
                name="load_subtitle",
                on_error=lambda exc: self.toast_manager.error(
                    t("message.subtitle_load_failed", error=exc)
                ),
            )

    def _show_speed_menu(self) -> None:
        menu = self.control_bar.speed_menu(
            self._controller.rate, self._controller.set_rate
        )
        self.control_bar.attach_menu("speed", menu)

    def _show_aspect_menu(self) -> None:
        menu = self.control_bar.aspect_menu(
            self.video_container.aspect_mode, self.video_container.set_aspect_mode
        )
        self.control_bar.attach_menu("aspect", menu)

    def _toggle_info_panel(self, visible: bool) -> None:
        self.info_panel.setVisible(visible)

    # -------------------------------------------------------------------------
    # Bridge event handlers
    # -------------------------------------------------------------------------
    def _on_state_changed(self, event: Any) -> None:
        state = event.state
        self.status_bar.set_state(state)
        self.control_bar.set_playing(state is PlaybackState.PLAYING)
        loaded = state not in (PlaybackState.IDLE, PlaybackState.STOPPED, PlaybackState.ERROR)
        self.control_bar.set_media_loaded(loaded)
        self.url_bar.set_media_loaded(loaded)

        # Empty state: visible whenever there is nothing to watch.  The container hides
        # the native render target while it is up, so nothing composites over the artwork.
        empty = state in (PlaybackState.IDLE, PlaybackState.STOPPED, PlaybackState.ERROR)
        self.video_container.set_empty(empty)

        # Status-line wording: the user sees "Connecting…"/"Buffering…" rather than
        # internal state names.
        if state is PlaybackState.OPENING:
            self.status_bar.set_message(t("message.connecting"))
        elif state is PlaybackState.BUFFERING:
            self.status_bar.set_message(t("message.buffering"))
        elif state is PlaybackState.PLAYING:
            self.status_bar.clear_message()

        self.info_panel.update_from(
            self._controller.engine.media_info,
            state=state,
            volume=self._controller.volume,
            muted=self._controller.muted,
            rate=self._controller.rate,
        )
        if state is PlaybackState.ERROR:
            self.toast_manager.error(t("message.playback_error_status"))
        elif state is PlaybackState.ENDED:
            if not self._controller.next_item():
                self.toast_manager.info(t("message.playback_finished"))
        if state in (PlaybackState.IDLE, PlaybackState.STOPPED):
            # Nothing is playing, so the reconnect watchdog has nothing to watch.
            self._watchdog.end_session()
        self._update_navigation_buttons()

    def _on_position_changed(self, event: Any) -> None:
        if self._scrubbing:
            return
        pos = event.position_ms
        # The event carries its own duration; the engine probe can lag (or report 0
        # between streams), and using it zeroed the remaining-time label.
        dur = int(event.duration_ms or 0) or self._controller.engine.duration_ms
        self.control_bar.set_position(pos, dur)
        self.info_panel.update_from(None, position_ms=pos)

    def _on_scrub_started(self) -> None:
        self._scrubbing = True

    def _on_scrub_finished(self) -> None:
        self._scrubbing = False

    def _on_length_changed(self, event: Any) -> None:
        dur = event.duration_ms
        info = self._controller.engine.media_info
        is_live = info.is_live if info else False
        self.control_bar.set_duration(dur, is_live=is_live)
        self.video_container.set_video_size(
            info.width or 0,
            info.height or 0,
        )
        self.status_bar.set_media_summary(
            resolution=info.resolution_label if info else "",
            video_codec=info.video_codec if info else "",
            fps=info.fps_label if info else "",
            bitrate=info.bitrate_label if info else "",
            is_live=is_live,
            transport=info.kind.label if info else "",
        )
        self.info_panel.update_from(info)

    def _on_tracks_discovered(self, event: Any) -> None:
        self._subtitle_manager.on_tracks_discovered()
        self.info_panel.update_from(
            None,
            catalog=self._subtitle_manager.catalog,
        )

    def _on_buffering(self, event: Any) -> None:
        # The engine publishes percent (0-100); the control bar takes a fraction (0-1).
        self.control_bar.set_buffered_fraction(event.percent / 100.0)

    def _on_media_opened(self, event: Any) -> None:
        uri = event.uri
        self.url_bar.set_url(uri, validate=False)
        self._update_window_title(self._controller.current_name or uri)
        # A fresh user-initiated open resets the watchdog's retry budget and resumes
        # stall/error monitoring for the new stream.  The open succeeded, so a later
        # error is a background failure (toast, not dialog).
        self._watchdog.begin_session()
        self._awaiting_open_uri = None
        self._subtitle_manager.begin_session(uri)
        self._task_runner.submit(
            self._subtitle_manager.auto_load_sidecars,
            uri,
            name="auto_load_sidecars",
        )
        info = self._controller.engine.media_info
        self.status_bar.set_media_summary(
            transport=info.kind.label if info else "",
            is_live=info.is_live if info else False,
        )
        self._update_navigation_buttons()

    def _on_playback_finished(self, event: Any) -> None:
        if not self._controller.next_item():
            self.toast_manager.info(t("message.playback_finished"))

    def _on_player_error(self, event: Any) -> None:
        message = str(event.message)
        # A failure while a user-initiated open is in flight gets the full friendly
        # dialog (with Retry); background errors (reconnects, track ops) only toast.
        if self._awaiting_open_uri is not None:
            self._awaiting_open_uri = None
            self._show_playback_error(message, str(event.detail or ""))
        else:
            self.toast_manager.error(message)
        self.status_bar.set_message(message, error=True)

    def _on_connection_state_changed(self, event: Any) -> None:
        # The status bar already reflects playback state; this is for future expansion.
        pass

    def _on_volume_changed(self, event: Any) -> None:
        self.control_bar.set_volume(event.volume, muted=None)
        self.info_panel.update_from(None, volume=event.volume)

    def _on_mute_changed(self, event: Any) -> None:
        self.control_bar.set_muted(event.muted)
        self.info_panel.update_from(None, muted=event.muted)

    def _on_rate_changed(self, event: Any) -> None:
        self.control_bar.set_rate(event.rate)
        self.info_panel.update_from(None, rate=event.rate)

    def _on_subtitle_track_changed(self, event: Any) -> None:
        active = event.track_id >= 0
        label = self._subtitle_manager.active_label() if active else ""
        self.control_bar.set_subtitle_active(active, label=label)
        self.status_bar.set_subtitles(
            active=label,
            delay=self._subtitle_manager.delay_label(),
            rtl=self._subtitle_manager.is_rtl_active(),
        )
        self.info_panel.update_from(
            None,
            subtitle_active=label,
            subtitle_delay_ms=self._subtitle_manager.delay_ms,
            subtitle_rtl=self._subtitle_manager.is_rtl_active(),
        )

    def _on_subtitle_delay_changed(self, event: Any) -> None:
        self.status_bar.set_subtitles(
            active=self._subtitle_manager.active_label(),
            delay=self._subtitle_manager.delay_label(),
            rtl=self._subtitle_manager.is_rtl_active(),
        )
        self.info_panel.update_from(None, subtitle_delay_ms=event.delay_ms)

    def _on_snapshot_taken(self, event: Any) -> None:
        self.toast_manager.success(t("message.snapshot_saved", name=Path(event.path).name))

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _update_navigation_buttons(self) -> None:
        playlist = self._controller.playlist
        index = self._controller.playlist_index
        self.control_bar.set_navigation_available(
            previous=index > 0,
            next=index >= 0 and index < len(playlist) - 1,
        )

    def _on_video_wheel(self, delta: int) -> None:
        if delta > 0:
            self._controller.volume_up(5)
        else:
            self._controller.volume_down(5)

    # -------------------------------------------------------------------------
    # Settings
    # -------------------------------------------------------------------------
    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._config, parent=self)
        # The language row applies on the spot — the dialog's own hint promises exactly
        # that.  The dialog is a child of this window, so ``refresh_language`` reaches it
        # and re-words the open form in place rather than leaving it half-translated.
        dialog.language_changed.connect(self._set_language)
        if dialog.exec() != QDialog.Accepted:
            return
        payload = dialog.collect()
        try:
            self._config.update(**payload)
        except Exception as exc:
            self.toast_manager.error(t("message.settings_failed", error=exc))
            return
        # Apply theme if changed, and re-read the auto-hide delay without a restart.
        app_settings = self._config.application
        theme = app_settings.ui.theme
        accent = app_settings.ui.accent_color or None
        self._theme_manager.apply(theme, accent=accent)
        self.toast_manager.set_duration(app_settings.ui.toast_duration_ms)
        self.toast_manager.set_enabled(app_settings.ui.show_toasts)
        self.toast_manager.success(t("message.settings_saved"))

    # -------------------------------------------------------------------------
    # Drag & drop
    # -------------------------------------------------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        data = event.mimeData()
        if data.hasUrls():
            for url in data.urls():
                if url.isLocalFile():
                    self._controller.open_external(url.toLocalFile())
                else:
                    self._controller.open_external(url.toString())
        elif data.hasText():
            self._controller.open_external(data.text())
        event.acceptProposedAction()

    # -------------------------------------------------------------------------
    # Window lifecycle
    # -------------------------------------------------------------------------
    def closeEvent(self, event: Any) -> None:
        try:
            self._watchdog.shutdown()
        except Exception:
            logger.exception("error shutting down the reconnect watchdog")
        ui = self._config.application.ui
        if ui.remember_window_geometry:
            ui.window_width = self.width()
            ui.window_height = self.height()
            ui.window_x = self.x()
            ui.window_y = self.y()
            ui.maximized = self.isMaximized()
        if ui.remember_last_url:
            ui.last_url = self.url_bar.current_url()

        try:
            self._controller.shutdown()
        except Exception:
            logger.exception("error during controller shutdown")
        try:
            self._config.save()
        except Exception:
            logger.exception("error saving configuration")
        # The card is a top-level window, so it would otherwise outlive its owner by a
        # frame or two and flash on the desktop.
        try:
            self.resume_prompt.dismiss_now()
        except Exception:  # noqa: BLE001 - teardown must never raise
            logger.debug("could not dismiss the resume prompt", exc_info=True)
        self.toast_manager.clear()
        event.accept()
