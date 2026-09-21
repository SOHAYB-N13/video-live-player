"""Regression tests for subtitle *style* application.

The whole style section of the settings dialog was inert, for five independent reasons, each
of which on its own was enough to make a style change do nothing:

1. ``StylePresetValues`` was not iterable, so ``dict(values)`` raised ``TypeError`` and
   ``SubtitleManager.apply_preset`` logged and returned without styling anything.
2. Even once expanded, the preset's field names do not match the settings model
   (``bold`` vs ``font_weight``), so a raw passthrough silently dropped the weight.
3. ``apply_preset`` iterated ``_plans``, which is keyed by libVLC track id and is empty until
   libVLC reports the track — i.e. it did nothing in the window in which a user clicks a
   preset.
4. A pure colour/outline/shadow change never selected the ASS path, so the regenerated file
   was byte-identical SRT and the change was discarded.
5. The embedded-track options were never passed to libVLC at all, and two of the option names
   in the set were rejected by the real engine — which makes ``libvlc_new`` fail outright.

These tests pin all five.  Anything requiring a real libVLC instance is marked so it can be
skipped on a machine without one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from LiveStreamer.config.settings import ApplicationSettings
from LiveStreamer.player.state import TrackInfo, TrackType
from LiveStreamer.subtitles.manager import SubtitleManager
from LiveStreamer.subtitles.renderer import RenderStrategy, SubtitleRenderer
from LiveStreamer.subtitles.styles import (
    STYLE_PRESETS,
    StylePreset,
    StylePresetValues,
    apply_preset,
    build_ass_style,
    explicit_appearance_fields,
)

# --------------------------------------------------------------------------------------
# Fixtures and doubles
# --------------------------------------------------------------------------------------
_SRT = (
    "1\n"
    "00:00:01,000 --> 00:00:03,000\n"
    "\u0633\u0644\u0627\u0645 \u062f\u0648\u0633\u062a\u0645\n"
    "\n"
    "2\n"
    "00:00:04,000 --> 00:00:06,000\n"
    "\u062f\u0631\u0633 12 \u0635\u0641\u062d\u0647\n"
)


@pytest.fixture()
def subtitle_file(tmp_path: Path) -> Path:
    """A small Persian SRT, the realistic input for styling."""
    path = tmp_path / "movie.fa.srt"
    path.write_text(_SRT, encoding="utf-8")
    return path


@pytest.fixture()
def renderer(tmp_path: Path) -> SubtitleRenderer:
    return SubtitleRenderer(cache_dir=tmp_path / "cache")


def _ass_bold_field(path: Path) -> str:
    """The ``Bold`` field of a generated ASS file's single style line.

    ASS style lines are ``Style: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,
    OutlineColour,BackColour,Bold,…`` — so after dropping the ``Style: `` prefix, field
    index 7 is Bold: ``-1`` for bold, ``0`` for not.  Reading it back from the artefact is
    the only way to observe the font weight, since it is not a settings field of its own.
    """
    assert path.suffix == ".ass", path
    line = next(
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith("Style:")
    )
    return line.removeprefix("Style:").split(",")[7]


class _StubEngine:
    """Stands in for the real engine, and models libVLC's *asynchronous* track reporting.

    ``report_track`` is what a real libVLC does a moment after an external file is attached:
    the new track shows up in the track list.  Until then the engine reports no tracks, which
    is exactly the state in which a user can still click a style preset.
    """

    def __init__(self) -> None:
        self.attached: list[tuple[str, bool]] = []
        self.tracks: list[TrackInfo] = []
        self.track_id = -1
        #: Reported video dimensions, so the manager can size the ASS canvas for the video.
        self.width = 0
        self.height = 0

    @property
    def media_info(self):
        """A minimal ``MediaInfo``-shaped snapshot carrying just the video dimensions."""
        from LiveStreamer.player.state import MediaInfo

        return MediaInfo(width=self.width, height=self.height)

    def report_track(self, track_id: int = 3) -> None:
        self.tracks = [TrackInfo(track_id, TrackType.SUBTITLE, f"Track {track_id}")]

    # -- MediaEngine surface used by SubtitleManager -----------------------------------
    def subtitle_tracks(self) -> list[TrackInfo]:
        return list(self.tracks)

    def audio_tracks(self) -> list[TrackInfo]:
        return []

    def video_tracks(self) -> list[TrackInfo]:
        return []

    def add_subtitle_file(self, path, *, select: bool = True) -> int:
        self.attached.append((str(path), select))
        return 3

    def set_subtitle_track(self, track_id: int) -> None:
        self.track_id = int(track_id)

    def set_subtitle_delay(self, delay_ms: int) -> None:
        self.delay = int(delay_ms)

    @property
    def subtitle_track_id(self) -> int:
        return self.track_id

    @property
    def subtitle_delay_ms(self) -> int:
        return 0


@pytest.fixture()
def manager(renderer: SubtitleRenderer, tmp_path: Path):
    """A manager wired to a real settings container, plus its stub engine."""
    container = ApplicationSettings()
    engine = _StubEngine()
    mgr = SubtitleManager(
        engine,
        renderer,
        settings_provider=lambda: container,
    )
    return mgr, engine, container


# --------------------------------------------------------------------------------------
# Defect 1 — the preset dataclass must be iterable
# --------------------------------------------------------------------------------------
class TestStylePresetValuesIsIterable:
    def test_iterating_yields_field_value_pairs(self) -> None:
        values = StylePresetValues()
        items = dict(values)
        assert items["font_family"] == "Segoe UI"
        assert items["font_size"] == 28

    def test_every_preset_can_be_expanded_to_a_dict(self) -> None:
        """The original defect: this raised ``TypeError: not iterable``."""
        for preset in StylePreset:
            assert dict(STYLE_PRESETS[preset]), preset

    def test_field_names_match_the_dataclass_declaration(self) -> None:
        import dataclasses

        declared = {f.name for f in dataclasses.fields(StylePresetValues)}
        assert set(dict(StylePresetValues())) == declared


# --------------------------------------------------------------------------------------
# Defect 2 — the preset patch must use the *settings model's* vocabulary
# --------------------------------------------------------------------------------------
class TestPresetPatchIsModelShaped:
    def test_weight_is_translated_from_bold_to_font_weight(self) -> None:
        settings = ApplicationSettings().subtitles
        fields = apply_preset(settings, StylePreset.MINIMAL)
        assert fields["font_weight"] == "normal"
        assert "bold" not in fields

    def test_every_preset_field_is_a_real_settings_field(self) -> None:
        """A key the model does not declare is silently dropped by ``model_copy``."""
        settings = ApplicationSettings().subtitles
        declared = set(type(settings).model_fields)
        for preset in StylePreset:
            unknown = set(apply_preset(settings, preset)) - declared
            assert not unknown, f"{preset} sets unknown fields: {unknown}"

    def test_patched_settings_actually_differ_and_remain_valid(self) -> None:
        settings = ApplicationSettings().subtitles
        for preset, values in STYLE_PRESETS.items():
            patched = settings.model_copy(update=apply_preset(settings, preset))
            assert patched.font_size == values.font_size, preset
            weight = getattr(patched.font_weight, "value", patched.font_weight)
            assert (weight == "bold") is values.bold, preset
            # Round-tripping through the ASS builder proves the patch is usable.
            assert build_ass_style(patched).font_size > 0, preset

    def test_the_manager_applies_the_weight_the_preset_asked_for(
        self, manager, subtitle_file: Path, tmp_path: Path
    ) -> None:
        """Pins *how the manager expands* a preset, not just that ``apply_preset`` can.

        Handing the raw preset dataclass to ``model_copy`` looks like it works — the font
        size and colours do land — but ``bold`` is not a settings field, so the font weight
        is silently discarded and MINIMAL renders bold.  This asserts on the generated ASS,
        which is the only place the weight is actually observable.
        """
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        assert mgr.apply_preset(StylePreset.MINIMAL) == 1
        assert _ass_bold_field(Path(engine.attached[-1][0])) == "0"

    def test_a_bold_preset_stays_bold(self, manager, subtitle_file: Path) -> None:
        """The converse, so the test above cannot pass by simply dropping the field."""
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        assert mgr.apply_preset(StylePreset.CINEMA) == 1
        assert _ass_bold_field(Path(engine.attached[-1][0])) == "-1"


# --------------------------------------------------------------------------------------
# Defect 3 — re-styling must not depend on libVLC having reported the track yet
# --------------------------------------------------------------------------------------
class TestRestyleWorksBeforeTheTrackIsReported:
    def test_preset_applies_immediately_after_attach(self, manager, subtitle_file: Path) -> None:
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        # libVLC has not reported the track yet.
        assert engine.tracks == []
        assert mgr.apply_preset(StylePreset.MINIMAL) == 1

    def test_preset_applies_once_the_track_appears(self, manager, subtitle_file: Path) -> None:
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        engine.report_track()
        mgr.refresh()
        assert mgr.apply_preset(StylePreset.KARAOKE) == 1

    def test_the_reattached_file_is_a_styled_ass(self, manager, subtitle_file: Path) -> None:
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        mgr.apply_preset(StylePreset.KARAOKE)
        assert engine.attached[-1][0].endswith(".ass")
        assert engine.attached[-1][1] is True

    def test_repeated_presets_each_produce_their_own_style(
        self, manager, subtitle_file: Path
    ) -> None:
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        for preset in StylePreset:
            assert mgr.apply_preset(preset) == 1, preset
        # Each run added exactly one attachment, so nothing was skipped.
        assert len(engine.attached) == 1 + len(StylePreset)

    def test_no_external_file_reports_zero_and_does_not_raise(self, manager) -> None:
        mgr, _engine, _container = manager
        assert mgr.apply_preset(StylePreset.MINIMAL) == 0

    def test_a_new_session_forgets_the_previous_files(self, manager, subtitle_file: Path) -> None:
        mgr, _engine, _container = manager
        mgr.load_external(subtitle_file)
        mgr.begin_session("https://example.invalid/movie.mkv")
        assert mgr.apply_preset(StylePreset.MINIMAL) == 0


# --------------------------------------------------------------------------------------
# Defect 7 — the plan behind a freshly attached track must be readable straight away
# --------------------------------------------------------------------------------------
class TestPlanIsReadableForANewlyAttachedTrack:
    """``plan_for`` used to return ``None`` between attaching and libVLC reporting the track.

    The information panel asks for the active track's plan; during that window it would
    report nothing, i.e. a styled subtitle with no styling description.
    """

    def test_the_new_track_id_resolves_to_its_plan(self, manager, subtitle_file: Path) -> None:
        mgr, engine, _container = manager
        mgr.load_external(subtitle_file)
        mgr.apply_preset(StylePreset.KARAOKE)
        # ``_StubEngine.add_subtitle_file`` reports track 3, modelling libVLC handing back
        # the id of the track it just created.
        plan = mgr.plan_for(3)
        assert plan is not None, "the freshly attached track has no plan"
        assert plan.styled, "the reported plan is not the styled one"

    def test_an_unreported_track_falls_back_rather_than_reporting_nothing(
        self, manager, subtitle_file: Path
    ) -> None:
        mgr, _engine, _container = manager
        mgr.load_external(subtitle_file)
        mgr.apply_preset(StylePreset.KARAOKE)
        # An id libVLC has not mapped yet — the active-track query in the async window.
        assert mgr.plan_for(9999) is not None

    def test_no_tracks_at_all_still_reports_nothing(self, manager) -> None:
        mgr, _engine, _container = manager
        assert mgr.plan_for(3) is None


# --------------------------------------------------------------------------------------
# Defect 4 — appearance changes must select the ASS path
# --------------------------------------------------------------------------------------
class TestAppearanceChangesSelectTheAssPath:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"text_color": "#FF0000"},
            {"outline_color": "#00FF00"},
            {"outline_thickness": 5},
            {"shadow_thickness": 5},
            {"font_family": "Tahoma"},
            {"font_size": 40},
            {"font_weight": "normal"},
            {"margin_vertical": 60},
            {"margin_horizontal": 80},
        ],
        ids=lambda o: next(iter(o)),
    )
    def test_a_change_from_the_default_forces_ass(
        self, tmp_path: Path, overrides: dict
    ) -> None:
        """A plain SRT carries no styling, so these must regenerate as ASS."""
        settings = ApplicationSettings().subtitles.model_copy(update=overrides)
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        plan = renderer.plan(path, settings)
        assert plan.strategy is RenderStrategy.EXTERNAL_STYLED_ASS
        assert plan.styled is True
        assert plan.output_path is not None
        assert plan.output_path.suffix == ".ass"

    def test_the_default_setting_still_uses_the_cheap_srt_path(self, tmp_path: Path) -> None:
        settings = ApplicationSettings().subtitles
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        plan = renderer.plan(path, settings)
        assert plan.strategy is RenderStrategy.EXTERNAL_TRANSCODED
        assert plan.styled is False

    def test_the_generated_ass_carries_the_requested_colour(self, tmp_path: Path) -> None:
        """A colour change must survive into the file libVLC reads."""
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        plan = renderer.plan(path, settings)
        assert plan.output_path is not None
        body = plan.output_path.read_text(encoding="utf-8")
        # ASS stores colours byte-reversed: #FF0000 is &H000000FF.
        assert "&H000000FF" in body

    def test_a_colour_change_alters_the_output_bytes(self, tmp_path: Path) -> None:
        """The defect in one assertion: the two outputs used to be identical."""
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        base = ApplicationSettings().subtitles
        red = base.model_copy(update={"text_color": "#FF0000"})
        a = renderer.plan(path, base).output_path
        b = renderer.plan(path, red).output_path
        assert a is not None and b is not None
        assert a.read_bytes() != b.read_bytes()

    def test_colour_comparison_is_case_insensitive(self, tmp_path: Path) -> None:
        """``#ffffff`` is the default colour, not a customisation."""
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FFFFFF"})
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        assert renderer.plan(path, settings).strategy is RenderStrategy.EXTERNAL_TRANSCODED

    def test_a_styled_ass_source_keeps_its_own_styling(self, tmp_path: Path) -> None:
        """With an already-styled ASS source the file's own style is honoured."""
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.ass"
        path.write_text(
            "[Script Info]\nScriptType: v4.00+\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour,"
            " OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX,"
            " ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL,"
            " MarginR, MarginV, Encoding\n"
            "Style: Default,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
            "0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            "Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,hello\n",
            encoding="utf-8",
        )
        plan = renderer.plan(path, settings)
        assert plan.strategy is not RenderStrategy.EXTERNAL_STYLED_ASS


# --------------------------------------------------------------------------------------
# Defect 5 — the embedded-track options must be valid and must reach libVLC
# --------------------------------------------------------------------------------------
class TestEmbeddedOptions:
    def test_the_style_options_are_generated(self) -> None:
        settings = ApplicationSettings().subtitles
        options = settings.to_vlc_options()
        assert any(o.startswith("--freetype-font=") for o in options)
        assert any(o.startswith("--freetype-color=") for o in options)

    def test_no_option_is_a_bare_unknown_token(self) -> None:
        """libVLC treats a value-less unknown token as a filename and refuses to start."""
        settings = ApplicationSettings().subtitles
        for option in settings.to_vlc_options():
            assert option.startswith("--"), option
            # Either a boolean switch, or an explicit name=value pair.
            assert "=" in option or option in {"--freetype-bold"}, option

    def test_removed_option_names_are_gone(self) -> None:
        """These names are rejected by real libVLC 3.0.23."""
        options = ApplicationSettings().subtitles.to_vlc_options()
        joined = " ".join(options)
        assert "--sub-align" not in joined
        assert "--freetype-shadow-thickness" not in joined

    def test_colour_is_encoded_as_decimal_rgb(self) -> None:
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})
        options = settings.to_vlc_options()
        assert "--freetype-color=16711680" in options

    def test_the_renderer_exposes_the_same_options(self, renderer: SubtitleRenderer) -> None:
        settings = ApplicationSettings().subtitles
        assert renderer.embedded_options(settings) == settings.to_vlc_options()

    def test_every_preset_produces_a_valid_option_set(self, renderer: SubtitleRenderer) -> None:
        container = ApplicationSettings()
        for preset in StylePreset:
            patched = container.subtitles.model_copy(
                update=apply_preset(container.subtitles, preset)
            )
            options = renderer.embedded_options(patched)
            assert options, preset
            for option in options:
                assert "=" in option or option == "--freetype-bold", (preset, option)

    def test_absolute_fontsize_is_always_pinned(self) -> None:
        """``--freetype-fontsize`` is the absolute pixel size and takes precedence over
        ``--freetype-rel-fontsize`` inside VLC's ``ConvertToLiveSize``.  Embedding it
        unconditionally is what guarantees the cue never collapses to a microscopic
        size on embedded MKV/ASS tracks (the path that ignores the rel-fontsize value).
        """
        settings = ApplicationSettings().subtitles
        options = settings.to_vlc_options()
        joined = " ".join(options)
        assert "--freetype-fontsize=" in joined, options
        # Default ``font_size`` (28) maps to 48 px — the same cue height that the
        # rel-size branch would render at on a 1080p source.
        assert "--freetype-fontsize=48" in options

    def test_absolute_fontsize_scales_with_font_size(self) -> None:
        """The slider should still mean something: raising ``font_size`` raises the
        absolute pixel size proportionally (anchored at 28 → 48)."""
        settings = ApplicationSettings().subtitles
        for size, expected in [(8, 14), (28, 48), (44, 75), (96, 164)]:
            patched = settings.model_copy(update={"font_size": size})
            options = patched.to_vlc_options()
            assert f"--freetype-fontsize={expected}" in options, (size, expected, options)

    def test_a_low_font_size_still_renders_readably(self) -> None:
        """The hard floor of 14 px stops a stray low value from collapsing the cue
        to a microscopic size — the bug the user reported."""
        settings = ApplicationSettings().subtitles.model_copy(update={"font_size": 1})
        options = settings.to_vlc_options()
        assert "--freetype-fontsize=14" in options

    def test_shadow_distance_is_a_float_not_an_integer(self) -> None:
        """The model ``shadow_thickness`` (0..8) is **not** the value of
        ``--freetype-shadow-distance``.  VLC's option is a *float in [0.0, 1.0]* and the
        default is 0.06; passing the integer ``1`` directly parses as ``1.0`` and offsets
        the shadow ≈half a glyph height, which the renderer draws as a second text row.
        Mapping lives in :meth:`SubtitleSettings._shadow_distance`."""
        settings = ApplicationSettings().subtitles
        options = settings.to_vlc_options()
        # Default thickness is 1; must produce VLC's own default, not ``=1``.
        assert "--freetype-shadow-distance=0.06" in options

    def test_shadow_distance_scales_with_thickness(self) -> None:
        """Higher thickness means a more pronounced shadow, but the value must stay
        inside VLC's ``[0.0, 1.0]`` float window so a stray max input cannot send the
        shadow glyph flying halfway across the picture."""
        settings = ApplicationSettings().subtitles
        for thickness, expected in [(0, "0.0"), (1, "0.06"), (2, "0.12"), (4, "0.24"), (8, "0.48")]:
            patched = settings.model_copy(update={"shadow_thickness": thickness})
            options = patched.to_vlc_options()
            assert f"--freetype-shadow-distance={expected}" in options, (thickness, expected, options)

    def test_shadow_thickness_zero_disables_the_glyph(self) -> None:
        """``shadow_thickness=0`` must set the distance to ``0`` so the shadow glyph is
        not even computed — the corresponding ``--freetype-shadow-opacity=0`` is a
        second line of defence (a non-zero distance with zero opacity still allocates a
        shadow subpicture)."""
        settings = ApplicationSettings().subtitles.model_copy(update={"shadow_thickness": 0})
        options = settings.to_vlc_options()
        assert "--freetype-shadow-distance=0.0" in options
        assert "--freetype-shadow-opacity=0" in options


# --------------------------------------------------------------------------------------
# Defect 6 — a preset must not silently discard a colour the user chose by hand
# --------------------------------------------------------------------------------------
class TestPresetKeepsUserChosenAppearance:
    """Reported symptom: "I change the colour and it doesn't work."

    A preset is a starting point, not a reset.  The original implementation returned every
    preset field unconditionally, so applying any style preset on top of a hand-picked colour
    replaced that colour with the preset's own — visible as the colour control reverting the
    moment a style was applied, with nothing in the UI to explain it.
    """

    def test_a_chosen_text_colour_survives_a_preset(self) -> None:
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})
        keep = explicit_appearance_fields(settings)
        fields = apply_preset(settings, StylePreset.CINEMA, keep=keep)
        assert "text_color" not in fields, "the preset would repaint the user's colour"

    def test_other_preset_fields_still_apply(self) -> None:
        """Keeping the colour must not turn the preset into a no-op."""
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})
        fields = apply_preset(
            settings, StylePreset.HIGH_CONTRAST, keep=explicit_appearance_fields(settings)
        )
        assert fields, "the preset stopped applying anything"
        # The preset's own distinguishing traits must still land.
        assert fields["font_size"] == STYLE_PRESETS[StylePreset.HIGH_CONTRAST].font_size
        assert fields["background_enabled"] is True

    def test_defaults_are_still_overridden(self) -> None:
        """With nothing customised, a preset must take full effect."""
        settings = ApplicationSettings().subtitles
        fields = apply_preset(settings, StylePreset.HIGH_CONTRAST)
        assert fields["text_color"] == STYLE_PRESETS[StylePreset.HIGH_CONTRAST].text_color

    def test_a_default_coloured_setting_is_not_treated_as_chosen(self) -> None:
        assert "text_color" not in explicit_appearance_fields(ApplicationSettings().subtitles)

    def test_a_changed_size_counts_as_chosen(self) -> None:
        settings = ApplicationSettings().subtitles.model_copy(update={"font_size": 44})
        assert "font_size" in explicit_appearance_fields(settings)

    def test_the_manager_keeps_the_users_colour(self, manager, subtitle_file: Path) -> None:
        """End-to-end through the manager, which is what the menu and the dialog both call."""
        mgr, engine, container = manager
        container.subtitles = container.subtitles.model_copy(
            update={"text_color": "#FF0000", "outline_color": "#000000"}
        )
        mgr.begin_session("movie.mkv")
        mgr.load_external(subtitle_file)
        restyled = mgr.apply_preset(StylePreset.CINEMA)
        assert restyled >= 1, "the preset did not re-style the attached file"

        # The re-styled file is what the viewer will actually see; read the colour back out
        # of it rather than trusting the settings object.  ``_external_sources`` is the
        # source-keyed map the manager maintains precisely so a plan is readable before
        # libVLC has reported the new track.
        plans = list(mgr._external_sources.values())
        assert plans, "the preset produced no re-styled plan"
        plan = plans[0]
        assert plan.styled, "the re-styled file is not a styled ASS"
        style_line = next(
            line
            for line in plan.output_path.read_text(encoding="utf-8-sig").splitlines()
            if line.startswith("Style:")
        )
        fields = style_line.removeprefix("Style:").split(",")
        assert fields[3].upper() == "&H000000FF", (
            f"the rendered cue is not red: {fields[3]}"
        )


# --------------------------------------------------------------------------------------
# Defect 8 — the ASS canvas must carry the video's aspect ratio, or the cue shrinks
# --------------------------------------------------------------------------------------
class TestTheScriptCanvasMatchesTheVideo:
    """Reported symptom: "the subtitle is so small you cannot read it".

    libass maps the ASS script canvas onto the video.  A canvas hardcoded to 16:9 on a 2.2:1
    film is letterboxed, and every cue shrinks with it.  The canvas must therefore take the
    video's own aspect ratio, while keeping its height on the 1080 reference so ``font_size``
    (authored against 1080) keeps its meaning.
    """

    def test_a_widescreen_video_keeps_its_own_ratio(self) -> None:
        """1920x804 (2.39:1) is shorter than the reference, so the canvas is the video itself."""
        assert SubtitleRenderer.script_resolution(1920, 804) == (1920, 804)

    def test_a_16_by_9_video_is_unchanged(self) -> None:
        assert SubtitleRenderer.script_resolution(1920, 1080) == (1920, 1080)

    def test_an_ultra_hd_video_uses_the_reference_canvas(self) -> None:
        """4K has the same aspect as the reference, so the canvas must not be 3840 wide."""
        assert SubtitleRenderer.script_resolution(3840, 2160) == (1920, 1080)

    def test_an_unknown_size_falls_back_to_the_reference(self) -> None:
        assert SubtitleRenderer.script_resolution(0, 0) == (1920, 1080)

    def test_a_widescreen_video_taller_than_the_reference_follows_the_ratio(self) -> None:
        """1280x534 is 2.4:1 but under 1080 tall, so the canvas is the video size."""
        assert SubtitleRenderer.script_resolution(1280, 534) == (1280, 534)

    def test_a_small_video_scales_the_canvas_down(self) -> None:
        script_x, script_y = SubtitleRenderer.script_resolution(1280, 720)
        assert script_y == 720
        assert round(script_x / script_y, 3) == round(1280 / 720, 3)

    def test_the_canvas_ratio_always_matches_the_video(self) -> None:
        for width, height in ((1920, 804), (1440, 1080), (3840, 1600), (720, 576)):
            script_x, script_y = SubtitleRenderer.script_resolution(width, height)
            assert round(script_x / script_y, 2) == round(width / height, 2), (width, height)

    def test_the_cue_keeps_the_same_fraction_of_the_picture(self) -> None:
        """The whole point: the cue must not shrink when the video is wider than 16:9.

        ``build_ass_style`` scales the font by ``play_res_y / 1080``, and libass maps the canvas
        to the video, so the font's share of *the canvas* is what a viewer actually sees.  It
        must stay constant (28/1080, i.e. the authored default) at every video size.
        """
        settings = ApplicationSettings().subtitles
        for width, height in ((1920, 1080), (1920, 804), (1280, 720), (3840, 2160)):
            script_x, script_y = SubtitleRenderer.script_resolution(width, height)
            style = build_ass_style(settings, play_res_x=script_x, play_res_y=script_y)
            fraction = style.font_size / script_y
            assert abs(fraction - 28 / 1080) < 0.002, (width, height, fraction)

    def test_the_plan_writes_the_video_dimensions_into_the_ass_header(self, tmp_path: Path) -> None:
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})

        plan = renderer.plan(path, settings, video_width=2560, video_height=1080)
        text = plan.output_path.read_text(encoding="utf-8-sig")
        assert "PlayResX: 2560" in text
        assert "PlayResY: 1080" in text
        # And the font must follow the canvas, not stay at the 1080 reference.
        style_line = next(ln for ln in text.splitlines() if ln.startswith("Style:"))
        assert style_line.removeprefix("Style:").split(",")[2].strip() == "28"

    def test_a_widescreen_video_scales_the_font_to_its_own_height(self, tmp_path: Path) -> None:
        """1920x804 is 2.39:1, so the canvas is 804 tall and the font scales down with it."""
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})

        plan = renderer.plan(path, settings, video_width=1920, video_height=804)
        text = plan.output_path.read_text(encoding="utf-8-sig")
        assert "PlayResX: 1920" in text
        assert "PlayResY: 804" in text
        style_line = next(ln for ln in text.splitlines() if ln.startswith("Style:"))
        size = int(style_line.removeprefix("Style:").split(",")[2].strip())
        # 28 * (804 / 1080) rounds to 21 — the same share of the picture as 28 at 1080.
        assert size == 21, size

    def test_without_dimensions_the_reference_canvas_is_used(self, tmp_path: Path) -> None:
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})

        plan = renderer.plan(path, settings)
        text = plan.output_path.read_text(encoding="utf-8-sig")
        assert "PlayResX: 1920" in text
        assert "PlayResY: 1080" in text

    def test_two_different_aspects_produce_different_files(self, tmp_path: Path) -> None:
        """A cached 16:9 script must not be reused for a widescreen video."""
        renderer = SubtitleRenderer(cache_dir=tmp_path)
        path = tmp_path / "s.srt"
        path.write_text(_SRT, encoding="utf-8")
        settings = ApplicationSettings().subtitles.model_copy(update={"text_color": "#FF0000"})

        wide = renderer.plan(path, settings, video_width=1920, video_height=804)
        tall = renderer.plan(path, settings, video_width=1920, video_height=1080)
        assert wide.output_path != tall.output_path

    def test_the_manager_passes_the_video_size_through(self, manager, subtitle_file: Path) -> None:
        """End to end: the manager must ask the engine for the video dimensions."""
        mgr, engine, container = manager
        engine.width, engine.height = 2560, 1080
        # A non-default appearance, so the ASS path is chosen and the header exists at all.
        container.subtitles = container.subtitles.model_copy(update={"text_color": "#FF0000"})
        mgr.begin_session("movie.mkv")
        plan = mgr.load_external(subtitle_file)
        assert plan is not None
        assert plan.styled, "the plan is not a styled ASS, so it has no PlayRes header"
        text = plan.output_path.read_text(encoding="utf-8-sig")
        assert "PlayResY: 1080" in text
        assert "PlayResX: 2560" in text, "the manager did not pass the video width through"


# --------------------------------------------------------------------------------------
# The service layer must describe a preset, not silently swallow it
# --------------------------------------------------------------------------------------
class TestSubtitleServicePresetRoundTrip:
    def test_saved_preset_is_detected_back(self, tmp_path: Path) -> None:
        from LiveStreamer.database.database import Database
        from LiveStreamer.database.repositories import Repositories
        from LiveStreamer.services.subtitle_service import SubtitleService
        from LiveStreamer.subtitles.renderer import SubtitleRenderer as _Renderer

        database = Database(tmp_path / "t.db")
        database.initialise()
        service = SubtitleService(
            Repositories(database), _Renderer(cache_dir=tmp_path / "cache")
        )
        fields = service.save_style_preset(StylePreset.HIGH_CONTRAST)
        assert fields, "save_style_preset returned no fields to apply"

        container = ApplicationSettings()
        container.subtitles = container.subtitles.model_copy(update=fields)
        assert service.current_preset(container.subtitles) is StylePreset.HIGH_CONTRAST
        database.close()
