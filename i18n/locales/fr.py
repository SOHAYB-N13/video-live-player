"""Français — French catalog.

French UI register with the terminology French users see in VLC: flux, lecture,
sous-titres, piste, mémoire tampon, plein écran.

Accented characters are used throughout and the interface fonts handle them natively; no
precomposed/decomposed issue arises because the catalog is UTF-8 source and Qt renders the
composed forms directly.

French labels run longer than English, so the settings dialog computes its label column
from the widest label instead of a fixed width.

Protocol names, codecs and product names remain unchanged.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "Diffusez sans télécharger le fichier entier",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "anglais",
    "language.fa": "persan",
    "language.ar": "arabe",
    "language.tr": "turc",
    "language.de": "allemand",
    "language.fr": "français",
    "language.es": "espagnol",
    "language.ru": "russe",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "arabe",
    "language_name.azerbaijani": "azéri",
    "language_name.chinese": "chinois",
    "language_name.czech": "tchèque",
    "language_name.danish": "danois",
    "language_name.dutch": "néerlandais",
    "language_name.english": "anglais",
    "language_name.finnish": "finnois",
    "language_name.french": "français",
    "language_name.german": "allemand",
    "language_name.greek": "grec",
    "language_name.hebrew": "hébreu",
    "language_name.hindi": "hindi",
    "language_name.hungarian": "hongrois",
    "language_name.italian": "italien",
    "language_name.japanese": "japonais",
    "language_name.korean": "coréen",
    "language_name.kurdish": "kurde",
    "language_name.norwegian": "norvégien",
    "language_name.persian": "persan",
    "language_name.polish": "polonais",
    "language_name.portuguese": "portugais",
    "language_name.romanian": "roumain",
    "language_name.russian": "russe",
    "language_name.spanish": "espagnol",
    "language_name.swedish": "suédois",
    "language_name.turkish": "turc",
    "language_name.ukrainian": "ukrainien",
    "language_name.urdu": "ourdou",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "Moteur de lecture indisponible",
    "engine.unavailable.python_vlc": "Le paquet « python-vlc » n'est pas installé.",
    "engine.unavailable.python_vlc_detail": "Installez-le avec :  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "libVLC est introuvable sur ce système.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer a besoin du framework multimédia VLC (et non de l'application VLC).\n"
        "Installez-le depuis https://www.videolan.org/vlc/ puis relancez LiveStreamer.\n"
        "Chemins explorés : {paths}"
    ),
    "engine.unavailable.init_failed": "libVLC a été trouvé mais n'a pas pu être initialisé.",
    "engine.unavailable.unknown_backend": "Moteur de lecture inconnu : {backend}",
    "engine.unavailable.supported_backends": "Moteurs pris en charge : vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "Collez l'adresse d'un flux pour commencer",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "Prend en charge HTTP/HTTPS, HLS (.m3u8), DASH (.mpd), RTSP, RTMP et les fichiers locaux."
    ),
    "url_bar.language_tooltip": "Langue de l'interface. Le choix est mémorisé et appliqué immédiatement.",
    "url_bar.open_file": "Ouvrir un fichier local  (Ctrl+O)",
    "url_bar.stop_tooltip": "Arrêter la lecture",
    "url_bar.stop_button": "Arrêter",
    "url_bar.load_tooltip": "Charger et lire  (Entrée)",
    "url_bar.load_button": "Lecture",
    "url_bar.loading_button": "Chargement…",
    "url_bar.settings": "Paramètres  (Ctrl+,)",
    "url_bar.minimize": "Réduire",
    "url_bar.maximize": "Agrandir",
    "url_bar.restore": "Restaurer",
    "url_bar.close": "Fermer",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "Saisissez l'adresse d'un flux pour commencer.",
    "validation.file_missing": "Fichier introuvable : {name}",
    "validation.local_file": "Fichier local · {name}",
    "validation.unrecognised": "Adresse non reconnue. Utilisez http, https, rtsp, rtmp ou un chemin de fichier.",
    "validation.no_host": "L'adresse ne contient pas de nom d'hôte.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "Le nom d'hôte n'a pas pu être résolu.",
    "validation.network_error.timeout": "La connexion a expiré.",
    "validation.network_error.refused": "Le serveur a refusé la connexion.",
    "validation.network_error.tls": "La connexion sécurisée n'a pas pu être établie.",
    "validation.network_error.generic": "Le flux est resté inaccessible.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "Prêt à lire",
    "empty_state.hint": "Saisissez un lien vidéo direct ci-dessus puis appuyez sur Lecture",
    "empty_state.drop": "Glissez-déposez une vidéo ou un flux ici",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "Flux précédent",
    "control.play_pause": "Lecture / Pause  (Espace)",
    "control.play": "Lecture  (Espace)",
    "control.pause": "Pause  (Espace)",
    "control.stop": "Arrêter",
    "control.reload": "Recharger le flux",
    "control.next": "Flux suivant",
    "control.mute": "Couper le son  (M)",
    "control.unmute": "Rétablir le son  (M)",
    "control.volume": "Volume",
    "control.speed": "Vitesse de lecture",
    "control.speed_normal": "{rate}x  (normale)",
    "control.speed_reset": "Revenir à 1.0x",
    "control.audio": "Pistes audio",
    "control.audio_with": "Audio : {label}",
    "control.subtitles": "Sous-titres",
    "control.subtitles_with": "Sous-titres : {label}",
    "control.subtitles_toggle": "Sous-titres  (V pour basculer)",
    "control.aspect": "Format d'image",
    "control.screenshot": "Capture d'écran  (S)",
    "control.info": "Informations sur le flux",
    "control.fullscreen": "Plein écran  (F)",
    "control.exit_fullscreen": "Quitter le plein écran  (F)",
    "control.live": "DIRECT",
    "control.no_audio_tracks": "Aucune piste audio",
    "control.track_n": "Piste {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "Par défaut (source)",
    "aspect.stretch": "Étirer pour remplir",
    "aspect.crop": "Rogner pour remplir",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "Prêt",
    "status.opening": "Ouverture…",
    "status.buffering": "Mise en mémoire tampon…",
    "status.playing": "Lecture en cours",
    "status.paused": "En pause",
    "status.reconnecting": "Reconnexion…",
    "status.stopped": "Arrêté",
    "status.ended": "Terminé",
    "status.error": "Erreur",
    "status.subtitles_off": "Sous-titres : désactivés",
    "status.subtitles_with": "Sous-titres : {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "Droite à gauche",
    "status.live": "DIRECT",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "Informations sur le flux",
    "info.group.media": "Média",
    "info.group.video": "Vidéo",
    "info.group.audio": "Audio",
    "info.group.subtitles": "Sous-titres",
    "info.group.playback": "Lecture",
    "info.field.title": "Titre",
    "info.field.transport": "Transport",
    "info.field.url": "Adresse",
    "info.field.duration": "Durée",
    "info.field.live": "Direct",
    "info.field.seekable": "Navigable",
    "info.field.resolution": "Résolution",
    "info.field.frame_rate": "Fréquence d'images",
    "info.field.codec": "Codec",
    "info.field.aspect": "Format",
    "info.field.hardware_decoding": "Décodage matériel",
    "info.field.channels": "Canaux",
    "info.field.sample_rate": "Fréquence d'échantillonnage",
    "info.field.volume": "Volume",
    "info.field.tracks": "Pistes",
    "info.field.active": "Actif",
    "info.field.delay": "Décalage",
    "info.field.rtl": "Droite à gauche",
    "info.field.state": "État",
    "info.field.bitrate": "Débit",
    "info.field.position": "Position",
    "info.field.speed": "Vitesse",
    "info.field.dropped_frames": "Images perdues",
    "info.yes": "Oui",
    "info.no": "Non",
    "info.off": "Désactivé",
    "info.muted_suffix": " (muet)",
    "info.channels_value": "{count} canaux",
    "info.sample_rate_value": "{value} kHz",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "Succès",
    "toast.warning": "Avertissement",
    "toast.error": "Erreur",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "Connexion…",
    "message.buffering": "Mise en mémoire tampon…",
    "message.playback_error_status": "Erreur de lecture. Les détails sont dans la barre d'état.",
    "message.playback_finished": "Lecture terminée.",
    "message.playlist_start": "Vous êtes déjà au début de la liste de lecture.",
    "message.playlist_end": "Vous êtes déjà à la fin de la liste de lecture.",
    "message.nothing_to_retry": "Rien à réessayer — saisissez d'abord une adresse.",
    "message.screenshot_saved": "Capture d'écran enregistrée dans {name}",
    "message.screenshot_failed": "La capture d'écran a échoué. Une vidéo est-elle en cours de lecture ?",
    "message.snapshot_saved": "Image enregistrée : {name}",
    "message.subtitle_style": "Style de sous-titre : {label}",
    "message.subtitle_style_failed": "Le style de sous-titre n'a pas pu être appliqué.",
    "message.load_stream_first": "Chargez un flux avant d'ajouter des sous-titres.",
    "message.subtitle_load_failed": "Le sous-titre n'a pas pu être chargé : {error}",
    "message.settings_saved": "Paramètres enregistrés.",
    "message.settings_failed": "Les paramètres n'ont pas pu être enregistrés : {error}",
    "message.audio_track": "Piste audio : {label}",
    "message.language_changed": "Langue de l'interface : {language}",
    "message.stream_offline": "Ce flux semble définitivement hors ligne.",
    "message.unable_to_play": "Impossible de lire le flux.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "Ouvrir un fichier multimédia",
    "dialog.open_media.filter": (
        "Fichiers multimédias (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;Tous les fichiers (*)"
    ),
    "dialog.load_subtitle.title": "Charger un sous-titre",
    "dialog.load_subtitle.filter": (
        "Fichiers de sous-titres (*.srt *.ass *.ssa *.vtt *.sub);;Tous les fichiers (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "Impossible de lire le flux",
    "error_dialog.reasons_title": "Causes possibles :",
    "error_dialog.reason.url": "L'adresse est invalide ou incomplète",
    "error_dialog.reason.network": "Le réseau est indisponible",
    "error_dialog.reason.offline": "Le flux est hors ligne ou inaccessible",
    "error_dialog.reason.format": "Le format n'est pas pris en charge par ce système",
    "error_dialog.show_details": "Afficher les détails techniques",
    "error_dialog.hide_details": "Masquer les détails techniques",
    "error_dialog.retry": "Réessayer",
    "error_dialog.copy": "Copier les détails de l'erreur",
    "error_dialog.copied": "Copié ✓",
    "dialog.cancel": "Annuler",
    "dialog.close": "Fermer",
    "error_dialog.clipboard_separator": "--- détails techniques ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "À propos de {name}",
    "about.version": "Version {version}",
    "about.tagline": "Un lecteur de flux modulaire construit sur PySide6 et libVLC.",
    "about.section.application": "Application",
    "about.section.engine": "Moteur multimédia",
    "about.section.environment": "Environnement",
    "about.section.storage": "Stockage",
    "about.section.diagnostics": "Diagnostic",
    "about.row.name": "Nom",
    "about.row.version": "Version",
    "about.row.interface": "Interface",
    "about.row.architecture": "Architecture",
    "about.row.backend": "Moteur de lecture",
    "about.row.engine_version": "Version du moteur",
    "about.row.library": "Bibliothèque",
    "about.row.plugins": "Extensions",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "Décodage matériel",
    "about.row.available": "Disponible",
    "about.row.python": "Python",
    "about.row.executable": "Exécutable",
    "about.row.os": "Système d'exploitation",
    "about.row.qt_platform": "Plateforme Qt",
    "about.row.events_recorded": "Événements enregistrés",
    "about.row.warnings": "Avertissements",
    "about.row.errors": "Erreurs",
    "about.row.crashes": "Plantages",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "Modulaire : moteur, sous-titres, services et interface sont indépendants",
    "about.not_detected": "non détecté",
    "about.not_found": "introuvable",
    "about.unknown": "inconnu",
    "about.note": (
        "Les sous-titres sont rendus par libVLC lui-même (libass pour ASS/SSA, FreeType pour "
        "les formats texte), ils restent donc corrects lors des déplacements, des passages en "
        "plein écran et de la lecture accélérée par le matériel."
    ),
    "about.open_logs": "Ouvrir le dossier des journaux",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "Paramètres",
    "settings.subtitle": "Les changements s'appliquent dès que vous cliquez sur Appliquer",
    "settings.restore_defaults": "Rétablir les valeurs par défaut",
    "settings.apply": "Appliquer",
    "settings.export_dialog_title": "Exporter le diagnostic",

    "settings.page.playback": "Lecture",
    "settings.page.subtitles": "Sous-titres",
    "settings.page.interface": "Interface",
    "settings.page.network": "Réseau",
    "settings.page.advanced": "Avancé",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "Comment le lecteur ouvre les flux, les reprend et alimente le décodeur."
    ),
    "settings.group.audio": "Audio",
    "settings.group.behaviour": "Comportement",
    "settings.group.video_decoding": "Vidéo et décodage",
    "settings.group.buffering": "Mémoire tampon",
    "settings.playback.volume": "Volume par défaut",
    "settings.playback.muted": "Démarrer en muet",
    "settings.playback.autoplay": "Démarrer la lecture immédiatement",
    "settings.playback.seek_step": "Pas de déplacement",
    "settings.playback.seek_step_long": "Pas de déplacement long",
    "settings.playback.loop_single": "Répéter le flux actuel",
    "settings.playback.hardware_acceleration": "Décodage matériel",
    "settings.playback.hwaccel.auto": "Automatique (recommandé)",
    "settings.playback.hwaccel.disabled": "Désactivé (logiciel)",
    "settings.playback.hardware_acceleration_hint": (
        "Le décodage matériel réduit la charge du processeur ; désactivez-le si l'image est corrompue."
    ),
    "settings.playback.drop_late_frames": "Supprimer les images en retard",
    "settings.playback.network_caching": "Tampon réseau",
    "settings.playback.network_caching_hint": (
        "Des valeurs élevées absorbent les variations des connexions instables, au prix de la latence."
    ),
    "settings.playback.file_caching": "Tampon de fichier",
    "settings.playback.low_latency": "Mode faible latence",
    "settings.playback.low_latency_hint": (
        "Réduit le délai des sources en direct ; peut provoquer des saccades sur une connexion faible."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "Les sous-titres sont rendus par libVLC lui-même : ils survivent aux déplacements, au "
        "plein écran et à la lecture accélérée par le matériel."
    ),
    "settings.group.style": "Style",
    "settings.group.rtl": "Droite à gauche (persan, arabe, hébreu)",
    "settings.subtitles.enabled": "Activer les sous-titres",
    "settings.subtitles.auto_load": "Charger automatiquement les fichiers de sous-titres",
    "settings.subtitles.auto_load_hint": (
        "Trouve des fichiers comme movie.fa.srt à côté d'une vidéo locale."
    ),
    "settings.subtitles.preferred": "Langues préférées",
    "settings.subtitles.preferred_hint": (
        "Codes séparés par des virgules, par ordre de priorité. Servent à choisir la piste par défaut."
    ),
    "settings.subtitles.forced_only": "Préférer les sous-titres forcés",
    "settings.subtitles.scan_depth": "Chercher dans les sous-dossiers",
    "settings.subtitles.preset": "Préréglage",
    "settings.subtitles.custom": "Personnalisé",
    "settings.subtitles.font_family": "Police",
    "settings.subtitles.font_size": "Taille de police",
    "settings.subtitles.font_weight": "Graisse",
    "settings.subtitles.weight.bold": "Gras",
    "settings.subtitles.weight.normal": "Normal",
    "settings.subtitles.text_color": "Couleur du texte",
    "settings.subtitles.outline_color": "Couleur du contour",
    "settings.subtitles.outline_thickness": "Épaisseur du contour",
    "settings.subtitles.shadow_thickness": "Épaisseur de l'ombre",
    "settings.subtitles.background_enabled": "Encadré de fond",
    "settings.subtitles.background_color": "Couleur de l'encadré",
    "settings.subtitles.background_opacity": "Opacité de l'encadré",
    "settings.subtitles.alignment": "Position",
    "settings.subtitles.alignment.bottom": "Bas (cinéma)",
    "settings.subtitles.alignment.middle": "Milieu",
    "settings.subtitles.alignment.top": "Haut",
    "settings.subtitles.alignment_hint": (
        "Les positions autres que Bas utilisent un fichier ASS généré pour un placement exact."
    ),
    "settings.subtitles.margin_vertical": "Marge verticale",
    "settings.subtitles.margin_horizontal": "Marge horizontale",
    "settings.subtitles.rtl_hint": (
        "Les versions officielles de libVLC mettent déjà correctement en forme et réordonnent "
        "l'écriture arabe. Les options ci-dessous sont un secours pour les versions sans cette "
        "prise en charge ; les activer sur une version récente traite le texte deux fois."
    ),
    "settings.subtitles.rtl_autodetect": "Détecter le texte de droite à gauche",
    "settings.subtitles.rtl_autodetect_hint": (
        "Normalise aussi les caractères proches de l'arabe vers leurs formes persanes."
    ),
    "settings.subtitles.arabic_shaping": "Appliquer la mise en forme des lettres arabes",
    "settings.subtitles.arabic_shaping_hint": (
        "Relie les lettres à leurs formes contextuelles. Nécessaire seulement sans HarfBuzz."
    ),
    "settings.subtitles.force_rtl": "Forcer l'ordre de droite à gauche",
    "settings.subtitles.force_rtl_hint": (
        "Réordonne le texte pour le rendu. Nécessaire seulement sans FriBidi."
    ),

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "Apparence et comportement de la fenêtre elle-même.",
    "settings.group.appearance": "Apparence",
    "settings.group.layout": "Disposition",
    "settings.group.notifications": "Notifications",
    "settings.ui.theme": "Thème",
    "settings.ui.accent_color": "Couleur d'accentuation",
    "settings.ui.animate_transitions": "Animer les transitions",
    "settings.ui.animate_transitions_hint": (
        "Désactivez pour une sensation plus vive ou dans une session de bureau à distance."
    ),
    "settings.ui.language": "Langue",
    "settings.ui.language_hint": "S'applique immédiatement dans chaque fenêtre ouverte.",
    "settings.ui.show_status_bar": "Afficher la barre d'état",
    "settings.ui.remember_window_geometry": "Mémoriser la taille de la fenêtre",
    "settings.ui.control_bar_auto_hide": "Masquer les commandes en plein écran après",
    "settings.ui.control_bar_auto_hide_hint": "La valeur 0 garde les commandes toujours visibles.",
    "settings.ui.show_toasts": "Afficher les notifications",
    "settings.ui.toast_duration": "Durée des notifications",
    "settings.ui.remember_last_url": "Mémoriser la dernière adresse",
    "settings.ui.osd_on_seek": "Afficher le temps lors des déplacements",
    "settings.ui.confirm_on_exit": "Confirmer avant de fermer pendant la lecture",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "Comportement du lecteur sur une connexion peu fiable.",
    "settings.group.reconnection": "Reconnexion automatique",
    "settings.group.stall_detection": "Détection de blocage",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "Se reconnecter automatiquement",
    "settings.network.max_attempts": "Nombre maximal de tentatives",
    "settings.network.initial_delay": "Délai de la première tentative",
    "settings.network.backoff_factor": "Facteur d'espacement",
    "settings.network.backoff_factor_hint": "Chaque tentative attend ce facteur de plus que la précédente.",
    "settings.network.max_delay": "Délai maximal entre les tentatives",
    "settings.network.watchdog_interval": "Vérifier toutes les",
    "settings.network.stall_threshold": "Considérer comme bloqué après",
    "settings.network.stall_threshold_hint": (
        "Un flux qui n'a pas progressé pendant cette durée est reconnecté."
    ),
    "settings.network.timeout": "Délai de connexion",
    "settings.network.user_agent": "Agent utilisateur",
    "settings.network.referrer": "Référent HTTP",
    "settings.network.referrer_hint": "Certains CDN exigent un référent précis.",
    "settings.network.referrer_placeholder": "Facultatif",
    "settings.export_filter": "Fichiers texte (*.txt)",
    "settings.network.proxy": "Proxy",
    "settings.network.verify_ssl": "Vérifier les certificats TLS",
    "settings.playback.rtsp_transport": "Transport RTSP",
    "settings.rtsp.auto": "Automatique",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP traverse plus sûrement les pare-feu ; UDP a une latence plus faible.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "Journalisation, données stockées et outils de diagnostic.",
    "settings.group.logging": "Journalisation",
    "settings.group.storage": "Stockage",
    "settings.group.diagnostics": "Diagnostic",
    "settings.logging.level": "Niveau de journalisation",
    "settings.logging.console": "Journaliser dans la console",
    "settings.logging.file": "Journaliser dans un fichier",
    "settings.logging.capture_vlc_logs": "Inclure les messages de libVLC",
    "settings.logging.rotation": "Renouveler à",
    "settings.logging.retention": "Fichiers conservés",
    "settings.clear_cache": "Vider le cache des sous-titres",
    "settings.open_data_folder": "Ouvrir le dossier de données",
    "settings.export_diagnostics": "Exporter le diagnostic",
    "settings.cache_summary": "Cache des sous-titres : {cache}\nDossier de données : {folder}",
    "settings.cache_cleared": "Fichiers de sous-titres générés supprimés : {count}",
    "settings.diagnostics_summary": (
        "Événements : {total}  ·  Avertissements : {warnings}  ·  Erreurs : {errors}  ·  Plantages : {crashes}"
    ),
    "settings.diagnostics_exported": "Entrées de journal exportées : {count} → {name}",
    "settings.cache_files": "Fichiers : {files} — {size} MiB",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "Trace",
    "log_level.debug": "Débogage",
    "log_level.info": "Info",
    "log_level.success": "Succès",
    "log_level.warning": "Avertissement",
    "log_level.error": "Erreur",
    "log_level.critical": "Critique",
    "theme.dark": "Sombre",
    "theme.light": "Clair",
    "theme.midnight": "Minuit",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "Aucune piste de sous-titres trouvée",
    "subtitle_menu.disable": "Désactiver",
    "subtitle_menu.synchronisation": "Synchronisation : {delay}",
    "subtitle_menu.back": "−{step} s   (H)",
    "subtitle_menu.forward": "+{step} s   (G)",
    "subtitle_menu.coarse": "Réglage grossier",
    "subtitle_menu.coarse_back": "−{step} s",
    "subtitle_menu.coarse_forward": "+{step} s",
    "subtitle_menu.reset_sync": "Réinitialiser la synchronisation",
    "subtitle_menu.style": "Style des sous-titres",
    "subtitle_menu.settings": "Paramètres des sous-titres…",
    "subtitle_menu.load_file": "Charger un fichier de sous-titres…",
    "subtitle_menu.load_file_tooltip": (
        "Attacher un fichier .srt, .ass, .ssa, .vtt ou .sub au flux actuel"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "Cinéma (blanc sur contour noir)",
    "preset.broadcast": "Diffusion (contour épais, ombre)",
    "preset.minimal": "Minimal (contour fin, sans ombre)",
    "preset.high_contrast": "Contraste élevé (jaune sur noir)",
    "preset.accessibility": "Accessibilité (grand, encadré)",
    "preset.karaoke": "Karaoké (gras, saturé)",

    # -- Stream kinds ------------------------------------------------------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "Fichier local",
    "stream_kind.unknown": "Inconnu",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "Piste {id}",
    "track.external": "· externe",
    "track.audio_mono": "mono",
    "track.audio_stereo": "stéréo",
    "track.audio_channels": "{count} canaux",
    "track.video_audio_subtitle_summary": (
        "{video} vidéo · {audio} audio · {subtitles} sous-titres"
    ),
    "track.summary_external": " ({count} externe)",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "La piste de sous-titres n'a pas pu être changée.",
    "subtitle.notice.selected": "Sous-titres : {label}",
    "subtitle.notice.disabled": "Sous-titres désactivés",
    "subtitle.notice.file_missing": "Fichier de sous-titres introuvable : {name}",
    "subtitle.notice.read_failed": "Lecture du fichier de sous-titres impossible : {name}",
    "subtitle.notice.no_usable": "Aucun sous-titre exploitable dans {name}",
    "subtitle.notice.vlc_rejected": "libVLC n'a pas pu charger {name}",
    "subtitle.notice.loaded": "Sous-titres chargés : {name}",
    "subtitle.notice.converted": " (converti depuis {encoding})",
    "subtitle.notice.styled": " · stylisé",
    "subtitle.notice.delay": "Décalage des sous-titres {delay}",
    "subtitle.notice.delay_reset": "Décalage des sous-titres remis à 0,0 s",
    "subtitle.active.off": "Désactivé",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "Reconnexion impossible après {count} tentatives.",
    "watchdog.reconnecting": "Reconnexion… tentative {attempt} sur {total}",
    "watchdog.reconnected": "Reconnecté — reprise de la lecture",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "Aucune adresse de flux n'a été fournie.",
    "error.media_create": "Impossible de créer un élément média pour {uri}.",
    "error.play_refused": "libVLC a refusé de démarrer la lecture.",
    "error.screenshot_capture": "La capture d'écran a échoué.",
    "error.screenshot_detail": "La sortie vidéo n'est peut-être pas encore prête.",
    "error.select_audio_track": "Impossible de sélectionner la piste audio {id}.",
    "error.select_subtitle_track": "Impossible de sélectionner la piste de sous-titres {id}.",
    "error.subtitle_file_missing": "Fichier de sous-titres introuvable : {path}",
    "error.subtitle_path_invalid": "Chemin de sous-titres invalide : {path}",
    "error.subtitle_rejected": "libVLC a refusé le fichier de sous-titres externe.",
    "error.stream_failed": "Le flux n'a pas pu être lu.",
    "error.could_not_play": "Impossible de lire {uri}",
    "error.stream_failed_detail": (
        "Le serveur a refusé la connexion, l'adresse est invalide ou le format du flux n'est "
        "pas pris en charge."
    ),
    "error.media_failed_detail": "Le média n'a pas pu être ouvert.",
    "error.track_failed_detail": "L'opération sur la piste n'a pas pu aboutir.",
    "error.unsupported_detail": "Cette opération n'est pas prise en charge par le moteur actuel.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "Reprendre la lecture ?",
    "resume.subtitle": "Reprendre à {time}",
    "resume.continue": "Reprendre",
    "resume.restart": "Recommencer",
    "resume.continue_tooltip": "Reprendre là où vous vous êtes arrêté",
    "resume.restart_tooltip": "Lire cette vidéo depuis le début",
}
