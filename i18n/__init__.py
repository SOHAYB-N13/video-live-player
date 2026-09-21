"""Localization for the entire application.

Usage
-----
Import the short alias and call it wherever a string is about to be shown::

    from LiveStreamer.i18n import t

    button.setText(t("control.play"))
    label.setText(t("message.screenshot_saved", name=path.name))

Widgets that hold text implement ``retranslate()`` and are re-read by
:func:`LiveStreamer.ui.widgets.common.refresh_language` when the user picks another
language — the same walk-the-widget-tree mechanism the theme system already uses, so live
switching needs no restart and no dialog rebuild.

Layout direction is exposed as a plain string (:func:`direction`) because this package is
deliberately Qt-free; the UI layer turns it into ``Qt.LayoutDirection``.
"""

from __future__ import annotations

from LiveStreamer.i18n.catalog import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    RTL_LANGUAGES,
    TRANSLATOR,
    Translator,
    available_languages,
    direction,
    get_language,
    has_key,
    is_rtl,
    iter_keys,
    language_label,
    normalise_language,
    set_language,
    subscribe,
    t,
    translate,
    unsubscribe,
)

__all__ = [
    "DEFAULT_LANGUAGE",
    "LANGUAGES",
    "RTL_LANGUAGES",
    "TRANSLATOR",
    "Translator",
    "available_languages",
    "direction",
    "get_language",
    "has_key",
    "is_rtl",
    "iter_keys",
    "language_label",
    "normalise_language",
    "set_language",
    "subscribe",
    "t",
    "translate",
    "unsubscribe",
]
