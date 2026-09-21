"""The subtitle menu, built as a rich control surface rather than a plain track list.

The brief asks for a subtitle experience comparable to VLC or PotPlayer, and that means the
menu has to do more than list tracks.  This one provides, in a single place:

* every track, labelled with its language, codec, encoding and whether it is external,
* an explicit **Disable** entry, always present and always first,
* **synchronisation** controls (``+0.5 s`` / ``-0.5 s`` / reset) showing the current offset,
* a **style** submenu with the presets, since font and outline changes are a two-click
  operation for a viewer, not a settings-dialog expedition,
* **Load subtitle file…** and a jump to the full subtitle settings.

Building it here rather than in the main window keeps the menu's structure next to the
:class:`~LiveStreamer.subtitles.tracks.TrackCatalog` that supplies its contents.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QWidget

from LiveStreamer.i18n import t
from LiveStreamer.player.controls import SUBTITLE_DELAY_STEP_MS
from LiveStreamer.subtitles.styles import STYLE_PRESETS, StylePreset
from LiveStreamer.subtitles.tracks import TrackCatalog
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import Palette

__all__ = ["SubtitleMenuBuilder"]

logger = logging.getLogger(__name__)

#: Extra synchronisation steps offered beyond the standard half second.
_COARSE_STEP_MS = 2000


class SubtitleMenuBuilder:
    """Constructs the subtitle menu from a catalog plus a set of callbacks.

    Holding the callbacks as a bundle keeps the menu-building code free of any knowledge of
    the controller or the window, so the same menu can be used from the control bar, a
    keyboard shortcut or a future compact mode.
    """

    def __init__(
        self,
        *,
        on_select_track: Callable[[int], None],
        on_adjust_delay: Callable[[int], None],
        on_reset_delay: Callable[[], None],
        on_apply_preset: Callable[[StylePreset], None],
        on_load_file: Callable[[], None],
        on_open_settings: Callable[[], None],
    ) -> None:
        self._on_select_track = on_select_track
        self._on_adjust_delay = on_adjust_delay
        self._on_reset_delay = on_reset_delay
        self._on_apply_preset = on_apply_preset
        self._on_load_file = on_load_file
        self._on_open_settings = on_open_settings

    def build(
        self,
        parent: QWidget,
        catalog: TrackCatalog,
        *,
        current_track_id: int,
        delay_ms: int,
        preferred_languages: list[str],
        palette: Palette,
        current_preset: StylePreset | None = None,
        has_media: bool = True,
    ) -> QMenu:
        """Assemble the menu.

        Parameters
        ----------
        catalog:
            The current track catalog; empty catalogs still produce a usable menu so the
            control never appears broken.
        current_track_id:
            The active track, or ``-1`` when subtitles are off.
        delay_ms:
            The active synchronisation offset, shown next to the delay controls.
        """
        menu = QMenu(parent)
        menu.setToolTipsVisible(True)

        self._add_track_section(menu, catalog, current_track_id, preferred_languages, palette)
        menu.addSeparator()
        self._add_delay_section(menu, delay_ms, palette)
        menu.addSeparator()
        self._add_style_section(menu, current_preset, palette)
        menu.addSeparator()
        self._add_file_section(menu, palette, has_media)
        return menu

    # ----------------------------------------------------------------------------------
    # Sections
    # ----------------------------------------------------------------------------------
    def _add_track_section(
        self,
        menu: QMenu,
        catalog: TrackCatalog,
        current_track_id: int,
        preferred_languages: list[str],
        palette: Palette,
    ) -> None:
        """The track list: Disable first, then tracks in preference order."""
        entries = catalog.subtitle_menu(preferred_languages)

        if not catalog.has_subtitles:
            hint = QAction(t("subtitle_menu.no_tracks"), menu)
            hint.setEnabled(False)
            menu.addAction(hint)

        group = QActionGroup(menu)
        group.setExclusive(True)

        for track_id, label in entries:
            action = QAction(label, menu)
            action.setCheckable(True)
            action.setChecked(track_id == current_track_id or (track_id < 0 and current_track_id < 0))
            if track_id < 0:
                action.setIcon(icons.icon(icons.IconName.CLOSE, palette.text_muted, 14))
            else:
                action.setIcon(icons.icon(icons.IconName.SUBTITLES, palette.text_secondary, 14))
            action.triggered.connect(
                lambda _checked=False, value=track_id: self._on_select_track(value)
            )
            group.addAction(action)
            menu.addAction(action)

    def _add_delay_section(self, menu: QMenu, delay_ms: int, palette: Palette) -> None:
        """Synchronisation controls, with the current offset visible."""
        header = QAction(t("subtitle_menu.synchronisation", delay=_format_delay(delay_ms)), menu)
        header.setEnabled(False)
        menu.addAction(header)

        step = f"{SUBTITLE_DELAY_STEP_MS / 1000:g}"
        back = QAction(t("subtitle_menu.back", step=step), menu)
        back.setIcon(icons.icon(icons.IconName.BACKWARD, palette.text_secondary, 14))
        back.triggered.connect(
            lambda: self._on_adjust_delay(-SUBTITLE_DELAY_STEP_MS)
        )
        menu.addAction(back)

        forward = QAction(t("subtitle_menu.forward", step=step), menu)
        forward.setIcon(icons.icon(icons.IconName.FORWARD, palette.text_secondary, 14))
        forward.triggered.connect(
            lambda: self._on_adjust_delay(SUBTITLE_DELAY_STEP_MS)
        )
        menu.addAction(forward)

        # Coarse steps are genuinely useful for subtitles authored for a different frame rate,
        # where the offset can be seconds rather than fractions of one.
        coarse = menu.addMenu(t("subtitle_menu.coarse"))
        coarse.setIcon(icons.icon(icons.IconName.SYNC, palette.text_secondary, 14))
        coarse_step = f"{_COARSE_STEP_MS / 1000:g}"
        for delta_ms, key in (
            (-_COARSE_STEP_MS, "subtitle_menu.coarse_back"),
            (_COARSE_STEP_MS, "subtitle_menu.coarse_forward"),
        ):
            action = coarse.addAction(t(key, step=coarse_step))
            action.triggered.connect(
                lambda _checked=False, value=delta_ms: self._on_adjust_delay(value)
            )

        reset = QAction(t("subtitle_menu.reset_sync"), menu)
        reset.setEnabled(delay_ms != 0)
        reset.triggered.connect(self._on_reset_delay)
        menu.addAction(reset)

    def _add_style_section(
        self, menu: QMenu, current_preset: StylePreset | None, palette: Palette
    ) -> None:
        """Style presets, applied to the running session's external subtitles."""
        style_menu = menu.addMenu(t("subtitle_menu.style"))
        style_menu.setIcon(icons.icon(icons.IconName.EDIT, palette.text_secondary, 14))

        group = QActionGroup(style_menu)
        group.setExclusive(True)
        for preset in StylePreset:
            action = QAction(preset.label, style_menu)
            action.setCheckable(True)
            action.setChecked(preset is current_preset)
            action.triggered.connect(
                lambda _checked=False, value=preset: self._on_apply_preset(value)
            )
            group.addAction(action)
            style_menu.addAction(action)

        style_menu.addSeparator()
        settings = style_menu.addAction(t("subtitle_menu.settings"))
        settings.triggered.connect(self._on_open_settings)

    def _add_file_section(self, menu: QMenu, palette: Palette, has_media: bool) -> None:
        """Actions that operate on files rather than tracks."""
        load = QAction(t("subtitle_menu.load_file"), menu)
        load.setIcon(icons.icon(icons.IconName.FOLDER, palette.text_secondary, 14))
        load.setEnabled(has_media)
        load.setToolTip(t("subtitle_menu.load_file_tooltip"))
        load.triggered.connect(self._on_load_file)
        menu.addAction(load)

        settings = QAction(t("subtitle_menu.settings"), menu)
        settings.setIcon(icons.icon(icons.IconName.SETTINGS, palette.text_secondary, 14))
        settings.triggered.connect(self._on_open_settings)
        menu.addAction(settings)


def _format_delay(delay_ms: int) -> str:
    """Format a subtitle offset for display, using a true minus sign."""
    if delay_ms == 0:
        return "0.0 s"
    sign = "+" if delay_ms > 0 else "\u2212"
    return f"{sign}{abs(delay_ms) / 1000:.1f} s"
