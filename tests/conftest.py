"""Shared pytest fixtures.

The GUI test modules all need the same thing: one ``QApplication`` for the session, with the
theme installed so widgets that paint from the palette render their real colours.  Qt allows
exactly one application per process, so the fixture is module-scoped and reuses whatever is
already running.
"""

from __future__ import annotations

import sys

import pytest
from PySide6.QtWidgets import QApplication

from LiveStreamer.ui.themes.theme_manager import ThemeManager


@pytest.fixture(scope="module")
def qt_app():
    """One QApplication for the whole module; widgets are never shown on screen."""
    app = QApplication.instance() or QApplication(sys.argv[:1])
    # The widgets paint with the theme palette, so install it once.
    ThemeManager().apply("dark")
    yield app
