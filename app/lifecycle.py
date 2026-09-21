"""Application lifecycle: logging setup and crash handling."""

from __future__ import annotations

import datetime as _datetime
import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from LiveStreamer.config.manager import ConfigManager

__all__ = ["configure_logging", "install_exception_hook"]

#: Set once the handlers are in place, so the crash hook can write beside the log file.
_LOG_DIR: Path | None = None


def _has_console() -> bool:
    """Whether a usable standard stream exists.

    A PyInstaller ``--windowed`` build has **no console**: the bootloader leaves
    ``sys.stdout``/``sys.stderr`` as ``None`` rather than connecting them to a device.  A
    :class:`logging.StreamHandler` built on ``None`` does not fail at construction — it
    fails on the *first record*, from inside ``Handler.handleError``, which prints a
    "--- Logging error ---" traceback to a stream that does not exist.  The visible effect
    is nothing at all and the real effect is that every log record costs an exception.
    """
    return getattr(sys, "stdout", None) is not None and getattr(sys, "stderr", None) is not None


def configure_logging(config: ConfigManager) -> None:
    """Set up Python logging with console and optional rotating file output.

    The file handler is the authoritative one for a released build: it is the only channel
    that survives the absence of a console, and it is what a support request can be
    answered from.  It always goes to a user-writable location (``%APPDATA%`` on Windows),
    never beside the executable — an application installed under ``C:\\Program Files``
    cannot write to its own directory without elevation, and must not ask for it.
    """
    global _LOG_DIR
    from LiveStreamer.config.settings import LogLevel

    settings = config.logging
    level = getattr(logging, settings.level.value, logging.INFO)

    handlers: list[logging.Handler] = []

    if settings.console and _has_console():
        console = logging.StreamHandler(sys.stdout)
        console.setLevel(level)
        handlers.append(console)

    if settings.file:
        log_dir = Path(config.application.paths.logs_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _LOG_DIR = log_dir
        log_file = log_dir / "livestreamer.log"
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=settings.rotation_mb * 1024 * 1024,
            backupCount=settings.retention_files,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        handlers.append(file_handler)

    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    formatter = logging.Formatter(fmt, datefmt="%Y-%m-%d %H:%M:%S")

    root = logging.getLogger()
    root.setLevel(level)
    # Avoid duplicate handlers if this function is called more than once.
    for handler in list(root.handlers):
        root.removeHandler(handler)
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)

    # A windowed build with no console still needs *somewhere* to send a record if the file
    # handler itself fails; ``lastResort`` is what keeps such a failure from being raised
    # into application code.
    if not handlers:
        logging.lastResort = None

    # Quieten chatty third-party libraries
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)


def _write_crash_report(detail: str) -> Path | None:
    """Persist an uncaught-exception traceback beside the rotating log.

    A single always-appended file rather than a new one per crash: an application that
    crashes on startup would otherwise fill the data directory, and the sequence of crashes
    is more useful than any one of them.
    """
    if _LOG_DIR is None:
        return None
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        report = _LOG_DIR / "crash.log"
        stamp = _datetime.datetime.now().isoformat(timespec="seconds")
        with report.open("a", encoding="utf-8") as handle:
            handle.write(f"\n===== uncaught exception at {stamp} =====\n")
            handle.write(detail)
            if not detail.endswith("\n"):
                handle.write("\n")
        return report
    except OSError:
        return None


def install_exception_hook() -> None:
    """Replace :data:`sys.excepthook` so uncaught exceptions are logged before propagation.

    In a windowed build the default hook writes the traceback to ``sys.stderr``, which does
    not exist — so an uncaught exception in the released application would leave *no* trace
    anywhere at all.  The hook therefore records the traceback to the log file and to
    ``crash.log`` before chaining to the original hook, which is what makes a user-reported
    crash diagnosable instead of invisible.
    """
    _original = sys.excepthook

    def _hook(
        exc_type: type[BaseException], exc_value: BaseException, tb: Any
    ) -> None:
        detail = "".join(traceback.format_exception(exc_type, exc_value, tb))
        logging.getLogger("crash").critical("Uncaught exception:\n%s", detail)
        report = _write_crash_report(detail)
        if report is not None:
            logging.getLogger("crash").info("crash report written to %s", report)
        _original(exc_type, exc_value, tb)

    sys.excepthook = _hook
