"""Tests for theme selection.

The settings model stores the theme as a :class:`~LiveStreamer.config.settings.ThemeName`
member.  ``ThemeName`` mixes in ``str`` without overriding ``__str__``, so ``str(member)``
yields ``"ThemeName.LIGHT"`` rather than ``"light"`` — a value no palette is keyed by.  The
lookup used to swallow that silently and return the dark palette, which made the theme
selector in the settings dialog appear to work while changing nothing.  These tests pin the
behaviour down so it cannot come back.
"""

from __future__ import annotations

import pytest

from LiveStreamer.config.settings import ThemeName
from LiveStreamer.ui.themes import PALETTES, available_themes, palette_for
from LiveStreamer.ui.themes.palettes import theme_id
from LiveStreamer.ui.themes.theme_manager import ThemeManager

ALL_THEMES = list(ThemeName)


# --------------------------------------------------------------------------------------
# theme_id
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize("member", ALL_THEMES)
def test_theme_id_unwraps_an_enum_member(member: ThemeName) -> None:
    assert theme_id(member) == member.value


def test_theme_id_leaves_a_plain_name_alone() -> None:
    assert theme_id("light") == "light"
    assert theme_id("LIGHT") == "light"


def test_str_of_the_enum_is_not_the_name() -> None:
    # The trap itself: if this ever stops being true the rest of these tests become vacuous
    # and the indirection in ``theme_id`` can be deleted.
    assert str(ThemeName.LIGHT) != "light"


# --------------------------------------------------------------------------------------
# palette_for
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize("member", ALL_THEMES)
def test_palette_for_resolves_an_enum_member(member: ThemeName) -> None:
    assert palette_for(member) is PALETTES[member.value]


@pytest.mark.parametrize("name", available_themes())
def test_palette_for_resolves_a_plain_name(name: str) -> None:
    assert palette_for(name) is PALETTES[name]


def test_every_theme_has_a_distinct_palette() -> None:
    backgrounds = {PALETTES[name].bg_window for name in available_themes()}
    assert len(backgrounds) == len(available_themes())


def test_unknown_name_falls_back_to_dark() -> None:
    # A corrupt config value must not stop the application from starting.
    assert palette_for("does-not-exist") is PALETTES["dark"]


# --------------------------------------------------------------------------------------
# ThemeManager
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize("member", ALL_THEMES)
def test_manager_renders_the_same_sheet_for_an_enum_and_a_name(
    qt_app, member: ThemeName
) -> None:
    # ``render`` is the cheap half of ``apply`` and covers the whole lookup path, so every
    # theme can be checked here.  ``apply`` installs an application-wide stylesheet, which
    # costs several seconds, so it is exercised once below rather than once per theme.
    manager = ThemeManager()
    assert manager.render(member) == manager.render(member.value)


def test_manager_applies_the_requested_theme_from_the_settings_model(qt_app) -> None:
    """The end-to-end path: a ``ThemeName`` from the settings model must select its palette."""
    manager = ThemeManager()
    palette = manager.apply(ThemeName.LIGHT)
    assert manager.theme_name == "light"
    assert palette is PALETTES["light"]


def test_manager_stylesheet_differs_between_themes(qt_app) -> None:
    manager = ThemeManager()
    dark = manager.render(ThemeName.DARK)
    light = manager.render(ThemeName.LIGHT)
    assert dark != light
    # The light palette's window colour must actually reach the sheet.
    assert PALETTES["light"].bg_window in light
