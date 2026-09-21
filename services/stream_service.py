"""Stream library service: the use cases behind the library panel.

This layer sits between the UI and the repositories and is responsible for the things a
repository should not know about: validating and normalising URLs, importing and exporting
playlists, and probing a URL to find out whether it is reachable before the user commits to
playing it.

Keeping this logic here rather than in the widgets means the library can be driven and
tested without a display, and the same operations are available to any future front end.
"""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from LiveStreamer.database.models import LibraryStatistics, StreamRecord, utc_now
from LiveStreamer.database.repositories import Repositories
from LiveStreamer.i18n import t
from LiveStreamer.player.state import VIDEO_EXTENSIONS, StreamKind, classify_stream

__all__ = [
    "StreamService",
    "StreamProbeResult",
    "UrlValidation",
    "validate_url",
    "normalise_url",
]

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------------------
# URL handling
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class UrlValidation:
    """Outcome of validating a URL typed into the address bar."""

    valid: bool
    kind: StreamKind = StreamKind.UNKNOWN
    message: str = ""
    normalised: str = ""

    def __bool__(self) -> bool:
        return self.valid


#: Suffixes that identify a bare token as a local filename rather than a host name.
#:
#: This distinction is what makes "movie.mkv" a file while "example.com" stays a host: both
#: are bare tokens with a dot, and only the extension tells them apart.
_MEDIA_SUFFIXES = frozenset(
    {
        *VIDEO_EXTENSIONS,
        ".m3u8", ".m3u", ".mpd",
        ".srt", ".ass", ".ssa", ".vtt", ".sub",
    }
)


def normalise_url(raw: str) -> str:
    """Clean up a URL the way a user expects a player to.

    Handles the sloppy input people actually paste: surrounding whitespace and quotes,
    a missing scheme, and ``//host/path`` protocol-relative URLs.
    """
    value = (raw or "").strip().strip('"').strip("'").strip()
    if not value:
        return ""

    # A protocol-relative URL must be handled before the local-path check below, because it
    # also begins with "/" and would otherwise be mistaken for a Unix path.
    if value.startswith("//"):
        return "https:" + value

    # A Windows path ("C:\...") or a Unix path is a local file, not a host.
    if value.startswith(("/", "\\")) or (len(value) > 1 and value[1] == ":"):
        return value

    lowered = value.lower()
    known_schemes = (
        "http://", "https://", "rtsp://", "rtsps://", "rtmp://", "rtmps://",
        "mms://", "udp://", "rtp://", "file://",
    )
    if any(lowered.startswith(scheme) for scheme in known_schemes):
        return value

    # No scheme.  Decide between "a bare filename" and "a host", because guessing wrong is
    # costly: prefixing "https://" onto a filename sends the player to the network to resolve
    # a domain that cannot exist, and it then hangs for the whole connection timeout.
    #
    # A single token carrying a media extension is a file; anything else is a host.
    if "/" not in value and PurePosixPath(value).suffix.lower() in _MEDIA_SUFFIXES:
        return value

    # Bare "host/path" or "host" input: assume HTTPS, which is the safer default.
    return "https://" + value.lstrip("/")


def validate_url(raw: str) -> UrlValidation:
    """Validate and classify a URL, producing a message suitable for the user.

    The messages are written to be shown verbatim in a status bar or tooltip, and are read
    from the translation catalog at call time — so re-validating after a language change
    yields the same verdict in the new language.
    """
    if not raw or not raw.strip():
        return UrlValidation(False, message=t("validation.empty"))

    normalised = normalise_url(raw)
    kind = classify_stream(normalised)

    if kind is StreamKind.LOCAL_FILE:
        path = Path(normalised)
        if not path.exists():
            return UrlValidation(
                False, kind, t("validation.file_missing", name=path.name), normalised
            )
        return UrlValidation(True, kind, t("validation.local_file", name=path.name), normalised)

    if kind is StreamKind.UNKNOWN:
        return UrlValidation(
            False, kind, t("validation.unrecognised"),
            normalised,
        )

    # A network URL must have a host.
    from urllib.parse import urlparse

    parsed = urlparse(normalised)
    if not parsed.hostname:
        return UrlValidation(False, kind, t("validation.no_host"), normalised)

    return UrlValidation(True, kind, t("validation.ok", kind=kind.label, host=parsed.hostname), normalised)


# --------------------------------------------------------------------------------------
# Probing
# --------------------------------------------------------------------------------------
@dataclass(slots=True)
class StreamProbeResult:
    """What a pre-flight network probe learned about a URL."""

    url: str = ""
    reachable: bool = False
    status_code: int = 0
    content_type: str = ""
    content_length: int = 0
    final_url: str = ""
    server: str = ""
    elapsed_ms: int = 0
    error: str = ""

    @property
    def content_length_label(self) -> str:
        """Human readable size, or an em dash when the server did not say."""
        if self.content_length <= 0:
            return "—"
        megabytes = self.content_length / (1024 * 1024)
        if megabytes >= 1024:
            return f"{megabytes / 1024:.2f} GiB"
        return f"{megabytes:.1f} MiB"

    @property
    def is_playlist(self) -> bool:
        """Whether the response looks like an HLS or DASH manifest."""
        lowered = self.content_type.lower()
        if "mpegurl" in lowered or "dash" in lowered:
            return True
        return self.final_url.lower().endswith((".m3u8", ".mpd"))


class StreamService:
    """Library operations: saving, searching, organising and importing streams."""

    def __init__(self, repositories: Repositories) -> None:
        self._repos = repositories

    # ==================================================================================
    # Library operations
    # ==================================================================================
    def save_stream(
        self, uri: str, *, name: str = "", category: str = "", notes: str = ""
    ) -> StreamRecord | None:
        """Save a stream to the library, validating the URL first.

        Returns ``None`` and logs when the URL is unusable, so the UI can show a message
        instead of storing a broken entry.
        """
        validation = validate_url(uri)
        if not validation:
            logger.warning("refusing to save invalid stream %r: %s", uri, validation.message)
            return None

        target = validation.normalised
        record = self._repos.streams.add(
            target,
            name=name.strip() or self._default_name(target),
            category=category.strip(),
            kind=validation.kind.value,
            notes=notes.strip(),
        )
        logger.info("saved stream %s (%s)", record.uri, record.display_name)
        return record

    @staticmethod
    def _default_name(uri: str) -> str:
        """Derive a readable name from a URL."""
        from urllib.parse import urlparse

        parsed = urlparse(uri)
        if parsed.hostname:
            tail = Path(parsed.path.rstrip("/")).name if parsed.path else ""
            return f"{parsed.hostname}/{tail}" if tail else parsed.hostname
        return Path(uri).name or uri

    def get(self, stream_id: int) -> StreamRecord | None:
        """Fetch a saved stream by id."""
        return self._repos.streams.get(stream_id)

    def list_streams(self, *, order: str = "name") -> list[StreamRecord]:
        """List the library in the requested order."""
        return self._repos.streams.list_all(order=order)

    def search(self, query: str, *, limit: int = 200) -> list[StreamRecord]:
        """Search the library."""
        return self._repos.streams.search(query, limit=limit)

    def rename(self, stream_id: int, name: str) -> None:
        """Rename a saved stream."""
        self._repos.streams.rename(stream_id, name)

    def set_category(self, stream_id: int, category: str) -> None:
        """Move a stream into a category."""
        self._repos.streams.set_category(stream_id, category)

    def toggle_favorite(self, stream_id: int) -> bool:
        """Toggle the favourite flag."""
        return self._repos.streams.toggle_favorite(stream_id)

    def delete(self, stream_id: int) -> bool:
        """Delete a saved stream."""
        return self._repos.streams.delete(stream_id)

    def delete_many(self, stream_ids: list[int]) -> int:
        """Delete several streams, returning how many were removed."""
        removed = 0
        for stream_id in stream_ids:
            if self.delete(stream_id):
                removed += 1
        return removed

    def categories(self) -> list[str]:
        """Categories in use, merged with explicitly defined ones."""
        from_defined = [category.name for category in self._repos.categories.list_all()]
        merged = list(dict.fromkeys([*from_defined, *self._repos.streams.categories()]))
        return sorted(merged, key=str.casefold)

    def create_category(self, name: str, *, color: str = "") -> bool:
        """Create an explicit category."""
        try:
            self._repos.categories.add(name, color=color)
            return True
        except ValueError:
            return False

    def rename_category(self, old_name: str, new_name: str) -> bool:
        """Rename a category, moving its streams with it."""
        record = self._repos.categories.get_by_name(old_name)
        if record is None:
            # The category only exists implicitly, via the streams that use it.
            for stream in self._repos.streams.search(old_name):
                if stream.category == old_name:
                    self._repos.streams.set_category(stream.id, new_name)
            return True
        self._repos.categories.rename(record.id, new_name)
        return True

    def delete_category(self, name: str) -> bool:
        """Delete a category and unassign its streams."""
        record = self._repos.categories.get_by_name(name)
        if record is None:
            for stream in self._repos.streams.list_all():
                if stream.category == name:
                    self._repos.streams.set_category(stream.id, "")
            return True
        return self._repos.categories.delete(record.id, clear_streams=True)

    def statistics(self) -> LibraryStatistics:
        """Library and session statistics."""
        return self._repos.statistics()

    # ==================================================================================
    # Import / export
    # ==================================================================================
    def export_m3u(self, destination: str | Path, streams: list[StreamRecord] | None = None) -> int:
        """Write the library as an extended M3U playlist.

        ``#EXTINF`` carries the display name and ``#EXTVLCOPT`` is not used, so the result
        stays portable across VLC, mpv and any other player.
        """
        records = streams if streams is not None else self.list_streams()
        lines = ["#EXTM3U"]
        for record in records:
            duration = -1
            lines.append(f"#EXTINF:{duration},{record.display_name}")
            if record.category:
                lines.append(f"#EXTGRP:{record.category}")
            lines.append(record.uri)
        path = Path(destination)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        logger.info("exported %d stream(s) to %s", len(records), path)
        return len(records)

    def import_m3u(self, source: str | Path, *, category: str = "") -> int:
        """Import an M3U/M3U8 playlist.

        Handles the two real-world variants: plain URL-per-line lists and extended playlists
        with ``#EXTINF`` metadata.  An HLS manifest is a valid playlist file too, and its
        entries are imported the same way.
        """
        path = Path(source)
        text = path.read_text(encoding="utf-8", errors="replace")
        imported = 0
        pending_name = ""

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#EXTINF"):
                # "#EXTINF:-1 tvg-name="X" ,Display Name" — the name is after the last comma.
                _, _, tail = line.partition(",")
                pending_name = tail.strip()
                continue
            if line.startswith("#"):
                continue

            validation = validate_url(line)
            if not validation:
                continue
            if self.save_stream(
                validation.normalised,
                name=pending_name or self._default_name(validation.normalised),
                category=category,
            ):
                imported += 1
            pending_name = ""

        logger.info("imported %d stream(s) from %s", imported, path)
        return imported

    def export_json(self, destination: str | Path) -> int:
        """Write the library as JSON."""
        records = self.list_streams()
        payload: dict[str, Any] = {
            "version": 1,
            "exported_at": utc_now(),
            "streams": [
                {
                    "uri": record.uri,
                    "name": record.name,
                    "category": record.category,
                    "kind": record.kind,
                    "favorite": record.favorite,
                    "notes": record.notes,
                    "play_count": record.play_count,
                }
                for record in records
            ],
        }
        path = Path(destination)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info("exported %d stream(s) to %s", len(records), path)
        return len(records)

    def import_json(self, source: str | Path) -> int:
        """Import a library previously written by :meth:`export_json`."""
        path = Path(source)
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = payload.get("streams", []) if isinstance(payload, dict) else []
        imported = 0

        for entry in entries:
            if not isinstance(entry, dict) or not entry.get("uri"):
                continue
            record = self.save_stream(
                entry["uri"],
                name=str(entry.get("name", "")),
                category=str(entry.get("category", "")),
                notes=str(entry.get("notes", "")),
            )
            if record is None:
                continue
            imported += 1
            if entry.get("favorite"):
                self._repos.streams.update(record.id, favorite=True)

        logger.info("imported %d stream(s) from %s", imported, path)
        return imported

    # ==================================================================================
    # Probing
    # ==================================================================================
    def probe(self, url: str, *, timeout: float = 8.0) -> StreamProbeResult:
        """Check whether a URL is reachable and gather what the server reports.

        Deliberately blocking, and documented as such: it performs network I/O, so the caller
        is responsible for running it off the GUI thread.  That is why the UI wraps it in a
        background worker rather than calling it directly.
        """
        result = StreamProbeResult(url=url)
        started = time.monotonic()

        validation = validate_url(url)
        if not validation:
            result.error = validation.message
            result.elapsed_ms = int((time.monotonic() - started) * 1000)
            return result

        if validation.kind is StreamKind.LOCAL_FILE:
            path = Path(validation.normalised)
            result.reachable = path.is_file()
            result.content_length = path.stat().st_size if path.is_file() else 0
            result.content_type = "local/file"
            result.final_url = str(path)
            result.elapsed_ms = int((time.monotonic() - started) * 1000)
            return result

        target = validation.normalised
        # A HEAD request is cheaper, but many CDNs reject it.  A ranged GET is the
        # pragmatic compromise: it fetches headers and one byte.
        request = urllib.request.Request(  # noqa: S310 - the scheme is validated above
            target,
            method="GET",
            headers={
                "User-Agent": "LiveStreamer/1.0",
                "Range": "bytes=0-1",
                "Accept": "*/*",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                result.status_code = int(getattr(response, "status", 200) or 200)
                result.reachable = 200 <= result.status_code < 400
                headers = response.headers
                result.content_type = headers.get("Content-Type", "") or ""
                result.server = headers.get("Server", "") or ""
                length = headers.get("Content-Length", "")
                result.content_length = int(length) if str(length).isdigit() else 0
                result.final_url = response.geturl()
        except urllib.error.HTTPError as exc:
            # An HTTP error still proves the server is reachable and tells us why.
            result.status_code = int(exc.code)
            result.reachable = exc.code < 500
            result.error = f"HTTP {exc.code} {exc.reason}"
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
            result.error = _describe_network_error(exc)
        except Exception as exc:  # noqa: BLE001 - never let a probe crash the caller
            result.error = str(exc)

        result.elapsed_ms = int((time.monotonic() - started) * 1000)
        return result


def _describe_network_error(error: BaseException) -> str:
    """Turn a socket/URL error into a sentence a user can act on."""
    reason = getattr(error, "reason", error)
    text = str(reason)

    lowered = text.lower()
    if "name or service not known" in lowered or "getaddrinfo" in lowered or "nodename" in lowered:
        return t("validation.network_error.dns")
    if "timed out" in lowered or "timeout" in lowered:
        return t("validation.network_error.timeout")
    if "refused" in lowered:
        return t("validation.network_error.refused")
    if "certificate" in lowered or "ssl" in lowered:
        return t("validation.network_error.tls")
    return text or t("validation.network_error.generic")
