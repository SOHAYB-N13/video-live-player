"""Subtitle track discovery, naming and selection policy.

libVLC reports subtitle tracks with terse or empty metadata: a track may be called
``"Track 1"``, ``"subt"``, ``"fa"`` or nothing at all.  A player that shows those strings
verbatim forces the user to guess.  This module turns raw tracks into a presentable,
correctly ordered menu and decides which track to select by default.

The selection policy is where the Persian-first requirement is implemented: the configured
preferred language list is honoured, so a file carrying Persian, English and Arabic
subtitle tracks starts with Persian selected and the others one click away.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from LiveStreamer.i18n import t
from LiveStreamer.player.state import TrackInfo

__all__ = [
    "LANGUAGE_NAMES",
    "language_display_name",
    "normalise_language",
    "TrackCatalog",
    "rank_subtitle_tracks",
    "rank_audio_tracks",
    "choose_default_subtitle",
    "choose_default_audio",
]

logger = logging.getLogger(__name__)


#: ISO 639-1 and 639-2 codes mapped to display names.  Persian is deliberately over-
#: represented because subtitle files label it inconsistently as ``fa``, ``per``, ``fas``,
#: ``pes`` or ``prs``, and failing to recognise it would defeat the language preference.
LANGUAGE_NAMES: dict[str, str] = {
    # Persian
    "fa": "Persian",
    "per": "Persian",
    "fas": "Persian",
    "pes": "Persian",
    "prs": "Persian",
    "farsi": "Persian",
    "persian": "Persian",
    # Arabic
    "ar": "Arabic",
    "ara": "Arabic",
    "arabic": "Arabic",
    # English
    "en": "English",
    "eng": "English",
    "english": "English",
    # Common others
    "tr": "Turkish", "tur": "Turkish",
    "az": "Azerbaijani", "aze": "Azerbaijani",
    "ku": "Kurdish", "kur": "Kurdish",
    "ur": "Urdu", "urd": "Urdu",
    "he": "Hebrew", "heb": "Hebrew",
    "fr": "French", "fra": "French", "fre": "French",
    "de": "German", "deu": "German", "ger": "German",
    "es": "Spanish", "spa": "Spanish",
    "it": "Italian", "ita": "Italian",
    "pt": "Portuguese", "por": "Portuguese",
    "ru": "Russian", "rus": "Russian",
    "zh": "Chinese", "zho": "Chinese", "chi": "Chinese",
    "ja": "Japanese", "jpn": "Japanese",
    "ko": "Korean", "kor": "Korean",
    "hi": "Hindi", "hin": "Hindi",
    "nl": "Dutch", "nld": "Dutch", "dut": "Dutch",
    "pl": "Polish", "pol": "Polish",
    "sv": "Swedish", "swe": "Swedish",
    "no": "Norwegian", "nor": "Norwegian",
    "da": "Danish", "dan": "Danish",
    "fi": "Finnish", "fin": "Finnish",
    "el": "Greek", "ell": "Greek", "gre": "Greek",
    "uk": "Ukrainian", "ukr": "Ukrainian",
    "ro": "Romanian", "ron": "Romanian",
    "cs": "Czech", "ces": "Czech",
    "hu": "Hungarian", "hun": "Hungarian",
}

#: Canonical two-letter form for the codes that matter, used so that ``"per"`` and ``"fa"``
#: compare equal when matching against a preferred-language list.
_CANONICAL: dict[str, str] = {
    "per": "fa", "fas": "fa", "pes": "fa", "prs": "fa", "farsi": "fa", "persian": "fa",
    "ara": "ar", "arabic": "ar",
    "eng": "en", "english": "en",
    "tur": "tr", "aze": "az", "kur": "ku", "urd": "ur", "heb": "he",
    "fra": "fr", "fre": "fr", "deu": "de", "ger": "de", "spa": "es", "ita": "it",
    "por": "pt", "rus": "ru", "zho": "zh", "chi": "zh", "jpn": "ja", "kor": "ko",
    "hin": "hi", "nld": "nl", "dut": "nl", "pol": "pl", "swe": "sv", "nor": "no",
    "dan": "da", "fin": "fi", "ell": "el", "gre": "el", "ukr": "uk", "ron": "ro",
    "ces": "cs", "hun": "hu",
}


def normalise_language(code: str) -> str:
    """Reduce a language tag to a canonical two-letter code.

    Handles the three shapes seen in real files: a plain code (``"fa"``), a three-letter
    code (``"per"``) and a regional tag (``"fa-IR"``, ``"en_US"``).
    """
    if not code:
        return ""
    base = code.strip().lower().replace("_", "-").split("-")[0]
    return _CANONICAL.get(base, base)


def language_display_name(code: str) -> str:
    """Return the display name of *code*, in the active interface language.

    The lookup table below is keyed on ISO codes and yields the *canonical English* name;
    that name is then used as a catalog key, so a German interface lists ``Persisch`` and a
    Persian one ``فارسی``.  An unknown code degrades to its upper-cased form, which is what
    the table-less behaviour used to be.
    """
    if not code:
        return ""
    lowered = code.strip().lower()
    english = LANGUAGE_NAMES.get(lowered) or LANGUAGE_NAMES.get(normalise_language(code))
    if english is None:
        return code.upper()
    key = f"language_name.{english.lower()}"
    translated = t(key)
    # ``translate`` returns the key itself when nothing matches, which must never reach the UI.
    return english if translated == key else translated


def _channel_layout(channels: int) -> str:
    """Name a channel count: mono, stereo, or a bare count for anything else."""
    if channels == 1:
        return t("track.audio_mono")
    if channels == 2:
        return t("track.audio_stereo")
    return t("track.audio_channels", count=channels)


# --------------------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------------------
def _language_rank(track: TrackInfo, preferred: list[str]) -> int:
    """Position of *track*'s language in the preference list; large when unlisted.

    A track with no language metadata ranks below every known language but above nothing at
    all, so unlabelled tracks end up after recognised ones rather than before them.
    """
    if not track.language:
        return len(preferred) + 1
    canonical = normalise_language(track.language)
    for index, candidate in enumerate(preferred):
        if normalise_language(candidate) == canonical:
            return index
    return len(preferred) + 1


def rank_subtitle_tracks(
    tracks: list[TrackInfo], preferred_languages: list[str] | None = None
) -> list[TrackInfo]:
    """Order subtitle tracks for display, with the disabled entry pinned first.

    Ordering: "Disable", then preferred languages in the user's order, then everything else
    alphabetically.  A stable, predictable menu is the difference between a professional
    player and one the user has to fight.
    """
    preferred = [normalise_language(code) for code in (preferred_languages or [])]

    disabled = [t for t in tracks if t.is_disabled]
    real = [t for t in tracks if not t.is_disabled]

    def sort_key(track: TrackInfo) -> tuple[int, str, int]:
        return (
            _language_rank(track, preferred),
            language_display_name(track.language) or track.name or "",
            track.track_id,
        )

    ordered = sorted(real, key=sort_key)
    # De-duplicate the disabled entries: libVLC sometimes emits more than one.
    return (disabled[:1] if disabled else []) + ordered


def rank_audio_tracks(
    tracks: list[TrackInfo], preferred_languages: list[str] | None = None
) -> list[TrackInfo]:
    """Order audio tracks for display, preferring the user's languages."""
    preferred = [normalise_language(code) for code in (preferred_languages or [])]
    disabled = [t for t in tracks if t.is_disabled]
    real = [t for t in tracks if not t.is_disabled]

    def sort_key(track: TrackInfo) -> tuple[int, int, int]:
        # Audio tracks default to the file's own order when languages tie, because the
        # first audio track is conventionally the original language.
        return (
            _language_rank(track, preferred),
            track.channels * -1 if track.channels else 0,
            track.track_id,
        )

    return (disabled[:1] if disabled else []) + sorted(real, key=sort_key)


def choose_default_subtitle(
    tracks: list[TrackInfo],
    preferred_languages: list[str] | None = None,
    *,
    forced_only: bool = False,
) -> int:
    """Pick the subtitle track to activate when a stream opens.

    Returns ``-1`` (disabled) when nothing suitable exists, which is the correct default:
    forcing a random language onto the viewer is worse than showing no subtitles.
    """
    candidates = [t for t in tracks if not t.is_disabled]
    if not candidates:
        return -1

    if forced_only:
        # "Forced" tracks are the ones carrying on-screen translations of foreign dialogue.
        # libVLC does not flag them, so a name heuristic is the only available signal.
        forced = [t for t in candidates if "forced" in t.name.lower()]
        candidates = forced or candidates

    ranked = rank_subtitle_tracks(candidates, preferred_languages)
    if not ranked:
        return -1

    # Only auto-select when the best candidate actually matches a preferred language.
    # Otherwise the user gets an unexpected foreign subtitle track they did not ask for.
    preferred = [normalise_language(code) for code in (preferred_languages or [])]
    best = ranked[0]
    if best.language and normalise_language(best.language) in preferred:
        return best.track_id
    if not best.language and len(ranked) == 1:
        # A single unnamed track: selecting it is the only sensible interpretation.
        return best.track_id
    return -1


def choose_default_audio(
    tracks: list[TrackInfo], preferred_languages: list[str] | None = None
) -> int:
    """Pick the audio track to activate; ``-1`` lets libVLC keep its own default."""
    candidates = [t for t in tracks if not t.is_disabled]
    if not candidates:
        return -1
    preferred = [normalise_language(code) for code in (preferred_languages or [])]
    ranked = rank_audio_tracks(candidates, preferred)
    best = ranked[0]
    if best.language and normalise_language(best.language) in preferred:
        return best.track_id
    # Let the container's own default stand rather than guessing.
    return -1


# --------------------------------------------------------------------------------------
# Catalog
# --------------------------------------------------------------------------------------
@dataclass(slots=True)
class TrackCatalog:
    """A snapshot of every track on the current media, with presentation helpers.

    The catalog is rebuilt whenever libVLC reports a change, and it is the single object the
    UI consults to populate the audio and subtitle menus.
    """

    audio: list[TrackInfo] = field(default_factory=list)
    video: list[TrackInfo] = field(default_factory=list)
    subtitles: list[TrackInfo] = field(default_factory=list)
    #: Track ids known to have been added by this application from external files.
    external_subtitle_ids: set[int] = field(default_factory=set)
    #: Display names for externally loaded files, keyed by track id.
    external_names: dict[int, str] = field(default_factory=dict)
    #: Encoding detected for each externally loaded file, keyed by track id.
    external_encodings: dict[int, str] = field(default_factory=dict)

    # -- Queries ---------------------------------------------------------------------
    def is_external_subtitle(self, track_id: int) -> bool:
        """Whether a subtitle track came from a file rather than the container."""
        return track_id in self.external_subtitle_ids

    def find(self, track_id: int) -> TrackInfo | None:
        """Look a track up by id across all categories."""
        for collection in (self.subtitles, self.audio, self.video):
            for track in collection:
                if track.track_id == track_id:
                    return track
        return None

    @property
    def has_subtitles(self) -> bool:
        """Whether any selectable subtitle track exists."""
        return any(not t.is_disabled for t in self.subtitles)

    @property
    def subtitle_count(self) -> int:
        """Number of selectable subtitle tracks."""
        return sum(1 for t in self.subtitles if not t.is_disabled)

    @property
    def audio_count(self) -> int:
        """Number of selectable audio tracks."""
        return sum(1 for t in self.audio if not t.is_disabled)

    def external_count(self) -> int:
        """Number of subtitle tracks that came from external files."""
        return len(self.external_subtitle_ids)

    # -- Presentation ------------------------------------------------------------------
    def subtitle_menu(self, preferred_languages: list[str] | None = None) -> list[tuple[int, str]]:
        """Build ``(track_id, label)`` pairs for the subtitle menu.

        The label combines the language name, the raw code, the codec and an external-file
        marker, e.g. ``"Persian (fa) · srt · external"``.  That is the level of detail VLC
        users expect and it removes all guesswork.
        """
        entries: list[tuple[int, str]] = []
        for track in rank_subtitle_tracks(self.subtitles, preferred_languages):
            if track.is_disabled:
                entries.append((-1, t("subtitle_menu.disable")))
                continue
            entries.append((track.track_id, self.describe_subtitle(track)))
        if not entries:
            entries.append((-1, t("subtitle_menu.disable")))
        return entries

    def describe_subtitle(self, track: TrackInfo) -> str:
        """Compose the display label for one subtitle track."""
        parts: list[str] = []

        name = self.external_names.get(track.track_id) or track.name
        language = language_display_name(track.language)

        if language and name and language.lower() not in name.lower():
            parts.append(f"{language} — {name}")
        elif language:
            parts.append(language)
        elif name:
            parts.append(name)
        else:
            parts.append(t("track.n", id=track.track_id))

        if track.language:
            parts.append(f"({track.language})")

        encoding = self.external_encodings.get(track.track_id)
        if encoding:
            parts.append(f"· {encoding.upper()}")

        if self.is_external_subtitle(track.track_id):
            parts.append(t("track.external"))
        elif track.codec:
            parts.append(f"· {track.codec}")

        return " ".join(parts)

    def audio_menu(self, preferred_languages: list[str] | None = None) -> list[tuple[int, str]]:
        """Build ``(track_id, label)`` pairs for the audio menu."""
        entries: list[tuple[int, str]] = []
        for track in rank_audio_tracks(self.audio, preferred_languages):
            if track.is_disabled:
                entries.append((-1, t("subtitle_menu.disable")))
                continue
            label_parts: list[str] = []
            language = language_display_name(track.language)
            if language:
                label_parts.append(language)
            if track.name and track.name.lower() not in " ".join(label_parts).lower():
                label_parts.append(track.name)
            if not label_parts:
                label_parts.append(t("track.n", id=track.track_id))
            if track.channels:
                label_parts.append("· " + _channel_layout(track.channels))
            if track.codec:
                label_parts.append(f"· {track.codec}")
            entries.append((track.track_id, " ".join(label_parts)))
        if not entries:
            entries.append((-1, t("subtitle_menu.disable")))
        return entries

    def summary(self) -> str:
        """Compact one-line description for the stream-information panel."""
        return t(
            "track.video_audio_subtitle_summary",
            video=self.video_count(),
            audio=self.audio_count,
            subtitles=self.subtitle_count,
        ) + (
            t("track.summary_external", count=self.external_count())
            if self.external_count()
            else ""
        )

    def video_count(self) -> int:
        """Number of selectable video tracks."""
        return sum(1 for t in self.video if not t.is_disabled)

    @classmethod
    def from_tracks(
        cls,
        audio: list[TrackInfo],
        video: list[TrackInfo],
        subtitles: list[TrackInfo],
        *,
        external_subtitle_ids: set[int] | None = None,
        external_names: dict[int, str] | None = None,
        external_encodings: dict[int, str] | None = None,
    ) -> "TrackCatalog":
        """Build a catalog from engine track lists."""
        return cls(
            audio=list(audio),
            video=list(video),
            subtitles=list(subtitles),
            external_subtitle_ids=set(external_subtitle_ids or ()),
            external_names=dict(external_names or {}),
            external_encodings=dict(external_encodings or {}),
        )
