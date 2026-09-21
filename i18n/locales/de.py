"""Deutsch — German catalog.

German UI register (Sie-neutral, infinitive-style menu entries), with the terminology
German users already know from VLC: Wiedergabe, Untertitel, Spur, Seitenverhältnis,
Vollbild.

German compounds are long, and a few settings labels are noticeably wider than their
English counterparts ("Bedienelemente im Vollbild ausblenden nach").  The settings dialog
and the information panel therefore compute their label column from the actual widest
label rather than using a fixed width, so nothing is truncated.

Protocol names, codecs and product names remain unchanged.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "Streamen, ohne die ganze Datei herunterzuladen",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "Englisch",
    "language.fa": "Persisch",
    "language.ar": "Arabisch",
    "language.tr": "Türkisch",
    "language.de": "Deutsch",
    "language.fr": "Französisch",
    "language.es": "Spanisch",
    "language.ru": "Russisch",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "Arabisch",
    "language_name.azerbaijani": "Aserbaidschanisch",
    "language_name.chinese": "Chinesisch",
    "language_name.czech": "Tschechisch",
    "language_name.danish": "Dänisch",
    "language_name.dutch": "Niederländisch",
    "language_name.english": "Englisch",
    "language_name.finnish": "Finnisch",
    "language_name.french": "Französisch",
    "language_name.german": "Deutsch",
    "language_name.greek": "Griechisch",
    "language_name.hebrew": "Hebräisch",
    "language_name.hindi": "Hindi",
    "language_name.hungarian": "Ungarisch",
    "language_name.italian": "Italienisch",
    "language_name.japanese": "Japanisch",
    "language_name.korean": "Koreanisch",
    "language_name.kurdish": "Kurdisch",
    "language_name.norwegian": "Norwegisch",
    "language_name.persian": "Persisch",
    "language_name.polish": "Polnisch",
    "language_name.portuguese": "Portugiesisch",
    "language_name.romanian": "Rumänisch",
    "language_name.russian": "Russisch",
    "language_name.spanish": "Spanisch",
    "language_name.swedish": "Schwedisch",
    "language_name.turkish": "Türkisch",
    "language_name.ukrainian": "Ukrainisch",
    "language_name.urdu": "Urdu",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "Wiedergabe-Engine nicht verfügbar",
    "engine.unavailable.python_vlc": "Das Paket „python-vlc“ ist nicht installiert.",
    "engine.unavailable.python_vlc_detail": "Installieren mit:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "libVLC wurde auf diesem System nicht gefunden.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer benötigt das VLC-Medienframework (nicht die VLC-Anwendung selbst).\n"
        "Installieren Sie es von https://www.videolan.org/vlc/ und starten Sie "
        "LiveStreamer neu.\n"
        "Durchsuchte Pfade: {paths}"
    ),
    "engine.unavailable.init_failed": "libVLC wurde gefunden, ließ sich aber nicht initialisieren.",
    "engine.unavailable.unknown_backend": "Unbekannte Wiedergabe-Engine: {backend}",
    "engine.unavailable.supported_backends": "Unterstützte Engines: vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "Stream-Adresse einfügen, um zu beginnen",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "Unterstützt HTTP/HTTPS, HLS (.m3u8), DASH (.mpd), RTSP, RTMP und lokale Dateien."
    ),
    "url_bar.language_tooltip": "Sprache der Oberfläche. Die Auswahl wird gespeichert und sofort angewendet.",
    "url_bar.open_file": "Lokale Datei öffnen  (Strg+O)",
    "url_bar.stop_tooltip": "Wiedergabe anhalten",
    "url_bar.stop_button": "Stopp",
    "url_bar.load_tooltip": "Laden und abspielen  (Enter)",
    "url_bar.load_button": "Abspielen",
    "url_bar.loading_button": "Wird geladen…",
    "url_bar.settings": "Einstellungen  (Strg+,)",
    "url_bar.minimize": "Minimieren",
    "url_bar.maximize": "Maximieren",
    "url_bar.restore": "Wiederherstellen",
    "url_bar.close": "Schließen",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "Geben Sie eine Stream-Adresse ein, um zu beginnen.",
    "validation.file_missing": "Datei nicht gefunden: {name}",
    "validation.local_file": "Lokale Datei · {name}",
    "validation.unrecognised": "Unbekannte Adresse. Verwenden Sie http, https, rtsp, rtmp oder einen Dateipfad.",
    "validation.no_host": "Die Adresse enthält keinen Hostnamen.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "Der Hostname konnte nicht aufgelöst werden.",
    "validation.network_error.timeout": "Die Verbindung hat zu lange gedauert.",
    "validation.network_error.refused": "Der Server hat die Verbindung abgelehnt.",
    "validation.network_error.tls": "Die sichere Verbindung konnte nicht hergestellt werden.",
    "validation.network_error.generic": "Der Stream war nicht erreichbar.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "Bereit zur Wiedergabe",
    "empty_state.hint": "Geben Sie oben einen direkten Videolink ein und drücken Sie Abspielen",
    "empty_state.drop": "Video oder Stream hierher ziehen",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "Vorheriger Stream",
    "control.play_pause": "Abspielen / Pause  (Leertaste)",
    "control.play": "Abspielen  (Leertaste)",
    "control.pause": "Pause  (Leertaste)",
    "control.stop": "Stopp",
    "control.reload": "Stream neu laden",
    "control.next": "Nächster Stream",
    "control.mute": "Stummschalten  (M)",
    "control.unmute": "Ton einschalten  (M)",
    "control.volume": "Lautstärke",
    "control.speed": "Wiedergabegeschwindigkeit",
    "control.speed_normal": "{rate}x  (normal)",
    "control.speed_reset": "Auf 1.0x zurücksetzen",
    "control.audio": "Audiospuren",
    "control.audio_with": "Audio: {label}",
    "control.subtitles": "Untertitel",
    "control.subtitles_with": "Untertitel: {label}",
    "control.subtitles_toggle": "Untertitel  (V zum Umschalten)",
    "control.aspect": "Seitenverhältnis",
    "control.screenshot": "Bildschirmfoto  (S)",
    "control.info": "Stream-Informationen",
    "control.fullscreen": "Vollbild  (F)",
    "control.exit_fullscreen": "Vollbild beenden  (F)",
    "control.live": "LIVE",
    "control.no_audio_tracks": "Keine Audiospuren",
    "control.track_n": "Spur {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "Standard (Quelle)",
    "aspect.stretch": "Zum Füllen strecken",
    "aspect.crop": "Zum Füllen zuschneiden",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "Bereit",
    "status.opening": "Wird geöffnet…",
    "status.buffering": "Puffern…",
    "status.playing": "Wiedergabe läuft",
    "status.paused": "Pausiert",
    "status.reconnecting": "Erneutes Verbinden…",
    "status.stopped": "Angehalten",
    "status.ended": "Beendet",
    "status.error": "Fehler",
    "status.subtitles_off": "Untertitel: aus",
    "status.subtitles_with": "Untertitel: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "Rechts nach links",
    "status.live": "LIVE",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "Stream-Informationen",
    "info.group.media": "Medien",
    "info.group.video": "Video",
    "info.group.audio": "Audio",
    "info.group.subtitles": "Untertitel",
    "info.group.playback": "Wiedergabe",
    "info.field.title": "Titel",
    "info.field.transport": "Transport",
    "info.field.url": "Adresse",
    "info.field.duration": "Dauer",
    "info.field.live": "Live",
    "info.field.seekable": "Spulbar",
    "info.field.resolution": "Auflösung",
    "info.field.frame_rate": "Bildrate",
    "info.field.codec": "Codec",
    "info.field.aspect": "Verhältnis",
    "info.field.hardware_decoding": "Hardware-Dekodierung",
    "info.field.channels": "Kanäle",
    "info.field.sample_rate": "Abtastrate",
    "info.field.volume": "Lautstärke",
    "info.field.tracks": "Spuren",
    "info.field.active": "Aktiv",
    "info.field.delay": "Verzögerung",
    "info.field.rtl": "Rechts nach links",
    "info.field.state": "Status",
    "info.field.bitrate": "Bitrate",
    "info.field.position": "Position",
    "info.field.speed": "Geschwindigkeit",
    "info.field.dropped_frames": "Verworfene Bilder",
    "info.yes": "Ja",
    "info.no": "Nein",
    "info.off": "Aus",
    "info.muted_suffix": " (stumm)",
    "info.channels_value": "{count} Kanäle",
    "info.sample_rate_value": "{value} kHz",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "Erfolg",
    "toast.warning": "Warnung",
    "toast.error": "Fehler",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "Verbinden…",
    "message.buffering": "Puffern…",
    "message.playback_error_status": "Wiedergabefehler. Details stehen in der Statusleiste.",
    "message.playback_finished": "Wiedergabe beendet.",
    "message.playlist_start": "Sie sind bereits am Anfang der Wiedergabeliste.",
    "message.playlist_end": "Sie sind bereits am Ende der Wiedergabeliste.",
    "message.nothing_to_retry": "Nichts zu wiederholen — geben Sie zuerst eine Adresse ein.",
    "message.screenshot_saved": "Bildschirmfoto gespeichert unter {name}",
    "message.screenshot_failed": "Bildschirmfoto fehlgeschlagen. Läuft ein Video?",
    "message.snapshot_saved": "Aufnahme gespeichert: {name}",
    "message.subtitle_style": "Untertitelstil: {label}",
    "message.subtitle_style_failed": "Der Untertitelstil konnte nicht angewendet werden.",
    "message.load_stream_first": "Laden Sie zuerst einen Stream, bevor Sie Untertitel hinzufügen.",
    "message.subtitle_load_failed": "Untertitel konnte nicht geladen werden: {error}",
    "message.settings_saved": "Einstellungen gespeichert.",
    "message.settings_failed": "Einstellungen konnten nicht gespeichert werden: {error}",
    "message.audio_track": "Audiospur: {label}",
    "message.language_changed": "Sprache der Oberfläche: {language}",
    "message.stream_offline": "Dieser Stream scheint dauerhaft offline zu sein.",
    "message.unable_to_play": "Der Stream kann nicht abgespielt werden.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "Mediendatei öffnen",
    "dialog.open_media.filter": (
        "Mediendateien (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;Alle Dateien (*)"
    ),
    "dialog.load_subtitle.title": "Untertitel laden",
    "dialog.load_subtitle.filter": (
        "Untertiteldateien (*.srt *.ass *.ssa *.vtt *.sub);;Alle Dateien (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "Der Stream kann nicht abgespielt werden",
    "error_dialog.reasons_title": "Mögliche Ursachen:",
    "error_dialog.reason.url": "Die Adresse ist ungültig oder unvollständig",
    "error_dialog.reason.network": "Das Netzwerk ist nicht verfügbar",
    "error_dialog.reason.offline": "Der Stream ist offline oder nicht erreichbar",
    "error_dialog.reason.format": "Das Format wird von diesem System nicht unterstützt",
    "error_dialog.show_details": "Technische Details anzeigen",
    "error_dialog.hide_details": "Technische Details ausblenden",
    "error_dialog.retry": "Erneut versuchen",
    "error_dialog.copy": "Fehlerdetails kopieren",
    "error_dialog.copied": "Kopiert ✓",
    "dialog.cancel": "Abbrechen",
    "dialog.close": "Schließen",
    "error_dialog.clipboard_separator": "--- technische Details ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "Über {name}",
    "about.version": "Version {version}",
    "about.tagline": "Ein modularer Live-Stream-Player auf Basis von PySide6 und libVLC.",
    "about.section.application": "Anwendung",
    "about.section.engine": "Multimedia-Engine",
    "about.section.environment": "Umgebung",
    "about.section.storage": "Speicher",
    "about.section.diagnostics": "Diagnose",
    "about.row.name": "Name",
    "about.row.version": "Version",
    "about.row.interface": "Oberfläche",
    "about.row.architecture": "Architektur",
    "about.row.backend": "Wiedergabe-Engine",
    "about.row.engine_version": "Engine-Version",
    "about.row.library": "Bibliothek",
    "about.row.plugins": "Plugins",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "Hardware-Dekodierung",
    "about.row.available": "Verfügbar",
    "about.row.python": "Python",
    "about.row.executable": "Programmdatei",
    "about.row.os": "Betriebssystem",
    "about.row.qt_platform": "Qt-Plattform",
    "about.row.events_recorded": "Aufgezeichnete Ereignisse",
    "about.row.warnings": "Warnungen",
    "about.row.errors": "Fehler",
    "about.row.crashes": "Abstürze",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "Modular: Engine, Untertitel, Dienste und Oberfläche sind unabhängig",
    "about.not_detected": "nicht erkannt",
    "about.not_found": "nicht gefunden",
    "about.unknown": "unbekannt",
    "about.note": (
        "Untertitel werden von libVLC selbst gerendert (libass für ASS/SSA, FreeType für "
        "Textformate) und bleiben daher beim Spulen, beim Wechsel ins Vollbild und bei "
        "hardwarebeschleunigter Wiedergabe korrekt."
    ),
    "about.open_logs": "Protokollordner öffnen",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "Einstellungen",
    "settings.subtitle": "Änderungen gelten sofort nach dem Klick auf Übernehmen",
    "settings.restore_defaults": "Standardwerte wiederherstellen",
    "settings.apply": "Übernehmen",
    "settings.export_dialog_title": "Diagnose exportieren",

    "settings.page.playback": "Wiedergabe",
    "settings.page.subtitles": "Untertitel",
    "settings.page.interface": "Oberfläche",
    "settings.page.network": "Netzwerk",
    "settings.page.advanced": "Erweitert",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "Wie der Player Streams öffnet, fortsetzt und die Daten an den Decoder übergibt."
    ),
    "settings.group.audio": "Audio",
    "settings.group.behaviour": "Verhalten",
    "settings.group.video_decoding": "Video und Dekodierung",
    "settings.group.buffering": "Puffern",
    "settings.playback.volume": "Standardlautstärke",
    "settings.playback.muted": "Stumm starten",
    "settings.playback.autoplay": "Sofort abspielen",
    "settings.playback.seek_step": "Spulschritt",
    "settings.playback.seek_step_long": "Weiter Spulschritt",
    "settings.playback.loop_single": "Aktuellen Stream wiederholen",
    "settings.playback.hardware_acceleration": "Hardware-Dekodierung",
    "settings.playback.hwaccel.auto": "Automatisch (empfohlen)",
    "settings.playback.hwaccel.disabled": "Deaktiviert (Software)",
    "settings.playback.hardware_acceleration_hint": (
        "Hardware-Dekodierung senkt die Prozessorlast; deaktivieren Sie sie bei Bildfehlern."
    ),
    "settings.playback.drop_late_frames": "Verspätete Bilder verwerfen",
    "settings.playback.network_caching": "Netzwerkpuffer",
    "settings.playback.network_caching_hint": (
        "Größere Werte gleichen Schwankungen instabiler Verbindungen aus, kosten aber Latenz."
    ),
    "settings.playback.file_caching": "Dateipuffer",
    "settings.playback.low_latency": "Modus niedriger Latenz",
    "settings.playback.low_latency_hint": (
        "Minimiert die Verzögerung bei Live-Quellen; kann bei schwacher Verbindung ruckeln."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "Untertitel werden von libVLC selbst gerendert und überstehen daher Spulen, Vollbild "
        "und hardwarebeschleunigte Wiedergabe."
    ),
    "settings.group.style": "Stil",
    "settings.group.rtl": "Rechts nach links (Persisch, Arabisch, Hebräisch)",
    "settings.subtitles.enabled": "Untertitel aktivieren",
    "settings.subtitles.auto_load": "Untertiteldateien automatisch laden",
    "settings.subtitles.auto_load_hint": (
        "Findet Dateien wie movie.fa.srt neben einer lokalen Videodatei."
    ),
    "settings.subtitles.preferred": "Bevorzugte Sprachen",
    "settings.subtitles.preferred_hint": (
        "Kommagetrennte Codes in Prioritätsreihenfolge. Bestimmen die Standardspur."
    ),
    "settings.subtitles.forced_only": "Erzwungene Untertitel bevorzugen",
    "settings.subtitles.scan_depth": "Unterordner durchsuchen",
    "settings.subtitles.preset": "Voreinstellung",
    "settings.subtitles.custom": "Benutzerdefiniert",
    "settings.subtitles.font_family": "Schriftart",
    "settings.subtitles.font_size": "Schriftgröße",
    "settings.subtitles.font_weight": "Schriftstärke",
    "settings.subtitles.weight.bold": "Fett",
    "settings.subtitles.weight.normal": "Normal",
    "settings.subtitles.text_color": "Textfarbe",
    "settings.subtitles.outline_color": "Konturfarbe",
    "settings.subtitles.outline_thickness": "Konturstärke",
    "settings.subtitles.shadow_thickness": "Schattenstärke",
    "settings.subtitles.background_enabled": "Hintergrundkasten",
    "settings.subtitles.background_color": "Kastenfarbe",
    "settings.subtitles.background_opacity": "Kastendeckkraft",
    "settings.subtitles.alignment": "Position",
    "settings.subtitles.alignment.bottom": "Unten (Kino)",
    "settings.subtitles.alignment.middle": "Mitte",
    "settings.subtitles.alignment.top": "Oben",
    "settings.subtitles.alignment_hint": (
        "Andere Positionen als Unten nutzen eine erzeugte ASS-Datei für die exakte Platzierung."
    ),
    "settings.subtitles.margin_vertical": "Vertikaler Abstand",
    "settings.subtitles.margin_horizontal": "Horizontaler Abstand",
    "settings.subtitles.rtl_hint": (
        "Offizielle libVLC-Builds formen und ordnen arabische Schrift bereits korrekt. Die "
        "Optionen unten sind ein Ersatz für Builds ohne diese Unterstützung; in einem "
        "aktuellen Build verarbeiten sie den Text ein zweites Mal."
    ),
    "settings.subtitles.rtl_autodetect": "Rechts-nach-links-Text erkennen",
    "settings.subtitles.rtl_autodetect_hint": (
        "Normalisiert außerdem arabische Ähnlichkeitszeichen in ihre persischen Formen."
    ),
    "settings.subtitles.arabic_shaping": "Arabische Buchstabenverbindung anwenden",
    "settings.subtitles.arabic_shaping_hint": (
        "Verbindet Buchstaben zu ihren kontextabhängigen Formen. Nur ohne HarfBuzz nötig."
    ),
    "settings.subtitles.force_rtl": "Rechts-nach-links-Reihenfolge erzwingen",
    "settings.subtitles.force_rtl_hint": (
        "Ordnet den Text für die Darstellung neu. Nur ohne FriBidi nötig."
    ),

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "Erscheinungsbild und Verhalten des Fensters selbst.",
    "settings.group.appearance": "Erscheinungsbild",
    "settings.group.layout": "Layout",
    "settings.group.notifications": "Benachrichtigungen",
    "settings.ui.theme": "Design",
    "settings.ui.accent_color": "Akzentfarbe",
    "settings.ui.animate_transitions": "Übergänge animieren",
    "settings.ui.animate_transitions_hint": (
        "Deaktivieren für ein direkteres Gefühl oder in einer Remotedesktop-Sitzung."
    ),
    "settings.ui.language": "Sprache",
    "settings.ui.language_hint": "Gilt sofort in jedem geöffneten Fenster.",
    "settings.ui.show_status_bar": "Statusleiste anzeigen",
    "settings.ui.remember_window_geometry": "Fenstergröße merken",
    "settings.ui.control_bar_auto_hide": "Bedienelemente im Vollbild ausblenden nach",
    "settings.ui.control_bar_auto_hide_hint": "Bei 0 bleiben die Bedienelemente sichtbar.",
    "settings.ui.show_toasts": "Benachrichtigungen anzeigen",
    "settings.ui.toast_duration": "Dauer der Benachrichtigung",
    "settings.ui.remember_last_url": "Letzte Adresse merken",
    "settings.ui.osd_on_seek": "Zeit beim Spulen anzeigen",
    "settings.ui.confirm_on_exit": "Vor dem Schließen während der Wiedergabe nachfragen",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "Wie sich der Player bei unzuverlässiger Verbindung verhält.",
    "settings.group.reconnection": "Automatische Wiederverbindung",
    "settings.group.stall_detection": "Erkennung von Stockungen",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "Automatisch neu verbinden",
    "settings.network.max_attempts": "Maximale Versuche",
    "settings.network.initial_delay": "Erste Wartezeit",
    "settings.network.backoff_factor": "Wartezeit-Faktor",
    "settings.network.backoff_factor_hint": "Jeder Versuch wartet entsprechend länger als der vorige.",
    "settings.network.max_delay": "Maximale Wartezeit",
    "settings.network.watchdog_interval": "Prüfen alle",
    "settings.network.stall_threshold": "Als stockend werten nach",
    "settings.network.stall_threshold_hint": (
        "Ein Stream, der so lange nicht vorankommt, wird neu verbunden."
    ),
    "settings.network.timeout": "Verbindungs-Zeitlimit",
    "settings.network.user_agent": "User-Agent",
    "settings.network.referrer": "HTTP-Referrer",
    "settings.network.referrer_hint": "Manche CDNs verlangen einen bestimmten Referrer.",
    "settings.network.referrer_placeholder": "Optional",
    "settings.export_filter": "Textdateien (*.txt)",
    "settings.network.proxy": "Proxy",
    "settings.network.verify_ssl": "TLS-Zertifikate prüfen",
    "settings.playback.rtsp_transport": "RTSP-Transport",
    "settings.rtsp.auto": "Automatisch",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP ist durch Firewalls zuverlässiger; UDP hat geringere Latenz.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "Protokollierung, gespeicherte Daten und Diagnosewerkzeuge.",
    "settings.group.logging": "Protokollierung",
    "settings.group.storage": "Speicher",
    "settings.group.diagnostics": "Diagnose",
    "settings.logging.level": "Protokollstufe",
    "settings.logging.console": "In die Konsole protokollieren",
    "settings.logging.file": "In eine Datei protokollieren",
    "settings.logging.capture_vlc_logs": "libVLC-Meldungen einbeziehen",
    "settings.logging.rotation": "Wechseln bei",
    "settings.logging.retention": "Dateien behalten",
    "settings.clear_cache": "Untertitel-Zwischenspeicher leeren",
    "settings.open_data_folder": "Datenordner öffnen",
    "settings.export_diagnostics": "Diagnose exportieren",
    "settings.cache_summary": "Untertitel-Zwischenspeicher: {cache}\nDatenordner: {folder}",
    "settings.cache_cleared": "Erzeugte Untertiteldateien entfernt: {count}",
    "settings.diagnostics_summary": (
        "Ereignisse: {total}  ·  Warnungen: {warnings}  ·  Fehler: {errors}  ·  Abstürze: {crashes}"
    ),
    "settings.diagnostics_exported": "Protokolleinträge exportiert: {count} → {name}",
    "settings.cache_files": "Dateien: {files} — {size} MiB",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "Trace",
    "log_level.debug": "Debug",
    "log_level.info": "Info",
    "log_level.success": "Erfolg",
    "log_level.warning": "Warnung",
    "log_level.error": "Fehler",
    "log_level.critical": "Kritisch",
    "theme.dark": "Dunkel",
    "theme.light": "Hell",
    "theme.midnight": "Mitternacht",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "Keine Untertitelspuren gefunden",
    "subtitle_menu.disable": "Aus",
    "subtitle_menu.synchronisation": "Synchronisierung: {delay}",
    "subtitle_menu.back": "−{step} s   (H)",
    "subtitle_menu.forward": "+{step} s   (G)",
    "subtitle_menu.coarse": "Grobe Anpassung",
    "subtitle_menu.coarse_back": "−{step} s",
    "subtitle_menu.coarse_forward": "+{step} s",
    "subtitle_menu.reset_sync": "Synchronisierung zurücksetzen",
    "subtitle_menu.style": "Untertitelstil",
    "subtitle_menu.settings": "Untertitel-Einstellungen…",
    "subtitle_menu.load_file": "Untertiteldatei laden…",
    "subtitle_menu.load_file_tooltip": (
        "Eine .srt-, .ass-, .ssa-, .vtt- oder .sub-Datei an den aktuellen Stream anhängen"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "Kino (Weiß auf schwarzer Kontur)",
    "preset.broadcast": "Broadcast (starke Kontur, Schatten)",
    "preset.minimal": "Minimal (dünne Kontur, kein Schatten)",
    "preset.high_contrast": "Hoher Kontrast (Gelb auf Schwarz)",
    "preset.accessibility": "Barrierefreiheit (groß, mit Kasten)",
    "preset.karaoke": "Karaoke (fett, kräftig)",

    # -- Stream kinds ------------------------------------------------------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "Lokale Datei",
    "stream_kind.unknown": "Unbekannt",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "Spur {id}",
    "track.external": "· extern",
    "track.audio_mono": "Mono",
    "track.audio_stereo": "Stereo",
    "track.audio_channels": "{count} Kanäle",
    "track.video_audio_subtitle_summary": (
        "{video} Video · {audio} Audio · {subtitles} Untertitel"
    ),
    "track.summary_external": " ({count} extern)",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "Die Untertitelspur konnte nicht gewechselt werden.",
    "subtitle.notice.selected": "Untertitel: {label}",
    "subtitle.notice.disabled": "Untertitel deaktiviert",
    "subtitle.notice.file_missing": "Untertiteldatei nicht gefunden: {name}",
    "subtitle.notice.read_failed": "Untertiteldatei konnte nicht gelesen werden: {name}",
    "subtitle.notice.no_usable": "Keine brauchbaren Untertitel in {name}",
    "subtitle.notice.vlc_rejected": "libVLC konnte {name} nicht laden",
    "subtitle.notice.loaded": "Untertitel geladen: {name}",
    "subtitle.notice.converted": " (aus {encoding} konvertiert)",
    "subtitle.notice.styled": " · gestylt",
    "subtitle.notice.delay": "Untertitelverzögerung {delay}",
    "subtitle.notice.delay_reset": "Untertitelverzögerung auf 0,0 s zurückgesetzt",
    "subtitle.active.off": "Aus",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "Nach {count} Versuchen konnte keine Verbindung hergestellt werden.",
    "watchdog.reconnecting": "Erneutes Verbinden… Versuch {attempt} von {total}",
    "watchdog.reconnected": "Neu verbunden — Wiedergabe wird fortgesetzt",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "Es wurde keine Stream-Adresse angegeben.",
    "error.media_create": "Für {uri} konnte kein Medienelement erstellt werden.",
    "error.play_refused": "libVLC hat den Start der Wiedergabe abgelehnt.",
    "error.screenshot_capture": "Bildschirmfoto konnte nicht erstellt werden.",
    "error.screenshot_detail": "Die Videoausgabe ist möglicherweise noch nicht bereit.",
    "error.select_audio_track": "Audiospur {id} konnte nicht ausgewählt werden.",
    "error.select_subtitle_track": "Untertitelspur {id} konnte nicht ausgewählt werden.",
    "error.subtitle_file_missing": "Untertiteldatei nicht gefunden: {path}",
    "error.subtitle_path_invalid": "Ungültiger Untertitelpfad: {path}",
    "error.subtitle_rejected": "libVLC hat die externe Untertiteldatei abgelehnt.",
    "error.stream_failed": "Der Stream konnte nicht abgespielt werden.",
    "error.could_not_play": "{uri} konnte nicht abgespielt werden",
    "error.stream_failed_detail": (
        "Der Server hat die Verbindung abgelehnt, die Adresse ist ungültig oder das "
        "Stream-Format wird nicht unterstützt."
    ),
    "error.media_failed_detail": "Die Medien konnten nicht geöffnet werden.",
    "error.track_failed_detail": "Der Spurvorgang konnte nicht abgeschlossen werden.",
    "error.unsupported_detail": "Dieser Vorgang wird von der aktuellen Engine nicht unterstützt.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "Weiterschauen?",
    "resume.subtitle": "Fortsetzen ab {time}",
    "resume.continue": "Fortsetzen",
    "resume.restart": "Neu starten",
    "resume.continue_tooltip": "An der Stelle fortsetzen, an der Sie aufgehört haben",
    "resume.restart_tooltip": "Dieses Video von Anfang an abspielen",
}
