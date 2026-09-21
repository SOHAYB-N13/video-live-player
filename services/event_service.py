"""Event service: persistent notifications, playback errors and crash records.

The brief asks for logging that stores "playback errors, network errors, crash logs".  The
rotating text log in :mod:`LiveStreamer.app.lifecycle` covers the developer-facing side; this
service covers the user-facing side by recording structured entries in the database, which
the application can then query and display ("this stream failed three times last week").

Keeping it separate from the text log matters: a text log is for reading, a table is for
querying, and mixing the two produces something bad at both jobs.
"""

from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass
from typing import Any

from LiveStreamer.database.models import EventLogRecord
from LiveStreamer.database.repositories import Repositories

__all__ = ["EventService", "EventLevel"]

logger = logging.getLogger(__name__)


class EventLevel:
    """Levels stored in the event log.

    A plain string namespace rather than an enum so that values written by an older build are
    never rejected by a newer one.
    """

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    CRASH = "crash"

    ALL = (INFO, SUCCESS, WARNING, ERROR, CRASH)


@dataclass(slots=True)
class EventSummary:
    """Counts used by the diagnostics view."""

    info: int = 0
    success: int = 0
    warning: int = 0
    error: int = 0
    crash: int = 0

    @property
    def total(self) -> int:
        return self.info + self.success + self.warning + self.error + self.crash

    @property
    def has_problems(self) -> bool:
        """Whether anything at warning level or above was recorded."""
        return self.warning + self.error + self.crash > 0


class EventService:
    """Records and queries structured application events.

    Every method swallows database failures after logging them.  That is intentional: this
    service is called from error paths, and an error-reporting mechanism that can itself raise
    turns one failure into two.
    """

    def __init__(self, repositories: Repositories) -> None:
        self._repos = repositories

    # ==================================================================================
    # Recording
    # ==================================================================================
    def record(
        self,
        message: str,
        *,
        level: str = EventLevel.INFO,
        category: str = "",
        detail: str = "",
    ) -> int:
        """Append an entry, returning its id (``0`` on failure)."""
        try:
            return self._repos.event_log.record(
                message, level=level, category=category, detail=detail
            )
        except Exception:  # noqa: BLE001 - error reporting must never raise
            logger.exception("could not record event: %s", message)
            return 0

    def info(self, message: str, *, category: str = "", detail: str = "") -> int:
        """Record an informational event."""
        return self.record(message, level=EventLevel.INFO, category=category, detail=detail)

    def success(self, message: str, *, category: str = "", detail: str = "") -> int:
        """Record a successful operation."""
        return self.record(message, level=EventLevel.SUCCESS, category=category, detail=detail)

    def warning(self, message: str, *, category: str = "", detail: str = "") -> int:
        """Record a warning."""
        return self.record(message, level=EventLevel.WARNING, category=category, detail=detail)

    def error(self, message: str, *, category: str = "", detail: str = "") -> int:
        """Record an error."""
        return self.record(message, level=EventLevel.ERROR, category=category, detail=detail)

    def network_error(self, message: str, *, url: str = "", detail: str = "") -> int:
        """Record a network failure, tagged so the diagnostics view can group them."""
        return self.record(
            message,
            level=EventLevel.ERROR,
            category="network",
            detail=f"{url}\n{detail}".strip(),
        )

    def playback_error(self, message: str, *, url: str = "", detail: str = "") -> int:
        """Record a playback failure."""
        return self.record(
            message,
            level=EventLevel.ERROR,
            category="playback",
            detail=f"{url}\n{detail}".strip(),
        )

    def crash(
        self,
        exception: BaseException,
        *,
        context: str = "",
        include_traceback: bool = True,
    ) -> int:
        """Record an unhandled exception.

        The full traceback is stored because a crash report without one is nearly useless for
        diagnosis — and because this is the only place the traceback survives after the
        process exits.
        """
        detail = ""
        if include_traceback:
            detail = "".join(
                traceback.format_exception(type(exception), exception, exception.__traceback__)
            )
        if context:
            detail = f"{context}\n\n{detail}"

        logger.critical("crash recorded: %s", exception, exc_info=exception)
        return self.record(
            f"{type(exception).__name__}: {exception}",
            level=EventLevel.CRASH,
            category="crash",
            detail=detail,
        )

    # ==================================================================================
    # Queries
    # ==================================================================================
    def recent(self, *, limit: int = 200, level: str = "") -> list[EventLogRecord]:
        """Recent entries, newest first."""
        try:
            return self._repos.event_log.recent(limit=limit, level=level)
        except Exception:  # noqa: BLE001
            logger.exception("could not read the event log")
            return []

    def problems(self, *, limit: int = 100) -> list[EventLogRecord]:
        """Entries at warning level or above, which is what a user wants to review."""
        entries: list[EventLogRecord] = []
        for level in (EventLevel.CRASH, EventLevel.ERROR, EventLevel.WARNING):
            entries.extend(self.recent(limit=limit, level=level))
        entries.sort(key=lambda entry: entry.created_at, reverse=True)
        return entries[:limit]

    def summary(self) -> EventSummary:
        """Counts per level."""
        summary = EventSummary()
        try:
            summary.info = self._repos.event_log.count_by_level(EventLevel.INFO)
            summary.success = self._repos.event_log.count_by_level(EventLevel.SUCCESS)
            summary.warning = self._repos.event_log.count_by_level(EventLevel.WARNING)
            summary.error = self._repos.event_log.count_by_level(EventLevel.ERROR)
            summary.crash = self._repos.event_log.count_by_level(EventLevel.CRASH)
        except Exception:  # noqa: BLE001
            logger.exception("could not summarise the event log")
        return summary

    def clear(self, *, keep_days: int = 0) -> int:
        """Clear entries, optionally keeping only those newer than *keep_days*."""
        try:
            return self._repos.event_log.clear(keep_days=keep_days)
        except Exception:  # noqa: BLE001
            logger.exception("could not clear the event log")
            return 0

    def export(self, destination: str) -> int:
        """Write the event log to a text file for a bug report."""
        entries = self.recent(limit=1000)
        lines: list[str] = []
        for entry in entries:
            lines.append(f"[{entry.created_at}] {entry.level.upper():8s} {entry.category}")
            lines.append(f"    {entry.message}")
            if entry.detail:
                for detail_line in entry.detail.splitlines():
                    lines.append(f"    | {detail_line}")
            lines.append("")
        try:
            with open(destination, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("\n".join(lines))
        except OSError:
            logger.exception("could not export the event log to %s", destination)
            return 0
        return len(entries)

    def diagnostics(self) -> dict[str, Any]:
        """Combined diagnostics payload for the About dialog."""
        summary = self.summary()
        return {
            "total": summary.total,
            "warnings": summary.warning,
            "errors": summary.error,
            "crashes": summary.crash,
            "has_problems": summary.has_problems,
        }
