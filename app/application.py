"""Application bootstrap and dependency injection."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from LiveStreamer import __app_name__, __organization__, __version__
from LiveStreamer.i18n import t
from LiveStreamer.app.lifecycle import configure_logging, install_exception_hook
from LiveStreamer.config.manager import ConfigManager
from LiveStreamer.database.database import Database, DatabaseError
from LiveStreamer.database.repositories import Repositories
from LiveStreamer.player.controls import PlaybackController
from LiveStreamer.player.engine import EngineUnavailableError, create_engine
from LiveStreamer.player.qt_bridge import QtEventBridge
from LiveStreamer.player.watchdog import ReconnectWatchdog
from LiveStreamer.services.resume_service import ResumeService
from LiveStreamer.subtitles.manager import SubtitleManager
from LiveStreamer.subtitles.renderer import SubtitleRenderer
from LiveStreamer.ui.main_window import MainWindow
from LiveStreamer.ui.themes.theme_manager import ThemeManager
from LiveStreamer.ui.workers import TaskRunner

__all__ = ["Application"]

logger = logging.getLogger(__name__)


class Application:
    """Owns the :class:`QApplication` and every top-level subsystem."""

    def __init__(self, argv: list[str] | None = None) -> None:
        self._argv = argv or sys.argv
        self._app: QApplication | None = None
        self._window: MainWindow | None = None
        self._config: ConfigManager | None = None
        self._database: Database | None = None
        self._resume: ResumeService | None = None

    # -------------------------------------------------------------------------
    # Bootstrap
    # -------------------------------------------------------------------------
    def bootstrap(self) -> QApplication:
        """Create the Qt application, load configuration, open the database and build the UI."""
        QCoreApplication.setApplicationName(__app_name__)
        QCoreApplication.setOrganizationName(__organization__)
        QCoreApplication.setApplicationVersion(__version__)

        # High-DPI scaling
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

        self._app = QApplication(self._argv)
        self._app.setQuitOnLastWindowClosed(True)

        # Configuration
        self._config = ConfigManager(app_name=__app_name__)
        self._config.load()

        # Logging & crash handling
        configure_logging(self._config)
        install_exception_hook()
        logger.info("starting %s %s", __app_name__, __version__)

        # Persistence.  A failure here is not fatal: the library features and the resume
        # history are enhancements, and refusing to start the player because a SQLite file
        # could not be opened would be the wrong trade.  Resume simply degrades to "no
        # history" and the player behaves exactly as it did before the feature existed.
        repositories = self._open_persistence()

        # Resume history ("continue watching").  Constructed before the controller so it
        # can be handed in as the controller's tracker port; with no database it is a
        # disabled service rather than an absent one, which keeps the call sites uniform.
        self._resume = ResumeService(
            repositories.playback_history if repositories is not None else None
        )
        if self._resume.enabled:
            self._resume.prune()

        # Playback engine.
        #
        # The subtitle *style* options are libVLC *instance* options: libVLC reads them when
        # the subtitle decoder is instantiated, so they must be supplied at construction and
        # cannot be changed mid-session.  Without them the embedded subtitle path ignores
        # every style setting in the dialog — font, colour, outline, shadow — and renders
        # plain white text, which is exactly what "the subtitle settings do nothing" looked
        # like.  External files are styled separately, through a generated ASS file.
        try:
            engine = create_engine(
                settings=self._config.application,
                subtitle_options=self._subtitle_style_options(),
            )
        except EngineUnavailableError as exc:
            logger.critical("playback engine unavailable: %s", exc.message)
            QMessageBox.critical(
                None,
                t("engine.unavailable.title"),
                f"{exc.message}\n\n{exc.detail}",
            )
            sys.exit(1)

        # Observe the player.  The service only *reads* the events the engine already
        # publishes; it never seeks and never opens media.
        self._resume.attach(engine.events)

        # Controller
        controller = PlaybackController(
            engine,
            settings_provider=lambda: self._config.application,
            screenshots_dir=self._config.application.paths.screenshots_dir,
            resume_tracker=self._resume,
        )

        # Subtitles
        subtitle_renderer = SubtitleRenderer(
            cache_dir=Path(self._config.application.paths.cache_dir),
        )
        subtitle_manager = SubtitleManager(
            engine,
            subtitle_renderer,
            settings_provider=lambda: self._config.application,
            on_notice=self._on_subtitle_notice,
        )

        # Event bridge
        bridge = QtEventBridge(engine.events)

        # Watchdog
        watchdog = ReconnectWatchdog(
            engine,
            settings_provider=lambda: self._config.application,
            # ``recover`` and not ``reload``: a network fault must return the viewer to the
            # position they were watching, whereas ``reload`` is the user's Reload button and
            # means "start this stream over".  Sharing one method made a transient error
            # restart the film from 00:00.
            reconnect=controller.recover,
            # A stalled stream is usually a dead connection, not a dead stream.  Asking the
            # engine to re-fetch the byte range it is already on costs one Range request;
            # the reconnect above costs a media recreation and a visible restart from 00:00.
            # It is only reached if the in-place attempt does not restore progress.
            nudge=getattr(engine, "nudge", None),
            on_notice=self._on_watchdog_notice,
            on_give_up=self._on_watchdog_give_up,
        )

        # Theme manager
        theme_manager = ThemeManager()

        # Background tasks
        task_runner = TaskRunner(max_threads=4)

        # Main window
        self._window = MainWindow(
            controller=controller,
            subtitle_manager=subtitle_manager,
            theme_manager=theme_manager,
            config_manager=self._config,
            task_runner=task_runner,
            bridge=bridge,
            watchdog=watchdog,
            resume_service=self._resume,
        )

        # Bind the video surface to the engine
        self._window.video_container.surface.attach(engine)

        # Start the reconnect watchdog: it is constructed earlier but only begins
        # monitoring (and only reacts to real sessions) once running.
        watchdog.start()

        # Restore window geometry
        ui_settings = self._config.application.ui
        if ui_settings.remember_window_geometry:
            self._window.resize(ui_settings.window_width, ui_settings.window_height)
            if ui_settings.window_x is not None and ui_settings.window_y is not None:
                self._window.move(ui_settings.window_x, ui_settings.window_y)
            if ui_settings.maximized:
                self._window.showMaximized()
            else:
                self._window.show()
        else:
            self._window.show()

        # Restore last URL
        if ui_settings.remember_last_url and ui_settings.last_url:
            self._window.url_bar.set_url(ui_settings.last_url, validate=False)

        return self._app

    # -------------------------------------------------------------------------
    # Run
    # -------------------------------------------------------------------------
    def run(self) -> int:
        """Enter the Qt event loop."""
        if self._app is None:
            self.bootstrap()
        assert self._app is not None
        # Whatever ends the event loop — the window closing, the last window closing, or
        # a quit from the system tray — the last playback position is written on the way
        # out so it survives the restart the viewer is about to make.
        self._app.aboutToQuit.connect(self.shutdown)
        return self._app.exec()

    # -------------------------------------------------------------------------
    # Subtitles
    # -------------------------------------------------------------------------
    def _subtitle_style_options(self) -> list[str]:
        """The libVLC ``--freetype-*`` instance options for embedded subtitle tracks.

        Failure here is not fatal: an unstyled subtitle is far better than a player that
        refuses to start, so any error degrades to "libVLC's own defaults".
        """
        try:
            from LiveStreamer.subtitles.renderer import SubtitleRenderer

            renderer = SubtitleRenderer(
                cache_dir=Path(self._config.application.paths.cache_dir),
            )
            return renderer.embedded_options(self._config.application.subtitles)
        except Exception:  # noqa: BLE001 - styling must never block startup
            logger.exception("could not build subtitle style options; using libVLC defaults")
            return []

    # -------------------------------------------------------------------------
    # Persistence
    # -------------------------------------------------------------------------
    def _open_persistence(self) -> Repositories | None:
        """Open the application database and return its repositories, or ``None``.

        The connection is intentionally kept for the lifetime of the process: SQLite
        connections are handed out per thread and the resume history is written from
        libVLC's own threads, so closing eagerly here would break every later write.
        """
        assert self._config is not None
        path = self._config.application.paths.database_file
        try:
            self._database = Database(path)
            # ``initialise`` is what actually creates the tables and runs the migrations —
            # without it every query fails with "no such table".  It is idempotent, so an
            # existing database is simply upgraded in place.
            self._database.initialise()
            repositories = Repositories(self._database)
        except (DatabaseError, OSError, ValueError) as exc:
            logger.warning(
                "could not open the database at %s; history features are disabled: %s",
                path, exc,
            )
            self._database = None
            return None
        logger.info("database ready at %s (schema v%s)", self._database.path, self._database.version)
        return repositories

    # -------------------------------------------------------------------------
    # Shutdown
    # -------------------------------------------------------------------------
    def shutdown(self) -> None:
        """Flush playback history and close the database.  Safe to call repeatedly."""
        if self._resume is not None:
            # Flushes the final position, then stops observing.
            self._resume.shutdown()
            self._resume = None
        if self._database is not None:
            try:
                self._database.close()
            except Exception:  # noqa: BLE001 - teardown must never raise
                logger.debug("could not close the database cleanly", exc_info=True)
            self._database = None

    # -------------------------------------------------------------------------
    # Internal callbacks
    # -------------------------------------------------------------------------
    def _on_subtitle_notice(self, level: str, message: str) -> None:
        """Forward a subtitle notice to the UI.

        **This is called from background threads.**  The sidecar loader runs on the task
        runner, and it reports success/failure through this callback; the window's
        ``post_notice`` marshals the toast onto the GUI thread, which is required because a
        toast is a ``QWidget``.  Calling the toast manager directly here deadlocked the
        application on the third consecutive open of the same media.
        """
        if self._window is None:
            return
        self._window.post_notice(level, message)

    def _on_watchdog_notice(self, level: str, message: str) -> None:
        """Forward a watchdog notice to the UI.  Also called from the watchdog's thread."""
        if self._window is None:
            return
        self._window.post_notice(level, message)

    def _on_watchdog_give_up(self) -> None:
        if self._window is not None:
            self._window.post_notice("error", t("message.stream_offline"))
