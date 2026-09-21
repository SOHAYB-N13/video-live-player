"""The seek bar: a custom-painted timeline with buffering, hover preview and scrubbing.

Why a custom widget rather than a styled :class:`QSlider`
---------------------------------------------------------
The timeline has to show four independent things at once — the elapsed portion, the buffered
portion, the draggable handle and a hover preview of the target time — and it has to do so
while remaining draggable anywhere along its length.  ``QSlider`` cannot express that: its
groove is a single value range, so a buffered region would have to be faked with a second
slider, and the result never scrubs cleanly.

Painting it directly also means the handle can appear only on hover, which is what makes the
control bar look calm when the user is not interacting with it.

Live streams disable the widget entirely rather than showing a meaningless bar, and the
component reports that state through :attr:`SeekSlider.is_live`.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from LiveStreamer.player.state import format_timecode
from LiveStreamer.ui.themes.palettes import Palette

__all__ = ["SeekSlider"]

logger = logging.getLogger(__name__)


class SeekSlider(QWidget):
    """A draggable timeline showing progress, buffered range and a hover preview.

    Signals
    -------
    seek_requested:
        Emitted with the requested position in milliseconds, on release and on keyboard
        seek.  Never emitted continuously while dragging: the single release seek is
        the only real seek.
    scrub_preview:
        Emitted continuously while dragging with the pointer-derived target in
        milliseconds.  A visual preview for time labels only — computed immediately
        from the pointer, never waiting on libVLC, never a seek.
    scrub_started / scrub_finished:
        Let the caller suppress position updates from the engine while the user drags, so the
        handle does not fight the incoming position events.
    """

    seek_requested = Signal(int)
    scrub_started = Signal()
    scrub_finished = Signal()
    #: Emitted continuously while dragging with the pointer-derived target in
    #: milliseconds.  Purely a visual preview for time labels — never a seek.
    #: The single real seek is still emitted once via ``seek_requested`` on release.
    scrub_preview = Signal(int)

    #: Total widget height.  The top ~22 px is reserved for the floating time label so
    #: it sits clearly above the groove; the groove itself is bottom-anchored so the
    #: text, the line and the handle never overlap.
    _HEIGHT = 42
    _GROOVE_HEIGHT = 4
    _HANDLE_RADIUS = 6.0
    _HOVER_RADIUS = 3.0
    #: Distance from the widget bottom edge to the groove bottom edge.
    _TRACK_BOTTOM_PAD = 8.0
    #: Top margin for the floating time bubble, so it never clips.
    _LABEL_TOP = 1.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SeekSlider")
        self.setFixedHeight(self._HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._position_ms = 0
        self._duration_ms = 0
        self._buffered_ms = 0
        self._is_live = False
        self._seekable = True

        self._dragging = False
        self._hover_x: float | None = None
        self._hover_ms = 0

        self._palette: Palette = Palette()

    # ==================================================================================
    # State
    # ==================================================================================
    def set_position(self, position_ms: int, duration_ms: int | None = None) -> None:
        """Update the elapsed position.

        Ignored while the user is dragging, so the handle tracks the pointer rather than
        jumping back to the engine's current position on every update.
        """
        if self._dragging:
            return
        self._position_ms = max(0, int(position_ms))
        # A zero duration is "unknown", not a reset: the engine reports 0 while probing
        # and after stop, and clobbering the known length here would zero the timeline.
        if duration_ms and int(duration_ms) > 0:
            self._duration_ms = int(duration_ms)
        self.update()

    def set_duration(self, duration_ms: int) -> None:
        """Update the media duration."""
        self._duration_ms = max(0, int(duration_ms))
        self.update()

    def set_buffered(self, buffered_ms: int) -> None:
        """Update the buffered extent, drawn as a subtle band behind the progress."""
        self._buffered_ms = max(0, int(buffered_ms))
        self.update()

    def set_buffered_fraction(self, fraction: float) -> None:
        """Update the buffered extent as a fraction of the duration."""
        if self._duration_ms > 0:
            self.set_buffered(int(max(0.0, min(1.0, fraction)) * self._duration_ms))

    def set_live(self, is_live: bool) -> None:
        """Mark the stream as live, which disables seeking."""
        if is_live == self._is_live:
            return
        self._is_live = bool(is_live)
        self.setCursor(
            Qt.CursorShape.ArrowCursor if self._is_live else Qt.CursorShape.PointingHandCursor
        )
        self.update()

    def set_seekable(self, seekable: bool) -> None:
        """Whether the stream supports seeking at all."""
        self._seekable = bool(seekable)
        self.update()

    @property
    def is_live(self) -> bool:
        """Whether the stream is live."""
        return self._is_live

    @property
    def is_dragging(self) -> bool:
        """Whether the user is currently dragging the handle."""
        return self._dragging

    @property
    def position_ms(self) -> int:
        """The currently displayed position."""
        return self._position_ms

    @property
    def duration_ms(self) -> int:
        """The currently known duration."""
        return self._duration_ms

    @property
    def progress(self) -> float:
        """Elapsed fraction, 0.0-1.0."""
        if self._duration_ms <= 0:
            return 0.0
        return max(0.0, min(1.0, self._position_ms / self._duration_ms))

    @property
    def interactive(self) -> bool:
        """Whether the timeline can be manipulated."""
        return self._seekable and not self._is_live and self._duration_ms > 0

    # ==================================================================================
    # Geometry helpers
    # ==================================================================================
    def _track_rect(self) -> QRectF:
        """The groove rectangle, inset so the handle never clips at either end.

        Bottom-anchored (rather than vertically centred) so the floating time
        label above it has a guaranteed clear band: text, groove and handle
        never share the same pixels.
        """
        inset = self._HANDLE_RADIUS + 1.0
        top = max(
            self._LABEL_TOP + 20.0,
            float(self.height()) - self._TRACK_BOTTOM_PAD - float(self._GROOVE_HEIGHT),
        )
        return QRectF(
            inset,
            top,
            max(1.0, self.width() - inset * 2),
            float(self._GROOVE_HEIGHT),
        )

    def _fraction_for_x(self, x: float) -> float:
        """Convert a horizontal pixel position to a 0.0-1.0 fraction.

        Mirrored under a right-to-left layout, where the groove starts at the right edge —
        the same mapping the user sees, so dragging still follows the pointer.
        """
        track = self._track_rect()
        if track.width() <= 0:
            return 0.0
        fraction = (x - track.left()) / track.width()
        if self._mirrored:
            fraction = 1.0 - fraction
        return max(0.0, min(1.0, fraction))

    def _x_for_fraction(self, fraction: float) -> float:
        """Convert a 0.0-1.0 fraction to a horizontal pixel position."""
        track = self._track_rect()
        fraction = max(0.0, min(1.0, fraction))
        if self._mirrored:
            fraction = 1.0 - fraction
        return track.left() + track.width() * fraction

    def _bar_rect(self, track: QRectF, fraction: float) -> QRectF:
        """A rectangle covering *fraction* of the groove, growing from its start edge."""
        fraction = max(0.0, min(1.0, fraction))
        width = track.width() * fraction
        left = track.right() - width if self._mirrored else track.left()
        return QRectF(left, track.top(), width, track.height())

    @property
    def _mirrored(self) -> bool:
        """Whether the groove runs right-to-left."""
        return self.layoutDirection() == Qt.LayoutDirection.RightToLeft

    # ==================================================================================
    # Painting
    # ==================================================================================
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            track = self._track_rect()
            radius = track.height() / 2.0

            # -- Base groove -----------------------------------------------------------
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self._palette.bg_active))
            painter.drawRoundedRect(track, radius, radius)

            if self._is_live:
                # A live stream has no meaningful timeline: show a slim "live" pulse band
                # instead of a progress bar, so the control does not look broken.
                self._paint_live_band(painter, track, radius)
            else:
                self._paint_progress(painter, track, radius)
                self._paint_time_label(painter, track)
                self._paint_hover_dot(painter, track)
                self._paint_handle(painter, track)
        finally:
            painter.end()

    def _paint_live_band(self, painter: QPainter, track: QRectF, radius: float) -> None:
        """Draw the animated-looking band used for live streams."""
        gradient = QLinearGradient(track.left(), 0, track.right(), 0)
        accent = QColor(self._palette.accent)
        transparent = QColor(self._palette.accent)
        transparent.setAlpha(40)
        gradient.setColorAt(0.0, transparent)
        gradient.setColorAt(0.55, accent)
        gradient.setColorAt(1.0, accent)
        painter.setBrush(gradient)
        painter.drawRoundedRect(track, radius, radius)

    def _paint_progress(self, painter: QPainter, track: QRectF, radius: float) -> None:
        """Draw the buffered band followed by the elapsed portion."""
        # Buffered: a muted fill so it reads as "available but not yet watched".
        if self._buffered_ms > 0 and self._duration_ms > 0:
            fraction = max(0.0, min(1.0, self._buffered_ms / self._duration_ms))
            painter.setBrush(QColor(self._palette.border_strong))
            painter.drawRoundedRect(self._bar_rect(track, fraction), radius, radius)

        # Elapsed: the accent colour, drawn on top, brightening while the user is engaged
        # with the timeline so the control feels live rather than static.
        if self._position_ms > 0 and self._duration_ms > 0:
            active = self._dragging or self.underMouse()
            painter.setBrush(
                QColor(self._palette.accent_hover if active else self._palette.accent)
            )
            painter.drawRoundedRect(self._bar_rect(track, self.progress), radius, radius)

    def _paint_bubble(self, painter: QPainter, x: float, ms: int) -> None:
        """Draw the floating time bubble above the groove, centred on *x*.

        Uses the existing glass tokens (elevated fill, strong border, primary
        text, app font, radius 5) so no new visual style is introduced.  The
        bubble lives in the reserved top band (``_LABEL_TOP``) while the groove
        is bottom-anchored, leaving a clear gap so the line and the handle can
        never cross through the text.
        """
        label = format_timecode(int(ms))
        font = QFont(self.font())
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1.5))
        painter.setFont(font)

        metrics = painter.fontMetrics()
        text_width = metrics.horizontalAdvance(label) + 10
        text_height = metrics.height() + 4

        # Keep the bubble fully inside the widget even at either extreme, and
        # fully above the groove so it never merges with the track.
        bubble_x = min(max(x - text_width / 2.0, 0.0), max(0.0, self.width() - text_width))
        bubble = QRectF(bubble_x, self._LABEL_TOP, text_width, text_height)

        painter.setBrush(QColor(self._palette.bg_elevated))
        painter.setPen(QColor(self._palette.border_strong))
        painter.drawRoundedRect(bubble, 5.0, 5.0)

        painter.setPen(QColor(self._palette.text_primary))
        painter.drawText(bubble, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_time_label(self, painter: QPainter, track: QRectF) -> None:
        """Draw the floating drag/hover preview bubble above the timeline.

        The bubble is a pointer preview, not a persistent readout — the side
        labels already show elapsed/remaining time — so it is painted only
        while hovering or dragging and normal playback stays uncluttered:

        - while dragging: the pointer-derived target (updates live, no VLC wait);
        - while hovering: the hover target;
        - otherwise: nothing.
        """
        if not self.interactive:
            return
        if self._hover_x is not None and (self._dragging or self.underMouse()):
            self._paint_bubble(painter, self._hover_x, self._hover_ms)

    def _paint_hover_dot(self, painter: QPainter, track: QRectF) -> None:
        """Draw the small hover marker on the groove (hover only, never drag)."""
        if self._hover_x is None or self._dragging or not self.interactive:
            return
        if not self.underMouse():
            return
        # The violet secondary accent is reserved for exactly this: a transient,
        # secondary affordance that must not be confused with actual progress.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._palette.accent_alt))
        painter.drawEllipse(
            QPointF(self._hover_x, track.center().y()),
            self._HOVER_RADIUS,
            self._HOVER_RADIUS,
        )

    def _paint_handle(self, painter: QPainter, track: QRectF) -> None:
        """Draw the draggable handle, enlarged while hovered or dragged."""
        if not self.interactive:
            return

        # Hide the handle until the user shows interest, unless dragging.
        show = self._dragging or self.underMouse() or self.hasFocus()
        if not show:
            return

        fraction = (
            self._fraction_for_x(self._hover_x) if self._dragging and self._hover_x else self.progress
        )
        x = self._x_for_fraction(fraction)

        painter.setPen(Qt.PenStyle.NoPen)
        # A soft halo behind the handle makes it easier to grab without a heavy outline.
        halo = QColor(self._palette.accent)
        halo.setAlpha(70)
        painter.setBrush(halo)
        radius = self._HANDLE_RADIUS + (2.5 if self._dragging else 1.5)
        painter.drawEllipse(QPointF(x, track.center().y()), radius, radius)

        painter.setBrush(QColor(self._palette.text_primary))
        painter.drawEllipse(
            QPointF(x, track.center().y()), self._HANDLE_RADIUS, self._HANDLE_RADIUS
        )

    # ==================================================================================
    # Interaction
    # ==================================================================================
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        if event.button() != Qt.MouseButton.LeftButton or not self.interactive:
            super().mousePressEvent(event)
            return
        self._dragging = True
        self._hover_x = event.position().x()
        # Show the press position immediately: the handle follows the pointer on
        # press, which is what makes a timeline feel directly manipulable.
        if self._duration_ms > 0:
            target = int(self._fraction_for_x(self._hover_x) * self._duration_ms)
            self._hover_ms = target
            self._position_ms = target
            # Visual preview only — computed from the pointer, never waiting on
            # libVLC.  The real seek still happens once, on release.
            self.scrub_preview.emit(target)
        self.scrub_started.emit()
        self.update()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        x = event.position().x()
        self._hover_x = x
        if self._duration_ms > 0:
            self._hover_ms = int(self._fraction_for_x(x) * self._duration_ms)
            if self._dragging:
                # Live-preview the target position while dragging so the elapsed label
                # tracks the pointer; the engine only seeks on release.
                self._position_ms = self._hover_ms
                self.scrub_preview.emit(self._hover_ms)
        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            super().mouseReleaseEvent(event)
            return

        self._dragging = False
        fraction = self._fraction_for_x(event.position().x())
        target = int(fraction * self._duration_ms) if self._duration_ms > 0 else 0
        # Show the requested position immediately; the engine's confirmation follows.
        self._position_ms = target
        self.update()
        self.scrub_finished.emit()
        self.seek_requested.emit(target)
        event.accept()

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # While dragging the pointer is grabbed: keep the last drag position so
        # the preview bubble does not vanish mid-drag.
        if not self._dragging:
            self._hover_x = None
            self.update()
        super().leaveEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Repaint on entry so the accent brightens without waiting for a mouse move."""
        self.update()
        super().enterEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # The wheel is left to the volume control, which owns it everywhere else.
        event.ignore()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Arrow keys nudge the position, which is what a focused timeline should do."""
        if not self.interactive:
            super().keyPressEvent(event)
            return

        step = 5000
        if event.key() == Qt.Key.Key_Left:
            self.seek_requested.emit(max(0, self._position_ms - step))
            event.accept()
            return
        if event.key() == Qt.Key.Key_Right:
            self.seek_requested.emit(
                min(self._duration_ms, self._position_ms + step)
            )
            event.accept()
            return
        if event.key() == Qt.Key.Key_Home:
            self.seek_requested.emit(0)
            event.accept()
            return
        if event.key() == Qt.Key.Key_End:
            self.seek_requested.emit(max(0, self._duration_ms - 500))
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_PageUp):
            self.seek_requested.emit(min(self._duration_ms, self._position_ms + 30_000))
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_PageDown):
            self.seek_requested.emit(max(0, self._position_ms - 30_000))
            event.accept()
            return
        super().keyPressEvent(event)

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette: Palette) -> None:
        """Adopt a palette and repaint."""
        self._palette = palette
        self.update()
