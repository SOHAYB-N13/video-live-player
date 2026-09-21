"""The resume prompt: "Continue watching?" — a compact card over the player.

Why a separate top-level window
-------------------------------
Exactly the constraint that shapes :mod:`LiveStreamer.ui.widgets.toast`: libVLC paints into a
native child window, and on Windows a Qt child widget placed over a native child window is
painted *behind* it.  A prompt implemented as a child of the video container would therefore
be invisible precisely when it is needed.  Making it a frameless, always-on-top top-level
window solves that with no change whatsoever to the video geometry: a top-level window takes
part in no layout, so showing or hiding it cannot resize, move or re-fit the picture, and it
needs no native child HWND of its own inside the container.

Because it is a top-level window, a translucent stylesheet background composites correctly —
which is what lets the card wear the same glass treatment as the media controller instead of
being a flat grey box.

Design
------
The card is deliberately built from parts the application already owns:

* the controller's glass colour and its large corner radius, at a higher opacity because the
  card carries a decision rather than a readout,
* the existing ``SectionTitle`` / ``SubtitleLabel`` typography,
* the existing ``PrimaryButton`` and ``SecondaryButton`` styles, so "Continue" carries the
  application's accent and "Restart" reads as the quieter alternative,
* the toast's fade-in, which is the animation already proven safe over the video surface.

Nothing here is VLC's dialog, and nothing here is a :class:`QMessageBox`.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import t
from LiveStreamer.player.state import format_timecode
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import apply_layout_direction, palette

__all__ = ["ResumePrompt"]

logger = logging.getLogger(__name__)

#: Fixed card width.  Long translations (German, Russian) wrap inside this rather than
#: stretching the card, so the prompt keeps the same footprint in every language.
_CARD_WIDTH = 404

#: How opaque the glass is.  Higher than the controller's 0.62: the controller is a
#: readout that should let the picture through, while this card asks the viewer to make a
#: choice and its text has to stay comfortably legible over bright footage.
_GLASS_ALPHA = 0.90

#: Margin kept between the card and the edge of the video area.
_EDGE_MARGIN = 16


def _rgb(colour: str) -> tuple[int, int, int]:
    """Parse ``#RRGGBB`` into its channels, tolerating a malformed value."""
    text = (colour or "").lstrip("#")
    try:
        number = int(text[:6], 16)
    except ValueError:
        return (8, 12, 20)
    return ((number >> 16) & 0xFF, (number >> 8) & 0xFF, number & 0xFF)


class ResumePrompt(QFrame):
    """A compact "continue watching?" card, shown over the player.

    Signals
    -------
    continue_clicked:
        The viewer wants to resume at the remembered position.
    restart_clicked:
        The viewer wants to start from the beginning.

    The widget only reports intent and hides itself; deciding what to play next belongs to
    the main window.
    """

    continue_clicked = Signal()
    restart_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        # A Tool window: no taskbar entry, no frame, and it does not take focus away from
        # the player.  Stays on top so it remains visible over a fullscreen window.
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setObjectName("ResumePrompt")
        self.setFixedWidth(_CARD_WIDTH)

        self._palette: Palette = palette()
        self._position_ms = 0
        self._duration_ms = 0
        self._anchor = QRect()
        self._closing = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("ResumeCard")
        root.addWidget(self._card)

        card = QVBoxLayout(self._card)
        card.setContentsMargins(18, 16, 18, 14)
        card.setSpacing(12)

        card.addLayout(self._build_header())

        # Actions: the stretch pushes the pair to the trailing edge, and Qt mirrors the
        # order for a right-to-left language the same way it mirrors a dialog's buttons.
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        actions.addStretch(1)

        self._restart_button = QPushButton(self._card)
        self._restart_button.setObjectName("SecondaryButton")
        self._restart_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._restart_button.clicked.connect(self._on_restart)
        actions.addWidget(self._restart_button)

        self._continue_button = QPushButton(self._card)
        self._continue_button.setObjectName("PrimaryButton")
        self._continue_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._continue_button.setDefault(True)
        self._continue_button.clicked.connect(self._on_continue)
        actions.addWidget(self._continue_button)

        card.addLayout(actions)

        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0.0)

        self._fade = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade.setDuration(170)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.apply_palette(self._palette)
        self.retranslate()

    # ==================================================================================
    # Construction
    # ==================================================================================
    def _build_header(self) -> QHBoxLayout:
        """The icon plus the two lines of copy, laid out like the toast's header."""
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)

        self._icon_label = QLabel(self._card)
        self._icon_label.setFixedSize(22, 22)
        header.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignTop)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)

        self._title_label = QLabel(self._card)
        self._title_label.setObjectName("SectionTitle")
        self._title_label.setWordWrap(True)
        column.addWidget(self._title_label)

        # The subtitle carries a timecode.  It is intentionally *not* pinned left-to-right:
        # the sentence belongs to the interface language, and Qt's bidirectional algorithm
        # already renders the embedded "01:24:37" as its own left-to-right run — pinning the
        # whole label would wrongly force the Persian and Arabic sentence itself to LTR.
        self._subtitle_label = QLabel(self._card)
        self._subtitle_label.setObjectName("SubtitleLabel")
        self._subtitle_label.setWordWrap(True)
        column.addWidget(self._subtitle_label)

        header.addLayout(column, 1)
        return header

    # ==================================================================================
    # Presentation
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Re-colour the glass, the border and the rendered icons.

        Only the card's own surface is styled here.  The labels and buttons keep the
        application's object names so they inherit the real stylesheet — which is what makes
        the prompt change with the theme and with the user's accent colour for free.
        """
        self._palette = palette_
        red, green, blue = _rgb(palette_.control_glass)
        self._card.setStyleSheet(
            "QFrame#ResumeCard {"
            f"  background-color: rgba({red}, {green}, {blue}, {_GLASS_ALPHA});"
            f"  border: {palette_.border_width}px solid {palette_.border_strong};"
            f"  border-radius: {palette_.radius_large}px;"
            "}"
        )
        self._render_icons()

    def _render_icons(self) -> None:
        """Draw the glyphs in the palette's colours.

        Icons are rendered pixmaps and never follow a stylesheet, so they are rebuilt on
        every palette change — and again on a language change, because a reading-direction
        switch moves the buttons but the pixmaps themselves do not move with them.
        """
        try:
            self._icon_label.setPixmap(
                icons.pixmap(icons.IconName.CLOCK, self._palette.accent, 20)
            )
            self._continue_button.setIcon(
                icons.crisp_icon(icons.IconName.PLAY, self._palette.text_on_accent, 15)
            )
            self._restart_button.setIcon(
                icons.crisp_icon(icons.IconName.RELOAD, self._palette.text_primary, 15)
            )
        except Exception:  # noqa: BLE001 - a missing glyph must not break the prompt
            logger.debug("could not render the resume prompt icons", exc_info=True)

    def retranslate(self) -> None:
        """Re-read every string, then re-fit the card around the new copy."""
        # Direction must be applied here, not inherited: the card is a *separate top-level
        # window*, so the main window's layout direction — which is where the application
        # stores the RTL choice — never reaches it.  Without this the prompt is laid out
        # left-to-right in Persian and Arabic while the rest of the interface is mirrored.
        apply_layout_direction(self)
        self._title_label.setText(t("resume.title"))
        self._subtitle_label.setText(
            t("resume.subtitle", time=format_timecode(self._position_ms))
        )
        self._continue_button.setText(t("resume.continue"))
        self._restart_button.setText(t("resume.restart"))
        self._continue_button.setToolTip(t("resume.continue_tooltip"))
        self._restart_button.setToolTip(t("resume.restart_tooltip"))
        self.setAccessibleName(t("resume.title"))
        self._continue_button.setAccessibleName(t("resume.continue"))
        self._restart_button.setAccessibleName(t("resume.restart"))
        self._render_icons()
        self.adjustSize()
        self.reposition()

    @property
    def position_ms(self) -> int:
        """The position the card is offering to resume from."""
        return self._position_ms

    # ==================================================================================
    # Showing
    # ==================================================================================
    def show_for(self, position_ms: int, duration_ms: int, anchor: QRect) -> None:
        """Show the card, offering *position_ms* over the rectangle *anchor*.

        *anchor* is the video area in global coordinates.  It is only used to place the
        card — the card is a top-level window and takes part in no layout, so this can never
        feed back into the video's geometry.
        """
        self._position_ms = max(0, int(position_ms))
        self._duration_ms = max(0, int(duration_ms))
        self._anchor = QRect(anchor)
        self.retranslate()
        self.reposition()
        self._closing = False
        self.show()
        self.raise_()

        self._fade.stop()
        self._disconnect_fade()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    def set_anchor(self, anchor: QRect) -> None:
        """Move the anchor rectangle, repositioning the card if it is visible."""
        self._anchor = QRect(anchor)
        self.reposition()

    def reposition(self) -> None:
        """Centre the card over the current anchor, clamped to the screen."""
        if self._anchor.isNull() or self._anchor.isEmpty():
            return
        hint = self.sizeHint()
        width = max(self.width(), hint.width())
        height = max(self.height(), hint.height())

        x = self._anchor.x() + (self._anchor.width() - width) // 2
        y = self._anchor.y() + (self._anchor.height() - height) // 2

        # Never let the card fall outside the anchor's own rectangle (a small window, or a
        # letterboxed video) …
        x = max(self._anchor.x() + _EDGE_MARGIN, min(x, self._anchor.right() - width - _EDGE_MARGIN))
        y = max(self._anchor.y() + _EDGE_MARGIN, min(y, self._anchor.bottom() - height - _EDGE_MARGIN))

        self.move(QPoint(x, y))

    def dismiss(self) -> None:
        """Fade out and hide.  Idempotent, so a double action cannot double-animate."""
        if self._closing:
            return
        if not self.isVisible():
            self._opacity.setOpacity(0.0)
            return
        self._closing = True
        self._fade.stop()
        self._disconnect_fade()
        self._fade.setStartValue(self._opacity.opacity())
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self._on_faded_out)
        self._fade.start()

    def _disconnect_fade(self) -> None:
        """Drop any ``finished`` handler, without warning when there is none.

        A bare ``disconnect()`` on a signal with no receivers does not raise in PySide6 —
        it emits a ``RuntimeWarning`` and prints ``Failed to disconnect (None) from signal
        "finished()"`` to stderr, which the ``try/except`` around it cannot suppress.  The
        receiver count has to be checked first; ``Toast`` already does exactly this.
        """
        if self._fade.receivers("finished()") > 0:
            self._fade.finished.disconnect()

    def _on_faded_out(self) -> None:
        self._closing = False
        self.hide()

    def dismiss_now(self) -> None:
        """Hide immediately, with no animation."""
        self._closing = False
        self._fade.stop()
        self._opacity.setOpacity(0.0)
        self.hide()

    # ==================================================================================
    # Actions
    # ==================================================================================
    def _on_continue(self) -> None:
        self.dismiss()
        self.continue_clicked.emit()

    def _on_restart(self) -> None:
        self.dismiss()
        self.restart_clicked.emit()
