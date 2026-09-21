"""The stream information panel.

Displays everything the engine knows about the loaded media, grouped the way a broadcast
engineer expects: container, video, audio, subtitles, playback.  Values are refreshed from
the engine's :class:`~LiveStreamer.player.state.MediaInfo` snapshot and from live statistics.

The panel is built from a declarative row specification rather than hand-placed labels, so
adding a field is one line and the layout stays aligned.  A monospaced value font is used
throughout because numbers that change in place are much easier to read when their digits do
not shift horizontally.

Each row is declared as a *catalog key*, never as a finished string, and the last engine
snapshot is retained.  :meth:`InfoPanel.retranslate` therefore rebuilds the whole panel —
captions, group headings and values — without needing the caller to push the state again.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import t
from LiveStreamer.player.state import MediaInfo, PlaybackState, format_timecode
from LiveStreamer.subtitles.tracks import TrackCatalog
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import (
    SectionHeader,
    mirror_alignment,
    palette,
    pin_left_to_right,
    section_text,
    section_tracking,
)

__all__ = ["InfoPanel"]

logger = logging.getLogger(__name__)

#: Narrowest the caption column may be.  This is the width the panel was designed around and
#: it is exactly right for English; other languages need more and get it from
#: :meth:`InfoPanel._fit_captions`.
_CAPTION_FLOOR = 96


@dataclass(slots=True)
class _Field:
    """One label/value pair, with a stable key used for in-place updates."""

    key: str
    label_key: str
    value: str = "—"


#: The panel's structure.  Values are filled in by :meth:`InfoPanel.update_from`.
_GROUPS: tuple[tuple[str, tuple[_Field, ...]], ...] = (
    (
        "info.group.media",
        (
            _Field("title", "info.field.title"),
            _Field("kind", "info.field.transport"),
            _Field("uri", "info.field.url"),
            _Field("duration", "info.field.duration"),
            _Field("live", "info.field.live"),
            _Field("seekable", "info.field.seekable"),
        ),
    ),
    (
        "info.group.video",
        (
            _Field("resolution", "info.field.resolution"),
            _Field("fps", "info.field.frame_rate"),
            _Field("video_codec", "info.field.codec"),
            _Field("aspect", "info.field.aspect"),
            _Field("hwdec", "info.field.hardware_decoding"),
        ),
    ),
    (
        "info.group.audio",
        (
            _Field("audio_codec", "info.field.codec"),
            _Field("audio_channels", "info.field.channels"),
            _Field("audio_rate", "info.field.sample_rate"),
            _Field("volume", "info.field.volume"),
        ),
    ),
    (
        "info.group.subtitles",
        (
            _Field("subtitle_count", "info.field.tracks"),
            _Field("subtitle_active", "info.field.active"),
            _Field("subtitle_delay", "info.field.delay"),
            _Field("subtitle_rtl", "info.field.rtl"),
        ),
    ),
    (
        "info.group.playback",
        (
            _Field("state", "info.field.state"),
            _Field("bitrate", "info.field.bitrate"),
            _Field("position", "info.field.position"),
            _Field("rate", "info.field.speed"),
            _Field("dropped", "info.field.dropped_frames"),
        ),
    ),
)

#: Flat key → caption key lookup, derived from the group table so the two cannot drift.
_LABEL_KEYS: dict[str, str] = {
    field.key: field.label_key for _title, fields in _GROUPS for field in fields
}


class InfoPanel(QFrame):
    """A scrollable, grouped view of the current stream's properties."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("InfoPanel")
        self._palette: Palette = palette()
        self._value_labels: dict[str, QLabel] = {}
        self._caption_labels: dict[str, QLabel] = {}
        self._group_headers: list[tuple[QLabel, str]] = []
        self._rows: dict[str, QWidget] = {}
        #: The per-group grids, so the caption column can be re-fitted on a language change.
        self._grids: list[QGridLayout] = []
        #: Width currently applied to the caption column; 0 until the first fit.
        self._caption_width = 0
        #: Arguments of the most recent :meth:`update_from`, replayed on a language change.
        self._last_update: dict[str, Any] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.section_header = SectionHeader(t("info.section"), parent=self)
        root.addWidget(self.section_header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setObjectName("SettingsScroll")

        self._content = QWidget(scroll)
        self._content.setObjectName("SettingsPage")
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(12, 0, 12, 12)
        self._content_layout.setSpacing(2)

        self._build_groups()
        self._content_layout.addStretch(1)
        scroll.setWidget(self._content)
        root.addWidget(scroll, 1)

        self.setMinimumWidth(250)
        self.setMaximumWidth(420)
        self.clear()

    # ==================================================================================
    # Construction
    # ==================================================================================
    def _build_groups(self) -> None:
        """Create every group and its rows once; updates only touch the value labels."""
        for title_key, fields in _GROUPS:
            self._add_group(title_key, list(fields))
        self._fit_captions()

    def _add_group(self, title_key: str, fields: list[_Field]) -> None:
        """Add a titled group of rows."""
        header = QLabel(section_text(t(title_key)), self._content)
        header.setObjectName("MutedLabel")
        header.setFont(self._group_font(header))
        header.setContentsMargins(0, 10, 0, 4)
        self._content_layout.addWidget(header)
        self._group_headers.append((header, title_key))

        container = QWidget(self._content)
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(3)
        grid.setColumnStretch(1, 1)
        self._grids.append(grid)

        for row, field in enumerate(fields):
            caption = QLabel(t(field.label_key), container)
            caption.setObjectName("MutedLabel")
            caption.setAlignment(
                mirror_alignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                )
            )
            caption.setFixedWidth(_CAPTION_FLOOR)
            grid.addWidget(caption, row, 0)

            value = QLabel(field.value, container)
            value.setObjectName("ValueLabel")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            grid.addWidget(value, row, 1)

            # Values are engine readouts — a URL, a timecode, "1920 x 1080", "48.0 kHz" —
            # and keep their left-to-right reading order even in a mirrored layout.
            pin_left_to_right(value)

            self._value_labels[field.key] = value
            self._caption_labels[field.key] = caption
            self._rows[field.key] = container

        self._content_layout.addWidget(container)

    def _fit_captions(self) -> None:
        """Widen the caption column to the longest caption in the active language.

        The column was a fixed 96 px, which is exactly wide enough for the English captions
        and clips German, French, Russian, Persian and Arabic ones — "Hardware-Dekodierung"
        needs 111 px, "Аппаратное декодирование" 144 px, "Fréquence d'échantillonnage" 137 px.
        Since a longer translation must never be truncated, the column is measured instead of
        guessed, and the *widest* caption across all groups is applied to every group so the
        panel still reads as one aligned table rather than five ragged ones.

        Values keep their own column: they wrap, so a narrower value column costs a line or
        two in the longest translations and never hides text.
        """
        widest = _CAPTION_FLOOR
        for caption in self._caption_labels.values():
            widest = max(widest, caption.fontMetrics().horizontalAdvance(caption.text()))
        if widest == self._caption_width:
            return
        self._caption_width = widest
        for caption in self._caption_labels.values():
            caption.setFixedWidth(widest)
        for grid in self._grids:
            grid.setColumnMinimumWidth(0, widest)

    @staticmethod
    def _group_font(reference: QLabel) -> QFont:
        """The small demi-bold face used for group headings, without Latin tracking in RTL."""
        font = QFont(reference.font())
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1.0))
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, section_tracking())
        return font

    # ==================================================================================
    # Updates
    # ==================================================================================
    def _set(self, key: str, value: str) -> None:
        """Update one value label, if it exists."""
        label = self._value_labels.get(key)
        if label is not None:
            label.setText(value or "—")

    def clear(self) -> None:
        """Reset every field to its placeholder."""
        for key in self._value_labels:
            self._set(key, "—")

    def update_from(
        self,
        info: MediaInfo | None,
        catalog: TrackCatalog | None = None,
        *,
        state: PlaybackState | None = None,
        position_ms: int = 0,
        volume: int = 0,
        muted: bool = False,
        rate: float = 1.0,
        subtitle_delay_ms: int = 0,
        subtitle_active: str = "",
        subtitle_rtl: bool = False,
    ) -> None:
        """Refresh the panel from the engine's current state.

        Every argument is optional so the caller can update the panel from whichever events it
        happens to be handling, without having to gather a complete snapshot each time.  The
        arguments are remembered so a language change can reproduce exactly this snapshot.
        """
        self._last_update = {
            "info": info,
            "catalog": catalog,
            "state": state,
            "position_ms": position_ms,
            "volume": volume,
            "muted": muted,
            "rate": rate,
            "subtitle_delay_ms": subtitle_delay_ms,
            "subtitle_active": subtitle_active,
            "subtitle_rtl": subtitle_rtl,
        }
        self._render(**self._last_update)

    def _render(
        self,
        *,
        info: MediaInfo | None,
        catalog: TrackCatalog | None,
        state: PlaybackState | None,
        position_ms: int,
        volume: int,
        muted: bool,
        rate: float,
        subtitle_delay_ms: int,
        subtitle_active: str,
        subtitle_rtl: bool,
    ) -> None:
        """Write one snapshot into the value labels, in the active language."""
        if info is not None:
            self._set("title", info.title or "—")
            self._set("kind", info.kind.label if info.kind else "—")
            self._set("uri", info.uri or "—")
            self._set("duration", info.duration_label)
            self._set("live", t("info.yes") if info.is_live else t("info.no"))
            self._set("seekable", t("info.yes") if info.is_seekable else t("info.no"))

            self._set("resolution", info.resolution_label)
            self._set("fps", info.fps_label)
            self._set("video_codec", (info.video_codec or "—").upper())
            self._set("aspect", f"{info.aspect_ratio:.3f} : 1")
            self._set("hwdec", info.hardware_decoding or "—")

            self._set("audio_codec", (info.audio_codec or "—").upper())
            self._set(
                "audio_channels",
                t("info.channels_value", count=info.audio_channels)
                if info.audio_channels
                else "—",
            )
            self._set(
                "audio_rate",
                t("info.sample_rate_value", value=f"{info.audio_sample_rate / 1000:.1f}")
                if info.audio_sample_rate
                else "—",
            )
            self._set("bitrate", info.bitrate_label)
            self._set("dropped", str(info.dropped_frames) if info.dropped_frames else "0")

        if catalog is not None:
            self._set("subtitle_count", str(catalog.subtitle_count))
            self._set("audio_tracks", str(catalog.audio_count))
        self._set("subtitle_active", subtitle_active or t("info.off"))
        self._set("subtitle_delay", f"{subtitle_delay_ms / 1000:+.1f} s")
        self._set("subtitle_rtl", t("info.yes") if subtitle_rtl else t("info.no"))

        if state is not None:
            self._set("state", t(f"status.{state.value}"))
        self._set("position", format_timecode(position_ms))
        self._set("rate", f"{rate:g}x")

        volume_text = f"{volume}%"
        if muted:
            volume_text += t("info.muted_suffix")
        self._set("volume", volume_text)

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Rebuild the headings, captions and values in the active language."""
        self.section_header.set_title(t("info.section"))
        for header, title_key in self._group_headers:
            header.setText(section_text(t(title_key)))
            header.setFont(self._group_font(header))
        alignment = mirror_alignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        for key, caption in self._caption_labels.items():
            caption.setText(t(_LABEL_KEYS[key]))
            caption.setAlignment(alignment)
        # A longer translation needs a wider caption column; measuring is the only reliable
        # way to know by how much, and it has to happen after the text is in place.
        self._fit_captions()
        if self._last_update:
            self._render(**self._last_update)

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Adopt a palette.  Labels are styled by QSS, so only the cache is refreshed."""
        self._palette = palette_
