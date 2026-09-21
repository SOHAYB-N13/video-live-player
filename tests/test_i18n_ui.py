"""Verifies the *rendered* interface, not just the catalogues.

``tests/test_i18n.py`` proves the eight catalogues are complete.  This module proves the
widgets actually use them: it builds the real header, controller, status bar, info panel,
subtitle menu, About dialog, error dialog and the whole settings form in every language,
harvests every string those widgets expose, and audits the result.

What it catches that a catalogue test cannot:

* a hardcoded English literal that never went through ``t()`` — the string appears in the
  widget but is absent from the active catalogue;
* a raw key leaking into the interface (``player.play``);
* an unfilled ``{placeholder}``;
* mojibake, and unfinished ``TODO`` markers;
* a widget that fails to re-word itself on a live language switch;
* a right-to-left language that did not mirror the layout, or a URL/timecode that was not
  pinned back to left-to-right.
"""

from __future__ import annotations

import re
import sys

import pytest

from LiveStreamer.i18n import LANGUAGES, set_language, t
from LiveStreamer.i18n.catalog import TRANSLATOR

pytest.importorskip("PySide6", reason="the interface layer needs Qt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QGroupBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

from LiveStreamer.config.manager import ConfigManager  # noqa: E402
from LiveStreamer.i18n import is_rtl  # noqa: E402
from LiveStreamer.player.state import StreamKind, TrackInfo, TrackType  # noqa: E402
from LiveStreamer.subtitles.tracks import TrackCatalog  # noqa: E402
from LiveStreamer.ui.dialogs.about_dialog import AboutDialog  # noqa: E402
from LiveStreamer.ui.dialogs.error_dialog import ErrorDialog  # noqa: E402
from LiveStreamer.ui.dialogs.settings_dialog import SettingsDialog  # noqa: E402
from LiveStreamer.ui.themes.theme_manager import ThemeManager  # noqa: E402
from LiveStreamer.ui.widgets.common import (  # noqa: E402
    apply_layout_direction,
    refresh_language,
)
from LiveStreamer.ui.widgets.control_bar import ControlBar  # noqa: E402
from LiveStreamer.ui.widgets.empty_state import EmptyStateOverlay  # noqa: E402
from LiveStreamer.ui.widgets.info_panel import InfoPanel  # noqa: E402
from LiveStreamer.ui.widgets.status_bar import StatusBar  # noqa: E402
from LiveStreamer.ui.widgets.subtitle_menu import SubtitleMenuBuilder  # noqa: E402
from LiveStreamer.ui.widgets.url_bar import UrlBar  # noqa: E402

LANGUAGE_CODES = tuple(code for code, _ in LANGUAGES)

#: A string that is exactly a dotted key — the shape of a catalog key leaking into the UI.
#: Case-insensitive on purpose: ``log_level.DEBUG`` shipped once because the enum value is
#: upper-case while the catalog key is not, and a lower-case-only pattern missed it.
RAW_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$")

#: An unfilled ``{placeholder}``.
UNFILLED = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")

#: A UTF-8 byte pair read back as Latin-1.
MOJIBAKE = re.compile(r"[\u00c0-\u00ff][\u0080-\u00bf]")

UNFINISHED = ("TODO", "FIXME", "XXX", "TRANSLATE ME")


# ======================================================================================
# Qt session
# ======================================================================================
#: ``qt_app`` lives in ``conftest.py`` so every GUI module shares one QApplication.


@pytest.fixture(autouse=True)
def restore_language():
    original = TRANSLATOR.language
    yield
    TRANSLATOR.set_language(original)


def english_values() -> set[str]:
    return set(TRANSLATOR.catalog("en").values())


def untranslated_in(code: str) -> set[str]:
    """English strings that have a *different* wording in *code*.

    Comparing against the active catalogue's own values is what makes this exact: a value
    that is legitimately identical in both languages (``HTTP``, ``LiveStreamer``, ``16:9``)
    is present in both sets and therefore never reported.
    """
    active = set(TRANSLATOR.catalog(code).values())
    return english_values() - active


# ======================================================================================
# String harvesting
# ======================================================================================
def strings_in(root: QWidget) -> dict[str, str]:
    """Every user-visible string beneath *root*, mapped to where it came from."""
    found: dict[str, str] = {}

    def note(where: str, value: object) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        found.setdefault(value, where)

    note("windowTitle", root.windowTitle())
    for widget in [root, *root.findChildren(QWidget)]:
        name = type(widget).__name__
        note(f"{name}.toolTip", widget.toolTip())
        note(f"{name}.statusTip", widget.statusTip())
        note(f"{name}.whatsThis", widget.whatsThis())
        if isinstance(widget, QDialog):
            note(f"{name}.windowTitle", widget.windowTitle())
        if isinstance(widget, QLabel):
            note(f"{name}.text", widget.text())
        if isinstance(widget, QAbstractButton):
            note(f"{name}.text", widget.text())
        if isinstance(widget, QGroupBox):
            note(f"{name}.title", widget.title())
        if isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)):
            if isinstance(widget, QLineEdit):
                note(f"{name}.placeholder", widget.placeholderText())
        if isinstance(widget, QComboBox):
            for index in range(widget.count()):
                note(f"{name}.item", widget.itemText(index))
        if isinstance(widget, QListWidget):
            for row in range(widget.count()):
                item = widget.item(row)
                if item is not None:
                    note(f"{name}.item", item.text())
    return found


def strings_in_menu(menu: QMenu) -> dict[str, str]:
    found: dict[str, str] = {}
    for action in menu.actions():
        if action.isSeparator():
            continue
        if action.text():
            found.setdefault(action.text(), "QMenu.action")
        if action.toolTip():
            found.setdefault(action.toolTip(), "QMenu.action.toolTip")
        submenu = action.menu()
        if submenu is not None:
            for text, where in strings_in_menu(submenu).items():
                found.setdefault(text, f"submenu.{where}")
    return found


def looks_like_a_raw_key(text: str) -> bool:
    """Whether *text* is a catalog key that leaked into the interface.

    Requiring the shape to match a *known* key (in either case) keeps filenames such as
    ``movie.fa.srt`` and version strings out of the way.
    """
    if not RAW_KEY.match(text):
        return False
    english = TRANSLATOR.catalog("en")
    return text in english or text.lower() in english


def audit(strings: dict[str, str], code: str, allow: frozenset[str] = frozenset()) -> None:
    """Fail on anything the interface must never show in language *code*.

    *allow* names strings that are content rather than chrome — a media title, a track
    name, a file name, an error detail.  Those are legitimately not translated, and one of
    them may coincidentally read exactly like a catalog value (a track genuinely named
    "English" is the obvious case), which would otherwise be a false positive.
    """
    leftovers = untranslated_in(code)
    problems: list[str] = []

    for text, where in sorted(strings.items()):
        if text in allow:
            continue
        if text in leftovers:
            problems.append(f"untranslated English at {where}: {text!r}")
        if looks_like_a_raw_key(text):
            problems.append(f"raw key at {where}: {text!r}")
        if UNFILLED.search(text):
            problems.append(f"unfilled placeholder at {where}: {text!r}")
        if MOJIBAKE.search(text):
            problems.append(f"mojibake at {where}: {text!r}")
        for marker in UNFINISHED:
            if marker in text:
                problems.append(f"unfinished marker at {where}: {text!r}")

    assert not problems, f"[{code}] " + "\n  ".join(problems)


def switch_to(widget: QWidget, code: str) -> None:
    """Reproduce what ``MainWindow._set_language`` does, in miniature."""
    set_language(code)
    apply_layout_direction(widget, code)
    refresh_language(widget)


# ======================================================================================
# Fixtures: real widgets, built once per test
# ======================================================================================
def sample_catalog() -> TrackCatalog:
    """A catalog with a few tracks so the menus render their real content.

    The names are deliberately content-like and chosen not to coincide with any catalog
    value — a track genuinely called "English" is legitimate and untranslated, and would
    make the audit ambiguous.
    """
    return TrackCatalog(
        audio=[
            TrackInfo(track_id=1, type=TrackType.AUDIO, name="Studio mix", language="en",
                      channels=2, sample_rate=48000),
            TrackInfo(track_id=2, type=TrackType.AUDIO, name="", language="fa",
                      channels=1, sample_rate=44100),
        ],
        video=[TrackInfo(track_id=0, type=TrackType.VIDEO, name="Main", codec="h264")],
        subtitles=[
            TrackInfo(track_id=3, type=TrackType.SUBTITLE, name="Studio subs", language="en"),
            TrackInfo(track_id=4, type=TrackType.SUBTITLE, name="", language="ar"),
        ],
        external_subtitle_ids={4},
        external_names={4: "movie.fa.srt"},
        external_encodings={4: "cp1256"},
    )


# ======================================================================================
# The header
# ======================================================================================
@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_url_bar_is_fully_translated(qt_app, code: str) -> None:
    set_language("en")
    bar = UrlBar()
    bar.set_media_loaded(True)
    bar.set_maximized(True)
    bar.set_loading(True)
    bar.set_status_message(t("validation.no_host"), error=True)
    switch_to(bar, code)
    audit(strings_in(bar), code)
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_url_bar_language_selector_lists_every_language(qt_app, code: str) -> None:
    set_language("en")
    bar = UrlBar()
    switch_to(bar, code)

    combo = bar.language_combo
    assert combo.count() == len(LANGUAGE_CODES)
    listed = {combo.itemText(i) for i in range(combo.count())}
    # Each language's name is written in the active interface language.
    for target in LANGUAGE_CODES:
        assert TRANSLATOR.language_label(target) in listed
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_control_bar_is_fully_translated(qt_app, code: str) -> None:
    set_language("en")
    bar = ControlBar()
    bar.set_media_loaded(True)
    bar.set_playing(True)
    bar.set_duration(120_000)
    bar.set_position(30_000, 120_000)
    bar.set_volume(80, muted=False)
    bar.set_fullscreen(True)
    bar.set_subtitle_active(True, label="English")
    bar.set_audio_label("Stereo")
    bar.set_navigation_available(previous=True, next=True)
    switch_to(bar, code)

    collected = strings_in(bar)
    for label in ("speed", "aspect"):
        menu = (
            bar.speed_menu(1.0, lambda _v: None)
            if label == "speed"
            else bar.aspect_menu(None, lambda _v: None)
        )
        collected.update(strings_in_menu(menu))
    audit(collected, code)
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_status_bar_is_fully_translated(qt_app, code: str) -> None:
    from LiveStreamer.player.state import PlaybackState

    set_language("en")
    bar = StatusBar()
    bar.set_state(PlaybackState.PLAYING)
    bar.set_media_summary(
        resolution="1920 × 1080",
        video_codec="h264",
        fps="25.00 fps",
        bitrate="4.5 Mbps",
        is_live=True,
        transport="HLS (m3u8)",
    )
    bar.set_subtitles(active="Studio subs", delay="+0.5 s")
    bar.set_message("the socket timed out", error=True)
    switch_to(bar, code)
    audit(strings_in(bar), code, allow=frozenset({"the socket timed out"}))
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_info_panel_is_fully_translated(qt_app, code: str) -> None:
    from LiveStreamer.player.state import MediaInfo, PlaybackState

    set_language("en")
    panel = InfoPanel()
    panel.update_from(
        MediaInfo(
            uri="https://example.com/live.m3u8",
            title="Sample stream",
            width=1920,
            height=1080,
            video_codec="h264",
            audio_codec="aac",
            frame_rate=25.0,
            bitrate=4_500_000,
            kind=StreamKind.HLS,
        ),
        sample_catalog(),
        state=PlaybackState.PLAYING,
        position_ms=30_000,
        volume=80,
        muted=True,
        rate=1.5,
        subtitle_delay_ms=500,
        subtitle_active="Studio subs",
        subtitle_rtl=True,
    )
    switch_to(panel, code)
    audit(strings_in(panel), code, allow=frozenset({"Sample stream", "Studio subs"}))
    panel.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_empty_state_uses_the_catalog(qt_app, code: str) -> None:
    """The empty state is hand-painted, so assert on its source strings."""
    set_language(code)
    EmptyStateOverlay()
    for key in ("empty_state.title", "empty_state.hint", "empty_state.drop"):
        value = t(key)
        assert value and value != key, f"{code} is missing {key}"


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_subtitle_menu_is_fully_translated(qt_app, code: str) -> None:
    from LiveStreamer.subtitles.styles import StylePreset
    from LiveStreamer.ui.widgets.common import palette

    set_language("en")
    builder = SubtitleMenuBuilder(
        on_select_track=lambda _i: None,
        on_adjust_delay=lambda _d: None,
        on_reset_delay=lambda: None,
        on_apply_preset=lambda _p: None,
        on_load_file=lambda: None,
        on_open_settings=lambda: None,
    )
    parent = QWidget()
    menu = builder.build(
        parent,
        sample_catalog(),
        current_track_id=4,
        delay_ms=500,
        preferred_languages=["fa", "en"],
        palette=palette(),
        current_preset=StylePreset.CINEMA,
    )
    # The menu is built on demand, so re-building after the switch is the real path.
    set_language(code)
    menu = builder.build(
        parent,
        sample_catalog(),
        current_track_id=4,
        delay_ms=500,
        preferred_languages=["fa", "en"],
        palette=palette(),
        current_preset=StylePreset.CINEMA,
    )
    audit(strings_in_menu(menu), code)
    parent.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_about_dialog_is_fully_translated(qt_app, code: str) -> None:
    set_language("en")
    dialog = AboutDialog(
        engine_info={"python": "3.13.12", "python_vlc": "3.0.21", "plugins": "/x/plugins"},
        paths={"data": "C:/data", "cache": "C:/cache"},
        diagnostics={"errors": 0, "warnings": 2},
    )
    switch_to(dialog, code)
    audit(strings_in(dialog), code)
    dialog.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_error_dialog_is_fully_translated(qt_app, code: str) -> None:
    set_language("en")
    dialog = ErrorDialog(
        title="error_dialog.title",
        message=t("error.could_not_play", uri="rtsp://example.com/live"),
        detail="libvlc error: 0x80000000",
        on_retry=lambda: None,
    )
    switch_to(dialog, code)
    audit(
        strings_in(dialog),
        code,
        # The message is built by the caller at the moment of failure and embeds a URI, so
        # it is content; the detail is a raw engine code, kept verbatim for bug reports.
        allow=frozenset(
            {
                TRANSLATOR.catalog("en")["error.could_not_play"].replace(
                    "{uri}", "rtsp://example.com/live"
                ),
                "libvlc error: 0x80000000",
            }
        ),
    )
    dialog.deleteLater()


def test_error_dialog_headline_follows_the_language(qt_app) -> None:
    """The headline is chrome, so it must re-word; the message is caller content."""
    set_language("en")
    dialog = ErrorDialog(title="error_dialog.title", message="opaque content")
    assert dialog.windowTitle() == t("error_dialog.title")
    assert dialog._headline.text() == t("error_dialog.title")

    switch_to(dialog, "ru")
    assert dialog.windowTitle() == t("error_dialog.title") == TRANSLATOR.catalog("ru")[
        "error_dialog.title"
    ]
    assert dialog._headline.text() == dialog.windowTitle()
    dialog.deleteLater()


def test_error_dialog_accepts_a_literal_title(qt_app) -> None:
    set_language("de")
    dialog = ErrorDialog(title="#Raw headline", message="content")
    assert dialog.windowTitle() == "Raw headline"
    assert dialog._headline.text() == "Raw headline"
    dialog.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_settings_dialog_is_fully_translated(qt_app, code: str, tmp_path) -> None:
    """The largest surface in the application: every page, every field, every combo."""
    set_language("en")
    config = ConfigManager(app_name="LiveStreamerTest", base_dir=tmp_path)
    config.load()
    dialog = SettingsDialog(config)
    switch_to(dialog, code)
    audit(strings_in(dialog), code)
    dialog.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_settings_dialog_offers_every_language(qt_app, code: str, tmp_path) -> None:
    set_language("en")
    config = ConfigManager(app_name="LiveStreamerTest", base_dir=tmp_path)
    config.load()
    dialog = SettingsDialog(config)
    switch_to(dialog, code)

    combo = dialog._language_combo
    assert combo.count() == len(LANGUAGE_CODES)
    offered = {combo.itemData(i) for i in range(combo.count())}
    assert offered == set(LANGUAGE_CODES)
    dialog.deleteLater()


# ======================================================================================
# Keys built from data
# ======================================================================================
#: Every ``<family>.<member>`` key the interface derives from an enum or a name list.
#: This is where a silent defect hides: the code builds the key from ``enum.value``, and a
#: casing mismatch produces a *raw key* on screen rather than an error.  ``log_level``
#: shipped exactly that way — the enum is upper-case, the catalog is not.
def _enum_key_families() -> list[tuple[str, list[str]]]:
    from LiveStreamer.config.settings import LogLevel
    from LiveStreamer.player.state import PlaybackState, StreamKind
    from LiveStreamer.subtitles.styles import StylePreset
    from LiveStreamer.ui.themes.theme_manager import available_themes

    return [
        ("preset", [f"preset.{m.value}" for m in StylePreset]),
        ("status", [f"status.{m.value}" for m in PlaybackState]),
        ("stream_kind", [f"stream_kind.{m.value}" for m in StreamKind]),
        ("log_level", [f"log_level.{m.value.lower()}" for m in LogLevel]),
        ("theme", [f"theme.{name}" for name in available_themes()]),
        ("language", [f"language.{code}" for code in LANGUAGE_CODES]),
    ]


def test_every_data_derived_key_exists(qt_app) -> None:
    """No combo may be able to render a raw key in any language."""
    english = TRANSLATOR.catalog("en")
    missing: list[str] = []
    for family, keys in _enum_key_families():
        for key in keys:
            if key not in english:
                missing.append(f"{family}: {key}")
    assert not missing, "keys built from data have no translation:\n  " + "\n  ".join(missing)


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_settings_combos_show_no_raw_keys(qt_app, code: str, tmp_path) -> None:
    """The combos whose items are keyed off data must render real text, not keys."""
    set_language("en")
    config = ConfigManager(app_name="LiveStreamerTest", base_dir=tmp_path)
    config.load()
    dialog = SettingsDialog(config)
    switch_to(dialog, code)

    bad: list[str] = []
    for combo in dialog.findChildren(QComboBox):
        for index in range(combo.count()):
            text = combo.itemText(index)
            if looks_like_a_raw_key(text):
                bad.append(f"{text!r}")
    assert not bad, f"[{code}] combos render raw keys: {sorted(set(bad))}"
    dialog.deleteLater()


#: Labels Qt supplies for its own standard buttons.  Qt does ship translations for these, but
#: an application only receives them by bundling Qt's ``.qm`` files — which this one does not,
#: so a standard button reads English in every language until its text is set from the
#: catalog.  The ampersand forms are included because Qt marks the mnemonic that way.
QT_STANDARD_LABELS = frozenset(
    {
        "OK",
        "Cancel",
        "Close",
        "Apply",
        "Reset",
        "Yes",
        "No",
        "Save",
        "Discard",
        "Help",
        "Open",
        "Retry",
        "Ignore",
        "Abort",
        "Restore Defaults",
        "Yes to All",
        "No to All",
        "Save All",
        "&OK",
        "&Cancel",
        "&Close",
        "&Apply",
        "&Reset",
        "&Yes",
        "&No",
        "&Save",
        "&Discard",
        "&Help",
        "&Open",
        "&Retry",
        "&Ignore",
        "&Abort",
        "&Restore Defaults",
    }
)


@pytest.mark.parametrize("code", [code for code in LANGUAGE_CODES if code != "en"])
def test_no_dialog_button_falls_back_to_a_qt_standard_label(qt_app, code: str, tmp_path) -> None:
    """Every dialog button must be worded by the catalog, never by Qt.

    This is a separate failure mode from a hardcoded literal: the text is not in the source at
    all, it is generated by ``QDialogButtonBox`` from Qt's own catalogue.  It is invisible to
    a catalogue audit, because "Cancel" only becomes suspicious once it is *also* a catalog
    value.  The About dialog's Close button and the settings dialog's Cancel button both
    shipped reading English for exactly this reason, so the check is made independently of
    what the catalog contains.
    """
    set_language("en")
    config = ConfigManager(app_name="LiveStreamerTest", base_dir=tmp_path)
    config.load()

    dialogs: list[tuple[str, QWidget]] = [
        ("settings", SettingsDialog(config)),
        (
            "about",
            AboutDialog(
                engine_info={"python": "3.13.12", "python_vlc": "3.0.21"},
                paths={"data": "C:/data", "cache": "C:/cache"},
                diagnostics={"errors": 0, "warnings": 0},
            ),
        ),
        (
            "error",
            ErrorDialog(
                title="error_dialog.title",
                message=t("error.could_not_play", uri="rtsp://example.com/live"),
                on_retry=lambda: None,
            ),
        ),
    ]

    problems: list[str] = []
    for name, dialog in dialogs:
        switch_to(dialog, code)
        for button in dialog.findChildren(QAbstractButton):
            text = button.text().strip()
            if text and text in QT_STANDARD_LABELS:
                owner = button.objectName() or type(button).__name__
                problems.append(f"{name}: {text!r} on {owner}")
        dialog.deleteLater()

    assert not problems, f"[{code}] buttons still labelled by Qt: " + ", ".join(problems)


def clipped_labels(root: QWidget) -> list[str]:
    """Labels whose text is wider than the space the layout gave them.

    This is the "do not truncate because the translation is longer" requirement made
    checkable.  Labels that elide on purpose (stream names, URLs) are skipped, as are
    wrapping labels, which grow vertically instead.
    """
    from LiveStreamer.ui.widgets.common import ElidedLabel

    problems: list[str] = []
    for label in root.findChildren(QLabel):
        if isinstance(label, ElidedLabel) or label.wordWrap():
            continue
        # Labels on a stacked page that is not current were never laid out, so their width
        # is the widget default and measuring them would only produce noise.
        if not label.isVisible():
            continue
        text = label.text()
        if not text or label.width() <= 0:
            continue
        needed = label.fontMetrics().horizontalAdvance(text)
        if needed > label.width() + 1:
            problems.append(
                f"{label.objectName() or type(label).__name__} needs {needed}px "
                f"but has {label.width()}px: {text!r}"
            )
    return problems


def lay_out(widget: QWidget, width: int = 1280, height: int = 720) -> None:
    """Give *widget* a real geometry so label widths mean something.

    ``WA_DontShowOnScreen`` marks the widget as shown for layout purposes without putting
    a window on the desktop, which is what makes the nested layouts inside the scroll areas
    actually compute their children's sizes.
    """
    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    widget.resize(width, height)
    widget.show()
    QApplication.processEvents()
    layout = widget.layout()
    if layout is not None:
        layout.activate()
    QApplication.processEvents()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_no_label_is_truncated_in_the_header(qt_app, code: str) -> None:
    set_language("en")
    bar = UrlBar()
    bar.set_media_loaded(True)
    switch_to(bar, code)
    lay_out(bar, 1280, 120)
    problems = clipped_labels(bar)
    assert not problems, f"[{code}] " + "\n  ".join(problems)
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_no_label_is_truncated_in_the_control_bar(qt_app, code: str) -> None:
    set_language("en")
    bar = ControlBar()
    bar.set_media_loaded(True)
    bar.set_duration(3_600_000)
    bar.set_position(1_234_000, 3_600_000)
    bar.set_volume(100)
    bar.set_rate(1.5)
    switch_to(bar, code)
    lay_out(bar, 1280, 140)
    problems = clipped_labels(bar)
    assert not problems, f"[{code}] " + "\n  ".join(problems)
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_no_label_is_truncated_in_the_status_bar(qt_app, code: str) -> None:
    from LiveStreamer.player.state import PlaybackState

    set_language("en")
    bar = StatusBar()
    bar.set_state(PlaybackState.RECONNECTING)
    bar.set_media_summary(
        resolution="3840 × 2160",
        video_codec="hevc",
        fps="59.94 fps",
        bitrate="18.4 Mbps",
        is_live=True,
        transport="MPEG-DASH",
    )
    bar.set_subtitles(active="Studio subs", delay="+2.5 s")
    switch_to(bar, code)
    lay_out(bar, 1280, 40)
    problems = clipped_labels(bar)
    assert not problems, f"[{code}] " + "\n  ".join(problems)
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_no_label_is_truncated_in_the_info_panel(qt_app, code: str) -> None:
    from LiveStreamer.player.state import MediaInfo, PlaybackState

    set_language("en")
    panel = InfoPanel()
    panel.update_from(
        MediaInfo(
            title="A very long stream title that keeps going",
            width=3840,
            height=2160,
            video_codec="hevc",
            audio_codec="eac3",
            frame_rate=59.94,
            bitrate=18_400_000,
            kind=StreamKind.DASH,
        ),
        sample_catalog(),
        state=PlaybackState.RECONNECTING,
        position_ms=1_234_000,
        volume=100,
        muted=True,
        rate=1.5,
        subtitle_delay_ms=2500,
        subtitle_active="Studio subs",
        subtitle_rtl=True,
    )
    switch_to(panel, code)
    lay_out(panel, 320, 700)
    problems = clipped_labels(panel)
    assert not problems, f"[{code}] " + "\n  ".join(problems)
    panel.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_no_label_is_truncated_in_the_settings_dialog(qt_app, code: str, tmp_path) -> None:
    """Every page is measured, because German and Russian captions are the longest."""
    set_language("en")
    config = ConfigManager(app_name="LiveStreamerTest", base_dir=tmp_path)
    config.load()
    dialog = SettingsDialog(config)
    switch_to(dialog, code)
    lay_out(dialog, 900, 660)

    problems: list[str] = []
    for index in range(dialog.nav.count()):
        dialog._select_page(index)
        QApplication.processEvents()
        page = dialog.nav.item(index).text()
        problems.extend(f"page {page!r}: {issue}" for issue in clipped_labels(dialog))
    assert not problems, f"[{code}] " + "\n  ".join(problems)
    dialog.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_no_label_is_truncated_in_the_about_dialog(qt_app, code: str) -> None:
    set_language("en")
    dialog = AboutDialog(
        engine_info={
            "python": "3.13.12",
            "python_vlc": "3.0.21",
            "plugins": r"C:\Program Files\VideoLAN\VLC\plugins",
        },
        paths={"data": r"C:\Users\someone\AppData\Roaming\LiveStreamer", "cache": "C:/cache"},
        diagnostics={"errors": 3, "warnings": 128},
    )
    switch_to(dialog, code)
    lay_out(dialog, 660, 600)
    problems = clipped_labels(dialog)
    assert not problems, f"[{code}] " + "\n  ".join(problems)
    dialog.deleteLater()


# ======================================================================================
# Live switching
# ======================================================================================
def test_live_switch_rewords_every_widget(qt_app) -> None:
    """Switching language must change the rendered text, not just the catalog."""
    set_language("en")
    bar = ControlBar()
    bar.set_media_loaded(True)
    bar.set_playing(True)
    english = set(strings_in(bar))

    switch_to(bar, "ru")
    russian = set(strings_in(bar))

    assert english != russian, "the control bar did not re-word itself"
    leftovers = russian & untranslated_in("ru")
    assert not leftovers, f"still English after switching: {sorted(leftovers)}"
    bar.deleteLater()


def test_live_switch_round_trips(qt_app) -> None:
    """Going en -> fa -> en must restore the original wording exactly.

    The widget is normalised through one English retranslation first: a few controls carry
    a deliberately generic label until the first state event arrives (the play button says
    "Play / Pause" before anything is known and "Play" once it is), and that difference is
    about state, not about language.
    """
    set_language("en")
    bar = ControlBar()
    bar.set_media_loaded(True)
    switch_to(bar, "en")
    before = dict(strings_in(bar))

    switch_to(bar, "fa")
    switch_to(bar, "en")
    after = dict(strings_in(bar))

    assert set(before) == set(after), (
        f"lost: {sorted(set(before) - set(after))}  gained: {sorted(set(after) - set(before))}"
    )
    bar.deleteLater()


# ======================================================================================
# Right-to-left layout
# ======================================================================================
@pytest.mark.parametrize("code", ("fa", "ar"))
def test_rtl_languages_mirror_the_layout(qt_app, code: str) -> None:
    set_language("en")
    bar = UrlBar()
    switch_to(bar, code)
    assert bar.layoutDirection() == Qt.LayoutDirection.RightToLeft
    bar.deleteLater()


@pytest.mark.parametrize("code", ("en", "tr", "de", "fr", "es", "ru"))
def test_ltr_languages_do_not_mirror_the_layout(qt_app, code: str) -> None:
    set_language("fa")
    bar = UrlBar()
    switch_to(bar, code)
    assert bar.layoutDirection() == Qt.LayoutDirection.LeftToRight
    bar.deleteLater()


@pytest.mark.parametrize("code", LANGUAGE_CODES)
def test_urls_and_timecodes_stay_left_to_right(qt_app, code: str) -> None:
    """A URL must never be reversed, in any language."""
    set_language("en")
    bar = UrlBar()
    control = ControlBar()
    switch_to(bar, code)
    switch_to(control, code)

    for widget in (
        bar.url_input,
        control.duration_label,
        control.volume_label,
        control.speed_label,
    ):
        assert widget.layoutDirection() == Qt.LayoutDirection.LeftToRight, (
            f"{type(widget).__name__} was mirrored in {code}"
        )

    bar.deleteLater()
    control.deleteLater()


def test_direction_is_reversible(qt_app) -> None:
    bar = UrlBar()
    switch_to(bar, "fa")
    assert bar.layoutDirection() == Qt.LayoutDirection.RightToLeft
    switch_to(bar, "en")
    assert bar.layoutDirection() == Qt.LayoutDirection.LeftToRight
    bar.deleteLater()


# ======================================================================================
# Themes
# ======================================================================================
def test_rtl_stylesheet_overrides_are_conditional(qt_app) -> None:
    """The right-to-left rules must not leak into a left-to-right interface."""
    manager = ThemeManager()
    set_language("en")
    ltr = manager.render("dark")
    set_language("fa")
    rtl = manager.render("dark")
    set_language("ar")
    rtl_ar = manager.render("dark")

    assert manager.rtl is True
    assert rtl != ltr, "the RTL overrides were not appended"
    assert rtl_ar != ltr
    assert len(rtl) == len(rtl_ar), "both RTL languages must get the same sheet"
    set_language("en")
    assert manager.rtl is False
    assert manager.render("dark") == ltr
