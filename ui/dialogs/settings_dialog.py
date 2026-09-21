"""The settings dialog.

Structure
---------
A left navigation list and a stacked page area, rather than a tab bar: the sections have
different amounts of content and a vertical list keeps the labels readable while giving the
form the full width of the window.

The dialog edits a **working copy**.  Nothing is written until the user accepts, so Cancel is
always safe and the live playback settings cannot be changed by accident while exploring.
:meth:`SettingsDialog.collect` returns a nested dictionary shaped exactly like the
configuration document, which the main window hands to
:class:`~LiveStreamer.config.manager.ConfigManager`.

The dialog also surfaces the live subsystem statistics it is given — subtitle cache size,
recorded errors, screenshot folder — because that is where a user looks for them.

Localisation
------------
Every caption, hint, group heading, navigation entry and combo option is declared as a
*catalog key* rather than a finished string, and each one is registered as it is built.
:meth:`SettingsDialog.retranslate` therefore re-words the whole form in place — including the
shared caption column width, which is re-fitted because a German or Russian label is often
wider than its English original.  Editing the widgets in place rather than rebuilding them is
deliberate: a rebuild would discard whatever the user had already typed.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.config.manager import ConfigManager
from LiveStreamer.config.settings import (
    FontWeight,
    HardwareAcceleration,
    LogLevel,
    RTSPTransport,
    SubtitleAlignment,
)
from LiveStreamer.i18n import LANGUAGES, has_key, t
from LiveStreamer.subtitles.styles import STYLE_PRESETS, StylePreset
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.theme_manager import available_themes
from LiveStreamer.ui.widgets.common import (
    CheckBox,
    ChevronComboBox,
    ChevronDoubleSpinBox,
    ChevronSpinBox,
    FieldRow,
    fit_field_rows,
    palette,
    pin_left_to_right,
    section_text,
    section_tracking,
)

__all__ = ["SettingsDialog", "ColorButton"]

logger = logging.getLogger(__name__)

#: Prefix that marks a combo label as literal text rather than a catalog key.  Protocol
#: acronyms (``DXVA2``, ``TCP``, ``VAAPI``) are proper names and are written identically in
#: every language, so they carry no key.
_LITERAL = "#"


def _resolve_label(spec: str) -> str:
    """Resolve a label spec: ``"#Text"`` is literal, anything else is a catalog key."""
    if spec.startswith(_LITERAL):
        return spec[len(_LITERAL):]
    return t(spec)


class ColorButton(QPushButton):
    """A button showing a colour swatch that opens the system colour picker."""

    color_changed = Signal(str)

    def __init__(self, color: str = "#FFFFFF", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color or "#FFFFFF"
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._choose)
        self._refresh()

    @property
    def color(self) -> str:
        """The selected colour as ``#RRGGBB``."""
        return self._color

    def set_color(self, color: str) -> None:
        """Set the colour without emitting the change signal."""
        self._color = color or "#FFFFFF"
        self._refresh()

    def _refresh(self) -> None:
        """Update the swatch and the hex label."""
        text_colour = "#000000" if QColor(self._color).lightness() > 140 else "#FFFFFF"
        self.setText(f"  {self._color.upper()}  ")
        self.setStyleSheet(
            f"QPushButton {{ background-color: {self._color}; color: {text_colour};"
            f" border: 1px solid rgba(128,128,128,0.5); border-radius: 6px;"
            f" padding: 4px 10px; font-family: monospace; }}"
        )

    def _choose(self) -> None:
        """Open the colour picker."""
        chosen = QColorDialog.getColor(
            QColor(self._color), self, t("settings.ui.accent_color")
        )
        if chosen.isValid():
            self._color = chosen.name().upper()
            self._refresh()
            self.color_changed.emit(self._color)


class SettingsDialog(QDialog):
    """Tabbed settings editor.

    Signals
    -------
    settings_applied:
        Emitted with the nested settings dictionary when the user accepts.  The main window
        persists it, so the dialog never writes to disk itself.
    language_changed:
        Emitted as soon as the language combo changes, so the interface can follow before
        Apply is pressed — which is what the row's hint promises.
    """

    settings_applied = Signal(dict)
    language_changed = Signal(str)

    #: Navigation entries: ``(key, catalog key for the label, icon name)``.
    _PAGES = (
        ("playback", "settings.page.playback", icons.IconName.PLAY),
        ("subtitles", "settings.page.subtitles", icons.IconName.SUBTITLES),
        ("interface", "settings.page.interface", icons.IconName.ASPECT),
        ("network", "settings.page.network", icons.IconName.LINK),
        ("advanced", "settings.page.advanced", icons.IconName.SETTINGS),
    )

    def __init__(
        self,
        config: ConfigManager,
        *,
        subtitle_service: Any | None = None,
        event_service: Any | None = None,
        screenshot_service: Any | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._subtitle_service = subtitle_service
        self._event_service = event_service
        self._screenshot_service = screenshot_service

        self.setWindowTitle(t("settings.title"))
        # Without this the native title bar shows the generic Windows placeholder glyph.
        # A gear in the theme accent is legible on both light and dark title bars.
        self.setWindowIcon(icons.multi_icon(icons.IconName.SETTINGS, palette().accent))
        self.setMinimumSize(820, 620)
        self.setModal(True)

        # Widgets are stored by a dotted key so collect() can rebuild the nested document
        # without a hand-written mapping for every field.
        self._widgets: dict[str, QWidget] = {}
        #: Localisation registry — everything that has to be re-worded in place.
        self._field_rows: dict[str, FieldRow] = {}
        self._row_specs: dict[str, tuple[str, str]] = {}
        self._group_headers: list[tuple[QLabel, str]] = []
        self._page_headings: list[tuple[QLabel, QLabel | None, str, str]] = []
        self._combo_specs: dict[QComboBox, list[tuple[str, str]]] = {}
        #: Placeholders are declared with the same key/literal convention as labels and
        #: re-resolved on every language change — a placeholder set once at construction
        #: would otherwise stay in the previous language forever.
        self._placeholders: list[tuple[QLineEdit, str]] = []
        self._rows_by_page: list[list[FieldRow]] = []
        self._page_rows: list[FieldRow] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())
        root.addWidget(self._build_body(), 1)
        root.addWidget(self._build_footer())

        self._populate()
        self._select_page(0)
        self._fit_pages()
        # Keyboard entry point: the navigation list is the first thing a keyboard user
        # reaches, and arrow keys move between pages from there.
        self.nav.setFocus()

    # ==================================================================================
    # Chrome
    # ==================================================================================
    def _build_header(self) -> QWidget:
        """Dialog title."""
        header = QFrame(self)
        header.setObjectName("DialogHeader")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        self._title_label = QLabel(t("settings.title"), header)
        self._title_label.setObjectName("TitleLabel")
        layout.addWidget(self._title_label)

        self._subtitle_label = QLabel(t("settings.subtitle"), header)
        self._subtitle_label.setObjectName("MutedLabel")
        layout.addWidget(self._subtitle_label)
        layout.addStretch(1)
        return header

    def _build_body(self) -> QWidget:
        """Navigation list on the left, page stack on the right."""
        body = QWidget(self)
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.nav = QListWidget(body)
        self.nav.setObjectName("SettingsNav")
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        self.nav.setFixedWidth(180)
        self.nav.setSpacing(2)
        for index, (_key, label_key, icon_name) in enumerate(self._PAGES):
            item = QListWidgetItem(icons.icon(icon_name, palette().text_secondary, 16), t(label_key))
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(self._select_page)
        layout.addWidget(self.nav)

        self.stack = QStackedWidget(body)
        for key, _label_key, _icon in self._PAGES:
            self.stack.addWidget(self._build_page(key))
        layout.addWidget(self.stack, 1)
        return body

    def _build_footer(self) -> QWidget:
        """Reset, Cancel and Apply buttons."""
        footer = QFrame(self)
        footer.setObjectName("DialogFooter")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(8)

        self.reset_button = QPushButton(t("settings.restore_defaults"), footer)
        self.reset_button.setObjectName("GhostButton")
        self.reset_button.clicked.connect(self._restore_defaults)
        layout.addWidget(self.reset_button)
        layout.addStretch(1)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok, footer
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("settings.apply"))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("PrimaryButton")
        # A standard button is labelled from Qt's own translation catalogue, which this
        # application does not ship — so both captions have to come from the catalog or the
        # reject button reads "Cancel" in every language.
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("dialog.cancel"))
        self.buttons.accepted.connect(self._apply)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        return footer

    def _select_page(self, index: int) -> None:
        """Switch the visible page."""
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self.nav.setCurrentRow(index)

    # ==================================================================================
    # Page construction helpers
    # ==================================================================================
    def _new_page(self, title_key: str, description_key: str = "") -> tuple[QWidget, QVBoxLayout]:
        """Create a scrollable page with a heading."""
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("SettingsScroll")

        page = QWidget(scroll)
        page.setObjectName("SettingsPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(6)

        heading = QLabel(t(title_key), page)
        heading.setObjectName("TitleLabel")
        layout.addWidget(heading)
        caption: QLabel | None = None
        if description_key:
            caption = QLabel(t(description_key), page)
            caption.setObjectName("MutedLabel")
            caption.setWordWrap(True)
            layout.addWidget(caption)
        layout.addSpacing(6)
        self._page_headings.append((heading, caption, title_key, description_key))

        scroll.setWidget(page)
        # The stack holds the scroll area; the caller fills ``layout``.
        container = QWidget(self)
        wrapper = QVBoxLayout(container)
        wrapper.setContentsMargins(0, 0, 0, 0)
        wrapper.addWidget(scroll)
        return container, layout

    def _group(self, layout: QVBoxLayout, title_key: str) -> None:
        """Insert a section heading into a page."""
        header = QLabel(section_text(t(title_key)), self)
        header.setObjectName("MutedLabel")
        header.setFont(self._group_font(header))
        header.setContentsMargins(0, 14, 0, 2)
        layout.addWidget(header)
        self._group_headers.append((header, title_key))

    @staticmethod
    def _group_font(reference: QLabel) -> QFont:
        """The small demi-bold face used for group headings."""
        font = QFont(reference.font())
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1.0))
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, section_tracking())
        return font

    def _row(
        self,
        layout: QVBoxLayout,
        key: str,
        label: str,
        widget: QWidget,
        hint: str = "",
    ) -> QWidget:
        """Add a labelled row and register the widget under *key*.

        ``label`` and ``hint`` are catalog keys (or ``"#literal"`` specs), so the row can be
        re-worded later without rebuilding the form.
        """
        row = FieldRow(_resolve_label(label), widget, hint=_resolve_label(hint) if hint else "", parent=self)
        layout.addWidget(row)
        self._widgets[key] = widget
        self._field_rows[key] = row
        self._row_specs[key] = (label, hint)
        self._page_rows.append(row)
        return row

    # -- Typed widget factories --------------------------------------------------------
    def _spin(self, minimum: int, maximum: int, suffix: str = "", step: int = 1) -> QSpinBox:
        widget = ChevronSpinBox(self)
        widget.setRange(minimum, maximum)
        widget.setSingleStep(step)
        if suffix:
            widget.setSuffix(f" {suffix}")
        widget.setMinimumWidth(120)
        return widget

    def _double_spin(
        self, minimum: float, maximum: float, step: float = 0.1, suffix: str = ""
    ) -> QDoubleSpinBox:
        widget = ChevronDoubleSpinBox(self)
        widget.setRange(minimum, maximum)
        widget.setSingleStep(step)
        widget.setDecimals(2)
        if suffix:
            widget.setSuffix(f" {suffix}")
        widget.setMinimumWidth(120)
        return widget

    def _combo(self, options: list[tuple[str, str]]) -> QComboBox:
        """Build a combo box from ``(label spec, value)`` pairs."""
        widget = ChevronComboBox(self)
        for spec, value in options:
            widget.addItem(_resolve_label(spec), value)
        widget.setMinimumWidth(160)
        self._combo_specs[widget] = list(options)
        return widget

    def _check(self, text: str = "") -> QCheckBox:
        return CheckBox(text, self)

    def _line(self, placeholder: str = "") -> QLineEdit:
        widget = QLineEdit(self)
        if placeholder:
            widget.setPlaceholderText(_resolve_label(placeholder))
            self._placeholders.append((widget, placeholder))
        widget.setMinimumWidth(160)
        return widget

    # ==================================================================================
    # Pages
    # ==================================================================================
    def _build_page(self, key: str) -> QWidget:
        """Dispatch to the page builder for *key*."""
        builders = {
            "playback": self._page_playback,
            "subtitles": self._page_subtitles,
            "interface": self._page_interface,
            "network": self._page_network,
            "advanced": self._page_advanced,
        }
        self._page_rows = []
        page = builders[key]()
        self._rows_by_page.append(self._page_rows)
        return page

    def _page_playback(self) -> QWidget:
        """Volume, resume behaviour, seeking, decoding and buffering."""
        container, layout = self._new_page(
            "settings.page.playback",
            "settings.playback.description",
        )

        self._group(layout, "settings.group.audio")
        self._row(layout, "playback.volume", "settings.playback.volume", self._spin(0, 100, "%"))
        self._row(layout, "playback.muted", "settings.playback.muted", self._check())

        self._group(layout, "settings.group.behaviour")
        self._row(
            layout, "playback.autoplay", "settings.playback.autoplay", self._check()
        )
        self._row(
            layout,
            "playback.seek_step_seconds",
            "settings.playback.seek_step",
            self._spin(1, 120, "s"),
        )
        self._row(
            layout,
            "playback.seek_step_long_seconds",
            "settings.playback.seek_step_long",
            self._spin(5, 600, "s"),
        )
        self._row(
            layout, "playback.loop_single", "settings.playback.loop_single", self._check()
        )

        self._group(layout, "settings.group.video_decoding")
        self._row(
            layout,
            "playback.hardware_acceleration",
            "settings.playback.hardware_acceleration",
            self._combo(
                [
                    ("settings.playback.hwaccel.auto", HardwareAcceleration.AUTO.value),
                    ("settings.playback.hwaccel.disabled", HardwareAcceleration.DISABLED.value),
                    (f"{_LITERAL}DXVA2", HardwareAcceleration.DXVA2.value),
                    (f"{_LITERAL}D3D11VA", HardwareAcceleration.D3D11VA.value),
                    (f"{_LITERAL}NVDEC", HardwareAcceleration.NVDEC.value),
                    (f"{_LITERAL}VAAPI", HardwareAcceleration.VAAPI.value),
                    (f"{_LITERAL}VideoToolbox", HardwareAcceleration.VIDEOTOOLBOX.value),
                ]
            ),
            "settings.playback.hardware_acceleration_hint",
        )
        self._row(
            layout,
            "playback.drop_late_frames",
            "settings.playback.drop_late_frames",
            self._check(),
        )

        self._group(layout, "settings.group.buffering")
        self._row(
            layout,
            "playback.network_caching_ms",
            "settings.playback.network_caching",
            self._spin(0, 60000, "ms", 250),
            "settings.playback.network_caching_hint",
        )
        self._row(
            layout,
            "playback.file_caching_ms",
            "settings.playback.file_caching",
            self._spin(0, 60000, "ms", 50),
        )
        self._row(
            layout,
            "playback.low_latency",
            "settings.playback.low_latency",
            self._check(),
            "settings.playback.low_latency_hint",
        )
        return container

    def _page_subtitles(self) -> QWidget:
        """Subtitle behaviour, style and right-to-left handling."""
        container, layout = self._new_page(
            "settings.page.subtitles",
            "settings.subtitles.description",
        )

        self._group(layout, "settings.group.behaviour")
        self._row(layout, "subtitles.enabled", "settings.subtitles.enabled", self._check())
        self._row(
            layout,
            "subtitles.auto_load_external",
            "settings.subtitles.auto_load",
            self._check(),
            "settings.subtitles.auto_load_hint",
        )
        self._row(
            layout,
            "subtitles.preferred_languages",
            "settings.subtitles.preferred",
            self._line(f"{_LITERAL}fa, en, ar"),
            "settings.subtitles.preferred_hint",
        )
        self._row(
            layout, "subtitles.forced_only", "settings.subtitles.forced_only", self._check()
        )
        self._row(
            layout,
            "subtitles.directory_scan_depth",
            "settings.subtitles.scan_depth",
            self._spin(0, 4),
        )

        self._group(layout, "settings.group.style")
        self._preset_combo = self._combo(
            [("settings.subtitles.custom", "")]
            + [(f"preset.{preset.value}", preset.value) for preset in StylePreset]
        )
        self._preset_combo.currentIndexChanged.connect(self._apply_preset_from_combo)
        self._row(layout, "subtitles.preset", "settings.subtitles.preset", self._preset_combo)

        # Live preview of subtitle colours: the swatch buttons recolour on pick, so the
        # user sees the choice without opening the player.
        for key in (
            "subtitles.text_color",
            "subtitles.outline_color",
            "subtitles.background_color",
        ):
            widget = self._widgets.get(key)
            if isinstance(widget, ColorButton):
                widget.color_changed.connect(self._recolor_preset_to_custom)

        self._row(
            layout, "subtitles.font_family", "settings.subtitles.font_family", self._line(f"{_LITERAL}Segoe UI")
        )
        self._row(
            layout, "subtitles.font_size", "settings.subtitles.font_size", self._spin(8, 96, "pt")
        )
        self._row(
            layout,
            "subtitles.font_weight",
            "settings.subtitles.font_weight",
            self._combo(
                [
                    ("settings.subtitles.weight.bold", FontWeight.BOLD.value),
                    ("settings.subtitles.weight.normal", FontWeight.NORMAL.value),
                ]
            ),
        )
        self._row(
            layout,
            "subtitles.text_color",
            "settings.subtitles.text_color",
            ColorButton("#FFFFFF", self),
        )
        self._row(
            layout,
            "subtitles.outline_color",
            "settings.subtitles.outline_color",
            ColorButton("#000000", self),
        )
        self._row(
            layout,
            "subtitles.outline_thickness",
            "settings.subtitles.outline_thickness",
            self._spin(0, 8, "px"),
        )
        self._row(
            layout,
            "subtitles.shadow_thickness",
            "settings.subtitles.shadow_thickness",
            self._spin(0, 8, "px"),
        )
        self._row(
            layout,
            "subtitles.background_enabled",
            "settings.subtitles.background_enabled",
            self._check(),
        )
        self._row(
            layout,
            "subtitles.background_color",
            "settings.subtitles.background_color",
            ColorButton("#000000", self),
        )
        self._row(
            layout,
            "subtitles.background_opacity",
            "settings.subtitles.background_opacity",
            self._double_spin(0.0, 1.0, 0.05),
        )
        self._row(
            layout,
            "subtitles.alignment",
            "settings.subtitles.alignment",
            self._combo(
                [
                    ("settings.subtitles.alignment.bottom", SubtitleAlignment.BOTTOM.value),
                    ("settings.subtitles.alignment.middle", SubtitleAlignment.MIDDLE.value),
                    ("settings.subtitles.alignment.top", SubtitleAlignment.TOP.value),
                ]
            ),
            "settings.subtitles.alignment_hint",
        )
        self._row(
            layout,
            "subtitles.margin_vertical",
            "settings.subtitles.margin_vertical",
            self._spin(0, 200, "px"),
        )
        self._row(
            layout,
            "subtitles.margin_horizontal",
            "settings.subtitles.margin_horizontal",
            self._spin(0, 200, "px"),
        )

        self._group(layout, "settings.group.rtl")
        self._rtl_hint = QLabel(t("settings.subtitles.rtl_hint"), self)
        self._rtl_hint.setObjectName("MutedLabel")
        self._rtl_hint.setWordWrap(True)
        layout.addWidget(self._rtl_hint)
        self._row(
            layout,
            "subtitles.rtl_autodetect",
            "settings.subtitles.rtl_autodetect",
            self._check(),
            "settings.subtitles.rtl_autodetect_hint",
        )
        self._row(
            layout,
            "subtitles.arabic_shaping",
            "settings.subtitles.arabic_shaping",
            self._check(),
            "settings.subtitles.arabic_shaping_hint",
        )
        self._row(
            layout,
            "subtitles.force_rtl",
            "settings.subtitles.force_rtl",
            self._check(),
            "settings.subtitles.force_rtl_hint",
        )
        return container

    def _page_interface(self) -> QWidget:
        """Theme, accent, language, notifications and window behaviour."""
        container, layout = self._new_page(
            "settings.page.interface", "settings.interface.description"
        )

        self._group(layout, "settings.group.appearance")
        self._row(
            layout,
            "ui.theme",
            "settings.ui.theme",
            self._combo(
                [
                    # Keyed off the theme name, with a literal fallback so a theme added
                    # without a translation reads "Midnight" rather than "theme.midnight".
                    (f"theme.{name}", name)
                    if has_key(f"theme.{name}")
                    else (f"{_LITERAL}{name.capitalize()}", name)
                    for name in available_themes()
                ]
            ),
        )
        self._row(
            layout, "ui.accent_color", "settings.ui.accent_color", ColorButton("#3B82F6", self)
        )
        self._language_combo = self._combo(
            [(f"language.{code}", code) for code, _endonym in LANGUAGES]
        )
        self._language_combo.currentIndexChanged.connect(self._on_language_combo)
        self._row(
            layout,
            "ui.language",
            "settings.ui.language",
            self._language_combo,
            "settings.ui.language_hint",
        )
        self._row(
            layout,
            "ui.animate_transitions",
            "settings.ui.animate_transitions",
            self._check(),
            "settings.ui.animate_transitions_hint",
        )

        self._group(layout, "settings.group.layout")
        self._row(
            layout, "ui.show_status_bar", "settings.ui.show_status_bar", self._check()
        )
        self._row(
            layout,
            "ui.remember_window_geometry",
            "settings.ui.remember_window_geometry",
            self._check(),
        )
        self._row(
            layout,
            "ui.control_bar_auto_hide_ms",
            "settings.ui.control_bar_auto_hide",
            self._spin(0, 60000, "ms", 250),
            "settings.ui.control_bar_auto_hide_hint",
        )

        self._group(layout, "settings.group.notifications")
        self._row(layout, "ui.show_toasts", "settings.ui.show_toasts", self._check())
        self._row(
            layout,
            "ui.toast_duration_ms",
            "settings.ui.toast_duration",
            self._spin(500, 20000, "ms", 100),
        )

        self._group(layout, "settings.group.behaviour")
        self._row(
            layout, "ui.remember_last_url", "settings.ui.remember_last_url", self._check()
        )
        self._row(layout, "ui.osd_on_seek", "settings.ui.osd_on_seek", self._check())
        self._row(
            layout,
            "ui.confirm_on_exit_while_playing",
            "settings.ui.confirm_on_exit",
            self._check(),
        )
        return container

    def _page_network(self) -> QWidget:
        """Reconnection policy and HTTP behaviour."""
        container, layout = self._new_page(
            "settings.page.network",
            "settings.network.description",
        )

        self._group(layout, "settings.group.reconnection")
        self._row(
            layout, "network.auto_reconnect", "settings.network.auto_reconnect", self._check()
        )
        self._row(
            layout,
            "network.max_reconnect_attempts",
            "settings.network.max_attempts",
            self._spin(0, 100),
        )
        self._row(
            layout,
            "network.reconnect_initial_delay_ms",
            "settings.network.initial_delay",
            self._spin(100, 60000, "ms", 100),
        )
        self._row(
            layout,
            "network.reconnect_backoff_factor",
            "settings.network.backoff_factor",
            self._double_spin(1.0, 5.0, 0.1),
            "settings.network.backoff_factor_hint",
        )
        self._row(
            layout,
            "network.reconnect_max_delay_ms",
            "settings.network.max_delay",
            self._spin(100, 120000, "ms", 500),
        )

        self._group(layout, "settings.group.stall_detection")
        self._row(
            layout,
            "network.watchdog_interval_ms",
            "settings.network.watchdog_interval",
            self._spin(500, 30000, "ms", 250),
        )
        self._row(
            layout,
            "network.stall_threshold_ms",
            "settings.network.stall_threshold",
            self._spin(2000, 300000, "ms", 1000),
            "settings.network.stall_threshold_hint",
        )

        self._group(layout, "settings.group.http")
        self._row(
            layout,
            "network.connection_timeout_s",
            "settings.network.timeout",
            self._spin(1, 120, "s"),
        )
        self._row(
            layout,
            "network.user_agent",
            "settings.network.user_agent",
            self._line(f"{_LITERAL}LiveStreamer/1.0"),
        )
        self._row(
            layout,
            "network.http_referrer",
            "settings.network.referrer",
            self._line("settings.network.referrer_placeholder"),
            "settings.network.referrer_hint",
        )
        self._row(
            layout,
            "network.proxy_url",
            "settings.network.proxy",
            self._line(f"{_LITERAL}http://host:port"),
        )
        self._row(
            layout, "network.verify_ssl", "settings.network.verify_ssl", self._check()
        )
        self._row(
            layout,
            "playback.rtsp_transport",
            "settings.playback.rtsp_transport",
            self._combo(
                [
                    ("settings.rtsp.auto", RTSPTransport.AUTO.value),
                    ("settings.rtsp.tcp", RTSPTransport.TCP.value),
                    ("settings.rtsp.udp", RTSPTransport.UDP.value),
                ]
            ),
            "settings.rtsp_transport_hint",
        )
        return container

    def _page_advanced(self) -> QWidget:
        """Logging, storage and diagnostics."""
        container, layout = self._new_page(
            "settings.page.advanced", "settings.advanced.description"
        )

        self._group(layout, "settings.group.logging")
        self._row(
            layout,
            "logging.level",
            "settings.logging.level",
            self._combo(
                [
                    # LogLevel values are upper-case; the catalog keys are not.
                    (f"log_level.{level.value.lower()}", level.value)
                    for level in LogLevel
                ]
            ),

        )
        self._row(layout, "logging.console", "settings.logging.console", self._check())
        self._row(layout, "logging.file", "settings.logging.file", self._check())
        self._row(
            layout,
            "logging.capture_vlc_logs",
            "settings.logging.capture_vlc_logs",
            self._check(),
        )
        self._row(
            layout, "logging.rotation_mb", "settings.logging.rotation", self._spin(1, 512, "MiB")
        )
        self._row(
            layout, "logging.retention_files", "settings.logging.retention", self._spin(1, 100)
        )

        self._group(layout, "settings.group.storage")
        self._storage_label = QLabel("—", self)
        self._storage_label.setObjectName("ValueLabel")
        self._storage_label.setWordWrap(True)
        pin_left_to_right(self._storage_label)
        layout.addWidget(self._storage_label)

        self._group(layout, "settings.group.diagnostics")
        self._diagnostics_label = QLabel("—", self)
        self._diagnostics_label.setObjectName("ValueLabel")
        self._diagnostics_label.setWordWrap(True)
        layout.addWidget(self._diagnostics_label)

        buttons = QWidget(self)
        button_layout = QHBoxLayout(buttons)
        button_layout.setContentsMargins(0, 8, 0, 0)
        button_layout.setSpacing(8)

        self.clear_cache_button = QPushButton(t("settings.clear_cache"), buttons)
        self.clear_cache_button.clicked.connect(self._clear_subtitle_cache)
        button_layout.addWidget(self.clear_cache_button)

        self.open_data_button = QPushButton(t("settings.open_data_folder"), buttons)
        self.open_data_button.clicked.connect(self._open_data_folder)
        button_layout.addWidget(self.open_data_button)

        self.export_log_button = QPushButton(t("settings.export_diagnostics"), buttons)
        self.export_log_button.clicked.connect(self._export_diagnostics)
        button_layout.addWidget(self.export_log_button)
        button_layout.addStretch(1)
        layout.addWidget(buttons)

        layout.addStretch(1)
        self._refresh_diagnostics()
        return container

    # ==================================================================================
    # Population
    # ==================================================================================
    def _populate(self) -> None:
        """Load the current configuration into every widget."""
        document = self._config.settings

        self._set("playback.volume", document.application.playback.volume)
        self._set("playback.muted", document.application.playback.muted)
        self._set("playback.autoplay", document.application.playback.autoplay)
        self._set("playback.seek_step_seconds", document.application.playback.seek_step_seconds)
        self._set(
            "playback.seek_step_long_seconds",
            document.application.playback.seek_step_long_seconds,
        )
        self._set("playback.loop_single", document.application.playback.loop_single)
        self._set(
            "playback.hardware_acceleration",
            document.application.playback.hardware_acceleration.value,
        )
        self._set("playback.drop_late_frames", document.application.playback.drop_late_frames)
        self._set(
            "playback.network_caching_ms", document.application.playback.network_caching_ms
        )
        self._set("playback.file_caching_ms", document.application.playback.file_caching_ms)
        self._set("playback.low_latency", document.application.playback.low_latency)
        self._set("playback.rtsp_transport", document.application.playback.rtsp_transport.value)

        subtitles = document.application.subtitles
        self._set("subtitles.enabled", subtitles.enabled)
        self._set("subtitles.auto_load_external", subtitles.auto_load_external)
        self._set("subtitles.preferred_languages", ", ".join(subtitles.preferred_languages))
        self._set("subtitles.forced_only", subtitles.forced_only)
        self._set("subtitles.directory_scan_depth", subtitles.directory_scan_depth)
        self._set("subtitles.font_family", subtitles.font_family)
        self._set("subtitles.font_size", subtitles.font_size)
        self._set("subtitles.font_weight", subtitles.font_weight.value)
        self._set("subtitles.text_color", subtitles.text_color)
        self._set("subtitles.outline_color", subtitles.outline_color)
        self._set("subtitles.outline_thickness", subtitles.outline_thickness)
        self._set("subtitles.shadow_thickness", subtitles.shadow_thickness)
        self._set("subtitles.background_enabled", subtitles.background_enabled)
        self._set("subtitles.background_color", subtitles.background_color)
        self._set("subtitles.background_opacity", subtitles.background_opacity)
        self._set("subtitles.alignment", subtitles.alignment.value)
        self._set("subtitles.margin_vertical", subtitles.margin_vertical)
        self._set("subtitles.margin_horizontal", subtitles.margin_horizontal)
        self._set("subtitles.rtl_autodetect", subtitles.rtl_autodetect)
        self._set("subtitles.arabic_shaping", subtitles.arabic_shaping)
        self._set("subtitles.force_rtl", subtitles.force_rtl)

        ui = document.application.ui
        self._set("ui.theme", ui.theme.value)
        self._set("ui.accent_color", ui.accent_color)
        self._set("ui.language", ui.language)
        self._set("ui.animate_transitions", ui.animate_transitions)
        self._set("ui.show_status_bar", ui.show_status_bar)
        self._set("ui.remember_window_geometry", ui.remember_window_geometry)
        self._set("ui.control_bar_auto_hide_ms", ui.control_bar_auto_hide_ms)
        self._set("ui.show_toasts", ui.show_toasts)
        self._set("ui.toast_duration_ms", ui.toast_duration_ms)
        self._set("ui.remember_last_url", ui.remember_last_url)
        self._set("ui.osd_on_seek", ui.osd_on_seek)
        self._set("ui.confirm_on_exit_while_playing", ui.confirm_on_exit_while_playing)

        network = document.application.network
        self._set("network.auto_reconnect", network.auto_reconnect)
        self._set("network.max_reconnect_attempts", network.max_reconnect_attempts)
        self._set("network.reconnect_initial_delay_ms", network.reconnect_initial_delay_ms)
        self._set("network.reconnect_backoff_factor", network.reconnect_backoff_factor)
        self._set("network.reconnect_max_delay_ms", network.reconnect_max_delay_ms)
        self._set("network.watchdog_interval_ms", network.watchdog_interval_ms)
        self._set("network.stall_threshold_ms", network.stall_threshold_ms)
        self._set("network.connection_timeout_s", network.connection_timeout_s)
        self._set("network.user_agent", network.user_agent)
        self._set("network.http_referrer", network.http_referrer)
        self._set("network.proxy_url", network.proxy_url)
        self._set("network.verify_ssl", network.verify_ssl)

        logging_settings = document.logging
        self._set("logging.level", logging_settings.level.value)
        self._set("logging.console", logging_settings.console)
        self._set("logging.file", logging_settings.file)
        self._set("logging.capture_vlc_logs", logging_settings.capture_vlc_logs)
        self._set("logging.rotation_mb", logging_settings.rotation_mb)
        self._set("logging.retention_files", logging_settings.retention_files)

    # -- Generic get/set ---------------------------------------------------------------
    def _set(self, key: str, value: Any) -> None:
        """Assign a value to a registered widget, dispatching on its type."""
        widget = self._widgets.get(key)
        if widget is None:
            logger.debug("settings key %r has no widget", key)
            return

        if isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        elif isinstance(widget, ColorButton):
            widget.set_color(str(value))
        elif isinstance(widget, QSpinBox):
            widget.setValue(int(value))
        elif isinstance(widget, QDoubleSpinBox):
            widget.setValue(float(value))
        elif isinstance(widget, QComboBox):
            index = widget.findData(value if not isinstance(value, list) else "")
            widget.setCurrentIndex(max(0, index))
        elif isinstance(widget, QLineEdit):
            widget.setText(str(value))

    def _get(self, key: str) -> Any:
        """Read a value from a registered widget."""
        widget = self._widgets.get(key)
        if widget is None:
            return None
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, ColorButton):
            return widget.color
        if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            return widget.value()
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, QLineEdit):
            return widget.text().strip()
        return None

    # ==================================================================================
    # Presets and actions
    # ==================================================================================
    def _on_language_combo(self) -> None:
        """Apply the language the moment it is picked, as the row's hint promises."""
        code = self._language_combo.currentData()
        if code:
            self.language_changed.emit(str(code))

    def _apply_preset_from_combo(self) -> None:
        """Push a chosen style preset into the individual style widgets."""
        value = self._preset_combo.currentData()
        if not value:
            return
        try:
            preset = StylePreset(value)
        except ValueError:
            return

        values = STYLE_PRESETS[preset]
        self._set("subtitles.font_family", values.font_family)
        self._set("subtitles.font_size", values.font_size)
        self._set("subtitles.font_weight", "bold" if values.bold else "normal")
        self._set("subtitles.text_color", values.text_color)
        self._set("subtitles.outline_color", values.outline_color)
        self._set("subtitles.outline_thickness", values.outline_thickness)
        self._set("subtitles.shadow_thickness", values.shadow_thickness)
        self._set("subtitles.background_enabled", values.background_enabled)
        self._set("subtitles.background_color", values.background_color)
        self._set("subtitles.background_opacity", values.background_opacity)
        self._set("subtitles.margin_vertical", values.margin_vertical)

    def _recolor_preset_to_custom(self) -> None:
        """Drop the preset selection back to Custom when an individual colour changes."""
        index = self._preset_combo.findData("")
        if index >= 0:
            self._preset_combo.blockSignals(True)
            self._preset_combo.setCurrentIndex(index)
            self._preset_combo.blockSignals(False)

    def _restore_defaults(self) -> None:
        """Reset the widgets to factory defaults without touching the stored file."""
        from LiveStreamer.config.settings import RootSettings

        defaults = RootSettings()
        for key in list(self._widgets):
            section, _, field = key.partition(".")
            if section == "logging":
                source: Any = defaults.logging
            else:
                source = getattr(defaults.application, section, None)
            if source is not None and hasattr(source, field):
                self._set(key, getattr(source, field))

    def _clear_subtitle_cache(self) -> None:
        """Delete generated subtitle files."""
        if self._subtitle_service is None:
            return
        removed = self._subtitle_service.clear_cache()
        self._refresh_diagnostics()
        self._storage_label.setText(t("settings.cache_cleared", count=removed))

    def _open_data_folder(self) -> None:
        """Open the application data directory in the system file manager."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._config.base_dir)))

    def _export_diagnostics(self) -> None:
        """Write the event log and environment details to a file for a bug report."""
        if self._event_service is None:
            return
        from PySide6.QtWidgets import QFileDialog

        destination, _ = QFileDialog.getSaveFileName(
            self,
            t("settings.export_dialog_title"),
            "livestreamer-diagnostics.txt",
            t("settings.export_filter"),
        )
        if not destination:
            return
        count = self._event_service.export(destination)
        self._storage_label.setText(
            t("settings.diagnostics_exported", count=count, name=Path(destination).name)
        )

    def _refresh_diagnostics(self) -> None:
        """Update the storage and diagnostics summaries."""
        if self._subtitle_service is not None:
            self._storage_label.setText(
                t(
                    "settings.cache_summary",
                    cache=self._subtitle_service.describe_cache(),
                    folder=self._config.base_dir,
                )
            )
        if self._event_service is not None:
            summary = self._event_service.summary()
            self._diagnostics_label.setText(
                t(
                    "settings.diagnostics_summary",
                    total=summary.total,
                    warnings=summary.warning,
                    errors=summary.error,
                    crashes=summary.crash,
                )
            )

    # ==================================================================================
    # Language
    # ==================================================================================
    def _fit_pages(self) -> None:
        """Give every page's caption column a shared width sized to its widest label."""
        for rows in self._rows_by_page:
            fit_field_rows(rows)

    def retranslate(self) -> None:
        """Re-word the whole form in place, without disturbing the user's edits.

        The caption column is re-fitted afterwards because translations are routinely wider
        than the English original — leaving the old width would elide German and Russian
        labels rather than show them.
        """
        self.setWindowTitle(t("settings.title"))
        self._title_label.setText(t("settings.title"))
        self._subtitle_label.setText(t("settings.subtitle"))
        self.reset_button.setText(t("settings.restore_defaults"))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("settings.apply"))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("dialog.cancel"))

        for index, (_key, label_key, _icon) in enumerate(self._PAGES):
            item = self.nav.item(index)
            if item is not None:
                item.setText(t(label_key))

        for heading, caption, title_key, description_key in self._page_headings:
            heading.setText(t(title_key))
            if caption is not None and description_key:
                caption.setText(t(description_key))

        for header, title_key in self._group_headers:
            header.setText(section_text(t(title_key)))
            header.setFont(self._group_font(header))

        for key, row in self._field_rows.items():
            label, hint = self._row_specs.get(key, ("", ""))
            row.set_label(_resolve_label(label), hint=_resolve_label(hint) if hint else "")

        for widget, specs in self._combo_specs.items():
            current = widget.currentData()
            widget.blockSignals(True)
            try:
                widget.clear()
                for spec, value in specs:
                    widget.addItem(_resolve_label(spec), value)
                index = widget.findData(current)
                widget.setCurrentIndex(index if index >= 0 else 0)
            finally:
                widget.blockSignals(False)

        for widget, spec in self._placeholders:
            widget.setPlaceholderText(_resolve_label(spec))

        self._rtl_hint.setText(t("settings.subtitles.rtl_hint"))
        # The storage and diagnostics blocks are rendered from live data, so re-rendering
        # them is the correct way to re-word them.
        self._refresh_diagnostics()

        self.clear_cache_button.setText(t("settings.clear_cache"))
        self.open_data_button.setText(t("settings.open_data_folder"))
        self.export_log_button.setText(t("settings.export_diagnostics"))

        self._fit_pages()

    # ==================================================================================
    # Applying
    # ==================================================================================
    def collect(self) -> dict[str, Any]:
        """Build the nested settings document from the current widget values.

        Values are validated by Pydantic when the document is applied, so this method only
        has to produce the right shape.
        """
        languages_raw = self._get("subtitles.preferred_languages") or ""
        languages = [code.strip() for code in languages_raw.split(",") if code.strip()]

        return {
            "application": {
                "playback": {
                    "volume": self._get("playback.volume"),
                    "muted": self._get("playback.muted"),
                    "autoplay": self._get("playback.autoplay"),
                    "seek_step_seconds": self._get("playback.seek_step_seconds"),
                    "seek_step_long_seconds": self._get("playback.seek_step_long_seconds"),
                    "loop_single": self._get("playback.loop_single"),
                    "hardware_acceleration": self._get("playback.hardware_acceleration"),
                    "drop_late_frames": self._get("playback.drop_late_frames"),
                    "network_caching_ms": self._get("playback.network_caching_ms"),
                    "file_caching_ms": self._get("playback.file_caching_ms"),
                    "low_latency": self._get("playback.low_latency"),
                    "rtsp_transport": self._get("playback.rtsp_transport"),
                },
                "subtitles": {
                    "enabled": self._get("subtitles.enabled"),
                    "auto_load_external": self._get("subtitles.auto_load_external"),
                    "preferred_languages": languages or ["fa", "per", "fas", "en", "eng"],
                    "forced_only": self._get("subtitles.forced_only"),
                    "directory_scan_depth": self._get("subtitles.directory_scan_depth"),
                    "font_family": self._get("subtitles.font_family") or "Segoe UI",
                    "font_size": self._get("subtitles.font_size"),
                    "font_weight": self._get("subtitles.font_weight"),
                    "text_color": self._get("subtitles.text_color"),
                    "outline_color": self._get("subtitles.outline_color"),
                    "outline_thickness": self._get("subtitles.outline_thickness"),
                    "shadow_thickness": self._get("subtitles.shadow_thickness"),
                    "background_enabled": self._get("subtitles.background_enabled"),
                    "background_color": self._get("subtitles.background_color"),
                    "background_opacity": self._get("subtitles.background_opacity"),
                    "alignment": self._get("subtitles.alignment"),
                    "margin_vertical": self._get("subtitles.margin_vertical"),
                    "margin_horizontal": self._get("subtitles.margin_horizontal"),
                    "rtl_autodetect": self._get("subtitles.rtl_autodetect"),
                    "arabic_shaping": self._get("subtitles.arabic_shaping"),
                    "force_rtl": self._get("subtitles.force_rtl"),
                },
                "ui": {
                    "theme": self._get("ui.theme"),
                    "accent_color": self._get("ui.accent_color"),
                    "language": self._get("ui.language"),
                    "animate_transitions": self._get("ui.animate_transitions"),
                    "show_status_bar": self._get("ui.show_status_bar"),
                    "remember_window_geometry": self._get("ui.remember_window_geometry"),
                    "control_bar_auto_hide_ms": self._get("ui.control_bar_auto_hide_ms"),
                    "show_toasts": self._get("ui.show_toasts"),
                    "toast_duration_ms": self._get("ui.toast_duration_ms"),
                    "remember_last_url": self._get("ui.remember_last_url"),
                    "osd_on_seek": self._get("ui.osd_on_seek"),
                    "confirm_on_exit_while_playing": self._get(
                        "ui.confirm_on_exit_while_playing"
                    ),
                },
                "network": {
                    "auto_reconnect": self._get("network.auto_reconnect"),
                    "max_reconnect_attempts": self._get("network.max_reconnect_attempts"),
                    "reconnect_initial_delay_ms": self._get(
                        "network.reconnect_initial_delay_ms"
                    ),
                    "reconnect_backoff_factor": self._get("network.reconnect_backoff_factor"),
                    "reconnect_max_delay_ms": self._get("network.reconnect_max_delay_ms"),
                    "watchdog_interval_ms": self._get("network.watchdog_interval_ms"),
                    "stall_threshold_ms": self._get("network.stall_threshold_ms"),
                    "connection_timeout_s": self._get("network.connection_timeout_s"),
                    "user_agent": self._get("network.user_agent") or "LiveStreamer/1.0",
                    "http_referrer": self._get("network.http_referrer"),
                    "proxy_url": self._get("network.proxy_url"),
                    "verify_ssl": self._get("network.verify_ssl"),
                },
            },
            "logging": {
                "level": self._get("logging.level"),
                "console": self._get("logging.console"),
                "file": self._get("logging.file"),
                "capture_vlc_logs": self._get("logging.capture_vlc_logs"),
                "rotation_mb": self._get("logging.rotation_mb"),
                "retention_files": self._get("logging.retention_files"),
            },
        }

    def _apply(self) -> None:
        """Emit the collected settings and close."""
        self.settings_applied.emit(self.collect())
        self.accept()
