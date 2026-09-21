"""Shared widget building blocks, theme plumbing and localization plumbing.

Two parallel "walk the widget tree and tell everything to re-read itself" mechanisms live
here, because the application has two axes of change that reach custom-painted widgets:

* **Theme** — every widget that draws its own pixels (icons, sliders, the toast)
  implements ``apply_palette(palette)``, and :func:`refresh_theme` walks the tree calling
  it.  Qt's stylesheet mechanism cannot repaint a pixmap.
* **Language** — every widget that displays text implements ``retranslate()``, and
  :func:`refresh_language` walks the tree calling it.  Qt's ``changeEvent`` does not fire
  for a language switch, so the walk is what makes the switch immediate.

Both walks are deliberately duck-typed rather than ``isinstance``-based: Qt's
``findChildren`` returns the concrete widget types, and Protocol instance checks on Qt
classes are unreliable across bindings.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol, runtime_checkable

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import direction as language_direction
from LiveStreamer.i18n import get_language, is_rtl
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import DARK, Palette

__all__ = [
    "ThemeAware",
    "palette",
    "set_active_palette",
    "refresh_theme",
    "refresh_language",
    "apply_layout_direction",
    "section_text",
    "section_tracking",
    "is_mirrored",
    "mirror_alignment",
    "pin_left_to_right",
    "IconButton",
    "ChevronComboBox",
    "ChevronSpinBox",
    "ChevronDoubleSpinBox",
    "CheckBox",
    "ElidedLabel",
    "Separator",
    "SectionHeader",
    "CardFrame",
    "FieldRow",
    "fit_field_rows",
    "StatusDot",
    "Toolbar",
]


# --------------------------------------------------------------------------------------
# Theme plumbing
# --------------------------------------------------------------------------------------
@runtime_checkable
class ThemeAware(Protocol):
    """Implemented by widgets that paint themselves and must react to a theme change."""

    def apply_palette(self, palette: Palette) -> None:
        """Re-render using *palette*."""


#: The palette currently in use.  Module-level so custom-painted widgets can read it
#: without every one of them having to be wired to the theme manager.
_active_palette: Palette = DARK


def set_active_palette(palette: Palette) -> None:
    """Record the active palette, called by the main window when the theme changes."""
    global _active_palette
    _active_palette = palette


def palette() -> Palette:
    """The active palette."""
    return _active_palette


def refresh_theme(root: QWidget, palette_: Palette | None = None) -> None:
    """Re-render every theme-aware widget beneath *root*.

    *palette_* is the palette that just became active.  Passing it is what actually
    propagates a theme change: without it the module-level palette would keep the value it
    was initialised with, so the stylesheet would switch to the new theme while every
    custom-painted widget (icons, the timeline, the empty state, the video frame) stayed on
    the old colours.

    Uses a duck-typed check rather than an isinstance test against a Protocol, because Qt's
    ``findChildren`` returns the concrete widget types and Protocol instance checks on Qt
    classes are unreliable across bindings.
    """
    if palette_ is not None:
        set_active_palette(palette_)
    for child in root.findChildren(QWidget):
        apply = getattr(child, "apply_palette", None)
        if callable(apply):
            try:
                apply(_active_palette)
            except Exception:  # noqa: BLE001 - one bad widget must not break the theme
                import logging

                logging.getLogger(__name__).exception(
                    "widget %s failed to apply the palette", type(child).__name__
                )
    # The root itself may be theme-aware too.
    apply = getattr(root, "apply_palette", None)
    if callable(apply):
        try:
            apply(_active_palette)
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------------------
# Language plumbing
# --------------------------------------------------------------------------------------
def refresh_language(root: QWidget) -> None:
    """Re-read every translated string beneath *root*.

    Called once per language change.  A widget opts in by defining ``retranslate()`` — the
    text counterpart of ``apply_palette()`` — and is responsible for re-reading *all* of
    its own strings, including state-dependent tooltips.

    Only ``QWidget`` children are visited; popup menus are built on demand and top-level
    toasts are recreated, so neither needs to be walked.
    """
    for child in root.findChildren(QWidget):
        retranslate = getattr(child, "retranslate", None)
        if callable(retranslate):
            try:
                retranslate()
            except Exception:  # noqa: BLE001 - one bad widget must not stop the switch
                import logging

                logging.getLogger(__name__).exception(
                    "widget %s failed to retranslate", type(child).__name__
                )
    retranslate = getattr(root, "retranslate", None)
    if callable(retranslate):
        try:
            retranslate()
        except Exception:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).exception(
                "widget %s failed to retranslate", type(root).__name__
            )


def apply_layout_direction(target: QApplication | QWidget, code: str | None = None) -> str:
    """Mirror the interface for a right-to-left language, and restore it otherwise.

    Direction is taken from the *language*, never guessed from the text: a Persian title
    inside an otherwise English interface must not flip the whole window.

    Mirroring is applied to the layout, which is what makes the transport cluster, the
    settings navigation and every label alignment read naturally in Persian and Arabic.
    Individual widgets that must stay left-to-right — URLs, timecodes, numeric readouts —
    opt out with :func:`pin_left_to_right`.
    """
    direction = language_direction(code if code is not None else get_language())
    layout_direction = (
        Qt.LayoutDirection.RightToLeft
        if direction == "rtl"
        else Qt.LayoutDirection.LeftToRight
    )
    if isinstance(target, QApplication):
        target.setLayoutDirection(layout_direction)
    else:
        target.setLayoutDirection(layout_direction)
        window = target.window()
        if window is not None and window is not target:
            window.setLayoutDirection(layout_direction)
    return direction


def pin_left_to_right(*widgets: QWidget | None) -> None:
    """Force the listed widgets to lay their text out left-to-right.

    Used for the values whose reading order is not negotiable: URLs, timecodes, volume and
    speed readouts.  Qt still applies the Unicode bidirectional algorithm *inside* these
    widgets, so a Persian stream title shown in one of them renders correctly — only the
    paragraph base direction is pinned.
    """
    for widget in widgets:
        if widget is not None:
            widget.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def is_mirrored(widget: QWidget) -> bool:
    """Whether *widget* is laid out right-to-left and therefore mirrors its own artwork."""
    return widget.layoutDirection() == Qt.LayoutDirection.RightToLeft


def mirror_alignment(
    alignment: Qt.AlignmentFlag, *, mirrored: bool | None = None
) -> Qt.AlignmentFlag:
    """Swap the horizontal component of *alignment* for a right-to-left layout.

    Qt mirrors the *order* of widgets in a layout but **not** an explicit alignment passed
    to :meth:`QLabel.setAlignment` — measured, Qt 6.11.  A label told to hug the centre of
    the row therefore keeps hugging the same physical edge after the row flips, and ends up
    at the far side of its cell.  Callers that mean "hug the inner edge" pass the
    left-to-right flag and get the correct one for the active direction.
    """
    if mirrored is None:
        mirrored = is_rtl(get_language())
    if not mirrored:
        return alignment
    horizontal = alignment & Qt.AlignmentFlag.AlignHorizontal_Mask
    if horizontal == Qt.AlignmentFlag.AlignLeft:
        swapped = Qt.AlignmentFlag.AlignRight
    elif horizontal == Qt.AlignmentFlag.AlignRight:
        swapped = Qt.AlignmentFlag.AlignLeft
    else:
        swapped = horizontal
    return (alignment & ~Qt.AlignmentFlag.AlignHorizontal_Mask) | swapped


def section_text(text: str) -> str:
    """Case a section heading for the active language.

    Small-caps-style uppercasing is a Latin-script convention.  Persian and Arabic have no
    case, so the transform is a no-op there and applying it is harmless — but returning the
    string untouched makes the intent explicit and keeps the heading readable.
    """
    return text if is_rtl(get_language()) else text.upper()


def section_tracking() -> float:
    """Letter spacing for section headings, in pixels.

    Tracking is a Latin typographic device; on Arabic script it inserts visible gaps
    between joined letters and looks broken, so it is switched off for RTL languages.
    """
    return 0.0 if is_rtl(get_language()) else 0.6


# --------------------------------------------------------------------------------------
# Widgets
# --------------------------------------------------------------------------------------
class IconButton(QPushButton):
    """A square button showing a single vector icon.

    Rebuilds its :class:`QIcon` whenever the palette changes, because an icon is a rendered
    pixmap and will not follow a stylesheet.

    A stylesheet can brighten a button's *background* on hover but can never brighten its
    *icon*, so the button can optionally swap to a second colour role while the pointer is
    inside it.  That is what makes hovering a control feel responsive rather than inert.
    """

    def __init__(
        self,
        icon_name: str,
        *,
        tooltip: str = "",
        size: int = 32,
        icon_size: int = 18,
        color_role: str = "primary",
        hover_color_role: str = "",
        checkable: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._color_role = color_role
        self._hover_color_role = hover_color_role
        self._hovered = False
        self.setObjectName("IconButton")
        self.setFixedSize(size, size)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(checkable)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if tooltip:
            self.setToolTip(tooltip)
        self.apply_palette(palette())

    # -- Configuration ---------------------------------------------------------------
    def set_icon_name(self, name: str) -> None:
        """Swap the icon, used for the play/pause toggle."""
        if name == self._icon_name:
            return
        self._icon_name = name
        self.apply_palette(palette())

    @property
    def icon_name(self) -> str:
        """The icon currently displayed."""
        return self._icon_name

    def set_color_role(self, role: str) -> None:
        """Change which palette colour the icon is drawn in."""
        self._color_role = role
        self.apply_palette(palette())

    def set_hover_color_role(self, role: str) -> None:
        """Change which palette colour the icon takes while hovered."""
        self._hover_color_role = role
        self.apply_palette(palette())

    def _resolve_color(self, palette_: Palette) -> str:
        role = self._color_role
        if self._hovered and self._hover_color_role:
            role = self._hover_color_role
        return {
            "primary": palette_.text_primary,
            "secondary": palette_.text_secondary,
            "muted": palette_.text_muted,
            "accent": palette_.accent,
            "accent_alt": palette_.accent_alt,
            "danger": palette_.danger,
            "warning": palette_.warning,
            "success": palette_.success,
            "on_accent": palette_.text_on_accent,
        }.get(role, palette_.text_primary)

    # -- Hover ---------------------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Brighten the glyph while the pointer is inside the button."""
        if self._hover_color_role and not self._hovered:
            self._hovered = True
            self.apply_palette(palette())
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Restore the resting glyph colour."""
        if self._hovered:
            self._hovered = False
            self.apply_palette(palette())
        super().leaveEvent(event)

    # -- Theme ----------------------------------------------------------------------
    def apply_palette(self, palette_: Palette) -> None:
        """Re-render the icon in the current palette's colour, sharp at the screen's DPI.

        Directional glyphs (previous/next, forward/backward, side chevrons) resolve to their
        counterpart while the layout runs right-to-left, so "previous" keeps pointing the way
        the reader's eye travels.
        """
        name = icons.directional(self._icon_name, mirrored=is_mirrored(self))
        self.setIcon(icons.crisp_icon(name, self._resolve_color(palette_), self._icon_size))

    # -- Language -------------------------------------------------------------------
    def retranslate(self) -> None:
        """Re-resolve the glyph after a reading-direction change.

        Icons are pixmaps and never follow a layout direction on their own, so the button
        has to redraw itself when the interface switches between Persian/Arabic and a
        left-to-right language.
        """
        self.apply_palette(palette())


# --------------------------------------------------------------------------------------
# Dropdown affordances
# --------------------------------------------------------------------------------------
def _paint_chevron(
    painter: QPainter,
    centre_x: float,
    centre_y: float,
    size: float,
    colour: str,
    *,
    up: bool = False,
) -> None:
    """Draw one small chevron, centred on ``(centre_x, centre_y)``.

    Painted rather than supplied as a stylesheet image because Qt renders a ``border``
    triangle in an arrow sub-control as a filled rectangle — the trick that works for
    borders elsewhere does not apply here, and a grey blob in every spin box is exactly the
    kind of unfinished detail this design pass exists to remove.
    """
    half = size / 2.0
    dy = -half * 0.55 if up else half * 0.55

    pen = QPen(QColor(colour))
    pen.setWidthF(max(1.3, size * 0.24))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    path = QPainterPath()
    path.moveTo(QPointF(centre_x - half, centre_y - dy))
    path.lineTo(QPointF(centre_x, centre_y + dy))
    path.lineTo(QPointF(centre_x + half, centre_y - dy))
    painter.drawPath(path)


class _ChevronMixin:
    """Shared palette handling for the widgets that paint their own chevrons."""

    _palette: Palette

    def apply_palette(self, palette_: Palette) -> None:
        """Adopt a palette and repaint the affordance."""
        self._palette = palette_
        self.update()

    def _chevron_colour(self) -> str:
        """The chevron colour, honouring the optional ``chevronRole`` property."""
        role = str(self.property("chevronRole") or "muted")
        if role == "secondary":
            return self._palette.text_secondary
        if role == "primary":
            return self._palette.text_primary
        return self._palette.text_muted

    def set_chevron_role(self, role: str) -> None:
        """Choose which palette colour the chevron is drawn in."""
        self.setProperty("chevronRole", role)
        self.update()

    def _chevron_x(self, inset: float) -> float:
        """Where the affordance sits horizontally, honouring the layout direction.

        Qt moves the drop-down sub-control and the spin buttons to the leading edge in a
        right-to-left layout, so the hand-painted chevron has to follow them or it ends up
        floating on the wrong side of the field.
        """
        if is_mirrored(self):
            return inset
        return self.width() - inset


class ChevronComboBox(_ChevronMixin, QComboBox):
    """A combo box that draws its own dropdown chevron.

    The chevron is what distinguishes a dropdown from a text field, and Qt's default arrow
    is suppressed by the stylesheet (it does not follow the theme well), so it is drawn
    here instead — DPI-correct, re-coloured on every theme change, and mirrored with the
    layout in a right-to-left language.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette()
        self.setProperty("chevronRole", "muted")

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            # The drop-down sub-control is 26 px wide and sits at the trailing edge, so the
            # glyph is centred 13 px in from it.
            _paint_chevron(
                painter,
                self._chevron_x(13.0),
                self.height() / 2.0,
                8.0,
                self._chevron_colour(),
            )
        finally:
            painter.end()


class ChevronSpinBox(_ChevronMixin, QSpinBox):
    """A spin box whose step buttons are drawn as chevrons rather than Qt's arrows."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            centre_x = self._chevron_x(11.0)
            middle = self.height() / 2.0
            colour = self._chevron_colour()
            _paint_chevron(painter, centre_x, middle - 5.0, 7.0, colour, up=True)
            _paint_chevron(painter, centre_x, middle + 5.0, 7.0, colour)
        finally:
            painter.end()


class ChevronDoubleSpinBox(_ChevronMixin, QDoubleSpinBox):
    """The floating-point twin of :class:`ChevronSpinBox`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            centre_x = self._chevron_x(11.0)
            middle = self.height() / 2.0
            colour = self._chevron_colour()
            _paint_chevron(painter, centre_x, middle - 5.0, 7.0, colour, up=True)
            _paint_chevron(painter, centre_x, middle + 5.0, 7.0, colour)
        finally:
            painter.end()


class CheckBox(_ChevronMixin, QCheckBox):
    """A checkbox that draws its own tick.

    The stylesheet can fill the indicator with the accent colour but cannot place a glyph
    inside it, and a bare filled square is genuinely ambiguous — it reads as "blocked" as
    easily as it reads as "on".  The tick is painted here so the state is unmistakable, and
    it follows the indicator to the trailing edge in a right-to-left layout.
    """

    #: Indicator side length, kept in step with the ``QCheckBox::indicator`` rule.
    INDICATOR = 16

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._palette = palette()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        if not self.isChecked():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            colour = self._palette.text_disabled if not self.isEnabled() else self._palette.text_on_accent
            pen = QPen(QColor(colour))
            pen.setWidthF(2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            # The indicator is on the leading edge and vertically centred by the stylesheet.
            size = float(self.INDICATOR)
            left = self.width() - size - 1.0 if is_mirrored(self) else 1.0
            top = (self.height() - size) / 2.0 + 1.0
            path = QPainterPath()
            path.moveTo(QPointF(left + size * 0.24, top + size * 0.52))
            path.lineTo(QPointF(left + size * 0.43, top + size * 0.72))
            path.lineTo(QPointF(left + size * 0.78, top + size * 0.28))
            painter.drawPath(path)
        finally:
            painter.end()


class ElidedLabel(QLabel):
    """A label that shortens its text with an ellipsis instead of forcing the layout wider.

    Essential for stream names and URLs, which are frequently far longer than the space
    available and would otherwise make the whole window refuse to shrink.
    """

    def __init__(
        self,
        text: str = "",
        *,
        mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        """Set the full text; elision is applied when painting."""
        self._full_text = text or ""
        super().setText(self._full_text)
        self._update_elision()

    def full_text(self) -> str:
        """The untruncated text, for tooltips."""
        return self._full_text

    def resizeEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._update_elision()

    def _update_elision(self) -> None:
        available = max(0, self.width() - 2)
        if available <= 0 or not self._full_text:
            return
        metrics = self.fontMetrics()
        elided = metrics.elidedText(self._full_text, self._mode, available)
        if elided != super().text():
            QLabel.setText(self, elided)


class Separator(QFrame):
    """A one-pixel rule, horizontal by default."""

    def __init__(self, *, vertical: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("VSeparator" if vertical else "Separator")
        if vertical:
            self.setFixedWidth(1)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        else:
            self.setFixedHeight(1)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


class SectionHeader(QWidget):
    """A titled section divider used inside the side panels."""

    def __init__(
        self,
        title: str,
        *,
        trailing: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 8, 6)
        layout.setSpacing(6)

        self._label = QLabel(self)
        self._label.setObjectName("MutedLabel")
        layout.addWidget(self._label)
        layout.addStretch(1)
        if trailing is not None:
            layout.addWidget(trailing)
        self.set_title(title)

    def set_title(self, title: str) -> None:
        """Set the heading text, casing and tracking it for the active language."""
        self._label.setText(section_text(title))
        font = self._label.font()
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1.0))
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, section_tracking())
        self._label.setFont(font)


class CardFrame(QFrame):
    """A raised surface with a border, used to group related controls."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")


class FieldRow(QWidget):
    """A label and a control on one line, with the label left-aligned and fixed-width.

    The fixed label width is what makes a settings page look deliberate rather than ragged.
    It is a *shared* width, not a hard-coded one: :func:`fit_field_rows` is called once a
    page is built — and again after a language change — to size the column from the widest
    label in the current language, which is what keeps a German or Russian translation from
    being clipped by a width that was chosen for English.
    """

    #: Minimum label column width, and the ceiling beyond which a label wraps instead.
    MIN_LABEL_WIDTH = 120
    MAX_LABEL_WIDTH = 320

    def __init__(
        self,
        label: str,
        control: QWidget,
        *,
        label_width: int = 150,
        hint: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(12)

        self.caption = QLabel(label, self)
        self.caption.setFixedWidth(label_width)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.caption.setWordWrap(True)
        if hint:
            self.caption.setToolTip(hint)
        layout.addWidget(self.caption)

        control.setSizePolicy(QSizePolicy.Policy.Expanding, control.sizePolicy().verticalPolicy())
        layout.addWidget(control, 1)

    def set_label(self, label: str, *, hint: str = "") -> None:
        """Replace the caption text, re-applying the hint."""
        self.caption.setText(label)
        self.caption.setToolTip(hint or "")

    def set_label_width(self, width: int) -> None:
        """Set the shared label column width."""
        self.caption.setFixedWidth(
            max(self.MIN_LABEL_WIDTH, min(self.MAX_LABEL_WIDTH, int(width)))
        )

    def required_label_width(self) -> int:
        """The width this row's caption needs, plus a small breathing margin."""
        metrics = self.caption.fontMetrics()
        needed = metrics.horizontalAdvance(self.caption.text())
        return needed + 10


def fit_field_rows(rows: Iterable["FieldRow"]) -> int:
    """Give a group of rows one shared caption width, sized to the widest label.

    Called after a page is built and again after every language change, so a translation
    that is longer than the English original widens the whole column instead of being
    elided.  Returns the width that was applied, which is handy in tests.
    """
    present = [row for row in rows if row is not None]
    if not present:
        return 0
    widest = max(row.required_label_width() for row in present)
    width = max(FieldRow.MIN_LABEL_WIDTH, min(FieldRow.MAX_LABEL_WIDTH, widest))
    for row in present:
        row.set_label_width(width)
    return width


class StatusDot(QLabel):
    """A small coloured dot indicating connection state.

    The state is set through a Qt dynamic property so the QSS ``[state="…"]`` selector drives
    the colour, keeping the palette in one place.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusIndicator")
        self.set_state("idle")

    def set_state(self, state: str) -> None:
        """Update the indicator.  One of ``idle``, ``connected``, ``buffering``,
        ``reconnecting`` or ``error``."""
        self.setProperty("state", state)
        # A dynamic property change only takes effect after a style re-polish.
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        self.update()

    @property
    def state(self) -> str:
        """The current indicator state."""
        return str(self.property("state") or "idle")


class Toolbar(QFrame):
    """A horizontal container with consistent spacing for a row of controls."""

    def __init__(
        self,
        *,
        margins: tuple[int, int, int, int] = (8, 6, 8, 6),
        spacing: int = 4,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(*margins)
        self._layout.setSpacing(spacing)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        """Append *widget* to the toolbar."""
        self._layout.addWidget(widget, stretch)
        return widget

    def add_stretch(self, stretch: int = 1) -> None:
        """Insert flexible space."""
        self._layout.addStretch(stretch)

    def add_separator(self) -> Separator:
        """Insert a vertical rule."""
        separator = Separator(vertical=True, parent=self)
        separator.setContentsMargins(0, 4, 0, 4)
        self._layout.addWidget(separator)
        return separator

    @property
    def box(self) -> QHBoxLayout:
        """The underlying layout, for advanced composition."""
        return self._layout


class VerticalPanel(QWidget):
    """A vertical container with consistent margins, used by the side panels."""

    def __init__(
        self,
        *,
        margins: tuple[int, int, int, int] = (0, 0, 0, 0),
        spacing: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(*margins)
        self._layout.setSpacing(spacing)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        """Append *widget*."""
        self._layout.addWidget(widget, stretch)
        return widget

    def add_stretch(self, stretch: int = 1) -> None:
        """Insert flexible space."""
        self._layout.addStretch(stretch)

    @property
    def box(self) -> QVBoxLayout:
        """The underlying layout, for advanced composition."""
        return self._layout
