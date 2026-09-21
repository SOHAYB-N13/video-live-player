"""The rounded frame the video sits inside.

Why this exists
---------------
The player area used to be a bare black rectangle butted against the window edges, which is
the single biggest reason the interface read as "unfinished".  This widget wraps the video
container in a deliberate panel: a rounded outline, a hairline border, and a very soft
blue-to-violet halo hugging the outside edge.

Two hard constraints shaped the implementation
----------------------------------------------
**The video is a native child window.**  ``QGraphicsDropShadowEffect`` (the obvious way to
get a soft glow) renders its target offscreen, which is not compatible with a widget that
contains a native child HWND — libVLC's surface would composite incorrectly.  The halo is
therefore painted directly, as a small stack of nested rounded rectangles with increasing
alpha.  Ten cheap fills, no offscreen pass, no interaction with the render surface.

**Fullscreen must stay edge-to-edge.**  Any padding or border left in place while
fullscreen would appear as a coloured ring around the picture — exactly the artefact the
fullscreen implementation goes to great lengths to avoid.  The card therefore collapses to
zero padding, zero radius and a black fill whenever the window is fullscreen, and it
watches the window's own state to do so.  It never needs the fullscreen code to call it.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import palette

__all__ = ["VideoCard"]

logger = logging.getLogger(__name__)


class VideoCard(QFrame):
    """A rounded panel with an ambient halo, wrapping the video container."""

    #: Thickness of the frame between the card's edge and the picture, in pixels.  Also the
    #: width of the halo band.
    PADDING = 10

    #: How many nested fills the halo is built from.  Enough to read as a gradient, few
    #: enough that a resize repaint stays trivially cheap.
    GLOW_STEPS = 10

    def __init__(self, content: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("VideoCard")
        # The card paints every pixel of itself, including the halo band outside the panel,
        # so Qt must not paint a styled background underneath it.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(False)

        self._palette: Palette = palette()
        self._fullscreen = False
        self._watched_window: QObject | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(self.PADDING, self.PADDING, self.PADDING, self.PADDING)
        layout.setSpacing(0)
        layout.addWidget(content)

    # ==================================================================================
    # Fullscreen awareness
    # ==================================================================================
    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Start watching the top-level window for state changes.

        A child widget is never told about its window's state directly, so the card
        subscribes to the top level itself.  This is what keeps the fullscreen handling out
        of ``MainWindow``: the fullscreen code stays exactly as it was.
        """
        super().showEvent(event)
        top = self.window()
        if top is not None and top is not self._watched_window:
            top.installEventFilter(self)
            self._watched_window = top
        self._sync_mode()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt naming
        """Collapse or restore the frame as the window enters and leaves fullscreen."""
        if obj is self._watched_window and event.type() == QEvent.Type.WindowStateChange:
            self._sync_mode()
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._sync_mode()

    def _sync_mode(self) -> None:
        """Match the frame's chrome to the window's fullscreen state."""
        window = self.window()
        fullscreen = bool(window is not None and window.isFullScreen())
        if fullscreen == self._fullscreen:
            return
        self._fullscreen = fullscreen

        margin = 0 if fullscreen else self.PADDING
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(margin, margin, margin, margin)
        self.update()

    # ==================================================================================
    # Painting
    # ==================================================================================
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Fill the frame, then draw the halo and the panel outline."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            rect = QRectF(self.rect())
            # Cover the whole widget first: nothing behind the card is relied upon, so the
            # halo can never show a stale pixel from a previous frame.
            base = self._palette.bg_video if self._fullscreen else self._palette.bg_window
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(base))
            painter.drawRect(rect)

            if self._fullscreen:
                return  # edge-to-edge: no frame, no halo, nothing that could read as a ring

            padding = float(self.PADDING)
            radius = float(self._palette.radius_large)
            self._paint_halo(painter, rect, radius, padding)
            self._paint_panel(painter, rect.adjusted(padding, padding, -padding, -padding), radius)
        finally:
            painter.end()

    def _paint_halo(
        self, painter: QPainter, rect: QRectF, radius: float, padding: float
    ) -> None:
        """Draw the ambient glow as nested rounded fills of increasing opacity.

        The blue-to-violet sweep is the only place the two accents meet, and it is kept at
        roughly a tenth of full opacity — this is meant to be felt as depth, not seen as a
        coloured border.
        """
        painter.setPen(Qt.PenStyle.NoPen)
        accent = QColor(self._palette.accent)
        accent_alt = QColor(self._palette.accent_alt)
        steps = self.GLOW_STEPS

        for step in range(steps):
            # 0.0 at the outer edge of the band, 1.0 where it meets the panel.
            t = step / (steps - 1)
            inset = padding * (1.0 - t)
            # Cubic falloff: the light clings to the panel and is all but gone by the outer
            # edge, which is what separates "ambient depth" from "coloured border".
            alpha = int(2 + 13 * t * t * t)
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            start = QColor(accent)
            start.setAlpha(alpha)
            end = QColor(accent_alt)
            end.setAlpha(alpha)
            gradient.setColorAt(0.0, start)
            gradient.setColorAt(1.0, end)
            painter.setBrush(gradient)
            painter.drawRoundedRect(
                rect.adjusted(inset, inset, -inset, -inset),
                radius + inset,
                radius + inset,
            )

    def _paint_panel(self, painter: QPainter, rect: QRectF, radius: float) -> None:
        """Draw the panel itself: a dark surface inside a hairline border."""
        painter.setBrush(QColor(self._palette.bg_panel))
        pen = QPen(QColor(self._palette.border))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        # The half-pixel inset keeps a 1 px pen on the pixel grid instead of straddling it.
        painter.drawRoundedRect(
            rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius
        )

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Adopt a palette and repaint the frame."""
        self._palette = palette_
        self.update()
