"""The localization engine: one catalog per language, one process-wide translator.

Why a hand-rolled catalog instead of Qt's ``.ts``/``.qm``
-------------------------------------------------------
The application already has a theme system that reaches *every* layer (see
:mod:`LiveStreamer.ui.themes`), and the player, service and subtitle layers are
deliberately Qt-free so they can be driven and tested without a display.  Qt's translation
machinery would have forced a ``QTranslator`` plus ``QCoreApplication`` into those layers,
and it resolves strings at ``retranslateUi`` time rather than on demand — which makes live
language switching, the hard requirement here, awkward.

Instead: a **flat, dotted key namespace** and a plain Python dictionary per language.  Every
string is looked up when it is about to be shown, so switching language is simply "set the
code and tell the widgets to re-read their strings".  No Qt dependency, no build step, no
``lrelease``, and the whole catalog is diffable and testable.

Contract
--------
* :func:`t` is the only way UI code obtains text.
* Keys are ``area.thing`` (``control.play``, ``settings.page.network``) — flat, never nested.
* ``{name}`` placeholders are filled by keyword through :meth:`str.format`.
* A missing key falls back to English and is logged once; it never renders a raw key such
  as ``player.play`` in the interface.
"""

from __future__ import annotations

import importlib
import logging
import threading
from collections.abc import Callable, Iterator

__all__ = [
    "DEFAULT_LANGUAGE",
    "LANGUAGES",
    "RTL_LANGUAGES",
    "Translator",
    "available_languages",
    "direction",
    "get_language",
    "is_rtl",
    "iter_keys",
    "language_label",
    "set_language",
    "subscribe",
    "t",
    "translate",
    "unsubscribe",
]

logger = logging.getLogger(__name__)


#: The language whose catalog is the source of truth and the fallback for every other one.
DEFAULT_LANGUAGE = "en"

#: The languages offered in the header selector, as ``(code, native label)``.  The label is
#: written in the language itself, which is the convention that lets a user find their own
#: language without already reading the current one.
LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("fa", "فارسی"),
    ("ar", "العربية"),
    ("tr", "Türkçe"),
    ("de", "Deutsch"),
    ("fr", "Français"),
    ("es", "Español"),
    ("ru", "Русский"),
)

#: Languages written right-to-left.  Used to flip the interface direction and to decide
#: which widgets must be pinned back to left-to-right (URLs, timecodes, numeric readouts).
RTL_LANGUAGES = frozenset({"fa", "ar", "he", "ur", "ps", "sd", "ug", "yi"})

_LABELS: dict[str, str] = dict(LANGUAGES)


# --------------------------------------------------------------------------------------
# Small pure helpers
# --------------------------------------------------------------------------------------
def normalise_language(code: str | None) -> str:
    """Reduce an arbitrary tag (``"FA"``, ``"fa-IR"``, ``" fa "``) to a bare lower-case code."""
    if not code:
        return ""
    return str(code).strip().lower().replace("_", "-").split("-")[0]


def available_languages() -> tuple[str, ...]:
    """Every language code the interface can be displayed in."""
    return tuple(code for code, _ in LANGUAGES)


def language_label(code: str) -> str:
    """The name of *code* in the active interface language.

    See :meth:`Translator.language_label`; this wrapper exists so the selector can call it
    without importing the translator singleton.
    """
    return TRANSLATOR.language_label(code)


def is_rtl(code: str | None) -> bool:
    """Whether *code* is written right-to-left."""
    return normalise_language(code) in RTL_LANGUAGES


def direction(code: str | None) -> str:
    """``"rtl"`` or ``"ltr"`` for *code* — a plain string so this module stays Qt-free."""
    return "rtl" if is_rtl(code) else "ltr"


# --------------------------------------------------------------------------------------
# Translator
# --------------------------------------------------------------------------------------
class Translator:
    """Holds the active language, its catalog and the list of interested observers.

    Thread-safe: the engine and the watchdog publish user-visible notices from worker
    threads, and they must be able to call :func:`t` at any moment.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._language = DEFAULT_LANGUAGE
        self._catalogs: dict[str, dict[str, str]] = {}
        self._observers: list[Callable[[str], None]] = []
        #: Keys already reported as missing, so the log carries each one exactly once.
        self._reported: set[str] = set()

    # -- Language ------------------------------------------------------------------
    @property
    def language(self) -> str:
        """The active language code."""
        with self._lock:
            return self._language

    def set_language(self, code: str | None) -> bool:
        """Switch the active language and notify every observer.

        Returns ``True`` when the language actually changed, so the caller can skip the
        retranslation walk when the user re-picked the current language.
        """
        target = normalise_language(code)
        if target not in _LABELS:
            logger.debug("unknown language %r, keeping %s", code, self._language)
            target = DEFAULT_LANGUAGE
        with self._lock:
            if target == self._language:
                return False
            self._language = target
            observers = list(self._observers)
        for callback in observers:
            try:
                callback(target)
            except Exception:  # noqa: BLE001 - one bad observer must not stop the switch
                logger.exception("language observer failed for %s", target)
        logger.info("interface language changed to %s", target)
        return True

    # -- Catalogs ------------------------------------------------------------------
    def catalog(self, code: str) -> dict[str, str]:
        """Load and cache the catalog for *code*, falling back to English."""
        target = normalise_language(code) or DEFAULT_LANGUAGE
        with self._lock:
            cached = self._catalogs.get(target)
        if cached is not None:
            return cached

        loaded = _load_catalog(target)
        if loaded is None and target != DEFAULT_LANGUAGE:
            logger.warning("no catalog for %r, falling back to %s", target, DEFAULT_LANGUAGE)
            loaded = _load_catalog(DEFAULT_LANGUAGE) or {}
        loaded = loaded or {}
        with self._lock:
            self._catalogs[target] = loaded
        return loaded

    # -- Translation ---------------------------------------------------------------
    def language_label(self, code: str) -> str:
        """The name of *code* in the active interface language.

        The selector is translated like any other piece of chrome — a Russian interface
        lists ``Английский``, not ``English``.  When a catalog has no entry the language's
        own endonym is used instead, so the list stays readable even if a translation is
        incomplete, and an unknown code degrades to the code itself.
        """
        target = normalise_language(code)
        if not target:
            return str(code or "")
        key = f"language.{target}"
        text = self.catalog(self.language).get(key)
        if text is None:
            text = self.catalog(DEFAULT_LANGUAGE).get(key)
        return text or _LABELS.get(target, str(code or ""))

    def has_key(self, key: str, code: str | None = None) -> bool:
        """Whether *key* is defined, in *code* or in the active language.

        Needed by the few places that build a key from data — the theme and log-level
        combos — so a value without a translation degrades to readable literal text
        instead of showing a raw key.
        """
        return key in self.catalog(code or self.language)

    def translate(self, key: str, /, **values: object) -> str:
        """Return *key* in the active language, with *values* substituted.

        Resolution order: active language → English → the key itself (logged once).  The
        last step exists only so a typo can never crash the interface; a missing key is a
        bug, and the tests assert that none exist.
        """
        text = self.catalog(self.language).get(key)
        if text is None:
            text = self.catalog(DEFAULT_LANGUAGE).get(key)
        if text is None:
            self._report_missing(key)
            return key
        if not values:
            return text
        try:
            return text.format(**values)
        except (KeyError, IndexError, ValueError):
            logger.warning("malformed placeholder in %r (%r)", key, text, exc_info=True)
            return text

    def _report_missing(self, key: str) -> None:
        with self._lock:
            if key in self._reported:
                return
            self._reported.add(key)
        logger.warning("missing translation key %r", key)

    # -- Observers -----------------------------------------------------------------
    def subscribe(self, callback: Callable[[str], None]) -> None:
        """Register *callback* to be called with the new code on every language change."""
        with self._lock:
            if callback not in self._observers:
                self._observers.append(callback)

    def unsubscribe(self, callback: Callable[[str], None]) -> None:
        """Remove a previously registered observer."""
        with self._lock:
            try:
                self._observers.remove(callback)
            except ValueError:
                pass


def _load_catalog(code: str) -> dict[str, str] | None:
    """Import ``LiveStreamer.i18n.locales.<code>`` and return its ``TRANSLATIONS`` map."""
    try:
        module = importlib.import_module(f"LiveStreamer.i18n.locales.{code}")
    except ImportError:
        logger.debug("catalog module for %r could not be imported", code, exc_info=True)
        return None
    translations = getattr(module, "TRANSLATIONS", None)
    if not isinstance(translations, dict):
        logger.error("catalog for %r has no TRANSLATIONS mapping", code)
        return None
    return {str(key): str(value) for key, value in translations.items()}


#: The single translator every module talks to.
TRANSLATOR = Translator()


# --------------------------------------------------------------------------------------
# Module-level API
# --------------------------------------------------------------------------------------
def translate(key: str, /, **values: object) -> str:
    """Translate *key* in the active language.  See :meth:`Translator.translate`."""
    return TRANSLATOR.translate(key, **values)


def has_key(key: str, code: str | None = None) -> bool:
    """Whether *key* is defined.  See :meth:`Translator.has_key`."""
    return TRANSLATOR.has_key(key, code)


#: The short alias used throughout the UI code.
t = translate


def get_language() -> str:
    """The active language code."""
    return TRANSLATOR.language


def set_language(code: str | None) -> bool:
    """Switch the active language.  Returns ``True`` when it changed."""
    return TRANSLATOR.set_language(code)


def subscribe(callback: Callable[[str], None]) -> None:
    """Observe language changes."""
    TRANSLATOR.subscribe(callback)


def unsubscribe(callback: Callable[[str], None]) -> None:
    """Stop observing language changes."""
    TRANSLATOR.unsubscribe(callback)


def iter_keys(code: str) -> Iterator[str]:
    """Every key defined by *code*'s catalog, for the completeness test."""
    return iter(TRANSLATOR.catalog(code))
