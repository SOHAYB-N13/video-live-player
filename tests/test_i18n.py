"""Tests for the localisation catalogues.

The interface ships in eight languages, and a language is only "supported" when it is
complete.  These tests are what make that claim checkable: they compare every catalogue
against the English source of truth and fail on a missing key, an extra key, a placeholder
that drifted, an empty value, an untranslated copy-paste, or mojibake.

They also pin the two properties the UI layer depends on — that the language list and the
right-to-left flags are what the widgets assume, and that a placeholder always substitutes
without raising.
"""

from __future__ import annotations

import re

import pytest

from LiveStreamer.i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    RTL_LANGUAGES,
    available_languages,
    direction,
    get_language,
    is_rtl,
    iter_keys,
    language_label,
    normalise_language,
    set_language,
    t,
)
from LiveStreamer.i18n.catalog import TRANSLATOR

#: The eight languages the interface offers, in the order the header lists them.
EXPECTED_LANGUAGES = ("en", "fa", "ar", "tr", "de", "fr", "es", "ru")

#: ``{name}`` placeholders, as understood by ``str.format``.
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")

#: Markers that must never survive into a shipped string.
UNFINISHED = ("TODO", "FIXME", "XXX", "TBD", "PLACEHOLDER", "TRANSLATE")

#: A UTF-8 byte pair read back as Latin-1 — the signature of a mis-decoded file
#: (``"é"`` becoming ``"Ã©"``).  Safe for Turkish and Cyrillic: their accented letters sit
#: above U+00FF, so they cannot be mistaken for the continuation byte of a mangled pair.
MOJIBAKE = re.compile(r"[\u00c0-\u00ff][\u0080-\u00bf]")


@pytest.fixture(autouse=True)
def restore_language():
    """Leave the process-wide translator as it was found."""
    original = get_language()
    yield
    TRANSLATOR.set_language(original)


def catalogs() -> dict[str, dict[str, str]]:
    """Every catalogue, loaded once per test."""
    return {code: TRANSLATOR.catalog(code) for code in EXPECTED_LANGUAGES}


def placeholders(text: str) -> set[str]:
    """The set of ``{name}`` placeholders in *text*."""
    return set(PLACEHOLDER.findall(text))


# ======================================================================================
# Catalogue shape
# ======================================================================================
def test_the_eight_languages_are_offered() -> None:
    assert available_languages() == EXPECTED_LANGUAGES
    assert tuple(code for code, _ in LANGUAGES) == EXPECTED_LANGUAGES


def test_every_language_loads_a_non_empty_catalog() -> None:
    for code, catalog in catalogs().items():
        assert catalog, f"{code} has no translations"


def test_key_sets_are_identical_across_languages() -> None:
    """A half-translated language must not be able to ship."""
    reference = set(catalogs()[DEFAULT_LANGUAGE])
    assert reference, "the English catalog is empty"

    problems: list[str] = []
    for code, catalog in catalogs().items():
        if code == DEFAULT_LANGUAGE:
            continue
        missing = sorted(reference - set(catalog))
        extra = sorted(set(catalog) - reference)
        if missing:
            problems.append(f"{code}: {len(missing)} missing, e.g. {missing[:5]}")
        if extra:
            problems.append(f"{code}: {len(extra)} unknown, e.g. {extra[:5]}")
    assert not problems, "catalog key sets differ:\n  " + "\n  ".join(problems)


def test_placeholders_match_english_exactly() -> None:
    """A translator may reorder placeholders, but never rename or drop one."""
    english = catalogs()[DEFAULT_LANGUAGE]
    problems: list[str] = []
    for code, catalog in catalogs().items():
        if code == DEFAULT_LANGUAGE:
            continue
        for key, source in english.items():
            expected = placeholders(source)
            actual = placeholders(catalog.get(key, ""))
            if expected != actual:
                problems.append(
                    f"{code}.{key}: expected {sorted(expected)}, got {sorted(actual)}"
                )
    assert not problems, "placeholder drift:\n  " + "\n  ".join(problems[:20])


def test_no_value_is_empty_or_blank() -> None:
    for code, catalog in catalogs().items():
        blanks = sorted(key for key, value in catalog.items() if not value.strip())
        assert not blanks, f"{code} has blank values: {blanks[:10]}"


def test_no_value_is_the_key_itself() -> None:
    """A value equal to its key means the string was never translated."""
    for code, catalog in catalogs().items():
        echoed = sorted(key for key, value in catalog.items() if value.strip() == key)
        assert not echoed, f"{code} echoes its own keys: {echoed[:10]}"


def test_no_unfinished_markers() -> None:
    for code, catalog in catalogs().items():
        for key, value in catalog.items():
            for marker in UNFINISHED:
                assert marker not in value, f"{code}.{key} still says {marker!r}"


def test_no_mojibake() -> None:
    for code, catalog in catalogs().items():
        for key, value in catalog.items():
            match = MOJIBAKE.search(value)
            assert match is None, (
                f"{code}.{key} looks mis-decoded near {match.group(0)!r}: {value!r}"
            )


def test_no_stray_escape_sequences() -> None:
    """A quoting slip once produced values ending in a literal backslash-quote."""
    for code, catalog in catalogs().items():
        for key, value in catalog.items():
            assert '\\"' not in value, f"{code}.{key} contains a stray escaped quote"
            assert not value.endswith("\\"), f"{code}.{key} ends with a backslash"


def test_no_trailing_whitespace() -> None:
    """Padding belongs in the layout, not smuggled into the string.

    A *leading* space is legitimate — several keys are sentence fragments that are
    concatenated onto a message (``subtitle.notice.converted``, ``info.muted_suffix``) and
    need to bring their own separator.  A trailing space never is.
    """
    for code, catalog in catalogs().items():
        for key, value in catalog.items():
            assert value == value.rstrip(), f"{code}.{key} has trailing space: {value!r}"


# ======================================================================================
# Translation quality
# ======================================================================================
#: Values that are not worth translating: URLs, bare placeholders, acronyms, and
#: single-token identifiers.  German and French legitimately share cognates with English
#: ("Normal", "Position", "Audio", "Codec", "Version"), so a per-value comparison would
#: produce false alarms; the test below therefore works on a ratio over the values that
#: genuinely carry prose.
def looks_translatable(value: str) -> bool:
    """Whether *value* is prose a translator would have had to rewrite."""
    if "://" in value or "\\" in value:
        return False
    stripped = PLACEHOLDER.sub("", value)
    if sum(1 for char in stripped if char.isalpha()) < 3:
        return False
    # An all-caps token (HTTP, RTSP, MMS, LIVE) is an acronym, not a word.
    return re.search(r"[a-z]", stripped) is not None


#: A catalogue is considered untranslated when more than this share of the prose values
#: still matches English.  German, the worst legitimate case, sits at 7.5%.
MAX_SHARED_RATIO = 0.15


def test_catalogs_are_translated_not_copied() -> None:
    """The non-English catalogues must differ from English almost everywhere.

    A catalogue that was copied from English and never translated would sit at 100%; this
    catches that without flagging the genuine cognates and technical identifiers.
    """
    english = catalogs()[DEFAULT_LANGUAGE]
    translatable = {key for key, value in english.items() if looks_translatable(value)}
    assert len(translatable) > 300, "the prose detector is broken"

    problems: list[str] = []
    for code, catalog in catalogs().items():
        if code == DEFAULT_LANGUAGE:
            continue
        shared = {
            key for key in translatable if catalog.get(key) == english.get(key)
        }
        ratio = len(shared) / len(translatable)
        if ratio > MAX_SHARED_RATIO:
            problems.append(
                f"{code}: {ratio:.0%} of prose values still match English, "
                f"e.g. {sorted(shared)[:8]}"
            )
    assert not problems, "catalogs look untranslated:\n  " + "\n  ".join(problems)


def test_english_is_the_source_of_truth() -> None:
    """English must define every key any other catalogue defines."""
    english = set(catalogs()[DEFAULT_LANGUAGE])
    for code in EXPECTED_LANGUAGES:
        if code == DEFAULT_LANGUAGE:
            continue
        assert set(catalogs()[code]) <= english


def test_language_names_are_localised() -> None:
    """The selector lists languages in the active interface language."""
    for code in EXPECTED_LANGUAGES:
        catalog = TRANSLATOR.catalog(code)
        for target in EXPECTED_LANGUAGES:
            assert f"language.{target}" in catalog, f"{code} is missing language.{target}"

    set_language("ru")
    assert language_label("en") == "Английский"
    set_language("fa")
    assert language_label("de") == "آلمانی"
    set_language("en")
    assert language_label("fa") == "Persian"


def test_language_label_degrades_gracefully() -> None:
    assert language_label("") == ""
    assert language_label("zz") == "zz"
    assert language_label("FA") == language_label("fa")


# ======================================================================================
# Resolution behaviour
# ======================================================================================
def test_placeholders_always_substitute() -> None:
    """Every key's placeholders must be fillable without raising or leaving braces."""
    for code in EXPECTED_LANGUAGES:
        set_language(code)
        catalog = TRANSLATOR.catalog(code)
        for key, value in catalog.items():
            names = placeholders(value)
            if not names:
                continue
            rendered = t(key, **{name: "X" for name in names})
            assert "{" not in rendered and "}" not in rendered, (
                f"{code}.{key} left braces behind: {rendered!r}"
            )


def test_unknown_placeholder_is_survivable() -> None:
    """Passing the wrong keyword must not raise in the middle of a repaint."""
    set_language("de")
    assert isinstance(t("message.screenshot_saved", wrong="x"), str)


def test_a_missing_key_falls_back_to_english() -> None:
    """A catalogue that lacks a key shows the English text, never a raw key."""
    catalog = TRANSLATOR.catalog("de")
    sentinel = "__i18n_test_sentinel__"
    catalog[sentinel] = catalog["control.play"]
    del catalog["control.play"]
    try:
        set_language("de")
        assert t("control.play") == TRANSLATOR.catalog(DEFAULT_LANGUAGE)["control.play"]
    finally:
        catalog["control.play"] = catalog.pop(sentinel)


def test_switching_language_changes_the_text() -> None:
    set_language("en")
    english = t("control.play")
    set_language("de")
    german = t("control.play")
    set_language("ru")
    russian = t("control.play")

    assert len({english, german, russian}) == 3
    assert english.startswith("Play")


def test_set_language_reports_whether_it_changed() -> None:
    set_language("en")
    assert TRANSLATOR.set_language("en") is False
    assert TRANSLATOR.set_language("fr") is True


def test_unknown_language_falls_back_to_the_default() -> None:
    TRANSLATOR.set_language("fr")
    TRANSLATOR.set_language("kl")  # Greenlandic: not offered
    assert get_language() == DEFAULT_LANGUAGE


def test_normalise_language_handles_region_tags() -> None:
    assert normalise_language("FA") == "fa"
    assert normalise_language("fa-IR") == "fa"
    assert normalise_language(" pt_BR ") == "pt"
    assert normalise_language(None) == ""
    assert normalise_language("") == ""


# ======================================================================================
# Direction
# ======================================================================================
def test_rtl_flags_match_the_shipped_languages() -> None:
    assert is_rtl("fa") and is_rtl("ar")
    for code in ("en", "tr", "de", "fr", "es", "ru"):
        assert not is_rtl(code), f"{code} must not be treated as right-to-left"


def test_direction_returns_a_plain_string() -> None:
    """The UI layer turns this into a Qt enum, so the engine stays Qt-free."""
    assert direction("fa") == "rtl"
    assert direction("ar") == "rtl"
    assert direction("en") == "ltr"
    assert direction("ru") == "ltr"
    assert RTL_LANGUAGES >= {"fa", "ar"}


def test_subscribers_are_notified_once_per_change() -> None:
    seen: list[str] = []
    TRANSLATOR.subscribe(seen.append)
    try:
        set_language("en")
        set_language("es")
        set_language("es")
        set_language("ru")
    finally:
        TRANSLATOR.unsubscribe(seen.append)
    assert seen == ["es", "ru"]


# ======================================================================================
# Key coverage
# ======================================================================================
def test_catalog_is_substantial() -> None:
    """A guard against a catalogue being truncated by a bad merge."""
    assert len(list(iter_keys(DEFAULT_LANGUAGE))) >= 400


def test_critical_areas_are_present() -> None:
    """Every area the interface surfaces must be represented."""
    keys = set(iter_keys(DEFAULT_LANGUAGE))
    for prefix in (
        "app.",
        "window.",
        "language.",
        "language_name.",
        "url_bar.",
        "control.",
        "status.",
        "info.",
        "empty_state.",
        "toast.",
        "subtitle_menu.",
        "subtitle.notice.",
        "settings.",
        "about.",
        "error_dialog.",
        "message.",
        "validation.",
        "error.",
        "engine.unavailable.",
        "track.",
        "preset.",
        "watchdog.",
    ):
        assert any(key.startswith(prefix) for key in keys), f"no keys under {prefix!r}"
