"""Tests for the persistence and service layers."""

from __future__ import annotations

from pathlib import Path

import pytest

from LiveStreamer.database.database import SCHEMA_VERSION, Database, DatabaseError
from LiveStreamer.database.models import utc_now
from LiveStreamer.database.repositories import Repositories
from LiveStreamer.player.state import StreamKind
from LiveStreamer.services.event_service import EventLevel, EventService
from LiveStreamer.services.screenshot_service import ScreenshotService
from LiveStreamer.services.stream_service import (
    StreamService,
    normalise_url,
    validate_url,
)
from LiveStreamer.services.subtitle_service import SubtitleService


@pytest.fixture()
def repos() -> Repositories:
    """An isolated in-memory database with the schema applied."""
    database = Database(":memory:")
    database.initialise()
    bundle = Repositories(database)
    yield bundle
    bundle.close()


# --------------------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------------------
class TestDatabase:
    def test_initialise_creates_schema(self) -> None:
        database = Database(":memory:")
        assert database.initialise() == SCHEMA_VERSION
        tables = {
            row["name"]
            for row in database.query("SELECT name FROM sqlite_master WHERE type='table'")
        }
        for expected in ("streams", "categories", "event_log"):
            assert expected in tables
        database.close()

    def test_initialise_is_idempotent(self) -> None:
        database = Database(":memory:")
        first = database.initialise()
        second = database.initialise()
        assert first == second == SCHEMA_VERSION
        database.close()

    def test_persists_across_reopen(self, tmp_path: Path) -> None:
        path = tmp_path / "test.db"
        first = Database(path)
        first.initialise()
        first.execute(
            "INSERT INTO streams (uri, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            ("http://example.com/a.m3u8", "Channel A", utc_now(), utc_now()),
        )
        first.close()

        second = Database(path)
        second.initialise()
        row = second.query_one("SELECT name FROM streams WHERE uri = ?", ("http://example.com/a.m3u8",))
        assert row is not None and row["name"] == "Channel A"
        second.close()

    def test_refuses_a_newer_schema(self, tmp_path: Path) -> None:
        path = tmp_path / "future.db"
        database = Database(path)
        database.initialise()
        database.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION + 5,))
        database.close()

        reopened = Database(path)
        with pytest.raises(DatabaseError, match="schema version"):
            reopened.initialise()

    def test_integrity_check(self) -> None:
        database = Database(":memory:")
        database.initialise()
        assert database.integrity_check()
        database.close()

    def test_transaction_rolls_back_on_error(self) -> None:
        database = Database(":memory:")
        database.initialise()
        with pytest.raises(DatabaseError):
            with database.transaction() as connection:
                connection.execute(
                    "INSERT INTO streams (uri, name, created_at, updated_at) "
                    "VALUES ('a', 'A', 'now', 'now')"
                )
                # A syntax error must roll the first insert back.
                connection.execute("INSERT INTO nonexistent_table VALUES (1)")
        assert database.scalar("SELECT COUNT(*) FROM streams") == 0
        database.close()

    def test_nested_transaction_joins_outer(self) -> None:
        database = Database(":memory:")
        database.initialise()
        with database.transaction() as outer:
            outer.execute(
                "INSERT INTO streams (uri, name, created_at, updated_at) "
                "VALUES ('a', 'A', 'now', 'now')"
            )
            with database.transaction() as inner:
                inner.execute(
                    "INSERT INTO streams (uri, name, created_at, updated_at) "
                    "VALUES ('b', 'B', 'now', 'now')"
                )
        assert database.scalar("SELECT COUNT(*) FROM streams") == 2
        database.close()

    def test_worker_thread_sees_the_same_database(self) -> None:
        """A background thread must share the data, not get its own empty database.

        This is what makes the per-thread connection scheme safe: a plain ``:memory:``
        database would be private to each connection, so a worker thread recording playback
        state would silently write into a database nobody else can see.
        """
        import threading

        database = Database(":memory:")
        database.initialise()
        database.execute(
            "INSERT INTO streams (uri, name, created_at, updated_at) VALUES ('a','A','n','n')"
        )

        results: list[int] = []
        errors: list[BaseException] = []

        def worker() -> None:
            try:
                results.append(int(database.scalar("SELECT COUNT(*) FROM streams") or 0))
                database.execute(
                    "INSERT INTO streams (uri, name, created_at, updated_at) "
                    "VALUES ('b','B','n','n')"
                )
            except BaseException as exc:  # noqa: BLE001 - surfaced via the assertion below
                errors.append(exc)

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()

        assert not errors, errors
        assert results == [1]
        # The write from the worker thread is visible to the main thread.
        assert database.scalar("SELECT COUNT(*) FROM streams") == 2
        database.close()


# --------------------------------------------------------------------------------------
# Streams repository
# --------------------------------------------------------------------------------------
class TestStreamRepository:
    def test_add_and_get(self, repos: Repositories) -> None:
        record = repos.streams.add("http://example.com/a.m3u8", name="Channel A", category="News")
        assert record.id > 0
        assert record.name == "Channel A"
        assert repos.streams.get(record.id).uri == "http://example.com/a.m3u8"

    def test_add_is_idempotent_per_uri(self, repos: Repositories) -> None:
        first = repos.streams.add("http://example.com/a", name="A")
        second = repos.streams.add("http://example.com/a", name="A renamed")
        assert first.id == second.id
        assert repos.streams.get(second.id).name == "A renamed"
        assert len(repos.streams.list_all()) == 1

    def test_search_matches_name_and_category(self, repos: Repositories) -> None:
        # The first stream's *name* contains "Sport"; its category does not add a second
        # match because it is the same row.
        repos.streams.add("http://a.example/x", name="Sports HD", category="Sport")
        repos.streams.add("http://b.example/y", name="News 24", category="News")
        assert len(repos.streams.search("Sports")) == 1
        assert len(repos.streams.search("News")) == 1

    def test_search_matches_category_when_name_differs(self, repos: Repositories) -> None:
        # Proves the category column is searched, not just the name.
        repos.streams.add("http://a.example/x", name="Channel One", category="Sport")
        repos.streams.add("http://b.example/y", name="News 24", category="News")
        results = repos.streams.search("Sport")
        assert len(results) == 1
        assert results[0].name == "Channel One"

    def test_search_is_case_insensitive(self, repos: Repositories) -> None:
        repos.streams.add("http://a.example/x", name="Sports HD")
        assert len(repos.streams.search("sports")) == 1

    def test_search_escapes_like_wildcards(self, repos: Repositories) -> None:
        # A literal '%' must not behave as "match everything".
        repos.streams.add("http://a.example/percent", name="100% Music")
        repos.streams.add("http://b.example/other", name="Other")
        assert len(repos.streams.search("%")) == 1

    def test_search_underscore_is_literal(self, repos: Repositories) -> None:
        repos.streams.add("http://a.example/x", name="a_b")
        repos.streams.add("http://b.example/y", name="axb")
        assert len(repos.streams.search("a_b")) == 1

    def test_rename_and_category(self, repos: Repositories) -> None:
        record = repos.streams.add("http://a.example/x", name="Old")
        repos.streams.rename(record.id, "New")
        repos.streams.set_category(record.id, "Films")
        updated = repos.streams.get(record.id)
        assert updated.name == "New"
        assert updated.category == "Films"

    def test_toggle_favorite(self, repos: Repositories) -> None:
        record = repos.streams.add("http://a.example/x")
        assert repos.streams.toggle_favorite(record.id) is True
        assert repos.streams.get(record.id).favorite is True
        assert repos.streams.toggle_favorite(record.id) is False

    def test_delete(self, repos: Repositories) -> None:
        record = repos.streams.add("http://a.example/x")
        assert repos.streams.delete(record.id) is True
        assert repos.streams.get(record.id) is None
        assert repos.streams.delete(record.id) is False

    def test_record_play_creates_row_for_unknown_url(self, repos: Repositories) -> None:
        repos.streams.record_play("http://unsaved.example/live", name="Live", kind="hls")
        record = repos.streams.get_by_uri("http://unsaved.example/live")
        assert record is not None
        assert record.play_count == 1
        assert record.last_played_at

    def test_record_play_increments_and_keeps_existing_name(self, repos: Repositories) -> None:
        repos.streams.add("http://a.example/x", name="User chosen")
        repos.streams.record_play("http://a.example/x", name="Auto derived")
        record = repos.streams.get_by_uri("http://a.example/x")
        assert record.play_count == 1
        assert record.name == "User chosen"

    def test_categories_lists_distinct(self, repos: Repositories) -> None:
        repos.streams.add("http://a.example/1", category="News")
        repos.streams.add("http://a.example/2", category="Sport")
        repos.streams.add("http://a.example/3", category="News")
        assert repos.streams.categories() == ["News", "Sport"]

    def test_order_by_recent(self, repos: Repositories) -> None:
        repos.streams.add("http://a.example/1", name="A")
        repos.streams.add("http://a.example/2", name="B")
        repos.streams.record_play("http://a.example/2")
        assert repos.streams.list_all(order="recent")[0].uri == "http://a.example/2"


# --------------------------------------------------------------------------------------
# Categories
# --------------------------------------------------------------------------------------
class TestCategoryRepository:
    def test_add_and_list(self, repos: Repositories) -> None:
        repos.categories.add("News", color="#FF0000")
        repos.categories.add("Sport")
        names = [category.name for category in repos.categories.list_all()]
        assert names == ["News", "Sport"]

    def test_add_is_idempotent(self, repos: Repositories) -> None:
        first = repos.categories.add("News")
        second = repos.categories.add("News")
        assert first.id == second.id

    def test_empty_name_rejected(self, repos: Repositories) -> None:
        with pytest.raises(ValueError):
            repos.categories.add("   ")

    def test_rename_moves_streams(self, repos: Repositories) -> None:
        repos.streams.add("http://a.example/x", category="Old")
        category = repos.categories.add("Old")
        repos.categories.rename(category.id, "New")
        assert repos.streams.list_all()[0].category == "New"

    def test_delete_clears_stream_category(self, repos: Repositories) -> None:
        category = repos.categories.add("Temp")
        repos.streams.add("http://a.example/x", category="Temp")
        repos.categories.delete(category.id, clear_streams=True)
        assert repos.streams.list_all()[0].category == ""


# --------------------------------------------------------------------------------------
# Subtitle preferences
# --------------------------------------------------------------------------------------
class TestSubtitlePreferenceRepository:
    def test_global_and_stream_scopes_are_separate(self, repos: Repositories) -> None:
        from LiveStreamer.database.models import SubtitlePreferenceRecord

        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="global", scope_key="", language="fa")
        )
        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="stream", scope_key="http://a", language="en")
        )
        assert repos.subtitle_preferences.load("global", "").language == "fa"
        assert repos.subtitle_preferences.load("stream", "http://a").language == "en"

    def test_stream_falls_back_to_global(self, repos: Repositories) -> None:
        from LiveStreamer.database.models import SubtitlePreferenceRecord

        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="global", scope_key="", language="fa")
        )
        assert repos.subtitle_preferences.load_for_stream("http://unseen").language == "fa"

    def test_stream_override_wins(self, repos: Repositories) -> None:
        from LiveStreamer.database.models import SubtitlePreferenceRecord

        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="global", scope_key="", language="fa")
        )
        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="stream", scope_key="http://a", language="en")
        )
        assert repos.subtitle_preferences.load_for_stream("http://a").language == "en"

    def test_list_by_scope(self, repos: Repositories) -> None:
        from LiveStreamer.database.models import SubtitlePreferenceRecord

        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="stream", scope_key="http://a", language="fa")
        )
        repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(scope="stream", scope_key="http://b", language="en")
        )
        assert len(repos.subtitle_preferences.list_by_scope("stream")) == 2


# --------------------------------------------------------------------------------------
# Event log
# --------------------------------------------------------------------------------------
class TestEventLogRepository:
    def test_record_and_query(self, repos: Repositories) -> None:
        repos.event_log.record("something happened", level="info", category="test")
        entries = repos.event_log.recent()
        assert len(entries) == 1
        assert entries[0].message == "something happened"

    def test_count_by_level(self, repos: Repositories) -> None:
        repos.event_log.record("a", level="error")
        repos.event_log.record("b", level="error")
        repos.event_log.record("c", level="info")
        assert repos.event_log.count_by_level("error") == 2
        assert repos.event_log.count_by_level("info") == 1

    def test_long_detail_is_truncated(self, repos: Repositories) -> None:
        repos.event_log.record("x", detail="y" * 10_000)
        assert len(repos.event_log.recent()[0].detail) <= 4000


# --------------------------------------------------------------------------------------
# URL handling
# --------------------------------------------------------------------------------------
class TestUrlHandling:
    def test_normalise_adds_scheme(self) -> None:
        assert normalise_url("example.com/live.m3u8") == "https://example.com/live.m3u8"

    def test_normalise_strips_quotes_and_space(self) -> None:
        assert normalise_url('  "http://a.example/x"  ') == "http://a.example/x"

    def test_normalise_protocol_relative(self) -> None:
        assert normalise_url("//a.example/x") == "https://a.example/x"

    def test_normalise_leaves_windows_path(self) -> None:
        assert normalise_url(r"D:\media\film.mkv") == r"D:\media\film.mkv"

    def test_normalise_leaves_unix_path(self) -> None:
        assert normalise_url("/media/film.mkv") == "/media/film.mkv"

    def test_normalise_leaves_bare_media_filename(self) -> None:
        # "movie.mkv" means a file on disk. Prefixing "https://" would send the player to the
        # network to resolve a domain that does not exist.
        assert normalise_url("movie.mkv") == "movie.mkv"
        assert normalise_url("episode.m3u8") == "episode.m3u8"

    def test_normalise_still_prefixes_a_host(self) -> None:
        assert normalise_url("example.com/live.m3u8") == "https://example.com/live.m3u8"
        assert normalise_url("example.com") == "https://example.com"

    def test_normalise_keeps_rtsp(self) -> None:
        assert normalise_url("rtsp://a.example/stream") == "rtsp://a.example/stream"

    def test_validate_empty(self) -> None:
        assert not validate_url("")
        assert "Enter a stream URL" in validate_url("").message

    def test_validate_http_stream(self) -> None:
        result = validate_url("https://a.example/live/index.m3u8")
        assert result.valid
        assert result.kind is StreamKind.HLS

    def test_validate_rejects_hostless(self) -> None:
        result = validate_url("https:///nohost")
        assert not result.valid

    def test_validate_local_file_missing(self) -> None:
        result = validate_url(r"D:\definitely\missing\file.mkv")
        assert not result.valid
        assert "not found" in result.message.lower()

    def test_validate_local_file_present(self, tmp_path: Path) -> None:
        path = tmp_path / "film.mkv"
        path.write_bytes(b"x")
        result = validate_url(str(path))
        assert result.valid
        assert result.kind is StreamKind.LOCAL_FILE

    def test_validation_is_truthy_when_valid(self) -> None:
        assert validate_url("https://a.example/x.m3u8")


# --------------------------------------------------------------------------------------
# Stream service
# --------------------------------------------------------------------------------------
class TestStreamService:
    def test_save_stream(self, repos: Repositories) -> None:
        service = StreamService(repos)
        record = service.save_stream("https://a.example/live/index.m3u8", category="News")
        assert record is not None
        assert record.kind == "hls"
        assert record.name  # a name is derived when none is given

    def test_save_rejects_invalid(self, repos: Repositories) -> None:
        service = StreamService(repos)
        assert service.save_stream("") is None

    def test_export_and_import_m3u(self, repos: Repositories, tmp_path: Path) -> None:
        service = StreamService(repos)
        service.save_stream("https://a.example/one.m3u8", name="One", category="News")
        service.save_stream("https://a.example/two.m3u8", name="Two")

        playlist = tmp_path / "out.m3u"
        assert service.export_m3u(playlist) == 2
        assert playlist.read_text(encoding="utf-8").startswith("#EXTM3U")

        # Importing into a fresh database must reproduce both entries with their names.
        other_database = Database(":memory:")
        other_database.initialise()
        other = StreamService(Repositories(other_database))
        assert other.import_m3u(playlist) == 2
        names = {record.name for record in other.list_streams()}
        assert names == {"One", "Two"}
        other_database.close()

    def test_export_and_import_json_round_trip(self, repos: Repositories, tmp_path: Path) -> None:
        service = StreamService(repos)
        service.save_stream("https://a.example/x.m3u8", name="X", category="C")

        payload = tmp_path / "library.json"
        service.export_json(payload)

        other_database = Database(":memory:")
        other_database.initialise()
        other = StreamService(Repositories(other_database))
        assert other.import_json(payload) == 1
        names = {record.name for record in other.list_streams()}
        assert names == {"X"}
        other_database.close()

    def test_categories_merge_defined_and_used(self, repos: Repositories) -> None:
        service = StreamService(repos)
        service.create_category("Defined")
        service.save_stream("https://a.example/x.m3u8", category="Used")
        assert set(service.categories()) == {"Defined", "Used"}

    def test_probe_missing_local_file(self, repos: Repositories) -> None:
        service = StreamService(repos)
        result = service.probe(str(Path("definitely-missing-file.mkv")))
        assert not result.reachable

    def test_probe_existing_local_file(self, repos: Repositories, tmp_path: Path) -> None:
        path = tmp_path / "clip.mp4"
        path.write_bytes(b"0123456789")
        result = StreamService(repos).probe(str(path))
        assert result.reachable
        assert result.content_length == 10

    def test_probe_unresolvable_host(self, repos: Repositories) -> None:
        # Reserved TLD that cannot resolve, so this fails fast without hitting the network
        # for real content.
        result = StreamService(repos).probe("https://this-host-does-not-exist.invalid/x.m3u8", timeout=3)
        assert not result.reachable
        assert result.error


# --------------------------------------------------------------------------------------
# Event service
# --------------------------------------------------------------------------------------
class TestEventService:
    def test_record_and_summary(self, repos: Repositories) -> None:
        service = EventService(repos)
        service.info("started")
        service.error("failed", category="network")
        summary = service.summary()
        assert summary.info == 1
        assert summary.error == 1
        assert summary.has_problems

    def test_crash_stores_traceback(self, repos: Repositories) -> None:
        service = EventService(repos)
        try:
            raise ValueError("boom")
        except ValueError as exc:
            service.crash(exc, context="unit test")

        entries = service.recent(level=EventLevel.CRASH)
        assert len(entries) == 1
        assert "ValueError: boom" in entries[0].message
        assert "Traceback" in entries[0].detail
        assert "unit test" in entries[0].detail

    def test_problems_sorted_newest_first(self, repos: Repositories) -> None:
        service = EventService(repos)
        service.warning("w")
        service.error("e")
        service.crash(ValueError("c"))
        assert len(service.problems()) == 3

    def test_export(self, repos: Repositories, tmp_path: Path) -> None:
        service = EventService(repos)
        service.error("something failed", detail="detail line")
        destination = tmp_path / "events.txt"
        assert service.export(str(destination)) == 1
        content = destination.read_text(encoding="utf-8")
        assert "something failed" in content
        assert "detail line" in content

    def test_diagnostics_payload(self, repos: Repositories) -> None:
        diagnostics = EventService(repos).diagnostics()
        assert set(diagnostics) >= {"total", "errors", "has_problems"}


# --------------------------------------------------------------------------------------
# Screenshot service
# --------------------------------------------------------------------------------------
class TestScreenshotService:
    def test_destination_is_unique(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path)
        first = service.destination_for("Channel A")
        first.write_bytes(b"png")
        second = service.destination_for("Channel A")
        assert first != second

    def test_destination_sanitises_name(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path)
        path = service.destination_for('bad:name/with\\chars?')
        assert not any(char in path.name for char in '<>:"/\\|?*')

    def test_destination_handles_empty_name(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path)
        assert service.destination_for("").name.startswith("stream-")

    def test_list_sorted_newest_first(self, tmp_path: Path) -> None:
        import os
        import time

        service = ScreenshotService(tmp_path)
        older = service.destination_for("a")
        older.write_bytes(b"1")
        time.sleep(0.01)
        newer = service.destination_for("b")
        newer.write_bytes(b"2")
        os.utime(older, (time.time() - 100, time.time() - 100))
        records = service.list_screenshots()
        assert records[0].path == newer

    def test_prune_removes_oldest(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path, max_files=3)
        for index in range(6):
            path = tmp_path / f"shot-{index}.png"
            path.write_bytes(b"x")
        removed = service.prune()
        assert removed == 3
        assert len(service.list_screenshots()) == 3

    def test_prune_noop_when_under_limit(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path, max_files=10)
        (tmp_path / "a.png").write_bytes(b"x")
        assert service.prune() == 0

    def test_delete_refuses_outside_directory(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path / "shots")
        outside = tmp_path / "important.txt"
        outside.write_text("do not delete", encoding="utf-8")
        assert service.delete(outside) is False
        assert outside.exists()

    def test_delete_inside_directory(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path)
        target = tmp_path / "shot.png"
        target.write_bytes(b"x")
        assert service.delete(target) is True
        assert not target.exists()

    def test_statistics(self, tmp_path: Path) -> None:
        service = ScreenshotService(tmp_path)
        (tmp_path / "a.png").write_bytes(b"12345")
        stats = service.statistics()
        assert stats["count"] == 1
        assert stats["bytes"] == 5


# --------------------------------------------------------------------------------------
# Subtitle service
# --------------------------------------------------------------------------------------
class TestSubtitleService:
    def _service(self, repos: Repositories, tmp_path: Path):
        from LiveStreamer.subtitles.renderer import SubtitleRenderer

        return SubtitleService(repos, SubtitleRenderer(tmp_path))

    def test_defaults_when_nothing_stored(self, repos: Repositories, tmp_path: Path) -> None:
        preferences = self._service(repos, tmp_path).preferences_for("https://a.example/x")
        assert preferences.language == ""
        assert preferences.from_stream is False

    def test_save_and_load_global(self, repos: Repositories, tmp_path: Path) -> None:
        service = self._service(repos, tmp_path)
        service.save_preferences(language="fa", style_preset="cinema")
        preferences = service.preferences_for("https://a.example/x")
        assert preferences.language == "fa"
        assert preferences.style_preset == "cinema"
        assert preferences.from_stream is False

    def test_stream_override_wins(self, repos: Repositories, tmp_path: Path) -> None:
        service = self._service(repos, tmp_path)
        service.save_preferences(language="fa")
        service.save_preferences(uri="https://a.example/x", language="en")
        preferences = service.preferences_for("https://a.example/x")
        assert preferences.language == "en"
        assert preferences.from_stream is True

    def test_clear_override_restores_global(self, repos: Repositories, tmp_path: Path) -> None:
        service = self._service(repos, tmp_path)
        service.save_preferences(language="fa")
        service.save_preferences(uri="https://a.example/x", language="en")
        assert service.clear_stream_override("https://a.example/x") is True
        assert service.preferences_for("https://a.example/x").language == "fa"

    def test_preferred_languages_round_trip(self, repos: Repositories, tmp_path: Path) -> None:
        service = self._service(repos, tmp_path)
        service.set_preferred_languages(["fa", "en", "ar"])
        assert service.preferred_languages() == ["fa", "en", "ar"]

    def test_preferred_languages_fallback(self, repos: Repositories, tmp_path: Path) -> None:
        service = self._service(repos, tmp_path)
        assert "fa" in service.preferred_languages()

    def test_cache_statistics_and_clear(self, repos: Repositories, tmp_path: Path) -> None:
        service = self._service(repos, tmp_path)
        service._renderer.cache_dir.mkdir(parents=True, exist_ok=True)
        (service._renderer.cache_dir / "a.srt").write_text("x", encoding="utf-8")
        assert service.cache_statistics()["files"] == 1
        assert service.clear_cache() == 1
        assert service.cache_statistics()["files"] == 0
