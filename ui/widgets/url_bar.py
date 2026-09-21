"""The application header: identity, window controls, and the stream URL panel.

This bar is the first thing a user interacts with, and on a frameless window it *is* the
title bar — so it carries three jobs at once:

1. **Identity.**  The application mark, the product name and a one-line description of what
   the application does.  On a desktop app the header is prime real estate, and a tagline
   here is what separates "a window with controls" from "a product".
2. **Window management.**  Minimise, maximise/restore and close, plus drag and
   double-click-to-maximise on the empty header space.  The behaviour is unchanged; only
   the styling of these controls is new.
3. **The primary action.**  Paste a link, press Play.

Validation feedback is inline rather than a modal error: the URL panel's border changes and
the line underneath explains why, which is far less disruptive than a dialog for what is
usually a typo.

The URL field deliberately has no border of its own.  :class:`~LiveStreamer.ui.widgets.
common.IconButton` and a plain ``QLineEdit`` inside a bordered, rounded panel is the modern
pattern, and a second outline around the input is the single most recognisable tell of a
default Qt form.

Every string below comes from the translation catalog, and :meth:`UrlBar.retranslate` re-reads
them, so the header follows a language change without a restart.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import LANGUAGES, language_label, t
from LiveStreamer.services.stream_service import UrlValidation, validate_url
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import (
    ChevronComboBox,
    IconButton,
    palette,
    pin_left_to_right,
)

__all__ = ["UrlBar", "LANGUAGES"]

#: Height of the URL panel and of the buttons that sit beside it, so the row reads as one
#: continuous line of controls.
_CONTROL_HEIGHT = 42


class _UrlPanelFocusWatcher(QObject):
    """Mirrors the URL field's focus state onto its surrounding panel.

    A stylesheet cannot style a parent based on a child's state, and the focus ring belongs
    on the panel (which owns the border) rather than on the borderless input.  An event
    filter is the only way to express that relationship in Qt.
    """

    def __init__(self, panel: QFrame, input_widget: QLineEdit) -> None:
        super().__init__(panel)
        self._panel = panel
        self._input = input_widget

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt naming
        if obj is self._input and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            self._panel.setProperty(
                "focused", "true" if event.type() == QEvent.Type.FocusIn else "false"
            )
            style = self._panel.style()
            if style is not None:
                style.unpolish(self._panel)
                style.polish(self._panel)
        return False


class UrlBar(QFrame):
    """The application header with the stream URL input.

    Signals
    -------
    load_requested:
        The validated URL the user wants to play.
    stop_requested:
        The user wants playback stopped.  Forwarded to the controller by the main window.
    browse_requested:
        The user wants to open a local file.
    settings_requested:
        Toolbar action.
    language_changed:
        The interface language the user picked, as an ISO code.
    """

    load_requested = Signal(str)
    stop_requested = Signal()
    browse_requested = Signal()
    settings_requested = Signal()
    language_changed = Signal(str)

    # -- Window management (the bar is the application's title/header area) ----------
    minimize_requested = Signal()
    toggle_maximize_requested = Signal()
    close_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TopBar")
        self._palette: Palette = palette()
        self._last_validation: UrlValidation | None = None
        #: Retained so :meth:`retranslate` can restore the two state-dependent labels.
        self._maximized = False
        self._loading = False

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 10, 12, 8)
        root.setSpacing(6)

        root.addLayout(self._build_title_row())
        root.addLayout(self._build_input_row())

        self.subtitle_label = QLabel(t("url_bar.subtitle_empty"), self)
        self.subtitle_label.setObjectName("MutedLabel")
        self.subtitle_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        root.addWidget(self.subtitle_label)

        self.apply_palette(self._palette)

    # ==================================================================================
    # Construction
    # ==================================================================================
    def _build_title_row(self) -> QHBoxLayout:
        """Logo, product identity, language selector and the window-level actions."""
        row = QHBoxLayout()
        row.setSpacing(10)

        # -- Identity ------------------------------------------------------------------
        self.logo_badge = QFrame(self)
        self.logo_badge.setObjectName("LogoBadge")
        self.logo_badge.setFixedSize(34, 34)
        badge_layout = QHBoxLayout(self.logo_badge)
        badge_layout.setContentsMargins(0, 0, 0, 0)

        self.logo_label = QLabel(self.logo_badge)
        self.logo_label.setObjectName("LogoLabel")
        self.logo_label.setFixedSize(20, 20)
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge_layout.addWidget(self.logo_label, 0, Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.logo_badge)

        brand = QVBoxLayout()
        brand.setContentsMargins(0, 0, 0, 0)
        brand.setSpacing(0)

        # The product name is a proper noun and stays as-is in every language; the tagline
        # beside it is translated.
        self.title_label = QLabel(t("app.name"), self)
        self.title_label.setObjectName("BrandLabel")
        brand.addWidget(self.title_label)

        self.tagline_label = QLabel(t("app.tagline"), self)
        self.tagline_label.setObjectName("BrandTagline")
        brand.addWidget(self.tagline_label)

        row.addLayout(brand)
        row.addStretch(1)

        # -- Language ------------------------------------------------------------------
        self.language_combo = ChevronComboBox(self)
        self.language_combo.setObjectName("LanguageSelector")
        self.language_combo.setProperty("chevronRole", "secondary")
        self.language_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.language_combo.setFixedHeight(28)
        self.language_combo.setToolTip(t("url_bar.language_tooltip"))
        self._populate_language_combo()
        self.language_combo.currentIndexChanged.connect(self._emit_language)
        row.addWidget(self.language_combo)

        self.settings_button = IconButton(
            icons.IconName.SETTINGS,
            tooltip=t("url_bar.settings"),
            size=30,
            icon_size=17,
            color_role="secondary",
            hover_color_role="primary",
            parent=self,
        )
        self.settings_button.clicked.connect(self.settings_requested)
        row.addWidget(self.settings_button)

        row.addSpacing(4)

        # -- Window controls -----------------------------------------------------------
        # Native style: minimise, maximise/restore, close.  The window is frameless by
        # design, so these live in the header's top-right corner.  Their behaviour is
        # unchanged from the original implementation.
        self.minimize_button = IconButton(
            icons.IconName.MINIMIZE,
            tooltip=t("url_bar.minimize"),
            size=30,
            icon_size=16,
            color_role="secondary",
            hover_color_role="primary",
            parent=self,
        )
        self.minimize_button.clicked.connect(self.minimize_requested)
        row.addWidget(self.minimize_button)

        self.maximize_button = IconButton(
            icons.IconName.MAXIMIZE,
            tooltip=t("url_bar.maximize"),
            size=30,
            icon_size=15,
            color_role="secondary",
            hover_color_role="primary",
            parent=self,
        )
        self.maximize_button.clicked.connect(self.toggle_maximize_requested)
        row.addWidget(self.maximize_button)

        self.close_button = IconButton(
            icons.IconName.CLOSE,
            tooltip=t("url_bar.close"),
            size=30,
            icon_size=16,
            color_role="secondary",
            hover_color_role="danger",
            parent=self,
        )
        self.close_button.setObjectName("CloseButton")
        self.close_button.clicked.connect(self.close_requested)
        row.addWidget(self.close_button)
        return row

    def _build_input_row(self) -> QHBoxLayout:
        """The URL panel, its validation message and the transport actions."""
        row = QHBoxLayout()
        row.setSpacing(8)

        # -- The URL panel -------------------------------------------------------------
        self.url_panel = QFrame(self)
        self.url_panel.setObjectName("UrlPanel")
        self.url_panel.setProperty("state", "")
        self.url_panel.setProperty("focused", "false")
        self.url_panel.setFixedHeight(_CONTROL_HEIGHT)
        self.url_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        panel_layout = QHBoxLayout(self.url_panel)
        panel_layout.setContentsMargins(12, 0, 6, 0)
        panel_layout.setSpacing(9)

        self.link_label = QLabel(self.url_panel)
        self.link_label.setObjectName("LinkBadge")
        self.link_label.setFixedSize(16, 16)
        panel_layout.addWidget(self.link_label)

        self.url_input = QLineEdit(self.url_panel)
        self.url_input.setObjectName("UrlInput")
        self.url_input.setPlaceholderText(t("url_bar.placeholder"))
        self.url_input.setClearButtonEnabled(True)
        self.url_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.url_input.setMinimumWidth(200)
        self.url_input.setToolTip(t("url_bar.tooltip"))
        self.url_input.returnPressed.connect(self._emit_load)
        self.url_input.textChanged.connect(self._on_text_changed)
        panel_layout.addWidget(self.url_input, 1)

        # A URL is always written left-to-right, even when the surrounding interface is
        # right-to-left: mirroring it would put the scheme and the path in the wrong order
        # for anyone who copies the value out.
        pin_left_to_right(self.url_input)

        self.browse_button = IconButton(
            icons.IconName.FOLDER,
            tooltip=t("url_bar.open_file"),
            size=32,
            icon_size=17,
            color_role="secondary",
            hover_color_role="primary",
            parent=self.url_panel,
        )
        self.browse_button.clicked.connect(self.browse_requested)
        panel_layout.addWidget(self.browse_button)
        row.addWidget(self.url_panel, 1)

        # -- Transport -----------------------------------------------------------------
        self.stop_button = QPushButton(self)
        self.stop_button.setObjectName("SecondaryButton")
        self.stop_button.setFixedHeight(_CONTROL_HEIGHT)
        self.stop_button.setMinimumWidth(100)
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.setToolTip(t("url_bar.stop_tooltip"))
        self.stop_button.setIconSize(QSize(15, 15))
        self.stop_button.setText(f"  {t('url_bar.stop_button')}")
        self.stop_button.clicked.connect(self.stop_requested)
        row.addWidget(self.stop_button)

        self.load_button = QPushButton(self)
        self.load_button.setObjectName("PrimaryButton")
        self.load_button.setFixedHeight(_CONTROL_HEIGHT)
        self.load_button.setMinimumWidth(120)
        self.load_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.load_button.setToolTip(t("url_bar.load_tooltip"))
        self.load_button.setIconSize(QSize(16, 16))
        # The Play button carries a label as well as an icon: it is the primary action, and
        # an icon alone would be ambiguous next to the round play button in the control bar.
        self.load_button.setText(f"  {t('url_bar.load_button')}")
        self.load_button.clicked.connect(self._emit_load)
        row.addWidget(self.load_button)

        # The panel owns the focus ring, so it has to observe the input's focus.
        self._focus_watcher = _UrlPanelFocusWatcher(self.url_panel, self.url_input)
        self.url_input.installEventFilter(self._focus_watcher)
        return row

    def _populate_language_combo(self) -> None:
        """(Re)fill the language selector, keeping the current selection.

        The names come from the catalog rather than from a hardcoded table, so the list reads
        naturally in whatever language is active.  Signals are blocked throughout: refilling
        the model must never be mistaken for the user picking a language.
        """
        combo = self.language_combo
        previous = combo.currentData()
        combo.blockSignals(True)
        try:
            combo.clear()
            for code, _endonym in LANGUAGES:
                combo.addItem(language_label(code), code)
            if previous:
                index = combo.findData(previous)
                if index >= 0:
                    combo.setCurrentIndex(index)
        finally:
            combo.blockSignals(False)

    # ==================================================================================
    # Title-bar behaviour: drag and double-click
    # ==================================================================================
    def set_maximized(self, maximized: bool) -> None:
        """Switch the maximise button between the maximise and restore glyphs."""
        self._maximized = bool(maximized)
        self.maximize_button.set_icon_name(
            icons.IconName.RESTORE if maximized else icons.IconName.MAXIMIZE
        )
        self.maximize_button.setToolTip(
            t("url_bar.restore") if maximized else t("url_bar.maximize")
        )

    def set_language(self, code: str) -> None:
        """Select a language in the header without emitting :attr:`language_changed`."""
        target = str(code or "").strip().lower()
        for index in range(self.language_combo.count()):
            if self.language_combo.itemData(index) == target:
                self.language_combo.blockSignals(True)
                self.language_combo.setCurrentIndex(index)
                self.language_combo.blockSignals(False)
                return

    def _emit_language(self, index: int) -> None:
        """Forward a user-driven language change."""
        code = self.language_combo.itemData(index)
        if code:
            self.language_changed.emit(str(code))

    @staticmethod
    def _is_interactive(child: QObject | None) -> bool:
        """Whether a click on *child* belongs to a control rather than to the title bar."""
        return isinstance(
            child,
            (
                QLineEdit,
                QAbstractButton,
                QComboBox,
                QAbstractSpinBox,
            ),
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Begin a native window drag when the header background is grabbed.

        Only empty header space and the passive labels start a drag; the URL input, the
        Play/Stop/browse/settings buttons, the language selector and the window controls
        keep their normal click behaviour.  ``startSystemMove`` is the Qt 6 native API —
        DPI-correct on Windows, and it performs the standard restore-when-dragging-a-
        maximised-window itself.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not self._is_interactive(child):
                window = self.window().windowHandle()
                if window is not None:
                    window.startSystemMove()
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Double-click on empty header space toggles maximise, like a native title bar."""
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not self._is_interactive(child):
                self.toggle_maximize_requested.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    # ==================================================================================
    # Validation
    # ==================================================================================
    def _on_text_changed(self, text: str) -> None:
        """Validate as the user types, but only once there is something to judge.

        Validating an empty field would immediately paint the box red, which reads as an
        error before the user has done anything.
        """
        stripped = text.strip()
        if not stripped:
            self._set_validation_state("", t("url_bar.subtitle_empty"))
            return

        validation = validate_url(stripped)
        self._last_validation = validation
        if validation.valid:
            self._set_validation_state("valid", validation.message)
        else:
            # Only mark invalid once the input looks finished, to avoid red borders while a
            # URL is still being typed.
            looks_complete = "://" in stripped or "." in stripped or len(stripped) > 12
            self._set_validation_state("invalid" if looks_complete else "", validation.message)

    def _set_validation_state(self, state: str, message: str) -> None:
        """Apply the validation styling and message.

        The state is mirrored onto the URL *panel* as well as the input, because the panel
        owns the visible border.
        """
        if self.url_input.property("state") != state:
            self.url_input.setProperty("state", state)
        if self.url_panel.property("state") != state:
            self.url_panel.setProperty("state", state)
            style = self.url_panel.style()
            if style is not None:
                style.unpolish(self.url_panel)
                style.polish(self.url_panel)

        self.subtitle_label.setText(message)
        self.subtitle_label.setObjectName("ErrorLabel" if state == "invalid" else "MutedLabel")
        style = self.subtitle_label.style()
        if style is not None:
            style.unpolish(self.subtitle_label)
            style.polish(self.subtitle_label)

    def _emit_load(self) -> None:
        """Validate and emit the load request."""
        raw = self.url_input.text().strip()
        if not raw:
            self.url_input.setFocus()
            self._set_validation_state("invalid", t("validation.empty"))
            return

        validation = validate_url(raw)
        self._last_validation = validation
        if not validation.valid:
            self._set_validation_state("invalid", validation.message)
            return

        self._set_validation_state("valid", validation.message)
        self.load_requested.emit(validation.normalised)

    # ==================================================================================
    # API
    # ==================================================================================
    def current_url(self) -> str:
        """The text currently in the field, stripped."""
        return self.url_input.text().strip()

    def set_url(self, url: str, *, validate: bool = True) -> None:
        """Populate the field, optionally re-validating."""
        self.url_input.setText(url)
        if validate:
            self._on_text_changed(url)

    def focus_input(self) -> None:
        """Focus and select the URL field, bound to Ctrl+L."""
        self.url_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.url_input.selectAll()

    def set_loading(self, loading: bool) -> None:
        """Show that a load is in progress.

        The button is disabled only for the duration of the synchronous open call, which is
        effectively instant; the engine's own state events drive everything afterwards.  A
        failed open always reaches the ``finally`` reset, so the button can never stay
        stuck on "Loading…".
        """
        self._loading = bool(loading)
        self.load_button.setEnabled(not loading)
        self.load_button.setText(
            f"  {t('url_bar.loading_button') if loading else t('url_bar.load_button')}"
        )

    def set_media_loaded(self, loaded: bool) -> None:
        """Enable the Stop action only while there is something to stop."""
        self.stop_button.setEnabled(bool(loaded))

    def set_status_message(self, message: str, *, error: bool = False) -> None:
        """Replace the status line under the URL panel."""
        self.subtitle_label.setText(message)
        self.subtitle_label.setObjectName("ErrorLabel" if error else "MutedLabel")
        style = self.subtitle_label.style()
        if style is not None:
            style.unpolish(self.subtitle_label)
            style.polish(self.subtitle_label)

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Re-read every string from the catalog.

        The validation line is regenerated from the field's current contents rather than
        stored, so it comes back in the new language instead of freezing in the old one.
        """
        self.title_label.setText(t("app.name"))
        self.tagline_label.setText(t("app.tagline"))
        self.language_combo.setToolTip(t("url_bar.language_tooltip"))
        self.settings_button.setToolTip(t("url_bar.settings"))
        self.minimize_button.setToolTip(t("url_bar.minimize"))
        self.maximize_button.setToolTip(
            t("url_bar.restore") if self._maximized else t("url_bar.maximize")
        )
        self.close_button.setToolTip(t("url_bar.close"))

        self.url_input.setPlaceholderText(t("url_bar.placeholder"))
        self.url_input.setToolTip(t("url_bar.tooltip"))
        self.browse_button.setToolTip(t("url_bar.open_file"))

        self.stop_button.setToolTip(t("url_bar.stop_tooltip"))
        self.stop_button.setText(f"  {t('url_bar.stop_button')}")
        self.load_button.setToolTip(t("url_bar.load_tooltip"))
        self.load_button.setText(
            f"  {t('url_bar.loading_button') if self._loading else t('url_bar.load_button')}"
        )

        self._populate_language_combo()
        self._on_text_changed(self.url_input.text())

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Re-render the mark, the badges and every icon in the header."""
        self._palette = palette_
        self.logo_label.setPixmap(icons.pixmap(icons.IconName.LOGO, palette_.accent, 20))
        self.link_label.setPixmap(
            icons.pixmap(icons.IconName.LINK, palette_.text_muted, 16)
        )
        for button in (
            self.browse_button,
            self.settings_button,
            self.minimize_button,
            self.maximize_button,
            self.close_button,
        ):
            button.apply_palette(palette_)
        self.language_combo.apply_palette(palette_)
        self.load_button.setIcon(icons.icon(icons.IconName.PLAY, palette_.text_on_accent, 16))
        self.stop_button.setIcon(icons.icon(icons.IconName.STOP, palette_.text_primary, 15))
