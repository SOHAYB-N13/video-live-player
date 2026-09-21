"""Toast notifications.

The constraint that shapes this module
-------------------------------------
libVLC paints into a native child window, and on Windows a Qt widget placed on top of a
native child window is painted *behind* it.  A toast implemented as a child of the video
widget would therefore be invisible exactly when it matters most.

The solution is to make each toast a **separate frameless, always-on-top top-level window**
positioned over the main window.  Top-level windows composite correctly over native child
windows, so the notifications are always visible regardless of what the video is doing.

Toasts stack upwards from the bottom-right of the parent window, fade in and out, and are
capped in number so a burst of reconnection attempts cannot paper over the interface.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import t
from LiveStreamer.services.event_service import EventLevel
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import palette

__all__ = ["Toast", "ToastManager", "NotificationLevel"]

logger = logging.getLogger(__name__)


class NotificationLevel:
    """Severity of a notification, mapping onto the event service's levels."""

    INFO = EventLevel.INFO
    SUCCESS = EventLevel.SUCCESS
    WARNING = EventLevel.WARNING
    ERROR = EventLevel.ERROR

    #: Levels the toast should auto-dismiss.  Errors persist longer because the user may need
    #: to read them, but they still dismiss so the interface cannot be blocked.
    AUTO_DISMISS = (INFO, SUCCESS, WARNING, ERROR)


_TOAST_WIDTH = 330


class Toast(QFrame):
    """One notification window."""

    def __init__(
        self,
        title: str,
        message: str,
        *,
        level: str = NotificationLevel.INFO,
        duration_ms: int = 3200,
        parent: QWidget | None = None,
    ) -> None:
        # A Tool window: no taskbar entry, no window frame, and it does not steal focus.
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setObjectName("Toast")
        self.setFixedWidth(_TOAST_WIDTH)

        self._level = level
        self._duration_ms = duration_ms
        self._palette: Palette = palette()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame(self)
        self._card.setObjectName("Card")
        root.addWidget(self._card)

        card_layout = QHBoxLayout(self._card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(10)

        self._icon_label = QLabel(self._card)
        self._icon_label.setFixedSize(18, 18)
        card_layout.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignTop)

        text_column = QVBoxLayout()
        text_column.setSpacing(2)

        self._title_label = QLabel(title, self._card)
        self._title_label.setObjectName("SectionTitle")
        self._title_label.setWordWrap(True)
        text_column.addWidget(self._title_label)

        self._message_label = QLabel(message, self._card)
        self._message_label.setObjectName("MutedLabel")
        self._message_label.setWordWrap(True)
        self._message_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        text_column.addWidget(self._message_label)

        card_layout.addLayout(text_column, 1)

        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0.0)

        self._fade = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade.setDuration(180)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.fade_out)

        self._closed = False
        self.apply_palette(self._palette)

    # ==================================================================================
    # Presentation
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Colour the icon to match the notification level."""
        self._palette = palette_
        name, colour = {
            NotificationLevel.SUCCESS: (icons.IconName.SUCCESS, palette_.success),
            NotificationLevel.WARNING: (icons.IconName.WARNING, palette_.warning),
            NotificationLevel.ERROR: (icons.IconName.ERROR, palette_.danger),
        }.get(self._level, (icons.IconName.INFO_CIRCLE, palette_.accent))
        self._icon_label.setPixmap(icons.pixmap(name, colour, 18))

    def show_at(self, position: QPoint) -> None:
        """Show the toast at *position*, fading in and starting the dismiss timer."""
        self.move(position)
        self.show()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._timer.start(self._duration_ms)

    def fade_out(self) -> None:
        """Fade out and close."""
        if self._closed:
            return
        self._fade.stop()
        if self._fade.receivers("finished()") > 0:
            self._fade.finished.disconnect()
        self._fade.setStartValue(self._opacity.opacity())
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self.close)
        self._fade.start()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._closed = True
        self._timer.stop()
        super().closeEvent(event)

    def dismiss_now(self) -> None:
        """Close immediately without animating, used when the manager clears everything."""
        self._closed = True
        self._timer.stop()
        self._fade.stop()
        self.close()


class ToastManager:
    """Creates, positions and retires toasts for one window."""

    #: Maximum simultaneous toasts.  Beyond this the oldest is retired early, because a wall
    #: of notifications is worse than a missing one.
    MAX_VISIBLE = 4

    #: Gap between stacked toasts, in pixels.
    SPACING = 8

    #: Distance from the parent window's bottom-right corner.
    MARGIN = 18

    def __init__(self, parent: QWidget, *, enabled: bool = True, duration_ms: int = 3200) -> None:
        self._parent = parent
        self._enabled = enabled
        self._duration_ms = duration_ms
        self._toasts: list[Toast] = []
        #: Optional zero-argument callable returning extra vertical clearance (px) that
        #: toasts must respect above the anchor's bottom edge — used by the main window to
        #: keep notifications clear of the control bar in fullscreen.
        self.bottom_inset: Callable[[], int] | None = None

    # ==================================================================================
    # Configuration
    # ==================================================================================
    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable notifications entirely."""
        self._enabled = bool(enabled)
        if not self._enabled:
            self.clear()

    def set_duration(self, duration_ms: int) -> None:
        """Set the default display duration."""
        self._duration_ms = max(500, int(duration_ms))

    @property
    def visible_count(self) -> int:
        """How many toasts are currently on screen."""
        return len([toast for toast in self._toasts if not toast._closed])

    # ==================================================================================
    # Showing
    # ==================================================================================
    def show(
        self,
        message: str,
        *,
        title: str = "",
        level: str = NotificationLevel.INFO,
        duration_ms: int | None = None,
    ) -> Toast | None:
        """Display a notification.

        Returns the toast, or ``None`` when notifications are disabled — so callers can log
        unconditionally and let the manager decide whether the user sees it.
        """
        if not self._enabled:
            return None

        # Retire the oldest if we are at the cap.
        self._prune()
        while len(self._toasts) >= self.MAX_VISIBLE:
            oldest = self._toasts.pop(0)
            oldest.dismiss_now()

        resolved_title = title or {
            NotificationLevel.SUCCESS: t("toast.success"),
            NotificationLevel.WARNING: t("toast.warning"),
            NotificationLevel.ERROR: t("toast.error"),
        }.get(level, t("app.name"))

        toast = Toast(
            resolved_title,
            message,
            level=level,
            duration_ms=duration_ms if duration_ms is not None else self._duration_ms,
            parent=None,  # top-level, so it composites over the native video window
        )
        toast.apply_palette(palette())
        self._toasts.append(toast)

        toast.show_at(self._next_position(toast))
        return toast

    def info(self, message: str, *, title: str = "") -> Toast | None:
        """Show an informational notification."""
        return self.show(message, title=title, level=NotificationLevel.INFO)

    def success(self, message: str, *, title: str = "") -> Toast | None:
        """Show a success notification."""
        return self.show(message, title=title, level=NotificationLevel.SUCCESS)

    def warning(self, message: str, *, title: str = "") -> Toast | None:
        """Show a warning notification."""
        return self.show(message, title=title, level=NotificationLevel.WARNING)

    def error(self, message: str, *, title: str = "") -> Toast | None:
        """Show an error notification, held on screen longer than the others."""
        return self.show(
            message, title=title, level=NotificationLevel.ERROR, duration_ms=self._duration_ms * 2
        )

    # ==================================================================================
    # Positioning
    # ==================================================================================
    def _prune(self) -> None:
        """Drop toasts that have already closed themselves."""
        self._toasts = [toast for toast in self._toasts if not toast._closed]

    def _anchor_geometry(self):
        """The parent's frame, or the primary screen when the parent has no geometry yet."""
        anchor = self._parent.frameGeometry()
        if anchor.width() <= 0 or anchor.height() <= 0:
            from PySide6.QtWidgets import QApplication

            screen = QApplication.primaryScreen()
            if screen is None:  # pragma: no cover - headless
                return anchor
            anchor = screen.availableGeometry()
        return anchor

    def _bottom_inset(self) -> int:
        """Extra clearance above the anchor's bottom edge, so toasts never cover the
        control bar while it is visible."""
        if self.bottom_inset is None:
            return 0
        try:
            return max(0, int(self.bottom_inset()))
        except Exception:  # noqa: BLE001 - a bad inset must never break notifications
            return 0

    def _next_position(self, toast: Toast) -> QPoint:
        """Compute where the next toast should appear.

        Newest at the bottom, older ones pushed up, anchored to the bottom-right of the parent
        window.  Falls back to the screen corner when the parent has no sensible geometry.
        """
        anchor = self._anchor_geometry()
        if anchor.width() <= 0 or anchor.height() <= 0:
            return QPoint(0, 0)

        height = toast.sizeHint().height()
        offset = self.MARGIN + self._bottom_inset()
        for existing in self._toasts[:-1]:
            if not existing._closed:
                offset += existing.sizeHint().height() + self.SPACING

        return QPoint(anchor.right() - _TOAST_WIDTH - self.MARGIN, anchor.bottom() - height - offset)

    def reposition(self) -> None:
        """Re-stack every toast, called when the parent window moves or resizes."""
        self._prune()
        anchor = self._anchor_geometry()
        if anchor.width() <= 0 or anchor.height() <= 0:
            return
        offset = self.MARGIN + self._bottom_inset()
        for toast in reversed(self._toasts):
            height = toast.sizeHint().height()
            toast.move(
                QPoint(
                    anchor.right() - _TOAST_WIDTH - self.MARGIN,
                    anchor.bottom() - height - offset,
                )
            )
            offset += height + self.SPACING

    def clear(self) -> None:
        """Dismiss every toast immediately."""
        for toast in self._toasts:
            toast.dismiss_now()
        self._toasts.clear()

    def apply_palette(self, palette_: Palette) -> None:
        """Re-colour every visible toast."""
        for toast in self._toasts:
            toast.apply_palette(palette_)
