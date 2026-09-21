"""Tests for Persian/Arabic script support: shaping, bidi reordering and encoding detection."""

from __future__ import annotations

import pytest

from LiveStreamer.subtitles.rtl import (
    contains_arabic,
    detect_encoding,
    is_rtl_text,
    prepare_for_renderer,
    reorder_bidi,
    shape_arabic,
    strip_diacritics,
    to_persian_characters,
    transcode_to_utf8,
)

# Persian/Arabic sample words used across the tests.
SALAM = "\u0633\u0644\u0627\u0645"          # سلام  - has a mandatory lam-alef ligature
DOOSTAM = "\u062f\u0648\u0633\u062a\u0645"   # دوستم
GOL = "\u06af\u0644"                         # گل    - Persian gaf
PERSIAN_LETTERS = "\u067e\u0698\u0686\u06af\u06a9\u06cc"  # پژچگکی
LESSON_12 = "\u062f\u0631\u0633 12 \u0635\u0641\u062d\u0647"  # درس 12 صفحه

#: Text that Windows-1256 can actually represent.
#:
#: This is a real constraint, not a test artefact: cp1256 has no code point for the Persian
#: yeh ``ی`` (U+06CC) or keheh ``ک`` (U+06A9), so a genuine Persian subtitle file saved in
#: that encoding necessarily uses the Arabic look-alikes ``ي`` and ``ك``.  Repairing that is
#: exactly what :func:`to_persian_characters` is for.
CP1256_TEXT = "\u0633\u0644\u0627\u0645 \u062f\u0648\u0633\u062a\u0645 \u067e\u0698\u0686\u06af"


def _codes(text: str) -> str:
    """Render a string as space-separated hex code points, for readable assertions."""
    return " ".join(f"{ord(ch):04X}" for ch in text)


# --------------------------------------------------------------------------------------
# Shaping
# --------------------------------------------------------------------------------------
class TestArabicShaping:
    def test_lam_alef_ligature_is_formed(self) -> None:
        # "سلام" must collapse from four code points to three: the lam and the alef are
        # replaced by the mandatory ligature.
        shaped = shape_arabic(SALAM)
        assert len(shaped) == 3
        assert ord(shaped[1]) == 0xFEFC  # lam-alef, final form

    def test_initial_form_selected(self) -> None:
        # First letter of "سلام": seen takes its initial form because lam follows.
        assert ord(shape_arabic(SALAM)[0]) == 0xFEB3

    def test_final_form_for_last_connector(self) -> None:
        # "گل": gaf is initial (lam follows), lam is final (gaf precedes).
        shaped = shape_arabic(GOL)
        assert [ord(ch) for ch in shaped] == [0xFB94, 0xFEDE]

    def test_right_joining_letter_does_not_connect_forward(self) -> None:
        # "اب": alef is right-joining, so it cannot connect to the following beh. The beh
        # must therefore take its isolated form, and the alef its isolated form too.
        shaped = shape_arabic("\u0627\u0628")
        assert [ord(ch) for ch in shaped] == [0xFE8D, 0xFE8F]

    def test_right_joining_letter_takes_final_form_after_a_connector(self) -> None:
        # "با": beh connects forward, so the alef takes its final form (0xFE8E).
        shaped = shape_arabic("\u0628\u0627")
        assert [ord(ch) for ch in shaped] == [0xFE91, 0xFE8E]

    def test_persian_specific_letters_are_shaped(self) -> None:
        # These live in Arabic Presentation Forms-A and are missed by naive implementations.
        shaped = shape_arabic(PERSIAN_LETTERS)
        for char in shaped:
            code = ord(char)
            assert 0xFB50 <= code <= 0xFDFF, f"{char!r} ({code:04X}) was not shaped"

    def test_persian_peh_takes_initial_form(self) -> None:
        # "پژ": peh is dual-joining and takes an initial form (0xFB58).
        shaped = shape_arabic("\u067e\u0698")
        assert ord(shaped[0]) == 0xFB58

    def test_isolated_form_when_surrounded_by_non_joining(self) -> None:
        # A lone letter between Latin words cannot connect to anything.
        shaped = shape_arabic("a \u0628 a")
        assert "\uFE8F" in shaped  # beh isolated form

    def test_diacritics_do_not_break_joining(self) -> None:
        # "بَ" + "ا": the fatha must be transparent for joining purposes.
        with_diacritic = shape_arabic("\u0628\u064e\u0627")
        # beh still connects forward to the alef, so it is initial (0xFE91).
        assert ord(with_diacritic[0]) == 0xFE91
        assert "\u064e" in with_diacritic  # the fatha survives

    def test_latin_text_is_untouched(self) -> None:
        assert shape_arabic("Hello world 123") == "Hello world 123"

    def test_mixed_text_preserves_latin(self) -> None:
        shaped = shape_arabic(f"Hello {SALAM} world")
        assert shaped.startswith("Hello ")
        assert shaped.endswith(" world")

    def test_empty_string(self) -> None:
        assert shape_arabic("") == ""

    def test_returns_string_not_bytes(self) -> None:
        assert isinstance(shape_arabic(SALAM), str)


# --------------------------------------------------------------------------------------
# Bidirectional reordering
# --------------------------------------------------------------------------------------
class TestBidiReordering:
    def test_latin_only_is_unchanged(self) -> None:
        assert reorder_bidi("hello world") == "hello world"

    def test_persian_only_is_reversed(self) -> None:
        assert reorder_bidi(SALAM) == SALAM[::-1]

    def test_latin_run_keeps_internal_order(self) -> None:
        # The Latin word must remain readable, and move to the left of the Persian text.
        assert reorder_bidi(f"{SALAM} ABC") == "ABC " + SALAM[::-1]

    def test_numbers_are_not_reversed(self) -> None:
        # The single most common RTL bug: "12" must not become "21".
        result = reorder_bidi(LESSON_12)
        assert "12" in result
        assert "21" not in result

    def test_numbers_keep_position_between_words(self) -> None:
        result = reorder_bidi(LESSON_12)
        # Visual order: reversed("صفحه") + " " + "12" + " " + reversed("درس")
        assert result == "\u0647\u062d\u0641\u0635 12 \u0633\u0631\u062f"

    def test_file_path_is_preserved(self) -> None:
        result = reorder_bidi("\u0641\u0627\u06cc\u0644: C:/media/video.mp4")
        assert "C:/media/video.mp4" in result

    def test_punctuation_follows_its_word(self) -> None:
        result = reorder_bidi("\u0633\u0644\u0627\u0645\u060c \u062f\u0646\u06cc\u0627!")
        # The exclamation mark terminates the second word, so it ends up leftmost.
        assert result.startswith("!")

    def test_empty_string(self) -> None:
        assert reorder_bidi("") == ""

    def test_explicit_base_direction_override(self) -> None:
        # Forcing LTR leaves RTL text alone, which is what an override is for.
        assert reorder_bidi(SALAM, base_rtl=False) == SALAM


# --------------------------------------------------------------------------------------
# Direction detection
# --------------------------------------------------------------------------------------
class TestDirectionDetection:
    def test_persian_is_rtl(self) -> None:
        assert is_rtl_text(SALAM)

    def test_latin_is_ltr(self) -> None:
        assert not is_rtl_text("hello")

    def test_leading_digits_do_not_decide(self) -> None:
        # Neutral characters are skipped, so the first strong character decides.
        assert is_rtl_text(f"123 {SALAM}")
        assert not is_rtl_text("123 hello")

    def test_empty_is_ltr(self) -> None:
        assert not is_rtl_text("")

    def test_contains_arabic(self) -> None:
        assert contains_arabic(SALAM)
        assert not contains_arabic("hello")
        assert contains_arabic(f"mixed {SALAM} text")


# --------------------------------------------------------------------------------------
# Text normalisation helpers
# --------------------------------------------------------------------------------------
class TestNormalisation:
    def test_arabic_yeh_becomes_persian_yeh(self) -> None:
        assert to_persian_characters("\u064a") == "\u06cc"

    def test_arabic_kaf_becomes_keheh(self) -> None:
        assert to_persian_characters("\u0643") == "\u06a9"

    def test_strip_diacritics(self) -> None:
        assert strip_diacritics("\u0628\u064e") == "\u0628"

    def test_prepare_without_flags_is_identity(self) -> None:
        # The conservative default: modern libVLC shapes and reorders on its own.
        assert prepare_for_renderer(SALAM) == SALAM

    def test_prepare_with_shaping(self) -> None:
        assert prepare_for_renderer(SALAM, shape=True) != SALAM

    def test_prepare_with_reordering(self) -> None:
        assert prepare_for_renderer(SALAM, reorder=True) == SALAM[::-1]

    def test_prepare_latin_unaffected_by_flags(self) -> None:
        assert prepare_for_renderer("hello", shape=True, reorder=True) == "hello"


# --------------------------------------------------------------------------------------
# Encoding detection
# --------------------------------------------------------------------------------------
class TestEncodingDetection:
    def test_utf8_detected(self) -> None:
        detection = detect_encoding(SALAM.encode("utf-8"))
        assert detection.encoding == "utf-8"
        assert detection.is_utf8
        assert detection.confidence > 0.9

    def test_ascii_detected_as_utf8(self) -> None:
        detection = detect_encoding(b"1\n00:00:01,000 --> 00:00:02,000\nHello\n")
        assert detection.is_utf8

    def test_utf8_bom_detected(self) -> None:
        detection = detect_encoding(b"\xef\xbb\xbf" + SALAM.encode("utf-8"))
        assert detection.has_bom
        assert detection.is_utf8

    def test_utf16_bom_detected(self) -> None:
        detection = detect_encoding(SALAM.encode("utf-16"))
        assert detection.encoding.startswith("utf-16")

    def test_windows_1256_detected(self) -> None:
        detection = detect_encoding(CP1256_TEXT.encode("cp1256"))
        assert detection.encoding == "cp1256"
        assert not detection.is_utf8

    def test_windows_1256_confidence_is_high(self) -> None:
        detection = detect_encoding(CP1256_TEXT.encode("cp1256"))
        assert detection.confidence > 0.7

    def test_iso_8859_6_detected(self) -> None:
        # ISO-8859-6 cannot represent the Persian-specific letters, so use plain Arabic.
        data = (SALAM + " " + DOOSTAM).encode("iso-8859-6")
        detection = detect_encoding(data)
        assert detection.encoding in ("iso-8859-6", "cp1256")

    def test_empty_input(self) -> None:
        detection = detect_encoding(b"")
        assert detection.is_utf8


class TestTranscoding:
    def test_utf8_passthrough(self) -> None:
        text, detection = transcode_to_utf8(SALAM.encode("utf-8"))
        assert text == SALAM
        assert detection.is_utf8

    def test_windows_1256_repaired(self) -> None:
        text, detection = transcode_to_utf8(SALAM.encode("cp1256"))
        assert text == SALAM
        assert detection.encoding == "cp1256"

    def test_bom_is_stripped(self) -> None:
        text, _ = transcode_to_utf8(b"\xef\xbb\xbf" + SALAM.encode("utf-8"))
        assert not text.startswith("\ufeff")
        assert text == SALAM

    def test_line_endings_normalised(self) -> None:
        text, _ = transcode_to_utf8(b"a\r\nb\rc\nd")
        assert text == "a\nb\nc\nd"

    def test_explicit_encoding_override(self) -> None:
        text, detection = transcode_to_utf8(SALAM.encode("cp1256"), encoding="cp1256")
        assert text == SALAM
        assert detection.encoding == "cp1256"

    def test_reads_from_path(self, tmp_path) -> None:
        path = tmp_path / "sample.srt"
        path.write_bytes((SALAM + "\n").encode("cp1256"))
        text, detection = transcode_to_utf8(path)
        assert SALAM in text
        assert detection.encoding == "cp1256"


# --------------------------------------------------------------------------------------
# The requirement: no broken, separated or reversed Persian
# --------------------------------------------------------------------------------------
class TestPersianRequirements:
    """Direct assertions against the brief's acceptance criteria for Persian subtitles."""

    def test_no_isolated_letters_in_a_connected_word(self) -> None:
        # After shaping, every letter of "دوستم" that should connect must be a presentation
        # form, not a base letter — an unshaped base letter is exactly what "broken letters"
        # means to a reader.
        shaped = shape_arabic(DOOSTAM)
        base_letters = [ch for ch in shaped if 0x0620 <= ord(ch) <= 0x06FF]
        assert not base_letters, f"unshaped base letters remain: {_codes(''.join(base_letters))}"

    def test_persian_specific_letters_render_connected(self) -> None:
        shaped = shape_arabic(PERSIAN_LETTERS)
        assert all(0xFB50 <= ord(ch) <= 0xFDFF for ch in shaped)

    def test_digits_are_not_reversed(self) -> None:
        assert "12" in reorder_bidi(LESSON_12)

    def test_round_trip_through_utf8_is_lossless(self) -> None:
        # Transcoding must never mangle the characters it is meant to repair.
        text, _ = transcode_to_utf8(CP1256_TEXT.encode("cp1256"))
        assert text == CP1256_TEXT

    def test_cp1256_forces_arabic_lookalikes_then_normalised(self) -> None:
        # A real Persian file saved as cp1256 stores the Arabic yeh, because cp1256 has no
        # code point for the Persian one. Reading it and normalising must yield the Persian
        # characters the reader expects.
        legacy = "\u064a"  # Arabic yeh, the only form cp1256 can hold
        text, _ = transcode_to_utf8(legacy.encode("cp1256"))
        assert text == "\u064a"
        assert to_persian_characters(text) == "\u06cc"

    @pytest.mark.parametrize(
        "letter,expected_isolated",
        [
            ("\u067e", 0xFB56),  # پ peh
            ("\u0686", 0xFB7A),  # چ tcheh
            ("\u0698", 0xFB8A),  # ژ jeh
            ("\u06af", 0xFB92),  # گ gaf
            ("\u06a9", 0xFB8E),  # ک keheh
            ("\u06cc", 0xFBFC),  # ی farsi yeh
        ],
    )
    def test_each_persian_letter_has_an_isolated_form(
        self, letter: str, expected_isolated: int
    ) -> None:
        # A lone letter must map to its isolated presentation form.
        shaped = shape_arabic(f" {letter} ")
        assert ord(shaped.strip()) == expected_isolated
