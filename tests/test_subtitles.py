"""Tests for the subtitle subsystem: parsing, styling, track policy and Persian support."""

from __future__ import annotations

from pathlib import Path

import pytest

from LiveStreamer.config.settings import SubtitleSettings
from LiveStreamer.player.state import TrackInfo, TrackType
from LiveStreamer.subtitles.parser import (
    SubtitleFormat,
    detect_format,
    format_ass_time,
    format_srt_time,
    parse_subtitle_file,
    parse_subtitle_text,
    serialize_ass,
    serialize_srt,
)
from LiveStreamer.subtitles.styles import (
    StylePreset,
    STYLE_PRESETS,
    alignment_to_ass,
    apply_preset,
    build_ass_style,
    hex_to_ass_colour,
    hex_to_decimal_rgb,
)
from LiveStreamer.subtitles.tracks import (
    TrackCatalog,
    choose_default_subtitle,
    language_display_name,
    normalise_language,
    rank_subtitle_tracks,
)

# Persian sample text used throughout: "salam doostam" / "lesson 12 page".
PERSIAN_TEXT = "\u0633\u0644\u0627\u0645 \u062f\u0648\u0633\u062a\u0645"
PERSIAN_NUMBERS = "\u062f\u0631\u0633 12 \u0635\u0641\u062d\u0647"


# --------------------------------------------------------------------------------------
# Format detection
# --------------------------------------------------------------------------------------
class TestFormatDetection:
    def test_detects_srt_from_extension(self) -> None:
        assert detect_format("movie.srt") is SubtitleFormat.SRT

    def test_detects_ass_from_content(self) -> None:
        content = "[Script Info]\nTitle: x\n[V4+ Styles]\n"
        assert detect_format(content) is SubtitleFormat.ASS

    def test_detects_vtt_from_header(self) -> None:
        assert detect_format("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhi") is SubtitleFormat.VTT

    def test_detects_microdvd(self) -> None:
        assert detect_format("{100}{200}hello") is SubtitleFormat.MICRODVD

    def test_detects_srt_from_content(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:02,000\nhello\n"
        assert detect_format(content) is SubtitleFormat.SRT

    def test_unknown_for_garbage(self) -> None:
        assert detect_format("just some random words") is SubtitleFormat.UNKNOWN


# --------------------------------------------------------------------------------------
# Timecodes
# --------------------------------------------------------------------------------------
class TestTimecodes:
    def test_format_srt_time(self) -> None:
        assert format_srt_time(3_661_500) == "01:01:01,500"
        assert format_srt_time(0) == "00:00:00,000"

    def test_format_ass_time_uses_centiseconds(self) -> None:
        assert format_ass_time(3_661_500) == "1:01:01.50"

    def test_round_trip_srt(self) -> None:
        from LiveStreamer.subtitles.parser import _parse_srt_time

        for value in (0, 1000, 59_999, 3_600_000, 7_265_432):
            assert _parse_srt_time(format_srt_time(value)) == value

    def test_round_trip_ass(self) -> None:
        from LiveStreamer.subtitles.parser import _parse_ass_time

        for value in (0, 1000, 60_000, 3_600_000):
            assert _parse_ass_time(format_ass_time(value)) == value


# --------------------------------------------------------------------------------------
# SRT parsing
# --------------------------------------------------------------------------------------
class TestSrtParsing:
    def test_parses_basic_file(self) -> None:
        content = (
            "1\n00:00:01,000 --> 00:00:03,500\nHello\n\n"
            "2\n00:00:04,000 --> 00:00:06,000\nWorld\n"
        )
        document = parse_subtitle_text(content)
        assert len(document.cues) == 2
        assert document.cues[0].start_ms == 1000
        assert document.cues[0].end_ms == 3500
        assert document.cues[0].text == "Hello"

    def test_parses_multiline_cue_text(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:03,000\nline one\nline two\n"
        document = parse_subtitle_text(content)
        assert document.cues[0].text == "line one\nline two"

    def test_tolerates_missing_index(self) -> None:
        content = "00:00:01,000 --> 00:00:03,000\nNo index here\n"
        document = parse_subtitle_text(content)
        assert len(document.cues) == 1

    def test_tolerates_crlf(self) -> None:
        content = "1\r\n00:00:01,000 --> 00:00:03,000\r\nCRLF line\r\n"
        document = parse_subtitle_text(content)
        assert len(document.cues) == 1
        assert document.cues[0].text == "CRLF line"

    def test_tolerates_dot_millisecond_separator(self) -> None:
        content = "1\n00:00:01.250 --> 00:00:03.750\nDot separator\n"
        document = parse_subtitle_text(content)
        assert document.cues[0].start_ms == 1250

    def test_strips_markup_from_plain_text(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:02,000\n<i>Hello</i> <b>world</b>\n"
        document = parse_subtitle_text(content)
        assert document.cues[0].plain_text == "Hello world"
        assert "<i>" in document.cues[0].text  # markup preserved for rendering

    def test_skips_cues_with_empty_text(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:02,000\n\n\n2\n00:00:03,000 --> 00:00:04,000\nok\n"
        document = parse_subtitle_text(content)
        assert len(document.cues) == 1

    def test_cue_at_position(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:03,000\nA\n\n2\n00:00:05,000 --> 00:00:07,000\nB\n"
        document = parse_subtitle_text(content)
        assert document.cue_at(2000).text == "A"
        assert document.cue_at(4000) is None
        assert document.cue_at(6000).text == "B"

    def test_sorted_and_renumbered(self) -> None:
        content = "1\n00:00:09,000 --> 00:00:10,000\nlate\n\n2\n00:00:01,000 --> 00:00:02,000\nearly\n"
        document = parse_subtitle_text(content)
        assert [c.text for c in document.cues] == ["early", "late"]
        assert [c.index for c in document.cues] == [1, 2]

    def test_parses_persian_content(self) -> None:
        content = f"1\n00:00:01,000 --> 00:00:03,000\n{PERSIAN_TEXT}\n"
        document = parse_subtitle_text(content)
        assert document.cues[0].text == PERSIAN_TEXT
        assert document.uses_rtl

    def test_uses_rtl_false_for_latin(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:03,000\nHello world\n"
        assert not parse_subtitle_text(content).uses_rtl


# --------------------------------------------------------------------------------------
# WebVTT parsing
# --------------------------------------------------------------------------------------
class TestVttParsing:
    def test_parses_short_timestamps(self) -> None:
        content = "WEBVTT\n\n00:01.000 --> 00:03.000\nShort form\n"
        document = parse_subtitle_text(content)
        assert document.cues[0].start_ms == 1000
        assert document.cues[0].end_ms == 3000

    def test_ignores_note_blocks(self) -> None:
        content = "WEBVTT\n\nNOTE this is a comment\n\n00:00:01.000 --> 00:00:02.000\nReal cue\n"
        document = parse_subtitle_text(content)
        assert len(document.cues) == 1
        assert document.cues[0].text == "Real cue"

    def test_ignores_cue_settings(self) -> None:
        content = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000 align:start position:10%\nCue\n"
        document = parse_subtitle_text(content)
        assert document.cues[0].end_ms == 2000

    def test_ignores_style_blocks(self) -> None:
        content = "WEBVTT\n\nSTYLE\n::cue { color: yellow }\n\n00:00:01.000 --> 00:00:02.000\nCue\n"
        document = parse_subtitle_text(content)
        assert len(document.cues) == 1


# --------------------------------------------------------------------------------------
# ASS parsing
# --------------------------------------------------------------------------------------
ASS_SAMPLE = (
    "[Script Info]\n"
    "Title: Sample\n"
    "ScriptType: v4.00+\n"
    "PlayResX: 1920\n"
    "PlayResY: 1080\n"
    "\n"
    "[V4+ Styles]\n"
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
    "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
    "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
    "Style: Default,Tahoma,42,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,"
    "100,100,0,0,1,2.0,1.0,2,20,20,30,1\n"
    "\n"
    "[Events]\n"
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    "Dialogue: 0,0:00:01.00,0:00:04.00,Default,,0,0,0,,Text with, a comma\n"
    "Dialogue: 0,0:00:05.00,0:00:08.00,Default,,0,0,0,,First\\NSecond\n"
    "Comment: 0,0:00:09.00,0:00:10.00,Default,,0,0,0,,Should be ignored\n"
)


class TestAssParsing:
    def test_parses_styles(self) -> None:
        document = parse_subtitle_text(ASS_SAMPLE)
        assert len(document.styles) == 1
        style = document.styles[0]
        assert style.name == "Default"
        assert style.font_name == "Tahoma"
        assert style.font_size == 42
        assert style.alignment == 2

    def test_preserves_commas_in_text(self) -> None:
        # The classic ASS trap: the text field may contain commas and must not be split.
        document = parse_subtitle_text(ASS_SAMPLE)
        assert document.cues[0].text == "Text with, a comma"

    def test_converts_line_break_escape(self) -> None:
        document = parse_subtitle_text(ASS_SAMPLE)
        assert document.cues[1].text == "First\nSecond"

    def test_ignores_comment_lines(self) -> None:
        document = parse_subtitle_text(ASS_SAMPLE)
        assert len(document.cues) == 2

    def test_parses_script_info(self) -> None:
        document = parse_subtitle_text(ASS_SAMPLE)
        assert document.script_info.get("Title") == "Sample"


# --------------------------------------------------------------------------------------
# Encoding handling
# --------------------------------------------------------------------------------------
class TestEncodingRepair:
    def test_reads_utf8_file(self, tmp_path: Path) -> None:
        path = tmp_path / "utf8.srt"
        path.write_text(f"1\n00:00:01,000 --> 00:00:03,000\n{PERSIAN_TEXT}\n", encoding="utf-8")
        document = parse_subtitle_file(path)
        assert document.cues[0].text == PERSIAN_TEXT
        assert document.encoding.is_utf8

    def test_repairs_windows_1256_file(self, tmp_path: Path) -> None:
        path = tmp_path / "legacy.srt"
        content = f"1\n00:00:01,000 --> 00:00:03,000\n{PERSIAN_TEXT}\n"
        path.write_bytes(content.encode("cp1256"))
        document = parse_subtitle_file(path)
        assert document.cues[0].text == PERSIAN_TEXT
        assert document.encoding.encoding == "cp1256"

    def test_repairs_utf8_with_bom(self, tmp_path: Path) -> None:
        path = tmp_path / "bom.srt"
        content = f"1\n00:00:01,000 --> 00:00:03,000\n{PERSIAN_TEXT}\n"
        path.write_bytes(b"\xef\xbb\xbf" + content.encode("utf-8"))
        document = parse_subtitle_file(path)
        # The BOM must not leak into the first cue's index or text.
        assert document.cues[0].text == PERSIAN_TEXT
        assert document.encoding.has_bom

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            parse_subtitle_file(tmp_path / "nope.srt")


# --------------------------------------------------------------------------------------
# Serialisation
# --------------------------------------------------------------------------------------
class TestSerialisation:
    def test_srt_round_trip(self) -> None:
        content = "1\n00:00:01,000 --> 00:00:03,000\nHello\n\n2\n00:00:04,000 --> 00:00:05,000\nWorld\n"
        document = parse_subtitle_text(content)
        reparsed = parse_subtitle_text(serialize_srt(document))
        assert [c.text for c in reparsed.cues] == ["Hello", "World"]
        assert reparsed.cues[0].start_ms == 1000

    def test_srt_output_is_utf8_ready(self) -> None:
        document = parse_subtitle_text(f"1\n00:00:01,000 --> 00:00:03,000\n{PERSIAN_TEXT}\n")
        output = serialize_srt(document)
        assert PERSIAN_TEXT in output
        output.encode("utf-8")  # must not raise

    def test_ass_output_has_required_sections(self) -> None:
        document = parse_subtitle_text("1\n00:00:01,000 --> 00:00:03,000\nHello\n")
        output = serialize_ass(document)
        for section in ("[Script Info]", "[V4+ Styles]", "[Events]"):
            assert section in output
        assert "Dialogue: 0,0:00:01.00,0:00:03.00" in output

    def test_ass_output_escapes_line_breaks(self) -> None:
        document = parse_subtitle_text("1\n00:00:01,000 --> 00:00:03,000\nline one\nline two\n")
        output = serialize_ass(document)
        assert "line one\\Nline two" in output

    def test_ass_output_is_reparseable(self) -> None:
        document = parse_subtitle_text("1\n00:00:01,000 --> 00:00:03,000\nHello\n")
        reparsed = parse_subtitle_text(serialize_ass(document))
        assert len(reparsed.cues) == 1
        assert reparsed.cues[0].text == "Hello"

    def test_srt_strips_ass_markup(self) -> None:
        document = parse_subtitle_text(ASS_SAMPLE)
        output = serialize_srt(document)
        assert "{" not in output


# --------------------------------------------------------------------------------------
# Styling
# --------------------------------------------------------------------------------------
class TestStyling:
    def test_ass_colour_is_byte_reversed(self) -> None:
        # ASS stores &HAABBGGRR, so pure red (#FF0000) becomes &H000000FF.
        assert hex_to_ass_colour("#FF0000") == "&H000000FF"
        assert hex_to_ass_colour("#0000FF") == "&H00FF0000"
        assert hex_to_ass_colour("#00FF00") == "&H0000FF00"

    def test_ass_colour_alpha_inverted(self) -> None:
        # 00 is fully opaque in ASS.
        assert hex_to_ass_colour("#FFFFFF", alpha=0).startswith("&H00")
        assert hex_to_ass_colour("#FFFFFF", alpha=255).startswith("&HFF")

    def test_decimal_rgb(self) -> None:
        assert hex_to_decimal_rgb("#FFFFFF") == 0xFFFFFF
        assert hex_to_decimal_rgb("#000000") == 0
        assert hex_to_decimal_rgb("#FF0000") == 0xFF0000

    def test_short_hex_form(self) -> None:
        assert hex_to_decimal_rgb("#FFF") == 0xFFFFFF

    def test_alignment_numpad_layout(self) -> None:
        assert alignment_to_ass("bottom", "center") == 2
        assert alignment_to_ass("middle", "center") == 5
        assert alignment_to_ass("top", "center") == 8
        assert alignment_to_ass("bottom", "left") == 1
        assert alignment_to_ass("top", "right") == 9

    def test_alignment_defaults_are_safe(self) -> None:
        assert alignment_to_ass("nonsense", "nonsense") == 2

    def test_cinema_style_is_white_on_black_bottom_centre(self) -> None:
        settings = _FakeSubtitleSettings()
        style = build_ass_style(settings)
        assert style.primary_colour == "&H00FFFFFF"
        assert style.outline_colour == "&H00000000"
        assert style.alignment == 2
        assert style.border_style == 1

    def test_background_switches_border_style(self) -> None:
        settings = _FakeSubtitleSettings(background_enabled=True, background_opacity=0.5)
        style = build_ass_style(settings)
        assert style.border_style == 3
        # 50% opacity means half-transparent: alpha should be near 128, not 0.
        assert "&H" in style.back_colour
        assert int(style.back_colour[2:4], 16) > 100

    def test_alignment_override(self) -> None:
        settings = _FakeSubtitleSettings()
        assert build_ass_style(settings, alignment_override="top").alignment == 8

    def test_every_preset_builds(self) -> None:
        for preset in StylePreset:
            fields = apply_preset(_FakeSubtitleSettings(), preset)
            assert fields, f"preset {preset} produced no fields"
            merged = _FakeSubtitleSettings(**fields)
            assert build_ass_style(merged).font_size > 0

    def test_preset_values_are_complete(self) -> None:
        for preset, values in STYLE_PRESETS.items():
            assert values.font_size > 0, preset
            assert values.text_color.startswith("#"), preset


class _FakeSubtitleSettings:
    """Minimal stand-in for SubtitleSettings, so styling tests need no config tree."""

    def __init__(self, **overrides: object) -> None:
        self.font_family = "Segoe UI"
        self.font_size = 28
        self.font_weight = "bold"
        self.text_color = "#FFFFFF"
        self.outline_color = "#000000"
        self.outline_thickness = 2
        self.shadow_thickness = 1
        self.background_enabled = False
        self.background_color = "#000000"
        self.background_opacity = 0.45
        self.alignment = "bottom"
        self.margin_vertical = 28
        self.margin_horizontal = 24
        for key, value in overrides.items():
            setattr(self, key, value)


# --------------------------------------------------------------------------------------
# Track policy
# --------------------------------------------------------------------------------------
class TestLanguageHandling:
    def test_normalises_three_letter_codes(self) -> None:
        assert normalise_language("per") == "fa"
        assert normalise_language("fas") == "fa"
        assert normalise_language("eng") == "en"

    def test_normalises_regional_tags(self) -> None:
        assert normalise_language("fa-IR") == "fa"
        assert normalise_language("en_US") == "en"

    def test_display_names(self) -> None:
        assert language_display_name("fa") == "Persian"
        assert language_display_name("per") == "Persian"
        assert language_display_name("eng") == "English"
        assert language_display_name("ara") == "Arabic"

    def test_unknown_code_falls_back_to_uppercase(self) -> None:
        assert language_display_name("xx") == "XX"


class TestPreferredLanguagesAreRepairedOnLoad:
    """The language list could arrive already double-flattened, and the corruption stuck.

    A settings file written by a buggy round-trip holds ``["['fa'", "'per'", …]`` — the ``repr``
    of the original list, split on its commas.  Pydantic accepted it as a ``list[str]``, the
    settings dialog joined and re-split it into the identical debris, and the file re-saved it
    unchanged.  Since these codes rank subtitle tracks for auto-selection, the visible symptom
    was that automatic track choice silently stopped preferring anything.
    """

    def test_a_corrupted_list_is_repaired(self) -> None:
        settings = SubtitleSettings(preferred_languages=["['fa'", "'per'", "'fas'", "'en'", "'eng']"])
        assert settings.preferred_languages == ["fa", "per", "fas", "en", "eng"]

    def test_the_round_trip_is_now_stable(self) -> None:
        """Join-and-split through the dialog's own logic must be idempotent."""
        settings = SubtitleSettings(preferred_languages=["['fa'", "'per'", "'fas'", "'en'", "'eng']"])
        first = SubtitleSettings(preferred_languages=list(settings.preferred_languages))
        joined = ", ".join(first.preferred_languages)
        second = SubtitleSettings(
            preferred_languages=[c.strip() for c in joined.split(",") if c.strip()]
        )
        assert second.preferred_languages == ["fa", "per", "fas", "en", "eng"]

    def test_a_single_string_is_split(self) -> None:
        settings = SubtitleSettings(preferred_languages="fa, per, en")
        assert settings.preferred_languages == ["fa", "per", "en"]

    def test_a_string_of_a_list_is_split(self) -> None:
        settings = SubtitleSettings(preferred_languages="['fa', 'per', 'fas']")
        assert settings.preferred_languages == ["fa", "per", "fas"]

    def test_a_healthy_list_is_untouched(self) -> None:
        settings = SubtitleSettings(preferred_languages=["fa", "eng"])
        assert settings.preferred_languages == ["fa", "eng"]

    def test_codes_are_lower_cased_and_blank_entries_dropped(self) -> None:
        settings = SubtitleSettings(preferred_languages=["FA", "  ", "ENG"])
        assert settings.preferred_languages == ["fa", "eng"]

    def test_an_empty_list_is_allowed(self) -> None:
        assert SubtitleSettings(preferred_languages=[]).preferred_languages == []

    def test_the_default_is_still_the_documented_one(self) -> None:
        assert SubtitleSettings().preferred_languages == ["fa", "per", "fas", "en", "eng"]

    def test_the_repaired_codes_actually_rank_tracks(self) -> None:
        """The point of repairing them: auto-selection must work again."""
        settings = SubtitleSettings(preferred_languages=["['fa'", "'per'", "'fas'", "'en'", "'eng']"])
        tracks = [
            TrackInfo(1, TrackType.SUBTITLE, "Track 1", "eng", "subt"),
            TrackInfo(2, TrackType.SUBTITLE, "Track 2", "fa", "subt"),
        ]
        ranked = rank_subtitle_tracks(tracks, settings.preferred_languages)
        assert ranked[0].track_id == 2, "Persian should win for a Persian-preferring config"


class TestTrackPolicy:
    def _tracks(self) -> list[TrackInfo]:
        return [
            TrackInfo(1, TrackType.SUBTITLE, "Track 1", "eng", "subt"),
            TrackInfo(2, TrackType.SUBTITLE, "", "fa", "subt"),
            TrackInfo(3, TrackType.SUBTITLE, "Arabic subs", "ar", "subt"),
            TrackInfo(-1, TrackType.SUBTITLE, "Disable"),
        ]

    def test_disable_entry_is_pinned_first(self) -> None:
        ranked = rank_subtitle_tracks(self._tracks(), ["fa"])
        assert ranked[0].is_disabled

    def test_preferred_language_ranks_highest(self) -> None:
        ranked = rank_subtitle_tracks(self._tracks(), ["fa", "en"])
        assert ranked[1].language == "fa"
        assert ranked[2].language == "eng"

    def test_three_letter_preference_matches_two_letter_track(self) -> None:
        tracks = [TrackInfo(1, TrackType.SUBTITLE, "", "fa"), TrackInfo(2, TrackType.SUBTITLE, "", "en")]
        ranked = rank_subtitle_tracks(tracks, ["per"])
        assert ranked[0].language == "fa"

    def test_choose_default_honours_preference(self) -> None:
        assert choose_default_subtitle(self._tracks(), ["fa", "en"]) == 2

    def test_choose_default_returns_disabled_without_preference(self) -> None:
        # No preferred language matches, so nothing should be forced on the viewer.
        assert choose_default_subtitle(self._tracks(), []) == -1

    def test_choose_default_with_empty_tracks(self) -> None:
        assert choose_default_subtitle([], ["fa"]) == -1

    def test_choose_default_prefers_forced_when_requested(self) -> None:
        tracks = [
            TrackInfo(1, TrackType.SUBTITLE, "English", "en"),
            TrackInfo(2, TrackType.SUBTITLE, "English Forced", "en"),
        ]
        assert choose_default_subtitle(tracks, ["en"], forced_only=True) == 2

    def test_single_unnamed_track_is_selected(self) -> None:
        tracks = [TrackInfo(1, TrackType.SUBTITLE, "")]
        assert choose_default_subtitle(tracks, ["fa"]) == 1


class TestTrackCatalog:
    def test_menu_labels_include_language_and_codec(self) -> None:
        tracks = [TrackInfo(1, TrackType.SUBTITLE, "", "fa", "subt")]
        catalog = TrackCatalog.from_tracks([], [], tracks)
        menu = catalog.subtitle_menu(["fa"])
        assert menu[0][0] == 1
        assert "Persian" in menu[0][1]

    def test_external_track_is_marked(self) -> None:
        tracks = [TrackInfo(5, TrackType.SUBTITLE, "movie.fa.srt")]
        catalog = TrackCatalog.from_tracks(
            [], [], tracks, external_subtitle_ids={5}, external_names={5: "movie.fa.srt"}
        )
        assert catalog.is_external_subtitle(5)
        assert "external" in catalog.describe_subtitle(tracks[0])

    def test_encoding_is_shown_for_external_tracks(self) -> None:
        tracks = [TrackInfo(5, TrackType.SUBTITLE, "legacy.srt", "fa")]
        catalog = TrackCatalog.from_tracks(
            [], [], tracks, external_subtitle_ids={5}, external_encodings={5: "cp1256"}
        )
        assert "CP1256" in catalog.describe_subtitle(tracks[0])

    def test_menu_always_offers_disable(self) -> None:
        catalog = TrackCatalog.from_tracks([], [], [])
        assert catalog.subtitle_menu() == [(-1, "Disable")]

    def test_counts_exclude_disabled_entries(self) -> None:
        tracks = [TrackInfo(-1, TrackType.SUBTITLE, "Disable"), TrackInfo(1, TrackType.SUBTITLE, "x")]
        catalog = TrackCatalog.from_tracks([], [], tracks)
        assert catalog.subtitle_count == 1

    def test_audio_menu_labels_channel_layout(self) -> None:
        tracks = [TrackInfo(1, TrackType.AUDIO, "", "en", "aac", channels=2)]
        catalog = TrackCatalog.from_tracks(tracks, [], [])
        assert "stereo" in catalog.audio_menu(["en"])[0][1]
