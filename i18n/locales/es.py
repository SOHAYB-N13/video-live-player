"""Español — Spanish catalog.

Neutral international Spanish (no regionalism), with the terminology Spanish speakers see
in VLC: transmisión, reproducción, subtítulos, pista, búfer, pantalla completa.

Spanish labels are consistently longer than English, so the settings dialog computes its
label column from the widest label rather than a fixed width.

Protocol names, codecs and product names remain unchanged.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "Reproduce en streaming sin descargar el archivo completo",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "inglés",
    "language.fa": "persa",
    "language.ar": "árabe",
    "language.tr": "turco",
    "language.de": "alemán",
    "language.fr": "francés",
    "language.es": "español",
    "language.ru": "ruso",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "árabe",
    "language_name.azerbaijani": "azerbaiyano",
    "language_name.chinese": "chino",
    "language_name.czech": "checo",
    "language_name.danish": "danés",
    "language_name.dutch": "neerlandés",
    "language_name.english": "inglés",
    "language_name.finnish": "finlandés",
    "language_name.french": "francés",
    "language_name.german": "alemán",
    "language_name.greek": "griego",
    "language_name.hebrew": "hebreo",
    "language_name.hindi": "hindi",
    "language_name.hungarian": "húngaro",
    "language_name.italian": "italiano",
    "language_name.japanese": "japonés",
    "language_name.korean": "coreano",
    "language_name.kurdish": "kurdo",
    "language_name.norwegian": "noruego",
    "language_name.persian": "persa",
    "language_name.polish": "polaco",
    "language_name.portuguese": "portugués",
    "language_name.romanian": "rumano",
    "language_name.russian": "ruso",
    "language_name.spanish": "español",
    "language_name.swedish": "sueco",
    "language_name.turkish": "turco",
    "language_name.ukrainian": "ucraniano",
    "language_name.urdu": "urdu",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "Motor de reproducción no disponible",
    "engine.unavailable.python_vlc": "El paquete «python-vlc» no está instalado.",
    "engine.unavailable.python_vlc_detail": "Instálalo con:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "No se encontró libVLC en este sistema.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer necesita el marco multimedia de VLC (no la aplicación VLC).\n"
        "Instálalo desde https://www.videolan.org/vlc/ y reinicia LiveStreamer.\n"
        "Rutas buscadas: {paths}"
    ),
    "engine.unavailable.init_failed": "Se encontró libVLC pero no se pudo inicializar.",
    "engine.unavailable.unknown_backend": "Motor de reproducción desconocido: {backend}",
    "engine.unavailable.supported_backends": "Motores compatibles: vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "Pega la dirección de una transmisión para empezar",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "Compatible con HTTP/HTTPS, HLS (.m3u8), DASH (.mpd), RTSP, RTMP y archivos locales."
    ),
    "url_bar.language_tooltip": "Idioma de la interfaz. La elección se guarda y se aplica al instante.",
    "url_bar.open_file": "Abrir un archivo local  (Ctrl+O)",
    "url_bar.stop_tooltip": "Detener la reproducción",
    "url_bar.stop_button": "Detener",
    "url_bar.load_tooltip": "Cargar y reproducir  (Intro)",
    "url_bar.load_button": "Reproducir",
    "url_bar.loading_button": "Cargando…",
    "url_bar.settings": "Configuración  (Ctrl+,)",
    "url_bar.minimize": "Minimizar",
    "url_bar.maximize": "Maximizar",
    "url_bar.restore": "Restaurar",
    "url_bar.close": "Cerrar",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "Introduce la dirección de una transmisión para empezar.",
    "validation.file_missing": "Archivo no encontrado: {name}",
    "validation.local_file": "Archivo local · {name}",
    "validation.unrecognised": "Dirección no reconocida. Usa http, https, rtsp, rtmp o una ruta de archivo.",
    "validation.no_host": "La dirección no tiene nombre de host.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "No se pudo resolver el nombre de host.",
    "validation.network_error.timeout": "Se agotó el tiempo de conexión.",
    "validation.network_error.refused": "El servidor rechazó la conexión.",
    "validation.network_error.tls": "No se pudo establecer la conexión segura.",
    "validation.network_error.generic": "No se pudo acceder a la transmisión.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "Listo para reproducir",
    "empty_state.hint": "Introduce arriba un enlace de vídeo directo y pulsa Reproducir",
    "empty_state.drop": "Arrastra y suelta aquí un vídeo o una transmisión",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "Transmisión anterior",
    "control.play_pause": "Reproducir / Pausa  (Espacio)",
    "control.play": "Reproducir  (Espacio)",
    "control.pause": "Pausa  (Espacio)",
    "control.stop": "Detener",
    "control.reload": "Recargar la transmisión",
    "control.next": "Transmisión siguiente",
    "control.mute": "Silenciar  (M)",
    "control.unmute": "Activar el sonido  (M)",
    "control.volume": "Volumen",
    "control.speed": "Velocidad de reproducción",
    "control.speed_normal": "{rate}x  (normal)",
    "control.speed_reset": "Volver a 1.0x",
    "control.audio": "Pistas de audio",
    "control.audio_with": "Audio: {label}",
    "control.subtitles": "Subtítulos",
    "control.subtitles_with": "Subtítulos: {label}",
    "control.subtitles_toggle": "Subtítulos  (V para alternar)",
    "control.aspect": "Relación de aspecto",
    "control.screenshot": "Captura de pantalla  (S)",
    "control.info": "Información de la transmisión",
    "control.fullscreen": "Pantalla completa  (F)",
    "control.exit_fullscreen": "Salir de pantalla completa  (F)",
    "control.live": "EN DIRECTO",
    "control.no_audio_tracks": "No hay pistas de audio",
    "control.track_n": "Pista {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "Predeterminada (origen)",
    "aspect.stretch": "Estirar para rellenar",
    "aspect.crop": "Recortar para rellenar",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "Listo",
    "status.opening": "Abriendo…",
    "status.buffering": "Almacenando en búfer…",
    "status.playing": "Reproduciendo",
    "status.paused": "En pausa",
    "status.reconnecting": "Reconectando…",
    "status.stopped": "Detenido",
    "status.ended": "Finalizado",
    "status.error": "Error",
    "status.subtitles_off": "Subtítulos: desactivados",
    "status.subtitles_with": "Subtítulos: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "Derecha a izquierda",
    "status.live": "EN DIRECTO",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "Información de la transmisión",
    "info.group.media": "Medio",
    "info.group.video": "Vídeo",
    "info.group.audio": "Audio",
    "info.group.subtitles": "Subtítulos",
    "info.group.playback": "Reproducción",
    "info.field.title": "Título",
    "info.field.transport": "Transporte",
    "info.field.url": "Dirección",
    "info.field.duration": "Duración",
    "info.field.live": "En directo",
    "info.field.seekable": "Desplazable",
    "info.field.resolution": "Resolución",
    "info.field.frame_rate": "Velocidad de fotogramas",
    "info.field.codec": "Códec",
    "info.field.aspect": "Aspecto",
    "info.field.hardware_decoding": "Decodificación por hardware",
    "info.field.channels": "Canales",
    "info.field.sample_rate": "Frecuencia de muestreo",
    "info.field.volume": "Volumen",
    "info.field.tracks": "Pistas",
    "info.field.active": "Activa",
    "info.field.delay": "Retardo",
    "info.field.rtl": "Derecha a izquierda",
    "info.field.state": "Estado",
    "info.field.bitrate": "Tasa de bits",
    "info.field.position": "Posición",
    "info.field.speed": "Velocidad",
    "info.field.dropped_frames": "Fotogramas descartados",
    "info.yes": "Sí",
    "info.no": "No",
    "info.off": "Desactivado",
    "info.muted_suffix": " (silenciado)",
    "info.channels_value": "{count} canales",
    "info.sample_rate_value": "{value} kHz",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "Correcto",
    "toast.warning": "Advertencia",
    "toast.error": "Error",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "Conectando…",
    "message.buffering": "Almacenando en búfer…",
    "message.playback_error_status": "Error de reproducción. Los detalles están en la barra de estado.",
    "message.playback_finished": "Reproducción finalizada.",
    "message.playlist_start": "Ya estás al principio de la lista de reproducción.",
    "message.playlist_end": "Ya estás al final de la lista de reproducción.",
    "message.nothing_to_retry": "No hay nada que reintentar — introduce una dirección primero.",
    "message.screenshot_saved": "Captura de pantalla guardada en {name}",
    "message.screenshot_failed": "No se pudo capturar la pantalla. ¿Se está reproduciendo vídeo?",
    "message.snapshot_saved": "Fotograma guardado: {name}",
    "message.subtitle_style": "Estilo de subtítulos: {label}",
    "message.subtitle_style_failed": "No se pudo aplicar el estilo de subtítulos.",
    "message.load_stream_first": "Carga una transmisión antes de añadir subtítulos.",
    "message.subtitle_load_failed": "No se pudo cargar el subtítulo: {error}",
    "message.settings_saved": "Configuración guardada.",
    "message.settings_failed": "No se pudo guardar la configuración: {error}",
    "message.audio_track": "Pista de audio: {label}",
    "message.language_changed": "Idioma de la interfaz: {language}",
    "message.stream_offline": "Esta transmisión parece estar permanentemente fuera de línea.",
    "message.unable_to_play": "No se puede reproducir la transmisión.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "Abrir archivo multimedia",
    "dialog.open_media.filter": (
        "Archivos multimedia (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;Todos los archivos (*)"
    ),
    "dialog.load_subtitle.title": "Cargar subtítulo",
    "dialog.load_subtitle.filter": (
        "Archivos de subtítulos (*.srt *.ass *.ssa *.vtt *.sub);;Todos los archivos (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "No se puede reproducir la transmisión",
    "error_dialog.reasons_title": "Causas posibles:",
    "error_dialog.reason.url": "La dirección no es válida o está incompleta",
    "error_dialog.reason.network": "La red no está disponible",
    "error_dialog.reason.offline": "La transmisión está fuera de línea o no es accesible",
    "error_dialog.reason.format": "El sistema no admite este formato",
    "error_dialog.show_details": "Mostrar detalles técnicos",
    "error_dialog.hide_details": "Ocultar detalles técnicos",
    "error_dialog.retry": "Reintentar",
    "error_dialog.copy": "Copiar detalles del error",
    "error_dialog.copied": "Copiado ✓",
    "dialog.cancel": "Cancelar",
    "dialog.close": "Cerrar",
    "error_dialog.clipboard_separator": "--- detalles técnicos ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "Acerca de {name}",
    "about.version": "Versión {version}",
    "about.tagline": "Un reproductor de transmisiones modular construido sobre PySide6 y libVLC.",
    "about.section.application": "Aplicación",
    "about.section.engine": "Motor multimedia",
    "about.section.environment": "Entorno",
    "about.section.storage": "Almacenamiento",
    "about.section.diagnostics": "Diagnóstico",
    "about.row.name": "Nombre",
    "about.row.version": "Versión",
    "about.row.interface": "Interfaz",
    "about.row.architecture": "Arquitectura",
    "about.row.backend": "Motor de reproducción",
    "about.row.engine_version": "Versión del motor",
    "about.row.library": "Biblioteca",
    "about.row.plugins": "Complementos",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "Decodificación por hardware",
    "about.row.available": "Disponible",
    "about.row.python": "Python",
    "about.row.executable": "Ejecutable",
    "about.row.os": "Sistema operativo",
    "about.row.qt_platform": "Plataforma Qt",
    "about.row.events_recorded": "Eventos registrados",
    "about.row.warnings": "Advertencias",
    "about.row.errors": "Errores",
    "about.row.crashes": "Fallos",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "Modular: motor, subtítulos, servicios e interfaz son independientes",
    "about.not_detected": "no detectado",
    "about.not_found": "no encontrado",
    "about.unknown": "desconocido",
    "about.note": (
        "Los subtítulos los dibuja libVLC (libass para ASS/SSA y FreeType para los formatos de "
        "texto), por lo que se mantienen correctos al desplazarse, al pasar a pantalla completa "
        "y durante la reproducción acelerada por hardware."
    ),
    "about.open_logs": "Abrir la carpeta de registros",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "Configuración",
    "settings.subtitle": "Los cambios se aplican en cuanto pulsas Aplicar",
    "settings.restore_defaults": "Restaurar valores predeterminados",
    "settings.apply": "Aplicar",
    "settings.export_dialog_title": "Exportar diagnóstico",

    "settings.page.playback": "Reproducción",
    "settings.page.subtitles": "Subtítulos",
    "settings.page.interface": "Interfaz",
    "settings.page.network": "Red",
    "settings.page.advanced": "Avanzado",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "Cómo abre el reproductor las transmisiones, las reanuda y alimenta al decodificador."
    ),
    "settings.group.audio": "Audio",
    "settings.group.behaviour": "Comportamiento",
    "settings.group.video_decoding": "Vídeo y decodificación",
    "settings.group.buffering": "Búfer",
    "settings.playback.volume": "Volumen predeterminado",
    "settings.playback.muted": "Empezar silenciado",
    "settings.playback.autoplay": "Empezar a reproducir de inmediato",
    "settings.playback.seek_step": "Salto de avance",
    "settings.playback.seek_step_long": "Salto de avance largo",
    "settings.playback.loop_single": "Repetir la transmisión actual",
    "settings.playback.hardware_acceleration": "Decodificación por hardware",
    "settings.playback.hwaccel.auto": "Automática (recomendada)",
    "settings.playback.hwaccel.disabled": "Desactivada (software)",
    "settings.playback.hardware_acceleration_hint": (
        "La decodificación por hardware reduce el uso del procesador; desactívala si la imagen se corrompe."
    ),
    "settings.playback.drop_late_frames": "Descartar fotogramas tardíos",
    "settings.playback.network_caching": "Búfer de red",
    "settings.playback.network_caching_hint": (
        "Los valores altos absorben las variaciones de las conexiones inestables a costa de la latencia."
    ),
    "settings.playback.file_caching": "Búfer de archivo",
    "settings.playback.low_latency": "Modo de baja latencia",
    "settings.playback.low_latency_hint": (
        "Reduce el retardo en fuentes en directo; puede provocar cortes en una conexión débil."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "Los subtítulos los dibuja libVLC, por lo que se mantienen correctos al desplazarse, en "
        "pantalla completa y con la reproducción acelerada por hardware."
    ),
    "settings.group.style": "Estilo",
    "settings.group.rtl": "Derecha a izquierda (persa, árabe, hebreo)",
    "settings.subtitles.enabled": "Activar los subtítulos",
    "settings.subtitles.auto_load": "Cargar automáticamente los archivos de subtítulos",
    "settings.subtitles.auto_load_hint": (
        "Encuentra archivos como movie.fa.srt junto a un vídeo local."
    ),
    "settings.subtitles.preferred": "Idiomas preferidos",
    "settings.subtitles.preferred_hint": (
        "Códigos separados por comas, por orden de prioridad. Se usan para elegir la pista predeterminada."
    ),
    "settings.subtitles.forced_only": "Preferir los subtítulos forzados",
    "settings.subtitles.scan_depth": "Buscar en subcarpetas",
    "settings.subtitles.preset": "Preajuste",
    "settings.subtitles.custom": "Personalizado",
    "settings.subtitles.font_family": "Fuente",
    "settings.subtitles.font_size": "Tamaño de fuente",
    "settings.subtitles.font_weight": "Grosor",
    "settings.subtitles.weight.bold": "Negrita",
    "settings.subtitles.weight.normal": "Normal",
    "settings.subtitles.text_color": "Color del texto",
    "settings.subtitles.outline_color": "Color del contorno",
    "settings.subtitles.outline_thickness": "Grosor del contorno",
    "settings.subtitles.shadow_thickness": "Grosor de la sombra",
    "settings.subtitles.background_enabled": "Recuadro de fondo",
    "settings.subtitles.background_color": "Color del recuadro",
    "settings.subtitles.background_opacity": "Opacidad del recuadro",
    "settings.subtitles.alignment": "Posición",
    "settings.subtitles.alignment.bottom": "Abajo (cine)",
    "settings.subtitles.alignment.middle": "Centro",
    "settings.subtitles.alignment.top": "Arriba",
    "settings.subtitles.alignment_hint": (
        "Las posiciones distintas de Abajo usan un archivo ASS generado para una colocación exacta."
    ),
    "settings.subtitles.margin_vertical": "Margen vertical",
    "settings.subtitles.margin_horizontal": "Margen horizontal",
    "settings.subtitles.rtl_hint": (
        "Las versiones oficiales de libVLC ya dan forma y reordenan correctamente la escritura "
        "árabe. Las opciones siguientes son un recurso para versiones sin ese soporte; "
        "activarlas en una versión moderna procesa el texto dos veces."
    ),
    "settings.subtitles.rtl_autodetect": "Detectar texto de derecha a izquierda",
    "settings.subtitles.rtl_autodetect_hint": (
        "También normaliza los caracteres similares al árabe a sus formas persas."
    ),
    "settings.subtitles.arabic_shaping": "Aplicar la formación de letras árabes",
    "settings.subtitles.arabic_shaping_hint": (
        "Une las letras en sus formas contextuales. Solo se necesita sin HarfBuzz."
    ),
    "settings.subtitles.force_rtl": "Forzar el orden de derecha a izquierda",
    "settings.subtitles.force_rtl_hint": (
        "Reordena el texto para el dibujado. Solo se necesita sin FriBidi."
    ),

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "El aspecto y el comportamiento de la propia ventana.",
    "settings.group.appearance": "Aspecto",
    "settings.group.layout": "Disposición",
    "settings.group.notifications": "Notificaciones",
    "settings.ui.theme": "Tema",
    "settings.ui.accent_color": "Color de acento",
    "settings.ui.animate_transitions": "Animar las transiciones",
    "settings.ui.animate_transitions_hint": (
        "Desactívalo para una sensación más ágil o en una sesión de escritorio remoto."
    ),
    "settings.ui.language": "Idioma",
    "settings.ui.language_hint": "Se aplica al instante en todas las ventanas abiertas.",
    "settings.ui.show_status_bar": "Mostrar la barra de estado",
    "settings.ui.remember_window_geometry": "Recordar el tamaño de la ventana",
    "settings.ui.control_bar_auto_hide": "Ocultar los controles en pantalla completa tras",
    "settings.ui.control_bar_auto_hide_hint": "El valor 0 mantiene los controles siempre visibles.",
    "settings.ui.show_toasts": "Mostrar notificaciones",
    "settings.ui.toast_duration": "Duración de las notificaciones",
    "settings.ui.remember_last_url": "Recordar la última dirección",
    "settings.ui.osd_on_seek": "Mostrar el tiempo al desplazarse",
    "settings.ui.confirm_on_exit": "Confirmar antes de cerrar mientras se reproduce",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "Cómo se comporta el reproductor en una conexión poco fiable.",
    "settings.group.reconnection": "Reconexión automática",
    "settings.group.stall_detection": "Detección de bloqueos",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "Reconectar automáticamente",
    "settings.network.max_attempts": "Número máximo de intentos",
    "settings.network.initial_delay": "Retardo del primer intento",
    "settings.network.backoff_factor": "Factor de espera",
    "settings.network.backoff_factor_hint": "Cada intento espera este factor más que el anterior.",
    "settings.network.max_delay": "Retardo máximo entre intentos",
    "settings.network.watchdog_interval": "Comprobar cada",
    "settings.network.stall_threshold": "Considerar bloqueado tras",
    "settings.network.stall_threshold_hint": (
        "Una transmisión que no avanza durante este tiempo se reconecta."
    ),
    "settings.network.timeout": "Tiempo límite de conexión",
    "settings.network.user_agent": "Agente de usuario",
    "settings.network.referrer": "Referente HTTP",
    "settings.network.referrer_hint": "Algunas CDN exigen un referente concreto.",
    "settings.network.referrer_placeholder": "Opcional",
    "settings.export_filter": "Archivos de texto (*.txt)",
    "settings.network.proxy": "Proxy",
    "settings.network.verify_ssl": "Verificar los certificados TLS",
    "settings.playback.rtsp_transport": "Transporte RTSP",
    "settings.rtsp.auto": "Automático",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP atraviesa mejor los cortafuegos; UDP tiene menos latencia.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "Registro, datos guardados y herramientas de diagnóstico.",
    "settings.group.logging": "Registro",
    "settings.group.storage": "Almacenamiento",
    "settings.group.diagnostics": "Diagnóstico",
    "settings.logging.level": "Nivel de registro",
    "settings.logging.console": "Registrar en la consola",
    "settings.logging.file": "Registrar en un archivo",
    "settings.logging.capture_vlc_logs": "Incluir los mensajes de libVLC",
    "settings.logging.rotation": "Rotar al alcanzar",
    "settings.logging.retention": "Archivos que conservar",
    "settings.clear_cache": "Borrar la caché de subtítulos",
    "settings.open_data_folder": "Abrir la carpeta de datos",
    "settings.export_diagnostics": "Exportar diagnóstico",
    "settings.cache_summary": "Caché de subtítulos: {cache}\nCarpeta de datos: {folder}",
    "settings.cache_cleared": "Archivos de subtítulos generados eliminados: {count}",
    "settings.diagnostics_summary": (
        "Eventos: {total}  ·  Advertencias: {warnings}  ·  Errores: {errors}  ·  Fallos: {crashes}"
    ),
    "settings.diagnostics_exported": "Entradas de registro exportadas: {count} → {name}",
    "settings.cache_files": "Archivos: {files} — {size} MiB",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "Traza",
    "log_level.debug": "Depuración",
    "log_level.info": "Información",
    "log_level.success": "Correcto",
    "log_level.warning": "Advertencia",
    "log_level.error": "Error",
    "log_level.critical": "Crítico",
    "theme.dark": "Oscuro",
    "theme.light": "Claro",
    "theme.midnight": "Medianoche",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "No se encontraron pistas de subtítulos",
    "subtitle_menu.disable": "Desactivar",
    "subtitle_menu.synchronisation": "Sincronización: {delay}",
    "subtitle_menu.back": "−{step} s   (H)",
    "subtitle_menu.forward": "+{step} s   (G)",
    "subtitle_menu.coarse": "Ajuste grueso",
    "subtitle_menu.coarse_back": "−{step} s",
    "subtitle_menu.coarse_forward": "+{step} s",
    "subtitle_menu.reset_sync": "Restablecer la sincronización",
    "subtitle_menu.style": "Estilo de los subtítulos",
    "subtitle_menu.settings": "Configuración de subtítulos…",
    "subtitle_menu.load_file": "Cargar archivo de subtítulos…",
    "subtitle_menu.load_file_tooltip": (
        "Adjuntar un archivo .srt, .ass, .ssa, .vtt o .sub a la transmisión actual"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "Cine (blanco con contorno negro)",
    "preset.broadcast": "Difusión (contorno grueso, sombra)",
    "preset.minimal": "Mínimo (contorno fino, sin sombra)",
    "preset.high_contrast": "Alto contraste (amarillo sobre negro)",
    "preset.accessibility": "Accesibilidad (grande, con recuadro)",
    "preset.karaoke": "Karaoke (negrita, saturado)",

    # -- Stream kinds ------------------------------------------------------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "Archivo local",
    "stream_kind.unknown": "Desconocido",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "Pista {id}",
    "track.external": "· externo",
    "track.audio_mono": "mono",
    "track.audio_stereo": "estéreo",
    "track.audio_channels": "{count} canales",
    "track.video_audio_subtitle_summary": (
        "{video} vídeo · {audio} audio · {subtitles} subtítulos"
    ),
    "track.summary_external": " ({count} externo)",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "No se pudo cambiar la pista de subtítulos.",
    "subtitle.notice.selected": "Subtítulos: {label}",
    "subtitle.notice.disabled": "Subtítulos desactivados",
    "subtitle.notice.file_missing": "Archivo de subtítulos no encontrado: {name}",
    "subtitle.notice.read_failed": "No se pudo leer el archivo de subtítulos: {name}",
    "subtitle.notice.no_usable": "No hay subtítulos utilizables en {name}",
    "subtitle.notice.vlc_rejected": "libVLC no pudo cargar {name}",
    "subtitle.notice.loaded": "Subtítulos cargados: {name}",
    "subtitle.notice.converted": " (convertido desde {encoding})",
    "subtitle.notice.styled": " · con estilo",
    "subtitle.notice.delay": "Retardo de subtítulos {delay}",
    "subtitle.notice.delay_reset": "Retardo de subtítulos restablecido a 0,0 s",
    "subtitle.active.off": "Desactivado",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "No se pudo reconectar tras {count} intentos.",
    "watchdog.reconnecting": "Reconectando… intento {attempt} de {total}",
    "watchdog.reconnected": "Reconectado — se reanuda la reproducción",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "No se ha indicado ninguna dirección de transmisión.",
    "error.media_create": "No se pudo crear un elemento multimedia para {uri}.",
    "error.play_refused": "libVLC se negó a iniciar la reproducción.",
    "error.screenshot_capture": "No se pudo capturar la pantalla.",
    "error.screenshot_detail": "Puede que la salida de vídeo aún no esté lista.",
    "error.select_audio_track": "No se pudo seleccionar la pista de audio {id}.",
    "error.select_subtitle_track": "No se pudo seleccionar la pista de subtítulos {id}.",
    "error.subtitle_file_missing": "Archivo de subtítulos no encontrado: {path}",
    "error.subtitle_path_invalid": "Ruta de subtítulos no válida: {path}",
    "error.subtitle_rejected": "libVLC rechazó el archivo de subtítulos externo.",
    "error.stream_failed": "No se pudo reproducir la transmisión.",
    "error.could_not_play": "No se pudo reproducir {uri}",
    "error.stream_failed_detail": (
        "El servidor rechazó la conexión, la dirección no es válida o el formato de la "
        "transmisión no es compatible."
    ),
    "error.media_failed_detail": "No se pudo abrir el medio.",
    "error.track_failed_detail": "No se pudo completar la operación sobre la pista.",
    "error.unsupported_detail": "El motor actual no admite esta operación.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "¿Continuar viendo?",
    "resume.subtitle": "Continuar desde {time}",
    "resume.continue": "Continuar",
    "resume.restart": "Reiniciar",
    "resume.continue_tooltip": "Continuar donde lo dejó",
    "resume.restart_tooltip": "Reproducir este vídeo desde el principio",
}
