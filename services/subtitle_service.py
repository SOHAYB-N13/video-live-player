"""Subtitle service: persistent subtitle preferences and cache housekeeping.

Two jobs, both of which need to outlive a single playback session:

**Preference persistence.**  A viewer who watches Persian subtitles wants that choice to
apply to the next stream too.  Preferences are stored globally and can be overridden per
stream, which is the behaviour that makes a player feel like it remembers you.

**Cache housekeeping.**  External subtitle files are transcoded and re-emitted into the
cache; the service reports and reclaims that space.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from LiveStreamer.database.models import SubtitlePreferenceRecord
from LiveStreamer.database.repositories import Repositories
from LiveStreamer.i18n import t
from LiveStreamer.subtitles.renderer import SubtitleRenderer
from LiveStreamer.subtitles.styles import StylePreset, apply_preset, detect_preset

__all__ = ["SubtitleService", "SubtitlePreferences"]

logger = logging.getLogger(__name__)


class SubtitlePreferences:
    """A resolved view of the subtitle preferences that apply to one stream.

    Flattens the "per-stream overrides global" rule into a single object so the UI does not
    have to re-implement the fallback logic every time it opens the subtitle menu.
    """

    def __init__(
        self,
        *,
        language: str = "",
        style_preset: str = "",
        delay_ms: int = 0,
        font_family: str = "",
        font_size: int | None = None,
        from_stream: bool = False,
    ) -> None:
        self.language = language
        self.style_preset = style_preset
        self.delay_ms = delay_ms
        self.font_family = font_family
        self.font_size = font_size
        #: Whether these came from a per-stream override rather than the global default.
        self.from_stream = from_stream

    @property
    def has_override(self) -> bool:
        """Whether a per-stream override is in effect."""
        return self.from_stream

    def to_dict(self) -> dict[str, Any]:
        """Plain dictionary form, for diagnostics."""
        return {
            "language": self.language,
            "style_preset": self.style_preset,
            "delay_ms": self.delay_ms,
            "font_family": self.font_family,
            "font_size": self.font_size,
            "source": "stream" if self.from_stream else "global",
        }


class SubtitleService:
    """Subtitle preference storage and cache management."""

    def __init__(self, repositories: Repositories, renderer: SubtitleRenderer) -> None:
        self._repos = repositories
        self._renderer = renderer

    # ==================================================================================
    # Preferences
    # ==================================================================================
    def preferences_for(self, uri: str = "") -> SubtitlePreferences:
        """Resolve the preferences that apply to *uri*.

        A per-stream record wins over the global one; when neither exists, sensible defaults
        are returned rather than ``None``, so callers never need a null check.
        """
        record: SubtitlePreferenceRecord | None = None
        from_stream = False

        if uri:
            record = self._repos.subtitle_preferences.load("stream", uri)
            from_stream = record is not None

        if record is None:
            record = self._repos.subtitle_preferences.load("global", "")

        if record is None:
            return SubtitlePreferences()

        return SubtitlePreferences(
            language=record.language,
            style_preset=record.style_preset,
            delay_ms=record.delay_ms,
            font_family=record.font_family,
            font_size=record.font_size,
            from_stream=from_stream,
        )

    def save_preferences(
        self,
        *,
        uri: str = "",
        language: str = "",
        style_preset: str = "",
        delay_ms: int = 0,
        font_family: str = "",
        font_size: int | None = None,
    ) -> None:
        """Persist preferences, globally when *uri* is empty, otherwise per stream."""
        scope = "stream" if uri else "global"
        self._repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(
                scope=scope,
                scope_key=uri,
                language=language,
                font_family=font_family,
                font_size=font_size,
                delay_ms=delay_ms,
                style_preset=style_preset,
            )
        )
        logger.debug("saved %s subtitle preferences (language=%r)", scope, language)

    def save_style_preset(self, preset: StylePreset, *, uri: str = "") -> dict[str, Any]:
        """Apply a preset and persist it.

        Returns the settings fields the preset expands to, so the caller can update the live
        configuration in one step.
        """
        fields = apply_preset(None, preset)
        self.save_preferences(uri=uri, style_preset=preset.value)
        return fields

    def current_preset(self, settings: Any) -> StylePreset | None:
        """Which preset the supplied settings currently match, if any."""
        return detect_preset(settings)

    def set_preferred_languages(self, languages: list[str]) -> None:
        """Persist the preferred language order used for automatic track selection."""
        self._repos.subtitle_preferences.save(
            SubtitlePreferenceRecord(
                scope="global",
                scope_key="",
                language=",".join(languages),
            )
        )

    def preferred_languages(self, fallback: list[str] | None = None) -> list[str]:
        """Read the persisted preferred language order."""
        record = self._repos.subtitle_preferences.load("global", "")
        if record is None or not record.language:
            return list(fallback or ["fa", "per", "fas", "en", "eng"])
        return [code.strip() for code in record.language.split(",") if code.strip()]

    def clear_stream_override(self, uri: str) -> bool:
        """Remove a per-stream override so the global preference applies again."""
        return self._repos.subtitle_preferences.delete("stream", uri)

    def all_overrides(self) -> list[SubtitlePreferenceRecord]:
        """Every per-stream override, for the settings dialog."""
        return self._repos.subtitle_preferences.list_by_scope("stream")

    # ==================================================================================
    # Cache
    # ==================================================================================
    def cache_statistics(self) -> dict[str, Any]:
        """Size and file count of the generated subtitle cache."""
        files = 0
        try:
            files = sum(1 for entry in self._renderer.cache_dir.glob("*") if entry.is_file())
        except OSError:
            pass
        return {
            "directory": str(self._renderer.cache_dir),
            "files": files,
            "bytes": self._renderer.cache_size_bytes(),
        }

    def clear_cache(self) -> int:
        """Delete generated subtitle files, returning how many were removed."""
        removed = self._renderer.clear_cache()
        logger.info("cleared %d generated subtitle file(s)", removed)
        return removed

    def describe_cache(self) -> str:
        """Human readable cache summary for the settings dialog."""
        stats = self.cache_statistics()
        megabytes = stats["bytes"] / (1024 * 1024)
        return t("settings.cache_files", files=stats["files"], size=f"{megabytes:.2f}")


def subtitle_files_in(directory: str | Path) -> list[Path]:
    """List subtitle files in *directory*, sorted by name.

    Utility used by the "load subtitle" dialog's default location and by the tests.
    """
    from LiveStreamer.subtitles.parser import SUBTITLE_EXTENSIONS

    folder = Path(directory)
    if not folder.is_dir():
        return []
    return sorted(
        (
            entry
            for entry in folder.iterdir()
            if entry.is_file() and entry.suffix.lower() in SUBTITLE_EXTENSIONS
        ),
        key=lambda path: path.name.casefold(),
    )
