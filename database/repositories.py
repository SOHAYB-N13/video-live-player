"""Repositories: every SQL statement in the application lives here.

The repositories translate between :mod:`LiveStreamer.database.models` dataclasses and
SQLite rows.  Nothing above this layer writes SQL, which means:

* the UI and services deal only in typed objects,
* a schema change touches exactly one package,
* every query is testable against an in-memory database.

Each repository is stateless with respect to the database handle it is given, so they are
safe to share across threads — the underlying :class:`~LiveStreamer.database.database.Database`
supplies a per-thread connection.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Sequence
from typing import Any

from LiveStreamer.database.database import Database
from LiveStreamer.database.models import (
    CategoryRecord,
    EventLogRecord,
    LibraryStatistics,
    PlaybackHistoryRecord,
    StreamRecord,
    SubtitlePreferenceRecord,
    utc_now,
)

__all__ = [
    "StreamRepository",
    "CategoryRepository",
    "SubtitlePreferenceRepository",
    "EventLogRepository",
    "PlaybackHistoryRepository",
    "Repositories",
]

logger = logging.getLogger(__name__)


def _escape_like(value: str) -> str:
    """Escape SQL ``LIKE`` wildcards so user input is matched literally.

    Without this, typing ``%`` into the library search box matches every row and ``_``
    matches any single character — a small bug that makes search feel broken.
    """
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# --------------------------------------------------------------------------------------
# Row converters
# --------------------------------------------------------------------------------------
def _stream_from_row(row: sqlite3.Row) -> StreamRecord:
    return StreamRecord(
        id=row["id"],
        uri=row["uri"],
        name=row["name"],
        category=row["category"],
        kind=row["kind"],
        favorite=bool(row["favorite"]),
        notes=row["notes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_played_at=row["last_played_at"],
        play_count=row["play_count"],
    )


def _category_from_row(row: sqlite3.Row) -> CategoryRecord:
    return CategoryRecord(
        id=row["id"], name=row["name"], color=row["color"], sort_order=row["sort_order"]
    )


def _preference_from_row(row: sqlite3.Row) -> SubtitlePreferenceRecord:
    return SubtitlePreferenceRecord(
        id=row["id"],
        scope=row["scope"],
        scope_key=row["scope_key"],
        language=row["language"],
        font_family=row["font_family"],
        font_size=row["font_size"],
        delay_ms=row["delay_ms"],
        style_preset=row["style_preset"],
        updated_at=row["updated_at"],
    )


def _event_from_row(row: sqlite3.Row) -> EventLogRecord:
    return EventLogRecord(
        id=row["id"],
        created_at=row["created_at"],
        level=row["level"],
        category=row["category"],
        message=row["message"],
        detail=row["detail"],
    )


def _history_from_row(row: sqlite3.Row) -> PlaybackHistoryRecord:
    return PlaybackHistoryRecord(
        id=row["id"],
        media_key=row["media_key"],
        position_ms=int(row["position_ms"]),
        duration_ms=int(row["duration_ms"]),
        completed=bool(row["completed"]),
        updated_at=row["updated_at"],
    )


# --------------------------------------------------------------------------------------
# Streams
# --------------------------------------------------------------------------------------
class StreamRepository:
    """The user's saved stream library."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def add(
        self,
        uri: str,
        *,
        name: str = "",
        category: str = "",
        kind: str = "",
        notes: str = "",
    ) -> StreamRecord:
        """Save a stream.  Saving a URL that already exists updates its metadata instead.

        Returning the existing record rather than raising keeps the "save current stream"
        action idempotent, which is what a user expects from a bookmark button.
        """
        now = utc_now()
        existing = self.get_by_uri(uri)
        if existing is not None:
            self.update(
                existing.id,
                name=name or existing.name,
                category=category or existing.category,
                kind=kind or existing.kind,
                notes=notes or existing.notes,
            )
            return self.get(existing.id) or existing

        cursor = self._db.execute(
            "INSERT INTO streams (uri, name, category, kind, notes, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (uri, name, category, kind, notes, now, now),
        )
        record = self.get(int(cursor.lastrowid or 0))
        if record is None:  # pragma: no cover - the insert just succeeded
            raise RuntimeError("the stream could not be read back after insertion")
        return record

    def get(self, stream_id: int) -> StreamRecord | None:
        """Fetch a stream by primary key."""
        row = self._db.query_one("SELECT * FROM streams WHERE id = ?", (stream_id,))
        return _stream_from_row(row) if row else None

    def get_by_uri(self, uri: str) -> StreamRecord | None:
        """Fetch a stream by its URL."""
        row = self._db.query_one("SELECT * FROM streams WHERE uri = ?", (uri,))
        return _stream_from_row(row) if row else None

    def list_all(self, *, order: str = "name") -> list[StreamRecord]:
        """List every saved stream.

        ``order`` accepts ``"name"``, ``"recent"``, ``"added"`` or ``"plays"``; anything else
        falls back to name order rather than raising, because a bad sort key from the UI
        should never be fatal.
        """
        clauses = {
            "name": "name COLLATE NOCASE ASC, uri ASC",
            "recent": "last_played_at DESC, name COLLATE NOCASE ASC",
            "added": "created_at DESC, name COLLATE NOCASE ASC",
            "plays": "play_count DESC, name COLLATE NOCASE ASC",
            "category": "category COLLATE NOCASE ASC, name COLLATE NOCASE ASC",
        }
        order_by = clauses.get(order, clauses["name"])
        rows = self._db.query(f"SELECT * FROM streams ORDER BY {order_by}")
        return [_stream_from_row(row) for row in rows]

    def search(self, query: str, *, limit: int = 200) -> list[StreamRecord]:
        """Search name, URL, category and notes.

        Uses SQL ``LIKE`` with an escaped pattern so that a user typing ``%`` searches for a
        literal percent sign instead of matching everything.
        """
        if not query.strip():
            return self.list_all()[:limit]
        pattern = f"%{_escape_like(query.strip())}%"
        rows = self._db.query(
            "SELECT * FROM streams "
            "WHERE name LIKE ? ESCAPE '\\' "
            "   OR uri LIKE ? ESCAPE '\\' "
            "   OR category LIKE ? ESCAPE '\\' "
            "   OR notes LIKE ? ESCAPE '\\' "
            "ORDER BY favorite DESC, name COLLATE NOCASE ASC LIMIT ?",
            (pattern, pattern, pattern, pattern, limit),
        )
        return [_stream_from_row(row) for row in rows]

    def update(self, stream_id: int, **fields: Any) -> None:
        """Update the supplied columns of a stream."""
        allowed = {"name", "category", "kind", "notes", "favorite", "uri"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        updates["updated_at"] = utc_now()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        parameters = [*updates.values(), stream_id]
        self._db.execute(f"UPDATE streams SET {assignments} WHERE id = ?", parameters)

    def rename(self, stream_id: int, name: str) -> None:
        """Rename a stream."""
        self.update(stream_id, name=name.strip())

    def set_category(self, stream_id: int, category: str) -> None:
        """Move a stream into a category."""
        self.update(stream_id, category=category.strip())

    def toggle_favorite(self, stream_id: int) -> bool:
        """Flip the favourite flag and return its new value."""
        row = self._db.query_one("SELECT favorite FROM streams WHERE id = ?", (stream_id,))
        if row is None:
            return False
        new_value = not bool(row["favorite"])
        self.update(stream_id, favorite=new_value)
        return new_value

    def delete(self, stream_id: int) -> bool:
        """Delete a stream, returning whether a row was removed."""
        cursor = self._db.execute("DELETE FROM streams WHERE id = ?", (stream_id,))
        return cursor.rowcount > 0

    def delete_by_uri(self, uri: str) -> bool:
        """Delete a stream by URL."""
        cursor = self._db.execute("DELETE FROM streams WHERE uri = ?", (uri,))
        return cursor.rowcount > 0

    def record_play(self, uri: str, *, name: str = "", kind: str = "") -> None:
        """Bump the play counter and timestamp for a URL.

        Creates the row when it does not exist yet, so "recently played" works even for
        streams the user never explicitly saved.
        """
        now = utc_now()
        with self._db.transaction() as connection:
            existing = connection.execute(
                "SELECT id, name, kind FROM streams WHERE uri = ?", (uri,)
            ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO streams (uri, name, category, kind, created_at, updated_at, "
                    "last_played_at, play_count) VALUES (?, ?, '', ?, ?, ?, ?, 1)",
                    (uri, name, kind, now, now, now),
                )
            else:
                # Keep an existing user-assigned name; only fill in a missing one.
                connection.execute(
                    "UPDATE streams SET last_played_at = ?, play_count = play_count + 1, "
                    "updated_at = ?, name = CASE WHEN name = '' THEN ? ELSE name END, "
                    "kind = CASE WHEN kind = '' THEN ? ELSE kind END WHERE id = ?",
                    (now, now, name, kind, existing["id"]),
                )

    def categories(self) -> list[str]:
        """Distinct non-empty categories currently in use."""
        rows = self._db.query(
            "SELECT DISTINCT category FROM streams WHERE category <> '' "
            "ORDER BY category COLLATE NOCASE ASC"
        )
        return [row["category"] for row in rows]

    def statistics(self) -> LibraryStatistics:
        """Aggregate library numbers for the summary panel."""
        stats = LibraryStatistics()
        stats.total_streams = int(self._db.scalar("SELECT COUNT(*) FROM streams", default=0) or 0)
        stats.favorites = int(
            self._db.scalar("SELECT COUNT(*) FROM streams WHERE favorite = 1", default=0) or 0
        )
        stats.categories = self.categories()
        last = self._db.scalar(
            "SELECT MAX(last_played_at) FROM streams WHERE last_played_at <> ''", default=""
        )
        stats.last_played = str(last or "")
        return stats


# --------------------------------------------------------------------------------------
# Categories
# --------------------------------------------------------------------------------------
class CategoryRepository:
    """User-defined categories for organising the library."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def add(self, name: str, *, color: str = "", sort_order: int = 0) -> CategoryRecord:
        """Create a category, or return the existing one with that name."""
        name = name.strip()
        if not name:
            raise ValueError("a category name is required")
        self._db.execute(
            "INSERT OR IGNORE INTO categories (name, color, sort_order) VALUES (?, ?, ?)",
            (name, color, sort_order),
        )
        record = self.get_by_name(name)
        if record is None:  # pragma: no cover - the insert just succeeded
            raise RuntimeError("the category could not be read back after insertion")
        return record

    def get_by_name(self, name: str) -> CategoryRecord | None:
        """Fetch a category by name."""
        row = self._db.query_one("SELECT * FROM categories WHERE name = ?", (name,))
        return _category_from_row(row) if row else None

    def list_all(self) -> list[CategoryRecord]:
        """All categories, in display order."""
        rows = self._db.query(
            "SELECT * FROM categories ORDER BY sort_order ASC, name COLLATE NOCASE ASC"
        )
        return [_category_from_row(row) for row in rows]

    def rename(self, category_id: int, new_name: str) -> None:
        """Rename a category and move its streams with it.

        Performed in one transaction so the library can never end up with streams pointing at
        a category that no longer exists.
        """
        new_name = new_name.strip()
        if not new_name:
            return
        existing = self._db.query_one("SELECT name FROM categories WHERE id = ?", (category_id,))
        if existing is None:
            return
        old_name = existing["name"]
        with self._db.transaction() as connection:
            connection.execute(
                "UPDATE categories SET name = ? WHERE id = ?", (new_name, category_id)
            )
            connection.execute(
                "UPDATE streams SET category = ? WHERE category = ?", (new_name, old_name)
            )

    def delete(self, category_id: int, *, clear_streams: bool = True) -> bool:
        """Delete a category, optionally unassigning its streams."""
        row = self._db.query_one("SELECT name FROM categories WHERE id = ?", (category_id,))
        if row is None:
            return False
        with self._db.transaction() as connection:
            if clear_streams:
                connection.execute(
                    "UPDATE streams SET category = '' WHERE category = ?", (row["name"],)
                )
            connection.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        return True


# --------------------------------------------------------------------------------------
# Subtitle preferences
# --------------------------------------------------------------------------------------
class SubtitlePreferenceRepository:
    """Global and per-stream subtitle preferences."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def save(self, record: SubtitlePreferenceRecord) -> None:
        """Insert or update a preference record."""
        record.updated_at = record.updated_at or utc_now()
        self._db.execute(
            "INSERT INTO subtitle_preferences (scope, scope_key, language, font_family, "
            "font_size, delay_ms, style_preset, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(scope, scope_key) DO UPDATE SET "
            "  language = excluded.language, font_family = excluded.font_family, "
            "  font_size = excluded.font_size, delay_ms = excluded.delay_ms, "
            "  style_preset = excluded.style_preset, updated_at = excluded.updated_at",
            (
                record.scope,
                record.scope_key,
                record.language,
                record.font_family,
                record.font_size,
                record.delay_ms,
                record.style_preset,
                record.updated_at,
            ),
        )

    def load(self, scope: str, scope_key: str = "") -> SubtitlePreferenceRecord | None:
        """Fetch the preference for a scope."""
        row = self._db.query_one(
            "SELECT * FROM subtitle_preferences WHERE scope = ? AND scope_key = ?",
            (scope, scope_key),
        )
        return _preference_from_row(row) if row else None

    def load_for_stream(self, uri: str) -> SubtitlePreferenceRecord | None:
        """Fetch the per-stream preference, falling back to the global one.

        The fallback is what makes "set Persian once, apply everywhere" work while still
        allowing a single stream to be overridden.
        """
        return self.load("stream", uri) or self.load("global", "")

    def list_by_scope(self, scope: str) -> list[SubtitlePreferenceRecord]:
        """List every preference record in one scope, most recently updated first."""
        rows = self._db.query(
            "SELECT * FROM subtitle_preferences WHERE scope = ? ORDER BY updated_at DESC",
            (scope,),
        )
        return [_preference_from_row(row) for row in rows]

    def delete(self, scope: str, scope_key: str = "") -> bool:
        """Remove a preference."""
        cursor = self._db.execute(
            "DELETE FROM subtitle_preferences WHERE scope = ? AND scope_key = ?",
            (scope, scope_key),
        )
        return cursor.rowcount > 0


# --------------------------------------------------------------------------------------
# Event log
# --------------------------------------------------------------------------------------
class EventLogRepository:
    """Persisted errors and notifications."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def record(
        self, message: str, *, level: str = "info", category: str = "", detail: str = ""
    ) -> int:
        """Append an entry and return its id."""
        cursor = self._db.execute(
            "INSERT INTO event_log (created_at, level, category, message, detail) "
            "VALUES (?, ?, ?, ?, ?)",
            (utc_now(), level, category, message, detail[:4000]),
        )
        return int(cursor.lastrowid or 0)

    def recent(self, *, limit: int = 200, level: str = "") -> list[EventLogRecord]:
        """Recent entries, newest first, optionally filtered by level."""
        if level:
            rows = self._db.query(
                "SELECT * FROM event_log WHERE level = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (level, limit),
            )
        else:
            rows = self._db.query(
                "SELECT * FROM event_log ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            )
        return [_event_from_row(row) for row in rows]

    def count_by_level(self, level: str) -> int:
        """Number of entries at one level."""
        return int(
            self._db.scalar("SELECT COUNT(*) FROM event_log WHERE level = ?", (level,), default=0)
            or 0
        )

    def clear(self, *, keep_days: int = 0) -> int:
        """Clear entries, optionally keeping only those newer than *keep_days*."""
        if keep_days > 0:
            cursor = self._db.execute(
                "DELETE FROM event_log WHERE created_at < datetime('now', ?)",
                (f"-{int(keep_days)} days",),
            )
        else:
            cursor = self._db.execute("DELETE FROM event_log")
        return max(0, cursor.rowcount)


# --------------------------------------------------------------------------------------
# Playback history (resume playback)
# --------------------------------------------------------------------------------------
class PlaybackHistoryRepository:
    """Per-media resume positions.

    One row per media, updated in place: re-watching an item moves its row rather than
    appending a new one, so the table stays small no matter how often something is played.
    """

    def __init__(self, database: Database) -> None:
        self._db = database

    def save_position(self, media_key: str, position_ms: int, duration_ms: int) -> None:
        """Insert or update the resume point for *media_key*, clearing completion.

        Saving a position implicitly means "not finished": a media that was completed and
        is being watched again becomes resumable from its new position.
        """
        self._db.execute(
            "INSERT INTO playback_history (media_key, position_ms, duration_ms, completed, "
            "updated_at) VALUES (?, ?, ?, 0, ?) "
            "ON CONFLICT(media_key) DO UPDATE SET "
            "  position_ms = excluded.position_ms, duration_ms = excluded.duration_ms, "
            "  completed = 0, updated_at = excluded.updated_at",
            (media_key, max(0, int(position_ms)), max(0, int(duration_ms)), utc_now()),
        )

    def get(self, media_key: str) -> PlaybackHistoryRecord | None:
        """Fetch the history row for *media_key*, or ``None``."""
        row = self._db.query_one(
            "SELECT * FROM playback_history WHERE media_key = ?", (media_key,)
        )
        return _history_from_row(row) if row else None

    def mark_completed(self, media_key: str, duration_ms: int = 0) -> None:
        """Record that *media_key* was watched to the end and drop its resume point.

        The row is kept (with ``completed = 1`` and a zeroed position) so "already
        watched" is distinguishable from "never seen" if a future feature wants it;
        a completed row is never a resume candidate.
        """
        existing = self.get(media_key)
        if existing is None:
            self._db.execute(
                "INSERT INTO playback_history (media_key, position_ms, duration_ms, "
                "completed, updated_at) VALUES (?, 0, ?, 1, ?)",
                (media_key, max(0, int(duration_ms)), utc_now()),
            )
        else:
            self._db.execute(
                "UPDATE playback_history SET position_ms = 0, completed = 1, "
                "duration_ms = CASE WHEN ? > 0 THEN ? ELSE duration_ms END, "
                "updated_at = ? WHERE media_key = ?",
                (max(0, int(duration_ms)), max(0, int(duration_ms)), utc_now(), media_key),
            )

    def clear(self, media_key: str) -> bool:
        """Delete the history row for *media_key*, returning whether one existed."""
        cursor = self._db.execute(
            "DELETE FROM playback_history WHERE media_key = ?", (media_key,)
        )
        return cursor.rowcount > 0

    def prune(self, *, keep_days: int = 30, keep_at_least: int = 50) -> int:
        """Delete old rows, returning how many were removed.

        Two guardrails so cleanup can never surprise: the *keep_at_least* most recently
        updated rows are always kept regardless of age, and anything newer than
        *keep_days* is kept regardless of count.
        """
        rows = self._db.query(
            "SELECT id FROM playback_history WHERE updated_at < datetime('now', ?) "
            "ORDER BY updated_at DESC, id DESC",
            (f"-{int(keep_days)} days",),
        )
        stale_ids = [int(row["id"]) for row in rows[int(keep_at_least):]]
        if not stale_ids:
            return 0
        placeholders = ", ".join("?" for _ in stale_ids)
        cursor = self._db.execute(
            f"DELETE FROM playback_history WHERE id IN ({placeholders})", stale_ids
        )
        return max(0, cursor.rowcount)


# --------------------------------------------------------------------------------------
# Aggregate
# --------------------------------------------------------------------------------------
class Repositories:
    """Convenience bundle so consumers depend on one object rather than several.

    Also exposes :meth:`statistics`, which aggregates the library numbers — the kind of
    cross-repository query that would otherwise leak into the UI layer.
    """

    def __init__(self, database: Database) -> None:
        self.database = database
        self.streams = StreamRepository(database)
        self.categories = CategoryRepository(database)
        self.subtitle_preferences = SubtitlePreferenceRepository(database)
        self.event_log = EventLogRepository(database)
        self.playback_history = PlaybackHistoryRepository(database)

    def statistics(self) -> LibraryStatistics:
        """Aggregate library statistics."""
        return self.streams.statistics()

    def close(self) -> None:
        """Close the underlying database."""
        self.database.close()
