"""The empty state: what the user sees before any stream has loaded.

A black rectangle reads as "broken"; a real empty state reads as "ready".  This widget
paints directly on the video container's letterbox area (it must paint rather than be a
child widget, because a Qt child over the native libVLC window would be hidden behind it).

It is only ever visible while no media is loaded, so it can never fight the video for
pixels — once playback starts the container hides it and libVLC owns the surface.

The composition is deliberately three things and no more: a mark on a soft blue-to-violet
halo, a headline, and one line telling the user exactly what to do next.  Empty states that
shout are worse than empty states that are quiet, and a big black void with a generic icon
in it is worse than both.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from LiveStreamer.i18n import t
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import palette

__all__ = ["EmptyStateOverlay"]


class EmptyStateOverlay(QWidget):
    """Paints the empty-state artwork and copy over the black letterbox area."""

    #: Side length of the rounded tile the mark sits on, at comfortable and compact window
    #: heights respectively.
    _BADGE_LARGE = 104.0
    _BADGE_COMPACT = 78.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("EmptyStateOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._palette: Palette = palette()

    # ==================================================================================
    # Painting
    # ==================================================================================
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            width = float(self.width())
            height = float(self.height())
            if width < 80 or height < 80:
                return

            compact = height < 420
            badge = self._BADGE_COMPACT if compact else self._BADGE_LARGE

            title_font = self._title_font(compact)
            hint_font = self._hint_font(compact)

            title_metrics = QFontMetricsF(title_font)
            hint_metrics = QFontMetricsF(hint_font)

            gap_after_badge = 22.0 if compact else 30.0
            gap_title = 9.0 if compact else 11.0
            gap_hint = 5.0

            block = (
                badge
                + gap_after_badge
                + title_metrics.height()
                + gap_title
                + hint_metrics.height()
                + gap_hint
                + hint_metrics.height()
            )
            top = max(12.0, (height - block) / 2.0)

            self._paint_badge(painter, width, top, badge)
            baseline = top + badge + gap_after_badge + title_metrics.ascent()
            self._draw_centred_line(
                painter,
                title_font,
                self._palette.text_primary,
                width,
                baseline,
                t("empty_state.title"),
            )

            baseline += title_metrics.descent() + gap_title + hint_metrics.ascent()
            self._draw_centred_line(
                painter,
                hint_font,
                self._palette.text_secondary,
                width,
                baseline,
                t("empty_state.hint"),
            )

            baseline += hint_metrics.descent() + gap_hint + hint_metrics.ascent()
            self._draw_centred_line(
                painter,
                hint_font,
                self._palette.text_muted,
                width,
                baseline,
                t("empty_state.drop"),
            )
        finally:
            painter.end()

    # -- Fonts -------------------------------------------------------------------------
    @staticmethod
    def _title_font(compact: bool) -> QFont:
        """The headline font: the one place the display face is used at a large size."""
        font = QFont()
        font.setPointSizeF(15.0 if compact else 18.5)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.2)
        return font

    @staticmethod
    def _hint_font(compact: bool) -> QFont:
        """The supporting copy: small, quiet, and never competing with the headline."""
        font = QFont()
        font.setPointSizeF(10.0 if compact else 11.0)
        return font

    # -- Artwork -----------------------------------------------------------------------
    def _paint_badge(self, painter: QPainter, width: float, top: float, badge: float) -> None:
        """Draw the halo, the rounded tile and the application mark."""
        left = (width - badge) / 2.0
        tile = QRectF(left, top, badge, badge)
        centre = tile.center()
        radius = badge * 0.28

        # -- Halo ----------------------------------------------------------------------
        # A radial wash that is invisible at its outer edge, so it reads as light falling
        # on the tile rather than as a drawn shape.  Blue at the core, violet as it falls
        # away — the only place in the interface where the two accents blend.
        glow_radius = badge * 1.15
        glow = QRadialGradient(centre, glow_radius)
        core = QColor(self._palette.accent)
        core.setAlpha(0)
        mid = QColor(self._palette.accent)
        mid.setAlpha(34)
        edge = QColor(self._palette.accent_alt)
        edge.setAlpha(0)
        glow.setColorAt(0.0, core)
        glow.setColorAt(0.42, mid)
        glow.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, glow_radius, glow_radius)

        # -- Tile ----------------------------------------------------------------------
        # A subtly raised surface: lighter at the top-left, settling darker at the
        # bottom-right, so the mark sits on something rather than floating on the void.
        fill = QLinearGradient(tile.topLeft(), tile.bottomRight())
        fill.setColorAt(0.0, QColor(self._palette.bg_elevated))
        fill.setColorAt(1.0, QColor(self._palette.bg_panel))
        painter.setBrush(fill)
        pen = QPen(QColor(self._palette.border_strong))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.drawRoundedRect(tile.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        # -- Mark ----------------------------------------------------------------------
        mark = badge * 0.5
        logo = icons.pixmap(icons.IconName.LOGO, self._palette.accent, int(round(mark)))
        painter.drawPixmap(
            QRectF(
                centre.x() - mark / 2.0,
                centre.y() - mark / 2.0,
                mark,
                mark,
            ).toRect(),
            logo,
        )

    # -- Copy --------------------------------------------------------------------------
    @staticmethod
    def _draw_centred_line(
        painter: QPainter,
        font: QFont,
        color: str,
        width: float,
        baseline_y: float,
        text: str,
    ) -> None:
        """Draw one horizontally centred line from its baseline.

        Drawing from a point rather than into a rectangle is what guarantees no line can
        ever be clipped, whatever the font or the available height.
        """
        painter.setFont(font)
        painter.setPen(QColor(color))
        advance = QFontMetricsF(font).horizontalAdvance(text)
        painter.drawText(QPointF((width - advance) / 2.0, baseline_y), text)

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Repaint with the new language's copy.

        The text is painted rather than owned by a label, so there is nothing to re-set —
        the next paint reads the catalog again.
        """
        self.update()

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Re-render with the new palette."""
        self._palette = palette_
        self.update()
