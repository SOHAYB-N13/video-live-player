"""Theme manager: turns a palette plus the QSS template into the live application style.

Responsibilities
----------------
* Render the stylesheet by substituting ``@token@`` placeholders from the active palette.
* Apply it to the :class:`QApplication`, along with a matching :class:`QPalette` so that the
  few native surfaces QSS does not reach (some tooltips, the window frame on some platforms)
  do not stay stubbornly light in a dark theme.
* Emit :attr:`ThemeManager.theme_changed` so widgets holding pre-rendered icons can
  re-render them in the new colours — icons are pixmaps, so they do not follow a stylesheet.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from LiveStreamer.app.paths import resource_path
from LiveStreamer.i18n import direction, get_language
from LiveStreamer.ui.themes.palettes import PALETTES, Palette, palette_for, theme_id

__all__ = ["ThemeManager", "available_themes"]

logger = logging.getLogger(__name__)

_TEMPLATE_NAME = "base.qss"

#: Matches ``@token@`` placeholders in the template.
_TOKEN_PATTERN = re.compile(r"@([A-Za-z_][A-Za-z0-9_]*)@")

#: Appended to the stylesheet for a right-to-left interface.
#:
#: Qt already mirrors everything a stylesheet cannot express declaratively: the
#: ``subcontrol-position`` of a drop-down or a spin button, the space that sub-control
#: reserves, the padding a rule declares, and the leading check / trailing arrow columns
#: of a menu item.  That is why the combo boxes, spin boxes and checkboxes need no
#: direction-specific rules at all — measured with the shipped sheet, the drop-down and
#: the indicator swap edges and the hand-painted chevron and tick follow them.
#:
#: What remains is a rule whose *value* has to differ by direction.  There is exactly one:
#: ``QMenu::item`` carries a 150 px floor so the English menus line up, but Persian and
#: Arabic labels are usually shorter, so the floor only adds dead space beside the text.
#: Letting the popup size to its own content keeps it tight.
#:
#: Known Qt limitation, recorded here so it is not "re-fixed" by guesswork later:
#: ``QStyleSheetStyle`` draws menu-item text with an explicit left alignment and offers no
#: hook — ``text-align`` in the rule is ignored, the draw does not route through
#: ``QStyle.drawItemText``, and padding cannot right-align text.  Menu labels therefore
#: sit at the leading-left edge in both directions.
_RTL_OVERRIDES = """
QMenu::item {
    min-width: 0;
}
"""

#: Used when the template file is missing, so a packaging mistake degrades to an ugly but
#: working interface rather than a crash or an unstyled window.
_FALLBACK_QSS = """
QWidget { background-color: %(bg_window)s; color: %(text_primary)s; }
QWidget#VideoSurface { background-color: #000000; }
QFrame#TopBar, QFrame#ControlBar, QFrame#InfoPanel {
    background-color: %(bg_panel)s;
}
QPushButton#PrimaryButton { background-color: %(accent)s; color: #FFFFFF; border: none;
    border-radius: 6px; padding: 7px 16px; }
"""


def available_themes() -> list[str]:
    """Names of the built-in themes."""
    return sorted(PALETTES)


def _default_themes_dir() -> Path:
    """Locate the directory holding ``base.qss``.

    The template is a plain data file, so it is *not* importable and cannot be found by
    walking the module tree — it has to be resolved explicitly.  Two layouts are possible:

    * a source checkout, where the file sits next to this module;
    * a frozen build, where the payload mirrors the source layout under ``sys._MEIPASS``.

    The ``__file__``-relative lookup is tried first because it is correct in both, and
    :func:`~LiveStreamer.app.paths.resource_path` is the fallback for the case where a
    packaging change ever moves the file.  Resolving through
    :mod:`LiveStreamer.app.paths` rather than a bare ``__file__`` walk is what keeps the
    stylesheet working when the application is launched from a Start Menu shortcut, whose
    working directory is ``C:\\Windows\\System32`` and not the install directory.
    """
    here = Path(__file__).resolve().parent
    if (here / _TEMPLATE_NAME).is_file():
        return here
    return resource_path("ui", "themes")


class ThemeManager(QObject):
    """Owns the active theme and applies it to the application."""

    #: Emitted with the new :class:`Palette` after the theme changes.
    theme_changed = Signal(object)

    def __init__(self, themes_dir: str | Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._themes_dir = Path(themes_dir) if themes_dir else _default_themes_dir()
        self._template: str | None = None
        self._palette: Palette = PALETTES["dark"]
        self._theme_name = "dark"
        self._accent_override: str | None = None
        self._unknown_tokens: set[str] = set()

    # ==================================================================================
    # Template
    # ==================================================================================
    @property
    def template_path(self) -> Path:
        """Location of the stylesheet template."""
        return self._themes_dir / _TEMPLATE_NAME

    def _load_template(self) -> str:
        """Read the QSS template once and cache it."""
        if self._template is not None:
            return self._template
        try:
            self._template = self.template_path.read_text(encoding="utf-8")
        except OSError:
            logger.error(
                "stylesheet template %s could not be read; using the built-in fallback",
                self.template_path,
                exc_info=True,
            )
            self._template = ""
        return self._template

    def render(self, theme_name: str, *, accent: str | None = None) -> str:
        """Produce the final stylesheet for a theme.

        Unknown tokens are left in place and reported once, because a typo in the template is
        far easier to diagnose from a warning than from a mysteriously unstyled widget.

        The reading direction of the active language decides whether the right-to-left
        overrides are appended, so the sheet always matches the language in force.
        """
        palette = palette_for(theme_name, accent=accent)
        template = self._load_template()

        if not template.strip():
            return _FALLBACK_QSS % palette.as_tokens()

        tokens = palette.as_tokens()
        unknown: set[str] = set()

        def substitute(match: re.Match[str]) -> str:
            name = match.group(1)
            if name in tokens:
                return tokens[name]
            unknown.add(name)
            return match.group(0)

        rendered = _TOKEN_PATTERN.sub(substitute, template)

        new_unknown = unknown - self._unknown_tokens
        if new_unknown:
            self._unknown_tokens |= new_unknown
            logger.warning("stylesheet template uses unknown tokens: %s", sorted(new_unknown))

        if self.rtl:
            rendered = f"{rendered}\n{_RTL_OVERRIDES}"

        return rendered

    @property
    def rtl(self) -> bool:
        """Whether the active interface language reads right-to-left."""
        return direction(get_language()) == "rtl"

    # ==================================================================================
    # Applying
    # ==================================================================================
    def apply(
        self,
        theme_name: str,
        *,
        accent: str | None = None,
        app: QApplication | None = None,
    ) -> Palette:
        """Render and install a theme.

        Returns the palette that became active so the caller can style anything QSS cannot
        reach — custom-painted widgets and icon pixmaps.
        """
        target = app or QApplication.instance()
        if target is None:  # pragma: no cover - only reachable in a non-GUI test
            raise RuntimeError("a QApplication must exist before a theme can be applied")

        palette = palette_for(theme_name, accent=accent)
        stylesheet = self.render(theme_name, accent=accent)

        self._palette = palette
        # Normalised, because the settings model hands over a ``ThemeName`` member and the
        # active theme is compared against the built-in names by callers.
        self._theme_name = theme_id(theme_name)
        self._accent_override = accent

        target.setStyleSheet(stylesheet)
        self._apply_qt_palette(target, palette)

        # Icons are rendered pixmaps and do not follow the stylesheet, so the cache must be
        # dropped before anything re-renders them.
        from LiveStreamer.ui import icons

        icons.clear_cache()

        logger.info("theme applied: %s (accent %s)", self._theme_name, palette.accent)
        self.theme_changed.emit(palette)
        return palette

    @staticmethod
    def _apply_qt_palette(app: QApplication, palette: Palette) -> None:
        """Mirror the token palette into Qt's own palette.

        QSS covers everything the application paints, but a handful of surfaces are drawn by
        the platform style — native tooltips, the text cursor, disabled text in some
        backends.  Without this, a dark theme shows white tooltips.
        """
        qt_palette = QPalette()
        roles = {
            QPalette.ColorRole.Window: palette.bg_window,
            QPalette.ColorRole.WindowText: palette.text_primary,
            QPalette.ColorRole.Base: palette.bg_input,
            QPalette.ColorRole.AlternateBase: palette.bg_elevated,
            QPalette.ColorRole.ToolTipBase: palette.bg_elevated,
            QPalette.ColorRole.ToolTipText: palette.text_primary,
            QPalette.ColorRole.Text: palette.text_primary,
            QPalette.ColorRole.Button: palette.bg_elevated,
            QPalette.ColorRole.ButtonText: palette.text_primary,
            QPalette.ColorRole.BrightText: palette.danger,
            QPalette.ColorRole.Link: palette.accent,
            QPalette.ColorRole.Highlight: palette.accent,
            QPalette.ColorRole.HighlightedText: palette.text_on_accent,
            QPalette.ColorRole.PlaceholderText: palette.text_muted,
        }
        for role, colour in roles.items():
            qt_palette.setColor(role, QColor(colour))

        disabled = {
            QPalette.ColorRole.WindowText: palette.text_disabled,
            QPalette.ColorRole.Text: palette.text_disabled,
            QPalette.ColorRole.ButtonText: palette.text_disabled,
        }
        for role, colour in disabled.items():
            qt_palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colour))

        app.setPalette(qt_palette)

    # ==================================================================================
    # State
    # ==================================================================================
    @property
    def palette(self) -> Palette:
        """The active palette."""
        return self._palette

    @property
    def theme_name(self) -> str:
        """Name of the active theme."""
        return self._theme_name

    @property
    def accent_override(self) -> str | None:
        """The user-chosen accent colour, or ``None`` when the theme default is used."""
        return self._accent_override

    @property
    def is_dark(self) -> bool:
        """Whether the active theme is dark."""
        return self._palette.is_dark

    def icon_color(self) -> str:
        """Colour to use for icons drawn on a panel background."""
        return self._palette.text_primary

    def muted_icon_color(self) -> str:
        """Colour for secondary icons, such as inactive control-bar buttons."""
        return self._palette.text_secondary

    def settings_payload(self) -> dict[str, Any]:
        """Theme state for persistence."""
        return {"theme": self._theme_name, "accent": self._accent_override or ""}
