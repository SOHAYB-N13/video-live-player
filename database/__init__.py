"""Persistence layer.

``database``     connection management, schema and migrations
``models``       typed row models
``repositories`` every SQL statement in the application

Only this package writes SQL.  The services layer consumes repositories and exposes
use-case-shaped methods; the UI never touches either directly.
"""

from LiveStreamer.database.database import MIGRATIONS, SCHEMA_VERSION, Database, DatabaseError
from LiveStreamer.database.models import (
    CategoryRecord,
    EventLogRecord,
    LibraryStatistics,
    PlaybackHistoryRecord,
    StreamRecord,
    SubtitlePreferenceRecord,
    parse_timestamp,
    utc_now,
)
from LiveStreamer.database.repositories import (
    CategoryRepository,
    EventLogRepository,
    PlaybackHistoryRepository,
    Repositories,
    StreamRepository,
    SubtitlePreferenceRepository,
)

__all__ = [
    "Database",
    "DatabaseError",
    "SCHEMA_VERSION",
    "MIGRATIONS",
    "StreamRecord",
    "CategoryRecord",
    "SubtitlePreferenceRecord",
    "EventLogRecord",
    "PlaybackHistoryRecord",
    "LibraryStatistics",
    "utc_now",
    "parse_timestamp",
    "StreamRepository",
    "CategoryRepository",
    "SubtitlePreferenceRepository",
    "EventLogRepository",
    "PlaybackHistoryRepository",
    "Repositories",
]
