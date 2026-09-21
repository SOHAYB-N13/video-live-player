"""Typed row models for the persistence layer.

These dataclasses are the boundary between SQL and the rest of the application: no other
module constructs raw rows or writes SQL, so a schema change is contained to this package.

Every model is a plain dataclass with ``slots`` for a small memory win and, more
importantly, to make accidental attribute typos fail loudly instead of silently creating a
new attribute.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

__all__ = [
    "utc_now",
    "parse_timestamp",
    "StreamRecord",
    "CategoryRecord",
    "SubtitlePreferenceRecord",
    "EventLogRecord",
    "PlaybackHistoryRecord",
]


def utc_now() -> str:
    """Current UTC time as an ISO-8601 string, the canonical storage format.

    Stored as text rather than a native datetime because SQLite has no date type, and
    ISO-8601 sorts correctly as a string — which keeps queries simple.
    """
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse a stored timestamp, tolerating the formats older rows may use."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    # Normalise naive timestamps so comparisons never mix aware and naive datetimes.
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


@dataclass(slots=True)
class StreamRecord:
    """A saved stream in the user's library."""

    id: int = 0
    uri: str = ""
    name: str = ""
    category: str = ""
    kind: str = ""
    favorite: bool = False
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""
    last_played_at: str = ""
    play_count: int = 0

    @property
    def display_name(self) -> str:
        """The name to show, falling back to the URL so the UI never renders a blank row."""
        return self.name or self.uri

    @property
    def last_played_datetime(self) -> datetime | None:
        """``last_played_at`` as a datetime, or ``None``."""
        return parse_timestamp(self.last_played_at)

    def matches(self, query: str) -> bool:
        """Case-insensitive substring match across the searchable fields.

        Implemented in Python as well as in SQL so that callers holding an already-loaded
        list (the library panel) can filter without another round trip.
        """
        if not query:
            return True
        needle = query.casefold()
        return any(
            needle in value.casefold()
            for value in (self.name, self.uri, self.category, self.notes)
        )


@dataclass(slots=True)
class CategoryRecord:
    """A user-defined library category."""

    id: int = 0
    name: str = ""
    color: str = ""
    sort_order: int = 0


@dataclass(slots=True)
class SubtitlePreferenceRecord:
    """A remembered subtitle choice, either global or scoped to one stream.

    ``scope`` is ``"global"`` with an empty ``scope_key``, or ``"stream"`` with the URI as
    the key.  This is what lets a user set Persian subtitles once and have every stream
    honour it, while still allowing a per-stream override.
    """

    id: int = 0
    scope: str = "global"
    scope_key: str = ""
    language: str = ""
    font_family: str = ""
    font_size: int | None = None
    delay_ms: int = 0
    style_preset: str = ""
    updated_at: str = ""


@dataclass(slots=True)
class EventLogRecord:
    """A persisted error or notification, for the diagnostics view.

    The rotating text log is for developers; this table is what the application can query
    and display ("3 errors in the last 24 hours").
    """

    id: int = 0
    created_at: str = ""
    level: str = "info"
    category: str = ""
    message: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, object]:
        """Plain dictionary form, used when exporting diagnostics."""
        return {
            "created_at": self.created_at,
            "level": self.level,
            "category": self.category,
            "message": self.message,
            "detail": self.detail,
        }


@dataclass(slots=True)
class PlaybackHistoryRecord:
    """Where the user stopped watching one media item, so playback can resume later.

    ``media_key`` is the canonical media identifier — the same normalised URI the rest of
    the application uses (``streams.uri``, per-stream subtitle preferences), so a row here
    belongs to exactly one media no matter how many times the player is recreated.
    """

    id: int = 0
    media_key: str = ""
    position_ms: int = 0
    duration_ms: int = 0
    completed: bool = False
    updated_at: str = ""

    @property
    def updated_datetime(self) -> datetime | None:
        """``updated_at`` as a datetime, or ``None``."""
        return parse_timestamp(self.updated_at)


@dataclass(slots=True)
class LibraryStatistics:
    """Aggregate numbers for the library summary."""

    total_streams: int = 0
    favorites: int = 0
    categories: list[str] = field(default_factory=list)
    last_played: str = ""

    @property
    def has_data(self) -> bool:
        return self.total_streams > 0
