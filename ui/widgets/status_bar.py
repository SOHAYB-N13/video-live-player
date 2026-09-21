"""The status bar: a quiet, always-accurate summary of the current session.

A status bar earns its place by answering the questions a viewer actually asks without
opening a dialog: *is it connected, what am I watching, and are subtitles on?*

Each indicator is a plain label updated in place.  Nothing here animates or draws attention;
the information is there when looked for and invisible when not.

Everything the bar can say comes from the translation catalog.  Because each indicator is
built from its inputs rather than stored as finished text, :meth:`StatusBar.retranslate`
simply replays the last inputs and the whole strip comes back in the new language.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget

from LiveStreamer.i18n import t
from LiveStreamer.player.state import PlaybackState
from LiveStreamer.ui.themes.palettes import Palette
from LiveStreamer.ui.widgets.common import (
    Separator,
    StatusDot,
    mirror_alignment,
    palette,
)

__all__ = ["StatusBar"]

logger = logging.getLogger(__name__)

#: Connection state shown by the indicator dot, mapped from the playback state.
_STATE_TO_INDICATOR: dict[PlaybackState, str] = {
    PlaybackState.IDLE: "idle",
    PlaybackState.OPENING: "buffering",
    PlaybackState.BUFFERING: "buffering",
    PlaybackState.PLAYING: "connected",
    PlaybackState.PAUSED: "connected",
    PlaybackState.RECONNECTING: "reconnecting",
    PlaybackState.STOPPED: "idle",
    PlaybackState.ENDED: "idle",
    PlaybackState.ERROR: "error",
}

#: Catalog key for each state's wording.
_STATE_KEYS: dict[PlaybackState, str] = {
    PlaybackState.IDLE: "status.idle",
    PlaybackState.OPENING: "status.opening",
    PlaybackState.BUFFERING: "status.buffering",
    PlaybackState.PLAYING: "status.playing",
    PlaybackState.PAUSED: "status.paused",
    PlaybackState.RECONNECTING: "status.reconnecting",
    PlaybackState.STOPPED: "status.stopped",
    PlaybackState.ENDED: "status.ended",
    PlaybackState.ERROR: "status.error",
}

#: Values that mean "no subtitle track", in the catalog's own wording plus the engine's
#: canonical English sentinels (libVLC reports ``"Disable"`` for the pseudo-track).
_DISABLED_SUBTITLE_WORDS = frozenset({"", "off", "disable", "disabled", "none"})


class StatusBar(QFrame):
    """The bottom status strip."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusBar")
        self._palette: Palette = palette()
        #: Last inputs, kept so a language change can rebuild every label verbatim.
        self._state: PlaybackState = PlaybackState.IDLE
        self._media_args: dict[str, object] = {}
        self._subtitle_args: dict[str, object] = {}
        self._message = ""
        self._message_error = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(8)

        self.indicator = StatusDot(self)
        layout.addWidget(self.indicator)

        self.state_label = QLabel(t("status.idle"), self)
        self.state_label.setObjectName("MutedLabel")
        self.state_label.setMinimumWidth(84)
        layout.addWidget(self.state_label)

        layout.addWidget(Separator(vertical=True, parent=self))

        self.media_label = QLabel("", self)
        self.media_label.setObjectName("MutedLabel")
        self.media_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.media_label, 1)

        self.subtitle_label = QLabel(t("status.subtitles_off"), self)
        self.subtitle_label.setObjectName("MutedLabel")
        layout.addWidget(self.subtitle_label)

        layout.addWidget(Separator(vertical=True, parent=self))

        self.message_label = QLabel("", self)
        self.message_label.setObjectName("MutedLabel")
        self.message_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self.message_label)

        self.apply_palette(self._palette)

    # ==================================================================================
    # Updates
    # ==================================================================================
    def set_state(self, state: PlaybackState) -> None:
        """Reflect the playback state in the indicator and the wording."""
        self._state = state
        self.indicator.set_state(_STATE_TO_INDICATOR.get(state, "idle"))
        key = _STATE_KEYS.get(state)
        self.state_label.setText(t(key) if key else str(state.value).capitalize())

    def set_media_summary(
        self,
        *,
        resolution: str = "",
        video_codec: str = "",
        fps: str = "",
        bitrate: str = "",
        is_live: bool = False,
        transport: str = "",
    ) -> None:
        """Show a compact description of the stream.

        Built as a single joined string rather than separate labels so it degrades gracefully:
        when a field is unknown it simply drops out of the line.
        """
        self._media_args = {
            "resolution": resolution,
            "video_codec": video_codec,
            "fps": fps,
            "bitrate": bitrate,
            "is_live": is_live,
            "transport": transport,
        }
        self._render_media_summary()

    def _render_media_summary(self) -> None:
        """Join the stored stream facts into one line, in the active language."""
        args = self._media_args
        parts: list[str] = []
        if args.get("transport"):
            parts.append(str(args["transport"]))
        if args.get("is_live"):
            parts.append(t("status.live"))
        resolution = str(args.get("resolution") or "")
        if resolution and resolution != "—":
            parts.append(resolution)
        codec = str(args.get("video_codec") or "")
        if codec and codec != "—":
            # Codec tags (h264, hevc, av1) are Latin identifiers in every language, so the
            # existing upper-casing is safe and is kept for the original look.
            parts.append(codec.upper())
        fps = str(args.get("fps") or "")
        if fps and fps != "—":
            parts.append(fps)
        bitrate = str(args.get("bitrate") or "")
        if bitrate and bitrate != "—":
            parts.append(bitrate)
        self.media_label.setText("  ·  ".join(parts))

    def set_subtitles(self, *, active: str = "off", delay: str = "", rtl: bool = False) -> None:
        """Describe the active subtitle track and its synchronisation offset."""
        self._subtitle_args = {"active": active, "delay": delay, "rtl": rtl}
        self._render_subtitles()

    def _render_subtitles(self) -> None:
        """Render the subtitle summary from the stored inputs."""
        active = str(self._subtitle_args.get("active") or "")
        delay = str(self._subtitle_args.get("delay") or "")
        rtl = bool(self._subtitle_args.get("rtl"))

        # ``active`` may be the raw engine sentinel ("Disable"/"Off") or the translated
        # wording the subtitle manager produced, so both spellings are accepted.
        stripped = active.strip()
        if stripped.casefold() in _DISABLED_SUBTITLE_WORDS or stripped in {
            t("subtitle_menu.disable"),
            t("info.off"),
            t("subtitle.active.off"),
        }:
            self.subtitle_label.setText(t("status.subtitles_off"))
            return

        text = t("status.subtitles_with", label=active)
        if delay and delay != "0.0 s":
            text += t("status.subtitles_delay_suffix", delay=delay)
        if rtl:
            text += "  ·  " + t("status.rtl")
        self.subtitle_label.setText(text)

    def set_message(self, message: str, *, error: bool = False) -> None:
        """Show a transient message, typically a toast's text."""
        self._message = message
        self._message_error = bool(error)
        self.message_label.setText(message)
        self.message_label.setObjectName("ErrorLabel" if error else "MutedLabel")
        style = self.message_label.style()
        style.unpolish(self.message_label)
        style.polish(self.message_label)

    def clear_message(self) -> None:
        """Clear the transient message."""
        self._message = ""
        self.message_label.setText("")

    def set_tooltip_detail(self, detail: str) -> None:
        """Attach a longer explanation, shown on hover."""
        self.media_label.setToolTip(detail)

    # ==================================================================================
    # Language
    # ==================================================================================
    def retranslate(self) -> None:
        """Rebuild every indicator from its last inputs, in the active language.

        The transient message is *not* re-translated: it is a snapshot of something that
        already happened, and the toast that produced it has expired by now.
        """
        self.set_state(self._state)
        self._render_media_summary()
        self._render_subtitles()
        if self._message:
            self.set_message(self._message, error=self._message_error)
        self.message_label.setAlignment(
            mirror_alignment(Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter
        )

    # ==================================================================================
    # Theme
    # ==================================================================================
    def apply_palette(self, palette_: Palette) -> None:
        """Adopt a palette.  All text is styled by QSS."""
        self._palette = palette_
