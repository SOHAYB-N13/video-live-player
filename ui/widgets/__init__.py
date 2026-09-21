"""Widget layer: the visual components the main window composes.

``common``          shared building blocks (icon buttons, elided labels, theme plumbing)
``video_surface``   the native window libVLC renders into, plus its letterbox container
``seek_slider``     the custom-painted timeline
``control_bar``     the media controller
``url_bar``         the header with the URL input
``info_panel``      the stream information view
``subtitle_menu``   the subtitle track, synchronisation and style menu
``toast``           notification windows
``resume_prompt``   the "continue watching?" card
``status_bar``      the bottom status strip

Two constraints run through all of these and are documented where they apply:

* libVLC paints into a **native child window**, so no Qt widget may be layered over the
  video.  That is why the control bar is a layout sibling, and why notifications are
  separate top-level windows rather than overlays.
* Icons are rendered **pixmaps**, so they do not follow a stylesheet.  Every widget that
  shows one implements ``apply_palette`` and is refreshed by
  :func:`~LiveStreamer.ui.widgets.common.refresh_theme`.
"""

from LiveStreamer.ui.widgets.common import (
    CardFrame,
    ElidedLabel,
    FieldRow,
    IconButton,
    SectionHeader,
    Separator,
    StatusDot,
    Toolbar,
    VerticalPanel,
    palette,
    refresh_theme,
    set_active_palette,
)
from LiveStreamer.ui.widgets.control_bar import ControlBar
from LiveStreamer.ui.widgets.info_panel import InfoPanel
from LiveStreamer.ui.widgets.resume_prompt import ResumePrompt
from LiveStreamer.ui.widgets.seek_slider import SeekSlider
from LiveStreamer.ui.widgets.status_bar import StatusBar
from LiveStreamer.ui.widgets.subtitle_menu import SubtitleMenuBuilder
from LiveStreamer.ui.widgets.toast import NotificationLevel, Toast, ToastManager
from LiveStreamer.ui.widgets.url_bar import UrlBar
from LiveStreamer.ui.widgets.video_surface import VideoContainer, VideoSurface

__all__ = [
    "IconButton",
    "ElidedLabel",
    "Separator",
    "SectionHeader",
    "CardFrame",
    "FieldRow",
    "StatusDot",
    "Toolbar",
    "VerticalPanel",
    "palette",
    "set_active_palette",
    "refresh_theme",
    "VideoSurface",
    "VideoContainer",
    "SeekSlider",
    "ControlBar",
    "UrlBar",
    "InfoPanel",
    "SubtitleMenuBuilder",
    "Toast",
    "ToastManager",
    "NotificationLevel",
    "ResumePrompt",
    "StatusBar",
]
