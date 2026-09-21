"""SQLite connection management, schema definition and migrations.

Design decisions worth stating, because they are what make the persistence layer safe to
call from a desktop application:

**Thread-local connections.**  ``sqlite3`` connections are not shareable across threads.  A
background worker that probed a stream must not use the GUI thread's connection, so each
thread gets its own, created lazily.  Combined with WAL mode this allows a reader and a
writer to proceed concurrently instead of one blocking the other.

**Write-ahead logging.**  WAL dramatically reduces the chance of the UI stalling behind a
write, and it survives a crash without corrupting the database.

**Versioned migrations.**  The schema version is stored in the database itself and every
migration is a numbered, idempotent step.  An older database is upgraded in place; a newer
one is refused rather than silently misread.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

__all__ = ["Database", "DatabaseError", "SCHEMA_VERSION", "MIGRATIONS"]

logger = logging.getLogger(__name__)

#: Current schema version.  Increment when adding a migration.
SCHEMA_VERSION = 2


class DatabaseError(RuntimeError):
    """Raised when the database cannot be opened, migrated or queried."""


#: Ordered migrations.  ``MIGRATIONS[n]`` upgrades version ``n`` to ``n + 1``.  Each entry
#: must be a list of statements that is safe to run exactly once.
MIGRATIONS: dict[int, list[str]] = {
    0: [
        """
        CREATE TABLE IF NOT EXISTS streams (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            uri            TEXT    NOT NULL UNIQUE,
            name           TEXT    NOT NULL DEFAULT '',
            category       TEXT    NOT NULL DEFAULT '',
            kind           TEXT    NOT NULL DEFAULT '',
            favorite       INTEGER NOT NULL DEFAULT 0,
            notes          TEXT    NOT NULL DEFAULT '',
            created_at     TEXT    NOT NULL,
            updated_at     TEXT    NOT NULL,
            last_played_at TEXT    NOT NULL DEFAULT '',
            play_count     INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_streams_name ON streams(name)",
        "CREATE INDEX IF NOT EXISTS idx_streams_category ON streams(category)",
        "CREATE INDEX IF NOT EXISTS idx_streams_last_played ON streams(last_played_at DESC)",
        """
        CREATE TABLE IF NOT EXISTS categories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT    NOT NULL UNIQUE,
            color      TEXT    NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS subtitle_preferences (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            scope        TEXT    NOT NULL DEFAULT 'global',
            scope_key    TEXT    NOT NULL DEFAULT '',
            language     TEXT    NOT NULL DEFAULT '',
            font_family  TEXT    NOT NULL DEFAULT '',
            font_size    INTEGER,
            delay_ms     INTEGER NOT NULL DEFAULT 0,
            style_preset TEXT    NOT NULL DEFAULT '',
            updated_at   TEXT    NOT NULL,
            UNIQUE(scope, scope_key)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS event_log (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT    NOT NULL,
            level      TEXT    NOT NULL DEFAULT 'info',
            category   TEXT    NOT NULL DEFAULT '',
            message    TEXT    NOT NULL,
            detail     TEXT    NOT NULL DEFAULT ''
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_event_log_created ON event_log(created_at DESC)",
    ],
    1: [
        # Resume-playback history: one row per media, keyed by the same canonical media
        # identifier the rest of the application uses.  Positions are updated in place —
        # the table never grows from re-watching the same item.
        """
        CREATE TABLE IF NOT EXISTS playback_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            media_key   TEXT    NOT NULL UNIQUE,
            position_ms INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            completed   INTEGER NOT NULL DEFAULT 0,
            updated_at  TEXT    NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_playback_history_updated "
        "ON playback_history(updated_at DESC)",
    ],
}


class Database:
    """Owns the SQLite file, its connections and its schema.

    Parameters
    ----------
    path:
        Database file.  ``":memory:"`` is supported and used by the test-suite.
    timeout:
        Seconds to wait for a lock before raising, which is what turns a transient
        contention into a short pause rather than an immediate error.
    """

    def __init__(self, path: str | Path = ":memory:", *, timeout: float = 10.0) -> None:
        self._path = str(path)
        self._timeout = timeout
        self._local = threading.local()
        self._lock = threading.RLock()
        self._connections: list[sqlite3.Connection] = []
        self._initialised = False
        self._version = 0
        self._uri = False

        if self._path == ":memory:":
            # A plain ":memory:" database is private to each connection, so a per-thread
            # connection scheme would give every thread its own empty database — a subtle
            # and very confusing failure.  A named shared-cache database makes all threads
            # see the same data, matching the behaviour of a file-backed database.
            self._connect_target = f"file:livestreamer-{id(self)}?mode=memory&cache=shared"
            self._uri = True
        else:
            self._connect_target = self._path
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)

    # ==================================================================================
    # Connection handling
    # ==================================================================================
    @property
    def path(self) -> str:
        """Location of the database file."""
        return self._path

    @property
    def version(self) -> int:
        """Schema version currently in use."""
        return self._version

    def _connect(self) -> sqlite3.Connection:
        """Return this thread's connection, creating it on first use."""
        connection = getattr(self._local, "connection", None)
        if connection is not None:
            return connection

        try:
            connection = sqlite3.connect(
                self._connect_target,
                timeout=self._timeout,
                check_same_thread=False,
                isolation_level=None,  # autocommit; transactions are explicit
                uri=self._uri,
            )
        except sqlite3.Error as exc:
            raise DatabaseError(f"Could not open the database at {self._path}: {exc}") from exc

        connection.row_factory = sqlite3.Row
        try:
            # WAL lets a reader proceed while a writer holds the lock, which is what keeps
            # the UI responsive while a background task records state.  It is unavailable
            # for in-memory databases, hence the guard.
            if not self._uri:
                connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=NORMAL")
            connection.execute("PRAGMA busy_timeout=10000")
        except sqlite3.Error:
            logger.debug("could not apply all SQLite pragmas", exc_info=True)

        self._local.connection = connection
        with self._lock:
            self._connections.append(connection)
        return connection

    @property
    def connection(self) -> sqlite3.Connection:
        """The calling thread's connection."""
        return self._connect()

    # ==================================================================================
    # Schema
    # ==================================================================================
    def initialise(self) -> int:
        """Create or upgrade the schema.  Safe to call more than once."""
        with self._lock:
            if self._initialised:
                return self._version

            connection = self._connect()
            self._version = self._read_version(connection)

            if self._version > SCHEMA_VERSION:
                raise DatabaseError(
                    f"The database at {self._path} uses schema version {self._version}, "
                    f"but this build supports at most {SCHEMA_VERSION}. "
                    "Upgrade LiveStreamer, or point it at a different data directory."
                )

            while self._version < SCHEMA_VERSION:
                migration = MIGRATIONS.get(self._version)
                if migration is None:
                    raise DatabaseError(
                        f"No migration path from schema version {self._version}."
                    )
                logger.info("migrating database %s -> %s", self._version, self._version + 1)
                try:
                    connection.execute("BEGIN")
                    for statement in migration:
                        connection.execute(statement)
                    connection.execute(
                        "INSERT OR REPLACE INTO schema_version (version) VALUES (?)",
                        (self._version + 1,),
                    )
                    connection.execute("COMMIT")
                except sqlite3.Error:
                    connection.execute("ROLLBACK")
                    raise
                self._version += 1

            self._initialised = True
            return self._version

    @staticmethod
    def _read_version(connection: sqlite3.Connection) -> int:
        """Read the stored schema version, returning ``0`` for a fresh database."""
        try:
            row = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_version'"
            ).fetchone()
            if row is None:
                connection.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
                connection.execute("INSERT INTO schema_version (version) VALUES (0)")
                return 0
            stored = connection.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
            return int(stored[0]) if stored else 0
        except sqlite3.Error as exc:
            raise DatabaseError(f"Could not read the schema version: {exc}") from exc

    # ==================================================================================
    # Query helpers
    # ==================================================================================
    def execute(self, sql: str, parameters: Sequence[Any] = ()) -> sqlite3.Cursor:
        """Run a single statement, converting SQLite errors into :class:`DatabaseError`."""
        try:
            return self._connect().execute(sql, parameters)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Query failed: {exc}\nSQL: {sql.strip()}") from exc

    def execute_many(self, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        """Run a statement for every row in *rows*."""
        try:
            self._connect().executemany(sql, rows)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Batch query failed: {exc}\nSQL: {sql.strip()}") from exc

    def query(self, sql: str, parameters: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """Run a query and return every row."""
        return list(self.execute(sql, parameters).fetchall())

    def query_one(self, sql: str, parameters: Sequence[Any] = ()) -> sqlite3.Row | None:
        """Run a query and return the first row, or ``None``."""
        return self.execute(sql, parameters).fetchone()

    def scalar(self, sql: str, parameters: Sequence[Any] = (), default: Any = None) -> Any:
        """Run a query and return the first column of the first row."""
        row = self.query_one(sql, parameters)
        if row is None or len(row) == 0:
            return default
        return row[0]

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a block inside a transaction, rolling back on any exception.

        Nested calls join the outer transaction rather than starting a second one, because
        SQLite has no true nested transactions and a naive implementation deadlocks.
        """
        connection = self._connect()
        if getattr(self._local, "in_transaction", False):
            # Already inside a transaction: participate in it.
            yield connection
            return

        self._local.in_transaction = True
        try:
            connection.execute("BEGIN")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")
        except sqlite3.Error as exc:
            raise DatabaseError(f"Transaction failed: {exc}") from exc
        finally:
            self._local.in_transaction = False

    # ==================================================================================
    # Maintenance
    # ==================================================================================
    def integrity_check(self) -> bool:
        """Whether SQLite reports the database as structurally sound."""
        try:
            result = self.scalar("PRAGMA integrity_check", default="unknown")
            return str(result).lower() == "ok"
        except DatabaseError:
            return False

    def vacuum(self) -> None:
        """Reclaim space.  Worth running after deleting a large number of rows."""
        try:
            self._connect().execute("VACUUM")
        except sqlite3.Error:
            logger.warning("VACUUM failed", exc_info=True)

    def size_bytes(self) -> int:
        """Size of the database file on disk, including the WAL sidecar."""
        if self._path == ":memory:":
            return 0
        total = 0
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(self._path + suffix)
            if candidate.is_file():
                total += candidate.stat().st_size
        return total

    def close(self) -> None:
        """Close every connection opened by this instance.

        Called on shutdown, and also when the last thread that used the database exits.
        """
        with self._lock:
            for connection in self._connections:
                try:
                    connection.close()
                except sqlite3.Error:
                    continue
            self._connections.clear()
            self._local = threading.local()
            self._initialised = False

    def __enter__(self) -> "Database":
        self.initialise()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
