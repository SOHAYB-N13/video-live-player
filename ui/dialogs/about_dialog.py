"""The About dialog, doubling as the diagnostics view.

Rather than a decorative splash, this dialog is the place a user (or someone helping them)
finds the answers that matter when something goes wrong: which multimedia engine is actually
loaded and from where, which decoder is in use, where the data lives, and what has been
logged.  A support conversation that starts with a screenshot of this dialog is a short one.

Every caption comes from the translation catalog, and the raw data behind them is kept so
:meth:`AboutDialog.retranslate` can rebuild the whole table in a new language.
"""

from __future__ import annotations

import logging
import platform
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer import __app_name__, __version__
from LiveStreamer.i18n import t
from LiveStreamer.ui import icons
from LiveStreamer.ui.widgets.common import (
    palette,
    pin_left_to_right,
    section_text,
    section_tracking,
)

__all__ = ["AboutDialog"]

logger = logging.getLogger(__name__)


class AboutDialog(QDialog):
    """Application, engine and environment information."""

    def __init__(
        self,
        *,
        engine_info: dict[str, Any] | None = None,
        paths: dict[str, str] | None = None,
        diagnostics: dict[str, Any] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("about.title", name=__app_name__))
        self.setModal(True)
        self.setMinimumSize(620, 560)

        self._engine_info = engine_info
        self._paths = paths
        self._diagnostics = diagnostics
        self._section_headers: list[tuple[QLabel, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())
        root.addWidget(self._build_body(), 1)
        root.addWidget(self._build_footer())

    # ==================================================================================
    # Chrome
    # ==================================================================================
    def _build_header(self) -> QWidget:
        """Logo, name and version."""
        header = QFrame(self)
        header.setObjectName("DialogHeader")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(16)

        logo = QLabel(header)
        logo.setFixedSize(56, 56)
        logo.setPixmap(icons.pixmap(icons.IconName.LOGO, palette().accent, 56))
        layout.addWidget(logo)

        text = QVBoxLayout()
        text.setSpacing(2)

        self._title_label = QLabel(__app_name__, header)
        self._title_label.setObjectName("TitleLabel")
        text.addWidget(self._title_label)

        self._version_label = QLabel(t("about.version", version=__version__), header)
        self._version_label.setObjectName("SubtitleLabel")
        text.addWidget(self._version_label)

        self._tagline_label = QLabel(t("about.tagline"), header)
        self._tagline_label.setObjectName("MutedLabel")
        text.addWidget(self._tagline_label)

        layout.addLayout(text, 1)
        return header

    def _build_body(self) -> QWidget:
        """Scrollable information sections."""
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("SettingsScroll")

        page = QWidget(scroll)
        page.setObjectName("SettingsPage")
        self._body_page = page
        self._body_layout = QVBoxLayout(page)
        self._body_layout.setContentsMargins(20, 16, 20, 16)
        self._body_layout.setSpacing(4)

        self._fill_body()

        scroll.setWidget(page)
        return scroll

    def _fill_body(self) -> None:
        """Populate the body from the stored data, in the active language."""
        self._section_headers = []
        self._add_section("about.section.application", self._application_rows())
        self._add_section("about.section.engine", self._engine_rows())
        self._add_section("about.section.environment", self._environment_rows())
        if self._paths:
            self._add_section(
                "about.section.storage",
                [(key, value) for key, value in self._paths.items()],
            )
        if self._diagnostics:
            diagnostics = self._diagnostics
            self._add_section(
                "about.section.diagnostics",
                [
                    ("about.row.events_recorded", str(diagnostics.get("total", 0))),
                    ("about.row.warnings", str(diagnostics.get("warnings", 0))),
                    ("about.row.errors", str(diagnostics.get("errors", 0))),
                    ("about.row.crashes", str(diagnostics.get("crashes", 0))),
                ],
            )

        self._note_label = QLabel(t("about.note"), self._body_page)
        self._note_label.setObjectName("MutedLabel")
        self._note_label.setWordWrap(True)
        self._note_label.setContentsMargins(0, 14, 0, 0)
        self._body_layout.addWidget(self._note_label)

        self._body_layout.addStretch(1)

    def _clear_body(self) -> None:
        """Delete every widget in the body so it can be rebuilt."""
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _build_footer(self) -> QWidget:
        """Close button and a shortcut to the log folder."""
        footer = QFrame(self)
        footer.setObjectName("DialogFooter")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(20, 12, 20, 12)
        layout.setSpacing(8)

        self.open_logs_button = QPushButton(t("about.open_logs"), footer)
        self.open_logs_button.clicked.connect(self._open_logs)
        layout.addWidget(self.open_logs_button)
        layout.addStretch(1)

        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, footer)
        self._buttons.rejected.connect(self.reject)
        # Qt labels a standard button from its own translation catalogue, which this
        # application does not ship — so the text has to be supplied from the catalog or
        # the button reads "Close" in every language.
        self._close_button = self._buttons.button(QDialogButtonBox.StandardButton.Close)
        self._close_button.setObjectName("PrimaryButton")
        self._close_button.setText(t("dialog.close"))
        layout.addWidget(self._buttons)
        return footer

    # ==================================================================================
    # Sections
    # ==================================================================================
    def _add_section(self, title_key: str, rows: list[tuple[str, str]]) -> None:
        """Add a titled key/value table.

        ``rows`` pairs a *catalog key* (or an already-translated string) with its value; a
        key that the catalog does not know is shown verbatim, which is what the storage
        section relies on since its captions come from the configuration tree.
        """
        header = QLabel(section_text(t(title_key)), self._body_page)
        header.setObjectName("MutedLabel")
        header.setFont(self._header_font(header))
        header.setContentsMargins(0, 12, 0, 4)
        self._body_layout.addWidget(header)

        container = QWidget(self._body_page)
        grid = QVBoxLayout(container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(3)

        for key, value in rows:
            grid.addWidget(self._kv_row(key, value, container))
        self._body_layout.addWidget(container)

    @staticmethod
    def _header_font(reference: QLabel) -> QFont:
        """The small demi-bold face used for section headings."""
        font = QFont(reference.font())
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1.0))
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, section_tracking())
        return font

    @staticmethod
    def _caption(key: str) -> str:
        """Translate a row caption, tolerating captions that are plain data."""
        if not key.startswith("about."):
            return key
        translated = t(key)
        return key if translated == key else translated

    @classmethod
    def _kv_row(cls, key: str, value: str, parent: QWidget) -> QWidget:
        """One label/value line with a monospaced, selectable value."""
        row = QWidget(parent)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        caption = QLabel(cls._caption(key), row)
        caption.setObjectName("MutedLabel")
        caption.setFixedWidth(150)
        caption.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(caption)

        text = QLabel(value or "—", row)
        text.setObjectName("ValueLabel")
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        # Paths, versions and platform strings are technical values: keep them LTR.
        pin_left_to_right(text)
        layout.addWidget(text, 1)
        return row

    # ==================================================================================
    # Content
    # ==================================================================================
    @staticmethod
    def _application_rows() -> list[tuple[str, str]]:
        """Application identity."""
        return [
            ("about.row.name", __app_name__),
            ("about.row.version", __version__),
            ("about.row.interface", t("about.interface_value")),
            ("about.row.architecture", t("about.architecture_value")),
        ]

    def _engine_rows(self) -> list[tuple[str, str]]:
        """Multimedia engine details, resolved live so a missing library is visible."""
        info = dict(self._engine_info or {})
        return [
            ("about.row.backend", str(info.get("backend", "libVLC"))),
            ("about.row.engine_version", str(info.get("version", t("about.not_detected")))),
            ("about.row.library", str(info.get("library", t("about.not_found")))),
            ("about.row.plugins", str(info.get("plugins", "—"))),
            ("about.row.python_vlc", str(info.get("python_vlc", "—"))),
            ("about.row.hardware_decoding", str(info.get("hardware_decoding", "—"))),
            (
                "about.row.available",
                t("info.yes") if info.get("available") else t("info.no"),
            ),
        ]

    @staticmethod
    def _environment_rows() -> list[tuple[str, str]]:
        """Python and operating system details."""
        return [
            ("about.row.python", sys.version.split()[0]),
            ("about.row.executable", sys.executable),
            (
                "about.row.os",
                f"{platform.system()} {platform.release()}",
            ),
            ("about.row.architecture", platform.machine()),
            ("about.row.qt_platform", QApplication.platformName() or t("about.unknown")),
        ]

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Rebuild the dialog in the active language.

        The window is modal, so in practice a language change cannot happen while it is
        open — but the walk that applies a new language visits every widget, and rebuilding
        here keeps the dialog honest rather than silently stale.
        """
        self.setWindowTitle(t("about.title", name=__app_name__))
        self._title_label.setText(__app_name__)
        self._version_label.setText(t("about.version", version=__version__))
        self._tagline_label.setText(t("about.tagline"))
        self.open_logs_button.setText(t("about.open_logs"))
        self._close_button.setText(t("dialog.close"))
        self._clear_body()
        self._fill_body()

    # ==================================================================================
    # Actions
    # ==================================================================================
    def _open_logs(self) -> None:
        """Open the log directory in the system file manager."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from LiveStreamer.app.lifecycle import log_directory

        directory = log_directory()
        if directory is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(directory))))
