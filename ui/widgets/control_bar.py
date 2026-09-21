"""The media controller: timeline plus the full transport and track control set.

Layout
------
Two rows, which is what separates a professional player from a minimal one:

1. **Timeline row** — elapsed time, the seek bar, total time.  The times sit either side of
   the bar so the eye reads "position ━━━ progress ━━━ duration" without a legend.
2. **Transport row** — previous, play/pause, stop, reload on the left; then volume; then the
   track and view controls (speed, audio, subtitles, aspect, screenshot, information,
   fullscreen) on the right.

The bar is a floating **overlay child** of the video container, positioned manually by
:meth:`VideoContainer.add_overlay` — never a member of any layout that determines the video's
available area.  This is a hard architectural rule: showing or hiding the controller must
never resize, move or re-fit the video by a single pixel.  The overlay is made a native
window so it stacks reliably above the (also native) libVLC render surface on Windows.

The widget is deliberately stateless with respect to playback: it emits intent through
signals and renders whatever state it is told to render.  Nothing here talks to the engine.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from LiveStreamer.i18n import t
from LiveStreamer.player.controls import RATE_PRESETS
from LiveStreamer.player.renderer import AspectRatioMode
from LiveStreamer.player.state import format_timecode
from LiveStreamer.ui import icons
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import (
    IconButton,
    mirror_alignment,
    palette,
    pin_left_to_right,
)
from LiveStreamer.ui.widgets.seek_slider import SeekSlider

__all__ = ["ControlBar"]

logger = logging.getLogger(__name__)


class ControlBar(QFrame):
    """The bottom media controller.

    Signals express user intent; the main window decides what to do with each one.
    """

    # -- Transport ---------------------------------------------------------------------
    play_pause_clicked = Signal()
    stop_clicked = Signal()
    previous_clicked = Signal()
    next_clicked = Signal()
    reload_clicked = Signal()
    seek_requested = Signal(int)
    skip_backward_clicked = Signal()
    skip_forward_clicked = Signal()

    # -- Audio -------------------------------------------------------------------------
    volume_changed = Signal(int)
    mute_toggled = Signal()

    # -- Track and view menus ----------------------------------------------------------
    audio_menu_requested = Signal()
    subtitle_menu_requested = Signal()
    speed_menu_requested = Signal()
    aspect_menu_requested = Signal()

    # -- Actions -----------------------------------------------------------------------
    screenshot_clicked = Signal()
    info_toggled = Signal(bool)
    fullscreen_toggled = Signal()

    #: How much one wheel notch changes the volume.
    VOLUME_STEP = 5

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ControlBar")
        self._palette: Palette = palette()
        self._volume = 80
        self._muted = False
        self._has_media = False
        self._rate = 1.0
        #: Temporary drag-preview target in ms while the timeline handle is being
        #: dragged, or ``None`` when not scrubbing.  Visual only: the real seek
        #: still happens once, on release, through the existing ``seek_requested``
        #: pipeline.  Cleared on release so labels re-sync to actual playback.
        self._scrub_preview_ms: int | None = None
        #: State behind the labels whose text depends on more than the catalog, so
        #: :meth:`retranslate` can rebuild them faithfully.
        self._playing = False
        self._fullscreen = False
        self._subtitle_active = False
        self._subtitle_label = ""
        self._audio_label = ""

        root = QVBoxLayout(self)
        # Generous internal padding: the bar is a floating glass panel over the picture, and
        # controls pressed against its edge read as cramped rather than considered.
        root.setContentsMargins(18, 9, 18, 11)
        root.setSpacing(5)

        root.addWidget(self._build_timeline_row())
        root.addWidget(self._build_transport_row())

        # Timecodes and numeric readouts keep their left-to-right reading order even in a
        # mirrored layout: "9:59:59" and "0.25x" are values, not prose.
        pin_left_to_right(
            self.elapsed_label,
            self.duration_label,
            self.volume_label,
            self.speed_label,
        )

        self.apply_palette(self._palette)
        self.set_media_loaded(False)

    # ==================================================================================
    # Construction
    # ==================================================================================
    def _build_timeline_row(self) -> QWidget:
        """Elapsed time, the seek bar and total time on one line."""
        row = QFrame(self)
        row.setObjectName("TimelinePanel")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        # No gap: the groove must stick to the elapsed/remaining labels.  The
        # labels already carry 4 px of horizontal QSS padding and the slider
        # keeps its own 7 px handle inset, so this is tight without colliding.
        layout.setSpacing(0)

        self.elapsed_label = QLabel("--:--", row)
        self.elapsed_label.setObjectName("TimeLabel")
        # Wide enough for "00:00" through "9:59:59" at the monospaced time font without
        # ever clipping or shifting the slider as digits change.
        self.elapsed_label.setMinimumWidth(64)
        # Height 20, bottom-anchored: 42 - 20/2 = 32, exactly the groove centre
        # (slider height 42, groove centre 32), so the text sits ON the track
        # line for any font instead of floating above or below it.
        self.elapsed_label.setFixedHeight(20)
        self.elapsed_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        # Bottom-anchored (not row-centred): the seek slider reserves its top band
        # for the floating time bubble and bottom-anchors the groove, so a label
        # stretched to the full row height would float ~12 px above the track.
        # Anchoring both labels to the bottom puts their text back on the track line.
        layout.addWidget(self.elapsed_label, 0, Qt.AlignmentFlag.AlignBottom)

        self.seek_slider = SeekSlider(row)
        self.seek_slider.seek_requested.connect(self.seek_requested)
        # Live drag preview: update the time labels immediately from the pointer
        # position (no libVLC wait).  The actual seek still fires once on release
        # via ``seek_requested`` — this signal never seeks.
        self.seek_slider.scrub_preview.connect(self._on_scrub_preview)
        self.seek_slider.scrub_finished.connect(self._on_scrub_finished)
        layout.addWidget(self.seek_slider, 1)

        self.duration_label = QLabel("--:--", row)
        self.duration_label.setObjectName("TimeLabel")
        self.duration_label.setMinimumWidth(64)
        # Same as the elapsed label: text centred on the groove centre.
        self.duration_label.setFixedHeight(20)
        self.duration_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter
        )
        # See above: anchored to the track line, not the row centre.
        layout.addWidget(self.duration_label, 0, Qt.AlignmentFlag.AlignBottom)
        return row

    def _build_transport_row(self) -> QWidget:
        """Transport buttons on the left, view controls on the right."""
        row = QFrame(self)
        row.setObjectName("TimelinePanel")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # -- Left: transport -----------------------------------------------------------
        self.previous_button = IconButton(
            icons.IconName.PREVIOUS,
            tooltip=t("control.previous"),
            size=34,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.previous_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.previous_button.clicked.connect(self.previous_clicked)
        layout.addWidget(self.previous_button)

        self.play_button = IconButton(
            icons.IconName.PLAY, tooltip=t("control.play_pause"), size=42, icon_size=20, parent=row
        )
        # The primary control gets the accent treatment from the stylesheet.
        self.play_button.setObjectName("PlayButton")
        self.play_button.set_color_role("on_accent")
        # NoFocus: the global Space shortcut owns pause.  If this button could take focus,
        # a focused Space press would fire both the shortcut and the button — pausing twice.
        self.play_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_button.clicked.connect(self.play_pause_clicked)
        layout.addWidget(self.play_button)

        self.stop_button = IconButton(
            icons.IconName.STOP,
            tooltip=t("control.stop"),
            size=34,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.stop_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stop_button.clicked.connect(self.stop_clicked)
        layout.addWidget(self.stop_button)

        self.reload_button = IconButton(
            icons.IconName.RELOAD,
            tooltip=t("control.reload"),
            size=34,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.reload_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.reload_button.clicked.connect(self.reload_clicked)
        layout.addWidget(self.reload_button)

        self.next_button = IconButton(
            icons.IconName.NEXT,
            tooltip=t("control.next"),
            size=34,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.next_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_button.clicked.connect(self.next_clicked)

        layout.addSpacing(6)
        layout.addWidget(self._vertical_rule(row))

        # -- Centre-left: volume -------------------------------------------------------
        self.mute_button = IconButton(
            icons.IconName.VOLUME_HIGH,
            tooltip=t("control.mute"),
            size=32,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.mute_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mute_button.clicked.connect(self.mute_toggled)
        layout.addWidget(self.mute_button)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal, row)
        self.volume_slider.setObjectName("VolumeSlider")
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(self._volume)
        self.volume_slider.setFixedWidth(110)
        self.volume_slider.setToolTip(t("control.volume"))
        self.volume_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.volume_slider.valueChanged.connect(self._on_volume_slider)
        layout.addWidget(self.volume_slider)

        self.volume_label = QLabel("80", row)
        self.volume_label.setObjectName("ValueLabel")
        # 26 px clips "100" in some font/DPI combinations; 30 px holds all three digits.
        self.volume_label.setFixedWidth(30)
        self.volume_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self.volume_label)

        layout.addStretch(1)

        # -- Right: tracks and view ----------------------------------------------------
        self.speed_button = self._menu_button(
            icons.IconName.SPEED, t("control.speed"), row, self.speed_menu_requested
        )
        self.speed_label = QLabel("1.0x", row)
        self.speed_label.setObjectName("ValueLabel")
        # 40 px holds "0.25x" and "4.0x" without clipping at any DPI.
        self.speed_label.setFixedWidth(40)
        self.speed_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self.speed_label)
        layout.addWidget(self.speed_button)

        self.audio_button = self._menu_button(
            icons.IconName.AUDIO, t("control.audio"), row, self.audio_menu_requested
        )
        layout.addWidget(self.audio_button)

        self.subtitle_button = self._menu_button(
            icons.IconName.SUBTITLES, t("control.subtitles_toggle"), row, self.subtitle_menu_requested
        )
        layout.addWidget(self.subtitle_button)

        self.aspect_button = self._menu_button(
            icons.IconName.ASPECT, t("control.aspect"), row, self.aspect_menu_requested
        )
        layout.addWidget(self.aspect_button)

        layout.addSpacing(6)
        layout.addWidget(self._vertical_rule(row))

        self.screenshot_button = IconButton(
            icons.IconName.SCREENSHOT,
            tooltip=t("control.screenshot"),
            size=32,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.screenshot_button.clicked.connect(self.screenshot_clicked)
        layout.addWidget(self.screenshot_button)

        self.info_button = IconButton(
            icons.IconName.INFO,
            tooltip=t("control.info"),
            size=32,
            color_role="secondary",
            hover_color_role="primary",
            checkable=True,
            parent=row,
        )
        self.info_button.toggled.connect(self.info_toggled)
        layout.addWidget(self.info_button)

        self.fullscreen_button = IconButton(
            icons.IconName.FULLSCREEN,
            tooltip=t("control.fullscreen"),
            size=32,
            color_role="secondary",
            hover_color_role="primary",
            parent=row,
        )
        self.fullscreen_button.clicked.connect(self.fullscreen_toggled)
        layout.addWidget(self.fullscreen_button)

        return row

    def _menu_button(
        self, icon_name: str, tooltip: str, parent: QWidget, signal: Signal
    ) -> QToolButton:
        """Build a tool button that pops a menu when clicked.

        A tool button rather than a push button because it can carry a menu indicator, and
        because the QSS gives it the compact padding the right-hand cluster needs.
        """
        button = QToolButton(parent)
        button.setIcon(icons.icon(icon_name, self._palette.text_secondary, 18))
        button.setIconSize(QSize(18, 18))
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(30, 30)
        # Deliberately NOT InstantPopup: that mode shows any previously attached menu
        # directly on press and never emits ``clicked``, which would freeze the menu
        # contents at whatever the engine reported the first time.  The button stays a
        # plain click source; the main window rebuilds the menu and calls ``showMenu()``.
        button.setProperty("iconName", icon_name)
        button.clicked.connect(signal)
        return button

    @staticmethod
    def _vertical_rule(parent: QWidget) -> QFrame:
        """A short vertical divider between control groups."""
        rule = QFrame(parent)
        rule.setObjectName("VSeparator")
        rule.setFixedWidth(1)
        rule.setFixedHeight(20)
        return rule

    # ==================================================================================
    # State updates
    # ==================================================================================
    def set_playing(self, playing: bool) -> None:
        """Switch the play button between the play and pause glyphs."""
        self._playing = bool(playing)
        self.play_button.set_icon_name(
            icons.IconName.PAUSE if playing else icons.IconName.PLAY
        )
        self.play_button.setToolTip(t("control.pause") if playing else t("control.play"))

    def set_position(self, position_ms: int, duration_ms: int) -> None:
        """Update the timeline, the elapsed label and the remaining-time label.

        The right-hand label always shows *remaining* time — ``00:32 ━━●━━ 01:48`` —
        which is the convention every commercial player follows.
        """
        self.seek_slider.set_position(position_ms, duration_ms)
        self.elapsed_label.setText(format_timecode(position_ms))
        # Remaining = duration - elapsed.  ``duration_ms`` may legitimately be 0 here
        # (engine still probing); the slider holds the real duration, so prefer that.
        if not self.seek_slider.is_live:
            effective = max(int(duration_ms), self.seek_slider.duration_ms)
            remaining = max(0, effective - int(position_ms))
            self.duration_label.setText(format_timecode(remaining))

    def _on_scrub_preview(self, preview_ms: int) -> None:
        """Show the drag target immediately in the time labels.

        Called continuously while the handle is dragged, with the
        pointer-derived target.  Visual only: no seek, no engine call, no
        blocking — the existing ``seek_requested``-on-release pipeline performs
        the single real seek.  The slider itself already tracks the pointer
        internally; this keeps the text labels in step with it.
        """
        if self.seek_slider.is_live:
            return
        self._scrub_preview_ms = max(0, int(preview_ms))
        self.elapsed_label.setText(format_timecode(self._scrub_preview_ms))
        effective = max(self.seek_slider.duration_ms, self._scrub_preview_ms)
        remaining = max(0, effective - self._scrub_preview_ms)
        self.duration_label.setText(format_timecode(remaining))

    def _on_scrub_finished(self) -> None:
        """Clear the temporary drag-preview state on release.

        The slider already shows the requested position and ``seek_requested``
        fires the single real seek; the next engine position update re-syncs
        the labels to actual playback.
        """
        self._scrub_preview_ms = None

    def set_duration(self, duration_ms: int, *, is_live: bool = False) -> None:
        """Update the remaining-time label and the timeline's live state."""
        self.seek_slider.set_duration(duration_ms)
        self.seek_slider.set_live(is_live)
        if is_live:
            self.duration_label.setText(t("status.live"))
        else:
            # Remaining = full length until the first position update refines it.
            self.duration_label.setText(format_timecode(max(0, duration_ms)))

    def set_buffered_fraction(self, fraction: float) -> None:
        """Show how much of the stream has been buffered."""
        self.seek_slider.set_buffered_fraction(fraction)

    def set_seekable(self, seekable: bool) -> None:
        """Enable or disable the timeline."""
        self.seek_slider.set_seekable(seekable)

    def set_volume(self, volume: int, *, muted: bool | None = None) -> None:
        """Update the volume slider and its icon."""
        self._volume = max(0, min(100, int(volume)))
        if muted is not None:
            self._muted = bool(muted)

        # Block signals so programmatic updates do not echo back as user input.
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(self._volume)
        self.volume_slider.blockSignals(False)

        self.volume_label.setText(str(self._volume))
        self._refresh_volume_icon()

    def set_muted(self, muted: bool) -> None:
        """Update the mute state."""
        self._muted = bool(muted)
        self._refresh_volume_icon()

    def _refresh_volume_icon(self) -> None:
        """Pick the volume glyph that matches the current level and mute state."""
        if self._muted or self._volume == 0:
            name = icons.IconName.VOLUME_MUTE
            tooltip = t("control.unmute")
        elif self._volume < 45:
            name = icons.IconName.VOLUME_LOW
            tooltip = t("control.mute")
        else:
            name = icons.IconName.VOLUME_HIGH
            tooltip = t("control.mute")
        self.mute_button.set_icon_name(name)
        self.mute_button.setToolTip(tooltip)
        # Muting is a state, so it is the one control that keeps a colour when inactive —
        # and it keeps it on hover too, rather than brightening into the neutral colour.
        self.mute_button.set_color_role("danger" if self._muted else "secondary")
        self.mute_button.set_hover_color_role("danger" if self._muted else "primary")

    def set_rate(self, rate: float) -> None:
        """Update the speed indicator."""
        self._rate = float(rate)
        self.speed_label.setText(f"{self._rate:g}x")
        # Speed is only worth highlighting when it is not the default.
        self.speed_button.setProperty("active", abs(self._rate - 1.0) > 1e-6)
        self.speed_label.setObjectName("AccentLabel" if abs(self._rate - 1.0) > 1e-6 else "ValueLabel")
        self.speed_label.style().unpolish(self.speed_label)
        self.speed_label.style().polish(self.speed_label)

    def set_subtitle_active(self, active: bool, *, label: str = "") -> None:
        """Highlight the subtitle button when subtitles are on."""
        self._subtitle_active = bool(active)
        self._subtitle_label = label
        self.subtitle_button.setProperty("active", active)
        tooltip = t("control.subtitles")
        if label:
            tooltip = t("control.subtitles_with", label=label)
        self.subtitle_button.setToolTip(tooltip)
        self.subtitle_button.style().unpolish(self.subtitle_button)
        self.subtitle_button.style().polish(self.subtitle_button)

    def set_audio_label(self, label: str) -> None:
        """Set the audio track tooltip."""
        self._audio_label = label
        self.audio_button.setToolTip(
            t("control.audio_with", label=label) if label else t("control.audio")
        )

    def set_fullscreen(self, fullscreen: bool) -> None:
        """Switch the fullscreen glyph."""
        self._fullscreen = bool(fullscreen)
        self.fullscreen_button.set_icon_name(
            icons.IconName.FULLSCREEN_EXIT if fullscreen else icons.IconName.FULLSCREEN
        )
        self.fullscreen_button.setToolTip(
            t("control.exit_fullscreen") if fullscreen else t("control.fullscreen")
        )

    def set_info_checked(self, checked: bool) -> None:
        """Sync the information button without emitting its signal."""
        self.info_button.blockSignals(True)
        self.info_button.setChecked(checked)
        self.info_button.blockSignals(False)

    def set_media_loaded(self, loaded: bool) -> None:
        """Enable the controls that require media.

        Disabling rather than hiding keeps the bar's geometry stable, so the interface does
        not jump around as streams are opened and closed.
        """
        self._has_media = loaded
        for widget in (
            self.play_button,
            self.stop_button,
            self.reload_button,
            self.screenshot_button,
            self.seek_slider,
            self.audio_button,
            self.subtitle_button,
            self.speed_button,
            self.aspect_button,
        ):
            widget.setEnabled(loaded)

        if not loaded:
            self._scrub_preview_ms = None
            self.elapsed_label.setText("--:--")
            self.duration_label.setText("--:--")
            self.seek_slider.set_position(0, 0)
            self.seek_slider.set_duration(0)
            self.seek_slider.set_buffered(0)
            self.seek_slider.set_live(False)

    def set_navigation_available(self, *, previous: bool, next: bool) -> None:
        """Enable the previous/next buttons only when the playlist has somewhere to go."""
        self.previous_button.setEnabled(previous)
        self.next_button.setEnabled(next)

    # ==================================================================================
    # Interaction
    # ==================================================================================
    def _on_volume_slider(self, value: int) -> None:
        """Forward a user-driven volume change."""
        self._volume = int(value)
        self.volume_label.setText(str(self._volume))
        if self._muted and value > 0:
            # Dragging the slider up is an implicit unmute.
            self._muted = False
        self._refresh_volume_icon()
        self.volume_changed.emit(self._volume)

    def adjust_volume(self, delta: int) -> None:
        """Change the volume by *delta*, used by the wheel and the Up/Down keys."""
        self.volume_slider.setValue(max(0, min(100, self._volume + delta)))

    def attach_menu(self, which: str, menu: QMenu) -> None:
        """Attach a freshly built menu to one of the menu buttons and pop it up.

        The previous menu object is deleted so menus rebuilt on every click cannot leak.
        ``showMenu()`` is deferred by a zero-delay single shot: the click handler returns
        first (a synchronous popup loop inside a signal handler risks re-entrancy), then
        the menu opens on the next event-loop pass.
        """
        button = {
            "audio": self.audio_button,
            "subtitle": self.subtitle_button,
            "speed": self.speed_button,
            "aspect": self.aspect_button,
        }.get(which)
        if button is None:
            logger.warning("unknown menu button %r", which)
            return
        old = button.menu()
        if old is not None:
            old.deleteLater()
        button.setMenu(menu)
        QTimer.singleShot(0, button.showMenu)

    def speed_menu(self, current_rate: float, on_select) -> QMenu:
        """Build the playback-speed menu.

        Provided here rather than in the main window because the preset list belongs to the
        player layer, and this keeps the two in step.
        """
        menu = QMenu(self)
        for rate in RATE_PRESETS:
            text = f"{rate:g}x"
            if rate == 1.0:
                text = t("control.speed_normal", rate=f"{rate:g}")
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(abs(rate - current_rate) < 1e-6)
            action.triggered.connect(lambda _checked=False, value=rate: on_select(value))
        menu.addSeparator()
        reset = menu.addAction(t("control.speed_reset"))
        reset.triggered.connect(lambda: on_select(1.0))
        return menu

    def aspect_menu(self, current: AspectRatioMode, on_select) -> QMenu:
        """Build the aspect-ratio menu."""
        menu = QMenu(self)
        for mode in AspectRatioMode:
            action = menu.addAction(mode.label)
            action.setCheckable(True)
            action.setChecked(mode is current)
            action.triggered.connect(lambda _checked=False, value=mode: on_select(value))
        return menu

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Re-read every string from the catalog.

        Each state-dependent label is rebuilt from the state stored when it was last set,
        so a language change never resets the play glyph, the mute state, the active
        subtitle track or the fullscreen indicator.
        """
        self.previous_button.setToolTip(t("control.previous"))
        self.play_button.setToolTip(t("control.play_pause"))
        self.stop_button.setToolTip(t("control.stop"))
        self.reload_button.setToolTip(t("control.reload"))
        self.next_button.setToolTip(t("control.next"))
        self.volume_slider.setToolTip(t("control.volume"))
        self.speed_button.setToolTip(t("control.speed"))
        self.audio_button.setToolTip(t("control.audio"))
        self.subtitle_button.setToolTip(t("control.subtitles_toggle"))
        self.aspect_button.setToolTip(t("control.aspect"))
        self.screenshot_button.setToolTip(t("control.screenshot"))
        self.info_button.setToolTip(t("control.info"))

        self.set_playing(self._playing)
        self._refresh_volume_icon()
        self.set_subtitle_active(self._subtitle_active, label=self._subtitle_label)
        self.set_audio_label(self._audio_label)
        self.set_fullscreen(self._fullscreen)
        # The timeline reads "LIVE" for a live source; a seekable one is unaffected.
        if self.seek_slider.is_live:
            self.duration_label.setText(t("status.live"))
        # Qt does not mirror explicit alignments, so the labels that hug the seek bar and
        # the volume groove have to be re-aligned whenever the reading direction changes.
        self.elapsed_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        self.duration_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter
        )
        self.volume_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        self.speed_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        self.seek_slider.update()

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Re-render the icons and the timeline in the new palette."""
        self._palette = palette_
        self.play_button.apply_palette(palette_)
        self.previous_button.apply_palette(palette_)
        self.next_button.apply_palette(palette_)
        self.stop_button.apply_palette(palette_)
        self.reload_button.apply_palette(palette_)
        self.mute_button.apply_palette(palette_)
        self.screenshot_button.apply_palette(palette_)
        self.info_button.apply_palette(palette_)
        self.fullscreen_button.apply_palette(palette_)
        self.seek_slider.apply_palette(palette_)

        for button in (
            self.speed_button,
            self.audio_button,
            self.subtitle_button,
            self.aspect_button,
        ):
            name = str(button.property("iconName") or "")
            if name:
                button.setIcon(icons.icon(name, palette_.text_secondary, 18))

        # Restore the accent highlight on the speed label if a non-default rate is active.
        self.set_rate(self._rate)
