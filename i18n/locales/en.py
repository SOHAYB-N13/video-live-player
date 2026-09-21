"""English — the source-of-truth catalog.

Every key the interface can display is defined here.  Other catalogs must define exactly
the same key set (enforced by ``tests/test_i18n.py``), so this file is also the checklist
for adding a string: add it here first, then translate.

Placeholders are ``{name}`` and are filled by keyword.  Never reorder or rename a
placeholder without updating its call site.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # ==================================================================================
    # Application identity (proper nouns — intentionally identical in every language)
    # ==================================================================================
    "app.name": "LiveStreamer",
    "app.tagline": "Stream without downloading the whole file",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "English",
    "language.fa": "Persian",
    "language.ar": "Arabic",
    "language.tr": "Turkish",
    "language.de": "German",
    "language.fr": "French",
    "language.es": "Spanish",
    "language.ru": "Russian",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "Arabic",
    "language_name.azerbaijani": "Azerbaijani",
    "language_name.chinese": "Chinese",
    "language_name.czech": "Czech",
    "language_name.danish": "Danish",
    "language_name.dutch": "Dutch",
    "language_name.english": "English",
    "language_name.finnish": "Finnish",
    "language_name.french": "French",
    "language_name.german": "German",
    "language_name.greek": "Greek",
    "language_name.hebrew": "Hebrew",
    "language_name.hindi": "Hindi",
    "language_name.hungarian": "Hungarian",
    "language_name.italian": "Italian",
    "language_name.japanese": "Japanese",
    "language_name.korean": "Korean",
    "language_name.kurdish": "Kurdish",
    "language_name.norwegian": "Norwegian",
    "language_name.persian": "Persian",
    "language_name.polish": "Polish",
    "language_name.portuguese": "Portuguese",
    "language_name.romanian": "Romanian",
    "language_name.russian": "Russian",
    "language_name.spanish": "Spanish",
    "language_name.swedish": "Swedish",
    "language_name.turkish": "Turkish",
    "language_name.ukrainian": "Ukrainian",
    "language_name.urdu": "Urdu",

    # ==================================================================================
    # Engine availability (shown before the window exists, in a native message box)
    # ==================================================================================
    "engine.unavailable.title": "Engine Unavailable",
    "engine.unavailable.python_vlc": "The 'python-vlc' package is not installed.",
    "engine.unavailable.python_vlc_detail": "Install it with:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "libVLC was not found on this system.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer needs the VLC media framework (not the VLC application UI).\n"
        "Install it from https://www.videolan.org/vlc/ and restart LiveStreamer.\n"
        "Searched: {paths}"
    ),
    "engine.unavailable.init_failed": "libVLC was found but could not be initialised.",
    "engine.unavailable.unknown_backend": "Unknown playback backend {backend}.",
    "engine.unavailable.supported_backends": "Supported backends: vlc",

    # ==================================================================================
    # URL bar / header
    # ==================================================================================
    "url_bar.subtitle_empty": "Paste a stream URL to begin",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "Supports HTTP/HTTPS, HLS (.m3u8), DASH (.mpd), RTSP, RTMP, and local files."
    ),
    "url_bar.language_tooltip": (
        "Interface language. The choice is remembered and applied immediately."
    ),
    "url_bar.open_file": "Open a local file  (Ctrl+O)",
    "url_bar.stop_tooltip": "Stop playback",
    "url_bar.stop_button": "Stop",
    "url_bar.load_tooltip": "Load and play  (Enter)",
    "url_bar.load_button": "Play",
    "url_bar.loading_button": "Loading…",
    "url_bar.settings": "Settings  (Ctrl+,)",
    "url_bar.minimize": "Minimize",
    "url_bar.maximize": "Maximize",
    "url_bar.restore": "Restore",
    "url_bar.close": "Close",

    # ==================================================================================
    # URL validation
    # ==================================================================================
    "validation.empty": "Enter a stream URL to begin.",
    "validation.file_missing": "File not found: {name}",
    "validation.local_file": "Local file · {name}",
    "validation.unrecognised": "Unrecognised URL. Use http, https, rtsp, rtmp or a file path.",
    "validation.no_host": "The URL has no host name.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "The host name could not be resolved.",
    "validation.network_error.timeout": "The connection timed out.",
    "validation.network_error.refused": "The server refused the connection.",
    "validation.network_error.tls": "The secure connection could not be established.",
    "validation.network_error.generic": "The stream could not be reached.",

    # ==================================================================================
    # Empty state
    # ==================================================================================
    "empty_state.title": "Ready to play",
    "empty_state.hint": "Enter a direct video link above and press Play",
    "empty_state.drop": "Drag & drop a video or stream here",

    # ==================================================================================
    # Media controller
    # ==================================================================================
    "control.previous": "Previous stream",
    "control.play_pause": "Play / Pause  (Space)",
    "control.play": "Play  (Space)",
    "control.pause": "Pause  (Space)",
    "control.stop": "Stop",
    "control.reload": "Reload stream",
    "control.next": "Next stream",
    "control.mute": "Mute  (M)",
    "control.unmute": "Unmute  (M)",
    "control.volume": "Volume",
    "control.speed": "Playback speed",
    "control.speed_normal": "{rate}x  (normal)",
    "control.speed_reset": "Reset to 1.0x",
    "control.audio": "Audio tracks",
    "control.audio_with": "Audio: {label}",
    "control.subtitles": "Subtitles",
    "control.subtitles_with": "Subtitles: {label}",
    "control.subtitles_toggle": "Subtitles  (V to toggle)",
    "control.aspect": "Aspect ratio",
    "control.screenshot": "Screenshot  (S)",
    "control.info": "Stream information",
    "control.fullscreen": "Fullscreen  (F)",
    "control.exit_fullscreen": "Exit fullscreen  (F)",
    "control.live": "LIVE",
    "control.no_audio_tracks": "No audio tracks",
    "control.track_n": "Track {id}",
    "control.track_language_suffix": "  ({language})",

    # ==================================================================================
    # Aspect-ratio modes (the numeric ratios are not translated)
    # ==================================================================================
    "aspect.auto": "Default (source)",
    "aspect.stretch": "Stretch to fill",
    "aspect.crop": "Crop to fill",

    # ==================================================================================
    # Status bar
    # ==================================================================================
    "status.idle": "Ready",
    "status.opening": "Opening…",
    "status.buffering": "Buffering…",
    "status.playing": "Playing",
    "status.paused": "Paused",
    "status.reconnecting": "Reconnecting…",
    "status.stopped": "Stopped",
    "status.ended": "Finished",
    "status.error": "Error",
    "status.subtitles_off": "Subtitles: off",
    "status.subtitles_with": "Subtitles: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "RTL",
    "status.live": "LIVE",

    # ==================================================================================
    # Stream information panel
    # ==================================================================================
    "info.section": "Stream information",
    "info.group.media": "Media",
    "info.group.video": "Video",
    "info.group.audio": "Audio",
    "info.group.subtitles": "Subtitles",
    "info.group.playback": "Playback",
    "info.field.title": "Title",
    "info.field.transport": "Transport",
    "info.field.url": "URL",
    "info.field.duration": "Duration",
    "info.field.live": "Live",
    "info.field.seekable": "Seekable",
    "info.field.resolution": "Resolution",
    "info.field.frame_rate": "Frame rate",
    "info.field.codec": "Codec",
    "info.field.aspect": "Aspect",
    "info.field.hardware_decoding": "Hardware decoding",
    "info.field.channels": "Channels",
    "info.field.sample_rate": "Sample rate",
    "info.field.volume": "Volume",
    "info.field.tracks": "Tracks",
    "info.field.active": "Active",
    "info.field.delay": "Delay",
    "info.field.rtl": "Right-to-left",
    "info.field.state": "State",
    "info.field.bitrate": "Bitrate",
    "info.field.position": "Position",
    "info.field.speed": "Speed",
    "info.field.dropped_frames": "Dropped frames",
    "info.yes": "Yes",
    "info.no": "No",
    "info.off": "Off",
    "info.muted_suffix": " (muted)",
    "info.channels_value": "{count} ch",
    "info.sample_rate_value": "{value} kHz",

    # ==================================================================================
    # Notifications
    # ==================================================================================
    "toast.success": "Success",
    "toast.warning": "Warning",
    "toast.error": "Error",

    # ==================================================================================
    # Main-window messages
    # ==================================================================================
    "message.connecting": "Connecting…",
    "message.buffering": "Buffering…",
    "message.playback_error_status": "Playback error. See the status bar for details.",
    "message.playback_finished": "Playback finished.",
    "message.playlist_start": "Already at the beginning of the playlist.",
    "message.playlist_end": "Already at the end of the playlist.",
    "message.nothing_to_retry": "Nothing to retry — enter a URL first.",
    "message.screenshot_saved": "Screenshot saved to {name}",
    "message.screenshot_failed": "Screenshot failed. Is video playing?",
    "message.snapshot_saved": "Snapshot saved: {name}",
    "message.subtitle_style": "Subtitle style: {label}",
    "message.subtitle_style_failed": "Could not apply the subtitle style.",
    "message.load_stream_first": "Load a stream before adding subtitles.",
    "message.subtitle_load_failed": "Could not load subtitle: {error}",
    "message.settings_saved": "Settings saved.",
    "message.settings_failed": "Could not save settings: {error}",
    "message.audio_track": "Audio track: {label}",
    "message.language_changed": "Interface language: {language}",
    "message.stream_offline": "The stream appears to be permanently offline.",
    "message.unable_to_play": "Unable to play stream.",

    # ==================================================================================
    # File dialogs
    # ==================================================================================
    "dialog.open_media.title": "Open Media File",
    "dialog.open_media.filter": (
        "Media files (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;All files (*)"
    ),
    "dialog.load_subtitle.title": "Load Subtitle",
    "dialog.load_subtitle.filter": (
        "Subtitle files (*.srt *.ass *.ssa *.vtt *.sub);;All files (*)"
    ),

    # ==================================================================================
    # Error dialog
    # ==================================================================================
    "error_dialog.title": "Unable to play stream",
    "error_dialog.reasons_title": "Possible reasons:",
    "error_dialog.reason.url": "The URL is invalid or incomplete",
    "error_dialog.reason.network": "The network is unavailable",
    "error_dialog.reason.offline": "The stream is offline or unreachable",
    "error_dialog.reason.format": "The format is not supported by this system",
    "error_dialog.show_details": "Show technical details",
    "error_dialog.hide_details": "Hide technical details",
    "error_dialog.retry": "Retry",
    "error_dialog.copy": "Copy error details",
    "error_dialog.copied": "Copied ✓",
    "dialog.cancel": "Cancel",
    "dialog.close": "Close",
    "error_dialog.clipboard_separator": "--- technical details ---",

    # ==================================================================================
    # About / diagnostics dialog
    # ==================================================================================
    "about.title": "About {name}",
    "about.version": "Version {version}",
    "about.tagline": "A modular live stream player built on PySide6 and libVLC.",
    "about.section.application": "Application",
    "about.section.engine": "Multimedia engine",
    "about.section.environment": "Environment",
    "about.section.storage": "Storage",
    "about.section.diagnostics": "Diagnostics",
    "about.row.name": "Name",
    "about.row.version": "Version",
    "about.row.interface": "Interface",
    "about.row.architecture": "Architecture",
    "about.row.backend": "Backend",
    "about.row.engine_version": "Engine version",
    "about.row.library": "Library",
    "about.row.plugins": "Plugins",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "Hardware decoding",
    "about.row.available": "Available",
    "about.row.python": "Python",
    "about.row.executable": "Executable",
    "about.row.os": "Operating system",
    "about.row.qt_platform": "Qt platform",
    "about.row.events_recorded": "Events recorded",
    "about.row.warnings": "Warnings",
    "about.row.errors": "Errors",
    "about.row.crashes": "Crashes",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "Modular: engine, subtitles, services and UI are independent",
    "about.not_detected": "not detected",
    "about.not_found": "not found",
    "about.unknown": "unknown",
    "about.note": (
        "Subtitles are rendered by libVLC (libass for ASS/SSA, FreeType for text formats), "
        "so they remain correct during seeking, fullscreen transitions and "
        "hardware-accelerated playback."
    ),
    "about.open_logs": "Open log folder",

    # ==================================================================================
    # Settings dialog — chrome
    # ==================================================================================
    "settings.title": "Settings",
    "settings.subtitle": "Changes apply immediately after you press Apply",
    "settings.restore_defaults": "Restore defaults",
    "settings.apply": "Apply",
    "settings.export_dialog_title": "Export diagnostics",

    # -- Navigation -------------------------------------------------------------------
    "settings.page.playback": "Playback",
    "settings.page.subtitles": "Subtitles",
    "settings.page.interface": "Interface",
    "settings.page.network": "Network",
    "settings.page.advanced": "Advanced",

    # -- Playback page ----------------------------------------------------------------
    "settings.playback.description": (
        "How the player opens streams, resumes them and feeds data to the decoder."
    ),
    "settings.group.audio": "Audio",
    "settings.group.behaviour": "Behaviour",
    "settings.group.video_decoding": "Video and decoding",
    "settings.group.buffering": "Buffering",
    "settings.playback.volume": "Default volume",
    "settings.playback.muted": "Start muted",
    "settings.playback.autoplay": "Start playing immediately",
    "settings.playback.seek_step": "Seek step",
    "settings.playback.seek_step_long": "Long seek step",
    "settings.playback.loop_single": "Repeat the current stream",
    "settings.playback.hardware_acceleration": "Hardware decoding",
    "settings.playback.hwaccel.auto": "Automatic (recommended)",
    "settings.playback.hwaccel.disabled": "Disabled (software)",
    "settings.playback.hardware_acceleration_hint": (
        "Hardware decoding reduces CPU use; disable it if the picture is corrupted."
    ),
    "settings.playback.drop_late_frames": "Drop late frames",
    "settings.playback.network_caching": "Network buffer",
    "settings.playback.network_caching_hint": (
        "Larger values absorb jitter on unstable connections at the cost of latency."
    ),
    "settings.playback.file_caching": "File buffer",
    "settings.playback.low_latency": "Low latency mode",
    "settings.playback.low_latency_hint": (
        "Minimises delay for live sources; may cause stuttering on a weak connection."
    ),

    # -- Subtitles page ---------------------------------------------------------------
    "settings.subtitles.description": (
        "Subtitles are rendered by libVLC itself, so they survive seeking, fullscreen and "
        "hardware-accelerated playback."
    ),
    "settings.group.style": "Style",
    "settings.group.rtl": "Right-to-left (Persian, Arabic, Hebrew)",
    "settings.subtitles.enabled": "Enable subtitles",
    "settings.subtitles.auto_load": "Load subtitle files automatically",
    "settings.subtitles.auto_load_hint": "Finds files such as movie.fa.srt next to a local video.",
    "settings.subtitles.preferred": "Preferred languages",
    "settings.subtitles.preferred_hint": (
        "Comma-separated codes, in priority order. Used to pick a default track."
    ),
    "settings.subtitles.forced_only": "Prefer forced subtitles",
    "settings.subtitles.scan_depth": "Search subfolders",
    "settings.subtitles.preset": "Preset",
    "settings.subtitles.custom": "Custom",
    "settings.subtitles.font_family": "Font",
    "settings.subtitles.font_size": "Font size",
    "settings.subtitles.font_weight": "Weight",
    "settings.subtitles.weight.bold": "Bold",
    "settings.subtitles.weight.normal": "Normal",
    "settings.subtitles.text_color": "Text colour",
    "settings.subtitles.outline_color": "Outline colour",
    "settings.subtitles.outline_thickness": "Outline thickness",
    "settings.subtitles.shadow_thickness": "Shadow thickness",
    "settings.subtitles.background_enabled": "Background box",
    "settings.subtitles.background_color": "Box colour",
    "settings.subtitles.background_opacity": "Box opacity",
    "settings.subtitles.alignment": "Position",
    "settings.subtitles.alignment.bottom": "Bottom (cinema)",
    "settings.subtitles.alignment.middle": "Middle",
    "settings.subtitles.alignment.top": "Top",
    "settings.subtitles.alignment_hint": (
        "Positions other than Bottom use a generated ASS file for exact placement."
    ),
    "settings.subtitles.margin_vertical": "Vertical margin",
    "settings.subtitles.margin_horizontal": "Horizontal margin",
    "settings.subtitles.rtl_hint": (
        "Official libVLC builds already shape and reorder Arabic script correctly. The "
        "options below are a fallback for builds without that support; enabling them on a "
        "modern build will process the text twice."
    ),
    "settings.subtitles.rtl_autodetect": "Detect right-to-left text",
    "settings.subtitles.rtl_autodetect_hint": (
        "Also normalises Arabic look-alikes to their Persian forms."
    ),
    "settings.subtitles.arabic_shaping": "Apply Arabic letter shaping",
    "settings.subtitles.arabic_shaping_hint": (
        "Joins letters into their contextual forms. Only needed without HarfBuzz."
    ),
    "settings.subtitles.force_rtl": "Force right-to-left ordering",
    "settings.subtitles.force_rtl_hint": (
        "Reorders text for rendering. Only needed without FriBidi."
    ),

    # -- Interface page ---------------------------------------------------------------
    "settings.interface.description": "Appearance and the behaviour of the window itself.",
    "settings.group.appearance": "Appearance",
    "settings.group.layout": "Layout",
    "settings.group.notifications": "Notifications",
    "settings.ui.theme": "Theme",
    "settings.ui.accent_color": "Accent colour",
    "settings.ui.animate_transitions": "Animate transitions",
    "settings.ui.animate_transitions_hint": (
        "Disable for a snappier feel or on a remote desktop session."
    ),
    "settings.ui.language": "Language",
    "settings.ui.language_hint": "Applies immediately, in every open window.",
    "settings.ui.show_status_bar": "Show the status bar",
    "settings.ui.remember_window_geometry": "Remember window size",
    "settings.ui.control_bar_auto_hide": "Hide controls in fullscreen after",
    "settings.ui.control_bar_auto_hide_hint": "Set to 0 to keep the controls visible.",
    "settings.ui.show_toasts": "Show notifications",
    "settings.ui.toast_duration": "Notification duration",
    "settings.ui.remember_last_url": "Remember the last URL",
    "settings.ui.osd_on_seek": "Show the time while seeking",
    "settings.ui.confirm_on_exit": "Confirm before closing while playing",

    # -- Network page -----------------------------------------------------------------
    "settings.network.description": "How the player behaves on an unreliable connection.",
    "settings.group.reconnection": "Automatic reconnection",
    "settings.group.stall_detection": "Stall detection",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "Reconnect automatically",
    "settings.network.max_attempts": "Maximum attempts",
    "settings.network.initial_delay": "First retry delay",
    "settings.network.backoff_factor": "Backoff factor",
    "settings.network.backoff_factor_hint": "Each retry waits this much longer than the previous one.",
    "settings.network.max_delay": "Maximum retry delay",
    "settings.network.watchdog_interval": "Check every",
    "settings.network.stall_threshold": "Treat as stalled after",
    "settings.network.stall_threshold_hint": (
        "A stream that has not advanced for this long is reconnected."
    ),
    "settings.network.timeout": "Connection timeout",
    "settings.network.user_agent": "User agent",
    "settings.network.referrer": "HTTP referrer",
    "settings.network.referrer_hint": "Some CDNs require a specific referrer.",
    "settings.network.referrer_placeholder": "Optional",
    "settings.export_filter": "Text files (*.txt)",
    "settings.network.proxy": "Proxy",
    "settings.network.verify_ssl": "Verify TLS certificates",
    "settings.playback.rtsp_transport": "RTSP transport",
    "settings.rtsp.auto": "Automatic",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": (
        "TCP is more reliable through firewalls; UDP has lower latency."
    ),

    # -- Advanced page ----------------------------------------------------------------
    "settings.advanced.description": "Logging, stored data and diagnostic tools.",
    "settings.group.logging": "Logging",
    "settings.group.storage": "Storage",
    "settings.group.diagnostics": "Diagnostics",
    "settings.logging.level": "Log level",
    "settings.logging.console": "Log to the console",
    "settings.logging.file": "Log to a file",
    "settings.logging.capture_vlc_logs": "Include libVLC messages",
    "settings.logging.rotation": "Rotate at",
    "settings.logging.retention": "Keep files",
    "settings.clear_cache": "Clear subtitle cache",
    "settings.open_data_folder": "Open data folder",
    "settings.export_diagnostics": "Export diagnostics",
    "settings.cache_summary": "Subtitle cache: {cache}\nData folder: {folder}",
    "settings.cache_cleared": "Removed generated subtitle files: {count}",
    "settings.diagnostics_summary": (
        "Events: {total}  ·  Warnings: {warnings}  ·  Errors: {errors}  ·  Crashes: {crashes}"
    ),
    "settings.diagnostics_exported": "Exported log entries: {count} → {name}",
    "settings.cache_files": "Files: {files}, {size} MiB",

    # ==================================================================================
    # Log levels and theme names (enum-derived labels)
    # ==================================================================================
    "log_level.trace": "Trace",
    "log_level.debug": "Debug",
    "log_level.info": "Info",
    "log_level.success": "Success",
    "log_level.warning": "Warning",
    "log_level.error": "Error",
    "log_level.critical": "Critical",
    "theme.dark": "Dark",
    "theme.light": "Light",
    "theme.midnight": "Midnight",

    # ==================================================================================
    # Subtitle menu
    # ==================================================================================
    "subtitle_menu.no_tracks": "No subtitle tracks found",
    "subtitle_menu.disable": "Disable",
    "subtitle_menu.synchronisation": "Synchronisation: {delay}",
    "subtitle_menu.back": "−{step} s   (H)",
    "subtitle_menu.forward": "+{step} s   (G)",
    "subtitle_menu.coarse": "Coarse adjustment",
    "subtitle_menu.coarse_back": "−{step} s",
    "subtitle_menu.coarse_forward": "+{step} s",
    "subtitle_menu.reset_sync": "Reset synchronisation",
    "subtitle_menu.style": "Subtitle style",
    "subtitle_menu.settings": "Subtitle settings…",
    "subtitle_menu.load_file": "Load subtitle file…",
    "subtitle_menu.load_file_tooltip": (
        "Attach an .srt, .ass, .ssa, .vtt or .sub file to the current stream"
    ),

    # ==================================================================================
    # Subtitle style presets
    # ==================================================================================
    "preset.cinema": "Cinema (white on black outline)",
    "preset.broadcast": "Broadcast (heavy outline, shadow)",
    "preset.minimal": "Minimal (thin outline, no shadow)",
    "preset.high_contrast": "High contrast (yellow on black)",
    "preset.accessibility": "Accessibility (large, boxed)",
    "preset.karaoke": "Karaoke (bold, saturated)",

    # ==================================================================================
    # Stream kinds
    # ==================================================================================
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "Local file",
    "stream_kind.unknown": "Unknown",

    # ==================================================================================
    # Track labels
    # ==================================================================================
    "track.n": "Track {id}",
    "track.external": "· external",
    "track.audio_mono": "mono",
    "track.audio_stereo": "stereo",
    "track.audio_channels": "{count} ch",
    "track.video_audio_subtitle_summary": (
        "{video} video · {audio} audio · {subtitles} subtitle"
    ),
    "track.summary_external": " ({count} external)",

    # ==================================================================================
    # Subtitle subsystem notices
    # ==================================================================================
    "subtitle.notice.track_failed": "Could not switch subtitle track.",
    "subtitle.notice.selected": "Subtitles: {label}",
    "subtitle.notice.disabled": "Subtitles disabled",
    "subtitle.notice.file_missing": "Subtitle file not found: {name}",
    "subtitle.notice.read_failed": "Could not read subtitle file: {name}",
    "subtitle.notice.no_usable": "No usable subtitles in {name}",
    "subtitle.notice.vlc_rejected": "libVLC could not load {name}",
    "subtitle.notice.loaded": "Subtitles loaded: {name}",
    "subtitle.notice.converted": " (converted from {encoding})",
    "subtitle.notice.styled": " · styled",
    "subtitle.notice.delay": "Subtitle delay {delay}",
    "subtitle.notice.delay_reset": "Subtitle delay reset to 0.0 s",
    "subtitle.active.off": "Off",

    # ==================================================================================
    # Reconnect watchdog notices
    # ==================================================================================
    "watchdog.reconnect_failed": "Could not reconnect after {count} attempts.",
    "watchdog.reconnecting": "Reconnecting… attempt {attempt} of {total}",
    "watchdog.reconnected": "Reconnected — resuming playback",

    # ==================================================================================
    # Playback errors surfaced by the engine
    # ==================================================================================
    "error.no_url": "No stream URL was provided.",
    "error.media_create": "Could not create a media item for {uri}.",
    "error.play_refused": "libVLC refused to start playback.",
    "error.screenshot_capture": "Could not capture a screenshot.",
    "error.screenshot_detail": "The video output may not be ready yet.",
    "error.select_audio_track": "Could not select audio track {id}.",
    "error.select_subtitle_track": "Could not select subtitle track {id}.",
    "error.subtitle_file_missing": "Subtitle file not found: {path}",
    "error.subtitle_path_invalid": "Invalid subtitle path: {path}",
    "error.subtitle_rejected": "libVLC rejected the external subtitle file.",
    "error.stream_failed": "The stream could not be played.",
    "error.could_not_play": "Could not play {uri}",
    "error.stream_failed_detail": (
        "The server refused the connection, the URL is invalid, or the stream format is "
        "not supported."
    ),
    "error.media_failed_detail": "The media could not be opened.",
    "error.track_failed_detail": "The track operation could not be completed.",
    "error.unsupported_detail": "This operation is not supported by the current backend.",

    # ==================================================================================
    # Resume playback ("continue watching?")
    # ==================================================================================
    "resume.title": "Continue watching?",
    "resume.subtitle": "Resume from {time}",
    "resume.continue": "Continue",
    "resume.restart": "Restart",
    "resume.continue_tooltip": "Resume from where you left off",
    "resume.restart_tooltip": "Start this video from the beginning",
}
