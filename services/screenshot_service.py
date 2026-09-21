"""Screenshot service: naming, storage and retention.

Screenshots are the one artefact the application writes outside its own data directory, so
the policy matters: predictable names, a user-visible folder, and a bounded number of files
so the folder does not grow forever.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

__all__ = ["ScreenshotService", "ScreenshotRecord"]

logger = logging.getLogger(__name__)

#: Characters that are illegal in a filename on Windows.  Stripped rather than replaced with
#: a different character, so names stay readable.
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(slots=True)
class ScreenshotRecord:
    """A screenshot on disk."""

    path: Path
    created_at: float = 0.0
    size_bytes: int = 0

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def size_label(self) -> str:
        """Human readable size."""
        if self.size_bytes >= 1024 * 1024:
            return f"{self.size_bytes / (1024 * 1024):.2f} MiB"
        return f"{self.size_bytes / 1024:.0f} KiB"


class ScreenshotService:
    """Manages where screenshots are written and how many are kept."""

    def __init__(self, directory: str | Path, *, max_files: int = 300) -> None:
        self._directory = Path(directory)
        self._max_files = max_files
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.warning("could not create the screenshot directory %s", self._directory)

    @property
    def directory(self) -> Path:
        """Folder screenshots are written to."""
        return self._directory

    def destination_for(self, stream_name: str = "", *, suffix: str = ".png") -> Path:
        """Build a unique, readable filename for the next screenshot.

        The name is ``<stream>-<timestamp>``, which sorts chronologically and makes it obvious
        which stream a file came from.  A collision (two screenshots in the same second) gets
        a numeric suffix rather than overwriting.
        """
        stem = _safe_stem(stream_name) or "stream"
        stamp = time.strftime("%Y%m%d-%H%M%S")
        candidate = self._directory / f"{stem}-{stamp}{suffix}"

        counter = 2
        while candidate.exists():
            candidate = self._directory / f"{stem}-{stamp}-{counter}{suffix}"
            counter += 1
        return candidate

    def list_screenshots(self) -> list[ScreenshotRecord]:
        """Every screenshot in the directory, newest first."""
        records: list[ScreenshotRecord] = []
        try:
            entries = list(self._directory.iterdir())
        except OSError:
            return records

        for entry in entries:
            if not entry.is_file() or entry.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                continue
            try:
                stat = entry.stat()
            except OSError:
                continue
            records.append(
                ScreenshotRecord(path=entry, created_at=stat.st_mtime, size_bytes=stat.st_size)
            )

        records.sort(key=lambda record: record.created_at, reverse=True)
        return records

    def total_size_bytes(self) -> int:
        """Combined size of every screenshot."""
        return sum(record.size_bytes for record in self.list_screenshots())

    def prune(self, *, keep: int | None = None) -> int:
        """Delete the oldest screenshots beyond the retention limit.

        Returns how many files were removed.  Deletion is explicit and bounded — never a
        wildcard sweep — and only ever touches files this service would have created.
        """
        limit = self._max_files if keep is None else keep
        if limit <= 0:
            return 0

        records = self.list_screenshots()
        if len(records) <= limit:
            return 0

        removed = 0
        for record in records[limit:]:
            try:
                record.path.unlink()
                removed += 1
            except OSError:
                logger.debug("could not delete screenshot %s", record.path, exc_info=True)

        if removed:
            logger.info("pruned %d old screenshot(s)", removed)
        return removed

    def delete(self, path: str | Path) -> bool:
        """Delete a single screenshot, refusing to touch anything outside the directory."""
        target = Path(path)
        try:
            resolved = target.resolve()
            root = self._directory.resolve()
        except OSError:
            return False

        # Guard against a path that escaped the screenshots folder.
        if root not in resolved.parents:
            logger.warning("refusing to delete %s: outside the screenshot directory", target)
            return False

        try:
            resolved.unlink()
            return True
        except OSError:
            logger.debug("could not delete %s", target, exc_info=True)
            return False

    def statistics(self) -> dict[str, object]:
        """Summary for the settings dialog."""
        records = self.list_screenshots()
        total = sum(record.size_bytes for record in records)
        return {
            "directory": str(self._directory),
            "count": len(records),
            "bytes": total,
            "latest": records[0].name if records else "",
        }


def _safe_stem(value: str) -> str:
    """Turn a stream name into something safe to use as a filename stem."""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", value or "")
    cleaned = cleaned.strip(" .")
    # Windows reserves these names regardless of extension.
    if cleaned.upper() in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        cleaned = f"_{cleaned}"
    return cleaned[:80]
