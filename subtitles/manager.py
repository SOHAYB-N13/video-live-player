"""Subtitle orchestration.

:class:`SubtitleManager` is the single object the rest of the application talks to about
subtitles.  It owns the track catalog, the sidecar discovery policy, the synchronisation
offset and the interaction with the rendering strategy in
:mod:`LiveStreamer.subtitles.renderer`.

The behaviour it implements, in the order a viewer encounters it:

1. **Auto-selection.**  When a stream opens and libVLC reports its tracks, the configured
   preferred languages decide which subtitle track is activated — Persian first by default —
   and nothing is selected if no preferred language is present.
2. **Sidecar discovery.**  For a local file, subtitle files sitting next to it are found and
   ranked, so ``movie.mkv`` automatically offers ``movie.fa.srt``.
3. **Encoding repair.**  Any external file is transcoded to UTF-8 before libVLC sees it.
4. **Synchronisation.**  The delay offset is remembered per stream and survives seeking,
   pausing and reconnecting.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from LiveStreamer.i18n import t
from LiveStreamer.player.engine import MediaEngine, PlayerError
from LiveStreamer.player.state import StreamKind, classify_stream
from LiveStreamer.subtitles.parser import SUBTITLE_EXTENSIONS
from LiveStreamer.subtitles.renderer import SubtitleRenderPlan, SubtitleRenderer
from LiveStreamer.subtitles.tracks import (
    TrackCatalog,
    choose_default_subtitle,
    language_display_name,
    normalise_language,
)

__all__ = ["SubtitleManager", "SidecarCandidate", "SUBTITLE_DELAY_STEP_MS"]

logger = logging.getLogger(__name__)

#: Step applied by the "+0.5 s" / "-0.5 s" buttons and the G/H shortcuts.
SUBTITLE_DELAY_STEP_MS = 500

#: Bounds for the synchronisation offset.
MAX_DELAY_MS = 60_000


@dataclass(slots=True)
class SidecarCandidate:
    """A subtitle file found alongside a media file, with its ranking score."""

    path: Path
    language: str = ""
    rank: int = 0
    is_forced: bool = False

    @property
    def label(self) -> str:
        """Display name for the candidate."""
        parts = [self.path.name]
        if self.language:
            parts.append(f"({language_display_name(self.language)})")
        if self.is_forced:
            parts.append("[forced]")
        return " ".join(parts)


class SubtitleManager:
    """Owns subtitle tracks, external files and synchronisation for one playback session.

    Parameters
    ----------
    engine:
        The playback engine used to select tracks and attach external files.
    renderer:
        Strategy object that prepares external files for libVLC.
    settings_provider:
        Zero-argument callable returning the live settings tree.
    on_notice:
        ``(level, message)`` callback for user-visible notifications.
    """

    def __init__(
        self,
        engine: MediaEngine,
        renderer: SubtitleRenderer,
        *,
        settings_provider: Callable[[], Any] | None = None,
        on_notice: Callable[[str, str], None] | None = None,
    ) -> None:
        self._engine = engine
        self._renderer = renderer
        self._settings_provider = settings_provider
        self._on_notice = on_notice

        self._catalog = TrackCatalog()
        self._external_ids: set[int] = set()
        self._external_names: dict[int, str] = {}
        self._external_encodings: dict[int, str] = {}
        self._plans: dict[int, SubtitleRenderPlan] = {}
        #: Every external file this session has attached, keyed by *source* path rather than
        #: by libVLC track id.  ``_plans`` can only be populated once libVLC reports the track,
        #: which on a network stream is a moment later — and a user can click a style preset
        #: inside that window.  Re-styling therefore reads this map, so a style change is never
        #: silently lost just because the track list had not caught up yet.
        self._external_sources: dict[str, SubtitleRenderPlan] = {}
        self._known_subtitle_ids: set[int] = set()
        self._auto_select_pending = False
        self._current_media_path: Path | None = None
        #: Set between attaching an external file and the track list reflecting it.
        self._pending_external: tuple[str, str, SubtitleRenderPlan] | None = None
        #: Set when a freshly attached file should become the active track but libVLC had not
        #: reported it yet.  Honoured by :meth:`refresh`, which runs again when the track list
        #: catches up — ``add_slave(select=True)`` alone does not activate the track.
        self._pending_select = False
        #: Track id to activate once the catalog has been rebuilt, set by :meth:`refresh`.
        self._deferred_select: int = -1
        #: Remembers the last active track so :meth:`toggle` can restore it.
        self._last_active_track: int = -1

    # ==================================================================================
    # Settings
    # ==================================================================================
    @property
    def _settings(self) -> Any:
        return self._settings_provider() if self._settings_provider else None

    @property
    def _subtitle_settings(self) -> Any:
        settings = self._settings
        return getattr(settings, "subtitles", None) if settings else None

    @property
    def _preferred_languages(self) -> list[str]:
        subtitle_settings = self._subtitle_settings
        if subtitle_settings is None:
            return ["fa", "per", "fas", "en", "eng"]
        return list(getattr(subtitle_settings, "preferred_languages", []) or [])

    def _video_size(self) -> tuple[int, int]:
        """The playing video's real dimensions, or ``(0, 0)`` when not yet known.

        Passed to the renderer so the generated ASS canvas matches the video's aspect ratio.
        Without it libass scales a 16:9 canvas onto (say) a 2.2:1 film, letterboxes it, and the
        cue shrinks to the point of being unreadable — the reported defect.  A measurement
        failure must never break subtitle loading, hence the blanket guard.
        """
        try:
            info = self._engine.media_info
        except Exception:  # noqa: BLE001 - dimensions are best-effort
            return 0, 0
        width = int(getattr(info, "width", 0) or 0)
        height = int(getattr(info, "height", 0) or 0)
        if width <= 0 or height <= 0:
            return 0, 0
        return width, height

    # ==================================================================================
    # Catalog
    # ==================================================================================
    @property
    def catalog(self) -> TrackCatalog:
        """The current track catalog."""
        return self._catalog

    @property
    def delay_ms(self) -> int:
        """Active synchronisation offset, in milliseconds."""
        return self._engine.subtitle_delay_ms

    @property
    def current_track_id(self) -> int:
        """Identifier of the active subtitle track, or ``-1``."""
        return self._engine.subtitle_track_id

    @property
    def enabled(self) -> bool:
        """Whether subtitles are switched on in the settings."""
        subtitle_settings = self._subtitle_settings
        return bool(getattr(subtitle_settings, "enabled", True)) if subtitle_settings else True

    def refresh(self) -> TrackCatalog:
        """Rebuild the catalog from the engine's current track lists.

        Newly appearing subtitle tracks that were not present before an external file was
        loaded are attributed to that file, which is how the menu can label them
        ``"external"`` with the encoding that was repaired.
        """
        subtitles = self._engine.subtitle_tracks()

        for track in subtitles:
            if track.is_disabled:
                continue
            if track.track_id not in self._known_subtitle_ids:
                # A track appeared that we did not know about.  If an external file is
                # pending, it is almost certainly the one we just attached.
                if self._pending_external is not None:
                    self._external_ids.add(track.track_id)
                    self._external_names[track.track_id] = self._pending_external[0]
                    self._external_encodings[track.track_id] = self._pending_external[1]
                    self._plans[track.track_id] = self._pending_external[2]
                    self._pending_external = None
                    # A deferred selection from :meth:`load_external` — libVLC had not
                    # reported the track when the file was attached.  ``add_slave(select=True)``
                    # does not activate a track, so this is the only thing that makes a
                    # late-arriving external file actually appear.
                    if self._pending_select:
                        self._pending_select = False
                        self._deferred_select = track.track_id

        self._known_subtitle_ids = {t.track_id for t in subtitles if not t.is_disabled}

        self._catalog = TrackCatalog.from_tracks(
            self._engine.audio_tracks(),
            self._engine.video_tracks(),
            subtitles,
            external_subtitle_ids=self._external_ids,
            external_names=self._external_names,
            external_encodings=self._external_encodings,
        )
        # Applied *after* the catalog is rebuilt, so ``select`` can label the track it is
        # switching to.  Kept out of the loop above because selecting while the catalog is
        # still stale would report the wrong label.
        deferred = self._deferred_select
        if deferred >= 0:
            self._deferred_select = -1
            self.select(deferred, announce=False)
        return self._catalog
    def menu_entries(self) -> list[tuple[int, str]]:
        """``(track_id, label)`` pairs for the subtitle menu."""
        return self._catalog.subtitle_menu(self._preferred_languages)

    def active_label(self) -> str:
        """Description of the active subtitle track, for the status bar."""
        track_id = self.current_track_id
        if track_id < 0:
            return t("subtitle.active.off")
        track = self._catalog.find(track_id)
        if track is None:
            return t("track.n", id=track_id)
        return self._catalog.describe_subtitle(track)

    def is_rtl_active(self) -> bool:
        """Whether the active subtitle track carries right-to-left text.

        Used by the status bar to reassure a Persian viewer that RTL handling is engaged.
        """
        track_id = self.current_track_id
        if track_id < 0:
            return False
        track = self._catalog.find(track_id)
        if track is None:
            return False
        if normalise_language(track.language) in ("fa", "ar", "he", "ur"):
            return True
        plan = self._plans.get(track_id)
        return bool(plan and plan.rtl_processed)

    def delay_label(self) -> str:
        """Format the synchronisation offset for display, e.g. ``"+0.5 s"``."""
        delay = self.delay_ms
        if delay == 0:
            return "0.0 s"
        sign = "+" if delay > 0 else "\u2212"  # proper minus sign, not a hyphen
        return f"{sign}{abs(delay) / 1000:.1f} s"

    # ==================================================================================
    # Session lifecycle
    # ==================================================================================
    def begin_session(self, uri: str) -> None:
        """Reset per-session state when a new stream is opened."""
        self._external_ids.clear()
        self._external_names.clear()
        self._external_encodings.clear()
        self._plans.clear()
        self._external_sources.clear()
        self._known_subtitle_ids.clear()
        self._pending_external = None
        self._pending_select = False
        self._deferred_select = -1
        self._catalog = TrackCatalog()
        self._auto_select_pending = True

        kind = classify_stream(uri)
        self._current_media_path = (
            Path(uri) if kind is StreamKind.LOCAL_FILE and Path(uri).is_file() else None
        )

    def end_session(self) -> None:
        """Clear per-session state when playback stops."""
        self._auto_select_pending = False
        self._current_media_path = None

    def on_tracks_discovered(self) -> None:
        """Handle libVLC reporting its track list.

        Called whenever the engine publishes :class:`TracksDiscovered`.  Auto-selection runs
        only once per session and only if the user has not already chosen a track, so a
        late-arriving HLS subtitle playlist does not override a deliberate choice.
        """
        first_report = self._auto_select_pending
        self.refresh()

        if not first_report:
            return
        if not self._catalog.has_subtitles:
            # HLS and DASH announce subtitle renditions after the video starts, so keep
            # waiting rather than giving up on the first empty report.
            return

        self._auto_select_pending = False
        self.auto_select()

    def auto_select(self) -> int:
        """Select the default subtitle track according to the settings.

        Returns the selected track id, or ``-1`` when nothing was selected.
        """
        if not self.enabled:
            logger.debug("subtitle auto-selection skipped: subtitles disabled in settings")
            return -1

        subtitle_settings = self._subtitle_settings
        forced_only = bool(getattr(subtitle_settings, "forced_only", False))

        track_id = choose_default_subtitle(
            self._catalog.subtitles,
            self._preferred_languages,
            forced_only=forced_only,
        )
        if track_id < 0:
            logger.debug("no preferred subtitle track found")
            return -1

        self.select(track_id, announce=False)
        logger.info("auto-selected subtitle track %d", track_id)
        return track_id

    # ==================================================================================
    # Track selection
    # ==================================================================================
    def select(self, track_id: int, *, announce: bool = True) -> None:
        """Switch the active subtitle track.

        Switching happens in place through libVLC, so playback continues uninterrupted — the
        requirement that tracks can be changed without restarting the stream.
        """
        try:
            self._engine.set_subtitle_track(int(track_id))
        except PlayerError:
            logger.exception("could not select subtitle track %s", track_id)
            self._notify("error", t("subtitle.notice.track_failed"))
            return

        if announce and track_id >= 0:
            track = self._catalog.find(track_id)
            label = (
                self._catalog.describe_subtitle(track) if track else t("track.n", id=track_id)
            )
            self._notify("info", t("subtitle.notice.selected", label=label))

    def disable(self) -> None:
        """Turn subtitles off without forgetting the rest of the session state."""
        self.select(-1, announce=False)
        self._notify("info", t("subtitle.notice.disabled"))

    def toggle(self) -> None:
        """Toggle between the active track and disabled."""
        if self.current_track_id >= 0:
            self._last_active_track = self.current_track_id
            self.disable()
        else:
            target = getattr(self, "_last_active_track", -1)
            if target < 0:
                target = self.auto_select()
            if target >= 0:
                self.select(target)

    # ==================================================================================
    # External files
    # ==================================================================================
    def load_external(self, path: str | Path, *, select: bool = True) -> SubtitleRenderPlan | None:
        """Attach an external subtitle file, repairing its encoding and applying styling.

        Returns the render plan describing what was done, or ``None`` on failure.
        """
        source = Path(path)
        try:
            width, height = self._video_size()
            plan = self._renderer.plan(
                source,
                self._subtitle_settings,
                video_width=width,
                video_height=height,
            )
        except FileNotFoundError:
            self._notify("error", t("subtitle.notice.file_missing", name=source.name))
            return None
        except Exception:  # noqa: BLE001 - a malformed file must not crash playback
            logger.exception("could not prepare subtitle file %s", source)
            self._notify("error", t("subtitle.notice.read_failed", name=source.name))
            return None

        if plan.output_path is None:
            self._notify("error", t("subtitle.notice.no_usable", name=source.name))
            return None

        # Remember the pending attribution before refreshing, so the new track is correctly
        # labelled as external.
        encoding_label = plan.source_encoding if plan.encoding_repaired else ""
        self._pending_external = (source.name, encoding_label, plan)
        # Recorded here, not in ``refresh``: the plan must be re-styleable from the instant
        # the file is attached, without waiting for libVLC to report the resulting track.
        self._external_sources[str(source)] = plan

        new_id = -1
        try:
            new_id = self._engine.add_subtitle_file(plan.output_path, select=select)
        except PlayerError:
            logger.exception("libVLC rejected the subtitle file %s", plan.output_path)
            self._pending_external = None
            self._external_sources.pop(str(source), None)
            self._notify("error", t("subtitle.notice.vlc_rejected", name=source.name))
            return None

        self.refresh()

        # ``refresh`` may not have seen the new track yet; re-run shortly afterwards, which is
        # what the engine's own delayed refresh triggers too.
        if self._pending_external is not None:
            self.refresh()

        # **`add_slave(select=True)` does not move the active track onto the new file.**  It
        # only marks the file as "the one to use when a track is *chosen*"; when subtitles are
        # currently off the selection stays off, and when another track is active it stays
        # active.  Measured: attaching a Persian sidecar with ``select=True`` left
        # ``subtitle_track_id`` at ``-1`` — the file was attached but never rendered, so
        # loading a subtitle appeared to do nothing.  The explicit switch below is what makes
        # the freshly loaded file actually appear, exactly as :meth:`apply_preset` already
        # does for re-styling.
        if select:
            if isinstance(new_id, int) and new_id >= 0:
                self.select(new_id, announce=False)
            else:
                # libVLC had not reported the track within the engine's poll window.  The
                # selection is deferred to :meth:`refresh`, which runs again when the track
                # list catches up.
                self._pending_select = True

        message = t("subtitle.notice.loaded", name=source.name)
        if plan.encoding_repaired:
            message += t("subtitle.notice.converted", encoding=plan.source_encoding.upper())
        if plan.styled:
            message += t("subtitle.notice.styled")
        self._notify("success", message)
        return plan

    def discover_sidecars(self, media_path: str | Path | None = None) -> list[SidecarCandidate]:
        """Find subtitle files sitting next to a media file.

        Ranking puts the configured preferred languages first, then forced tracks, then
        everything else.  This is what makes ``movie.mkv`` offer ``movie.fa.srt`` before
        ``movie.en.srt`` when Persian is preferred.
        """
        media = Path(media_path) if media_path else self._current_media_path
        if media is None or not media.is_file():
            return []

        subtitle_settings = self._subtitle_settings
        depth = int(getattr(subtitle_settings, "directory_scan_depth", 1) or 0)
        preferred = self._preferred_languages

        candidates: list[SidecarCandidate] = []
        for directory in _scan_directories(media.parent, depth):
            try:
                entries = list(directory.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_file() or entry.suffix.lower() not in SUBTITLE_EXTENSIONS:
                    continue
                if not _matches_media(entry, media):
                    continue
                language = _language_from_filename(entry, media)
                is_forced = "forced" in entry.stem.lower()
                rank = _sidecar_rank(language, is_forced, preferred)
                candidates.append(
                    SidecarCandidate(
                        path=entry, language=language, rank=rank, is_forced=is_forced
                    )
                )

        candidates.sort(key=lambda c: (c.rank, c.path.name.lower()))
        return candidates

    def auto_load_sidecars(self, media_path: str | Path | None = None) -> int:
        """Load the best sidecar subtitle file for a local media file.

        Returns the number of files loaded.  Only called for local files: a network stream
        has no filesystem neighbourhood to search.
        """
        subtitle_settings = self._subtitle_settings
        if subtitle_settings is not None and not getattr(subtitle_settings, "auto_load_external", True):
            return 0

        candidates = self.discover_sidecars(media_path)
        if not candidates:
            return 0

        loaded = 0
        for candidate in candidates:
            # Load every matching file so the user can switch between them from the menu;
            # only the best-ranked one is selected.
            plan = self.load_external(candidate.path, select=(loaded == 0))
            if plan is not None:
                loaded += 1
                if loaded >= 6:  # a sane ceiling; no film ships with 20 sidecars
                    break

        if loaded:
            logger.info("auto-loaded %d sidecar subtitle file(s)", loaded)
        return loaded

    def plan_for(self, track_id: int) -> SubtitleRenderPlan | None:
        """The render plan behind an external track, for the information panel.

        Falls back to the source-keyed map when the track id is not in ``_plans``.  libVLC
        reports a newly attached track asynchronously, so between attaching a re-styled file
        and the track list catching up there is a window in which ``_plans`` has no entry —
        querying the active track in that window would otherwise report "no plan", which is
        what the information panel would show the user as a blank styling description.
        """
        plan = self._plans.get(track_id)
        if plan is not None:
            return plan
        if track_id >= 0 and self._external_sources:
            newest = list(self._external_sources.values())[-1]
            logger.debug(
                "plan_for(%s): no mapped plan yet; reporting the most recent styled plan %s",
                track_id,
                newest.output_path,
            )
            return newest
        return None

    # ==================================================================================
    # Synchronisation
    # ==================================================================================
    def apply_preset(self, preset) -> int:
        """Re-render every external subtitle file with *preset*'s style.

        External tracks are plain files libVLC re-reads on attach, so a style change is
        applied by re-planning each source with the patched settings and re-attaching the
        result.  libVLC selects the freshly added track, so the new style is visible
        immediately.  Returns the number of tracks re-styled.

        The patch is built with :func:`~LiveStreamer.subtitles.styles.apply_preset`, not from
        ``dict(STYLE_PRESETS[preset])``: the preset dataclass stores ``bold`` as a bool while
        the settings model stores ``font_weight``, so a raw passthrough would leave the weight
        unchanged — and any key the model does not declare is silently discarded by
        ``model_copy``, which is how a styling bug becomes invisible.
        """
        from LiveStreamer.subtitles.styles import apply_preset, explicit_appearance_fields

        settings = self._subtitle_settings
        if settings is None:
            return 0
        # A preset supplies the values the user has *not* chosen.  Anything they set by hand
        # wins, because the alternative is that picking a colour and then a style silently
        # discards the colour — which reads to the user as "the colour control does nothing".
        keep = explicit_appearance_fields(settings)
        try:
            values = apply_preset(settings, preset, keep=keep)
        except Exception:  # noqa: BLE001 - a bad preset must not break playback
            logger.exception("could not expand subtitle preset %s", preset)
            return 0
        if not values:
            logger.info(
                "preset %s would override nothing: every appearance field is user-chosen (%s)",
                preset,
                ", ".join(sorted(keep)),
            )
            return 0
        try:
            patched = settings.model_copy(update=values)
        except Exception:  # noqa: BLE001 - a bad preset must not break playback
            logger.exception("could not build patched subtitle settings for %s", preset)
            return 0

        restyled = 0
        #: libVLC track ids of the re-styled files, so the active track can be moved onto one.
        replacement_ids: list[int] = []
        # Iterate the *source* map, not ``_plans``: the latter is keyed by libVLC track id and
        # is only populated once the track list has caught up, so reading it here would make a
        # preset click do nothing on a freshly attached file.  The track ids are mapped back
        # afterwards so the per-track plan stays in step.
        for source_key, old_plan in list(self._external_sources.items()):
            source = old_plan.source_path
            if source is None or not Path(source).is_file():
                continue
            try:
                width, height = self._video_size()
                plan = self._renderer.plan(
                    source,
                    patched,
                    force_styled_ass=True,
                    video_width=width,
                    video_height=height,
                )
            except Exception:  # noqa: BLE001
                logger.exception("could not re-style %s", source)
                continue
            self._external_sources[source_key] = plan
            for track_id, mapped in list(self._plans.items()):
                if mapped is old_plan:
                    self._plans[track_id] = plan
            try:
                new_id = self._engine.add_subtitle_file(plan.output_path, select=True)
                restyled += 1
            except PlayerError:
                logger.exception("libVLC rejected the re-styled subtitle %s", plan.output_path)
                continue
            if isinstance(new_id, int) and new_id >= 0:
                replacement_ids.append(new_id)
                # Record the new track id straight away.  ``refresh()`` will reconcile it
                # later, but until then the information panel would ask for the plan of a
                # track that has just become active and get nothing.
                self._plans[new_id] = plan

        # ``select=True`` on ``add_slave`` only marks the new file as "the one to use when a
        # track is chosen"; it does **not** move an already-active track onto it.  Without the
        # explicit switch below the re-styled file is attached but never rendered, and the
        # viewer keeps seeing the old style — which makes a working preset look broken.
        #
        # The switch is skipped when subtitles are off, so re-styling cannot turn them on
        # behind the user's back.
        if self.current_track_id >= 0 and replacement_ids:
            self.select(replacement_ids[0], announce=False)

        if restyled:
            self.refresh()
        else:
            logger.info("no external subtitle file to re-style for preset %s", preset)
        return restyled

    def set_delay(self, delay_ms: int) -> None:
        """Set the subtitle offset, clamped to a sane range."""
        clamped = max(-MAX_DELAY_MS, min(MAX_DELAY_MS, int(delay_ms)))
        self._engine.set_subtitle_delay(clamped)

    def nudge_delay(self, delta_ms: int = SUBTITLE_DELAY_STEP_MS) -> None:
        """Nudge the offset — the ``+0.5 s`` / ``-0.5 s`` buttons and the G/H shortcuts.

        libVLC keeps the offset internally across seeks, and the engine re-applies it after
        every reconnect, so synchronisation survives seeking, pausing and resuming.
        """
        self.set_delay(self.delay_ms + delta_ms)
        self._notify("info", t("subtitle.notice.delay", delay=self.delay_label()))

    def reset_delay(self) -> None:
        """Return the offset to zero."""
        self.set_delay(0)
        self._notify("info", t("subtitle.notice.delay_reset"))

    # ==================================================================================
    # Session memory
    # ==================================================================================
    def restore(self, track_id: int | None, delay_ms: int) -> None:
        """Apply remembered track and delay values for a resumed stream."""
        if delay_ms:
            self.set_delay(delay_ms)
        if track_id is not None and track_id >= 0:
            self.select(track_id, announce=False)

    def snapshot(self) -> tuple[int, int]:
        """``(track_id, delay_ms)`` for persistence."""
        return (self.current_track_id, self.delay_ms)

    # ==================================================================================
    # Diagnostics
    # ==================================================================================
    def statistics(self) -> dict[str, Any]:
        """Subtitle diagnostics for the information panel and the About dialog."""
        return {
            "tracks": self._catalog.subtitle_count,
            "external_tracks": len(self._external_ids),
            "audio_tracks": self._catalog.audio_count,
            "active_track": self.current_track_id,
            "active_label": self.active_label(),
            "delay_ms": self.delay_ms,
            "rtl_active": self.is_rtl_active(),
            "cache_files": len(self._plans),
            "cache_bytes": self._renderer.cache_size_bytes(),
            "preferred_languages": self._preferred_languages,
        }

    def _notify(self, level: str, message: str) -> None:
        if self._on_notice is None:
            return
        try:
            self._on_notice(level, message)
        except Exception:  # noqa: BLE001
            logger.exception("subtitle notice callback failed")


# --------------------------------------------------------------------------------------
# Sidecar helpers
# --------------------------------------------------------------------------------------
def _scan_directories(root: Path, depth: int) -> list[Path]:
    """Return *root* plus up to *depth* levels of subdirectories."""
    directories = [root]
    if depth <= 0:
        return directories

    frontier = [root]
    for _ in range(depth):
        next_frontier: list[Path] = []
        for directory in frontier:
            try:
                children = [entry for entry in directory.iterdir() if entry.is_dir()]
            except OSError:
                continue
            for child in children:
                directories.append(child)
                next_frontier.append(child)
        frontier = next_frontier
    return directories


def _matches_media(subtitle_file: Path, media: Path) -> bool:
    """Whether *subtitle_file* plausibly belongs to *media*.

    A sidecar either shares the media file's stem (``movie.mkv`` / ``movie.srt``) or extends
    it with a language tag (``movie.fa.srt``).  Requiring that prefix is what stops an
    unrelated ``readme.txt`` or a subtitle belonging to a different episode from being
    loaded.
    """
    media_stem = media.stem.lower()
    subtitle_stem = subtitle_file.stem.lower()
    if subtitle_stem == media_stem:
        return True
    return subtitle_stem.startswith(media_stem + ".") or subtitle_stem.startswith(media_stem + "_")


def _language_from_filename(subtitle_file: Path, media: Path) -> str:
    """Extract a language code from a sidecar filename, e.g. ``movie.fa.srt`` → ``"fa"``."""
    media_stem = media.stem.lower()
    remainder = subtitle_file.stem.lower()
    if remainder.startswith(media_stem):
        remainder = remainder[len(media_stem) :]
    remainder = remainder.strip("._- ")

    for token in remainder.replace("-", ".").replace("_", ".").split("."):
        token = token.strip()
        if not token:
            continue
        if token in ("forced", "sdh", "hi", "cc"):
            continue
        canonical = normalise_language(token)
        if canonical and len(canonical) in (2, 3) and canonical.isalpha():
            return canonical
    return ""


def _sidecar_rank(language: str, is_forced: bool, preferred: list[str]) -> int:
    """Lower is better.  Preferred languages win, then forced tracks, then the rest."""
    normalised = [normalise_language(code) for code in preferred]
    if language and normalise_language(language) in normalised:
        return normalised.index(normalise_language(language))
    if is_forced:
        return len(normalised) + 1
    return len(normalised) + 2
