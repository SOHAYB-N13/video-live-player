"""The user-facing error dialog.

Design contract: raw exceptions never reach the user.  The dialog states **what failed**
in plain language, offers the standard recovery paths — Retry, Copy error details, Close —
and keeps the technical traceback out of sight without hiding it from someone filing a bug.

The same surface is used for playback failures and engine problems so the application has
one consistent error voice.

The headline is supplied as a *catalog key* (or as ``#literal`` text) and the message as
already-formatted text, since only the caller knows which failure occurred and the message
may embed a URI.  Everything the dialog itself words — the reason list, the buttons, the
detail toggle — comes from the catalog.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import t
from LiveStreamer.ui import icons
from LiveStreamer.ui.widgets.common import palette

__all__ = ["ErrorDialog"]

logger = logging.getLogger(__name__)

#: Reasons shown for every playback failure, per the UX brief: the user should never have
#: to guess *why* a stream did not open.  Catalog keys, resolved when the dialog is built.
_REASON_KEYS = (
    "error_dialog.reason.url",
    "error_dialog.reason.network",
    "error_dialog.reason.offline",
    "error_dialog.reason.format",
)

#: Prefix marking a title spec as literal text rather than a catalog key.  The same
#: convention the settings dialog uses for its label specs, so there is one rule to learn.
_LITERAL = "#"


def _resolve_title(spec: str) -> str:
    """A ``#``-prefixed title is literal text; anything else is a catalog key."""
    text = str(spec or "")
    if text.startswith(_LITERAL):
        return text[len(_LITERAL):]
    return t(text)


class ErrorDialog(QDialog):
    """A friendly, actionable error surface."""

    def __init__(
        self,
        *,
        title: str = "error_dialog.title",
        message: str,
        detail: str = "",
        on_retry=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_retry = on_retry
        self._detail = detail or ""
        self._detail_visible = False
        #: Kept as a spec, not as resolved text, so the headline can be re-worded when the
        #: interface language changes.  ``message`` is different: it is built by the caller
        #: at the moment of failure and may embed a URI, so it is content, not chrome.
        self._title_spec = title or "error_dialog.title"

        self.setWindowTitle(_resolve_title(self._title_spec))
        self.setModal(True)
        self.setMinimumSize(440, 220)
        self.setMaximumWidth(560)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        # -- Headline ------------------------------------------------------------------
        head = QHBoxLayout()
        head.setSpacing(12)

        icon_label = QLabel(self)
        icon_label.setPixmap(icons.pixmap(icons.IconName.ERROR, palette().danger, 28))
        icon_label.setFixedSize(28, 28)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        head.addWidget(icon_label)

        self._headline = QLabel(_resolve_title(self._title_spec), self)
        self._headline.setObjectName("SectionTitle")
        self._headline.setWordWrap(True)
        head.addWidget(self._headline, 1)
        root.addLayout(head)

        # -- Message and reasons -------------------------------------------------------
        self._message_label = QLabel(message, self)
        self._message_label.setWordWrap(True)
        self._message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        root.addWidget(self._message_label)

        self._reasons_title = QLabel(t("error_dialog.reasons_title"), self)
        self._reasons_title.setObjectName("MutedLabel")
        root.addWidget(self._reasons_title)

        self._reason_labels: list[QLabel] = []
        for key in _REASON_KEYS:
            row = QLabel(f"•  {t(key)}", self)
            row.setObjectName("MutedLabel")
            row.setContentsMargins(12, 0, 0, 0)
            root.addWidget(row)
            self._reason_labels.append(row)

        # -- Technical detail (collapsed by default) -----------------------------------
        if self._detail:
            self._detail_box = QPlainTextEdit(self)
            self._detail_box.setObjectName("ErrorDetail")
            self._detail_box.setPlainText(self._detail)
            self._detail_box.setReadOnly(True)
            self._detail_box.setVisible(False)
            self._detail_box.setFixedHeight(110)
            root.addWidget(self._detail_box)

            self._detail_toggle = QPushButton(t("error_dialog.show_details"), self)
            self._detail_toggle.setObjectName("GhostButton")
            self._detail_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
            self._detail_toggle.setFlat(True)
            self._detail_toggle.clicked.connect(self._toggle_detail)
            row = QHBoxLayout()
            row.addWidget(self._detail_toggle)
            row.addStretch(1)
            root.addLayout(row)

        root.addStretch(1)

        # -- Actions -------------------------------------------------------------------
        buttons = QFrame(self)
        layout = QHBoxLayout(buttons)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)

        if on_retry is not None:
            self._retry_button = QPushButton(t("error_dialog.retry"), buttons)
            self._retry_button.clicked.connect(self._do_retry)
            layout.addWidget(self._retry_button)

        if self._detail:
            self._copy_button = QPushButton(t("error_dialog.copy"), buttons)
            self._copy_button.setObjectName("GhostButton")
            self._copy_button.clicked.connect(self._copy_details)
            layout.addWidget(self._copy_button)

        layout.addStretch(1)

        self._close_button = QPushButton(t("dialog.close"), buttons)
        self._close_button.setObjectName("PrimaryButton")
        self._close_button.clicked.connect(self.reject)
        self._close_button.setDefault(True)
        layout.addWidget(self._close_button)
        root.addWidget(buttons)

    # ==================================================================================
    # Actions
    # ==================================================================================
    def _toggle_detail(self) -> None:
        """Show or hide the technical detail block."""
        self._detail_visible = not self._detail_box.isVisible()
        self._detail_box.setVisible(self._detail_visible)
        self._detail_toggle.setText(
            t("error_dialog.hide_details")
            if self._detail_visible
            else t("error_dialog.show_details")
        )
        self.adjustSize()

    def _copy_details(self) -> None:
        """Copy the message plus technical detail to the clipboard."""
        text = self._message_label.text()
        if self._detail:
            text += "\n\n" + t("error_dialog.clipboard_separator") + "\n" + self._detail
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self._copy_button.setText(t("error_dialog.copied"))

    def _do_retry(self) -> None:
        """Close and invoke the caller's retry callback."""
        self.accept()
        if self._on_retry is not None:
            try:
                self._on_retry()
            except Exception:  # noqa: BLE001 - a failing retry must not crash the dialog
                logger.exception("retry callback failed")

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Re-word everything the dialog words itself.

        The headline is re-resolved from its spec.  ``message`` is left alone: the caller
        builds it when the failure happens, and it can embed a URI or a codec name that no
        catalogue knows about.  In practice this dialog is modal, so a language change
        cannot happen while it is open — the walk that applies a new language visits it
        anyway, and this keeps it honest rather than silently stale.
        """
        self.setWindowTitle(_resolve_title(self._title_spec))
        self._headline.setText(_resolve_title(self._title_spec))
        self._reasons_title.setText(t("error_dialog.reasons_title"))
        for label, key in zip(self._reason_labels, _REASON_KEYS):
            label.setText(f"•  {t(key)}")
        if self._detail:
            self._detail_toggle.setText(
                t("error_dialog.hide_details")
                if self._detail_visible
                else t("error_dialog.show_details")
            )
            self._copy_button.setText(t("error_dialog.copy"))
        if self._on_retry is not None:
            self._retry_button.setText(t("error_dialog.retry"))
        self._close_button.setText(t("dialog.close"))
