"""Theming: palettes, the QSS template and the manager that applies them.

The design is one template plus one palette per theme, rather than a separate complete
stylesheet per theme.  ``base.qss`` contains ``@token@`` placeholders and
:class:`~LiveStreamer.ui.themes.theme_manager.ThemeManager` substitutes them from the active
:class:`~LiveStreamer.ui.themes.palettes.Palette`.

The reason is maintainability: a new theme is a ~40-line palette instead of a 700-line
stylesheet that has to be kept in sync with every other one, and a token a theme forgets to
define is impossible because the palette dataclass requires all of them.
"""

from LiveStreamer.ui.themes.palettes import (
    DARK,
    LIGHT,
    MIDNIGHT,
    PALETTES,
    TOKEN_ORDER,
    Palette,
    palette_for,
)
from LiveStreamer.ui.themes.theme_manager import ThemeManager, available_themes

__all__ = [
    "Palette",
    "PALETTES",
    "DARK",
    "MIDNIGHT",
    "LIGHT",
    "TOKEN_ORDER",
    "palette_for",
    "ThemeManager",
    "available_themes",
]
