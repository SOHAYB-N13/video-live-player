"""Русский — Russian catalog.

Russian UI register with the terminology Russian speakers see in VLC: поток,
воспроизведение, субтитры, дорожка, буфер, полноэкранный режим.

Russian is the widest of the eight catalogs, and a few labels are markedly longer than the
English originals ("Свернуть панель управления в полноэкранном режиме через").  The
settings dialog and the information panel size their label column from the widest label, so
nothing is truncated and the layout keeps its alignment.

Plural-sensitive strings are phrased as label/value pairs ("Записано событий: 12") rather
than English-style "N events", which sidesteps the three-form Russian plural entirely and
reads more naturally in an information panel.

Protocol names, codecs and product names remain unchanged.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "Просмотр потоков без загрузки файла целиком",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "Английский",
    "language.fa": "Персидский",
    "language.ar": "Арабский",
    "language.tr": "Турецкий",
    "language.de": "Немецкий",
    "language.fr": "Французский",
    "language.es": "Испанский",
    "language.ru": "Русский",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "Арабский",
    "language_name.azerbaijani": "Азербайджанский",
    "language_name.chinese": "Китайский",
    "language_name.czech": "Чешский",
    "language_name.danish": "Датский",
    "language_name.dutch": "Нидерландский",
    "language_name.english": "Английский",
    "language_name.finnish": "Финский",
    "language_name.french": "Французский",
    "language_name.german": "Немецкий",
    "language_name.greek": "Греческий",
    "language_name.hebrew": "Иврит",
    "language_name.hindi": "Хинди",
    "language_name.hungarian": "Венгерский",
    "language_name.italian": "Итальянский",
    "language_name.japanese": "Японский",
    "language_name.korean": "Корейский",
    "language_name.kurdish": "Курдский",
    "language_name.norwegian": "Норвежский",
    "language_name.persian": "Персидский",
    "language_name.polish": "Польский",
    "language_name.portuguese": "Португальский",
    "language_name.romanian": "Румынский",
    "language_name.russian": "Русский",
    "language_name.spanish": "Испанский",
    "language_name.swedish": "Шведский",
    "language_name.turkish": "Турецкий",
    "language_name.ukrainian": "Украинский",
    "language_name.urdu": "Урду",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "Движок воспроизведения недоступен",
    "engine.unavailable.python_vlc": "Пакет «python-vlc» не установлен.",
    "engine.unavailable.python_vlc_detail": "Установите его командой:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "libVLC не найден в этой системе.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer нуждается в мультимедийной платформе VLC (а не в приложении VLC).\n"
        "Установите её с https://www.videolan.org/vlc/ и перезапустите LiveStreamer.\n"
        "Проверенные пути: {paths}"
    ),
    "engine.unavailable.init_failed": "libVLC найден, но не удалось его инициализировать.",
    "engine.unavailable.unknown_backend": "Неизвестный движок воспроизведения: {backend}",
    "engine.unavailable.supported_backends": "Поддерживаемые движки: vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "Вставьте адрес потока, чтобы начать",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "Поддерживаются HTTP/HTTPS, HLS (.m3u8), DASH (.mpd), RTSP, RTMP и локальные файлы."
    ),
    "url_bar.language_tooltip": "Язык интерфейса. Выбор запоминается и применяется сразу.",
    "url_bar.open_file": "Открыть локальный файл  (Ctrl+O)",
    "url_bar.stop_tooltip": "Остановить воспроизведение",
    "url_bar.stop_button": "Остановить",
    "url_bar.load_tooltip": "Загрузить и воспроизвести  (Enter)",
    "url_bar.load_button": "Воспроизвести",
    "url_bar.loading_button": "Загрузка…",
    "url_bar.settings": "Настройки  (Ctrl+,)",
    "url_bar.minimize": "Свернуть",
    "url_bar.maximize": "Развернуть",
    "url_bar.restore": "Восстановить",
    "url_bar.close": "Закрыть",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "Введите адрес потока, чтобы начать.",
    "validation.file_missing": "Файл не найден: {name}",
    "validation.local_file": "Локальный файл · {name}",
    "validation.unrecognised": "Адрес не распознан. Используйте http, https, rtsp, rtmp или путь к файлу.",
    "validation.no_host": "В адресе отсутствует имя узла.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "Не удалось разрешить имя узла.",
    "validation.network_error.timeout": "Время ожидания подключения истекло.",
    "validation.network_error.refused": "Сервер отклонил подключение.",
    "validation.network_error.tls": "Не удалось установить защищённое соединение.",
    "validation.network_error.generic": "Не удалось получить доступ к потоку.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "Готово к воспроизведению",
    "empty_state.hint": "Введите выше прямую ссылку на видео и нажмите «Воспроизвести»",
    "empty_state.drop": "Перетащите сюда видео или поток",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "Предыдущий поток",
    "control.play_pause": "Воспроизведение / Пауза  (Пробел)",
    "control.play": "Воспроизвести  (Пробел)",
    "control.pause": "Пауза  (Пробел)",
    "control.stop": "Остановить",
    "control.reload": "Перезагрузить поток",
    "control.next": "Следующий поток",
    "control.mute": "Отключить звук  (M)",
    "control.unmute": "Включить звук  (M)",
    "control.volume": "Громкость",
    "control.speed": "Скорость воспроизведения",
    "control.speed_normal": "{rate}x  (обычная)",
    "control.speed_reset": "Вернуть 1.0x",
    "control.audio": "Аудиодорожки",
    "control.audio_with": "Звук: {label}",
    "control.subtitles": "Субтитры",
    "control.subtitles_with": "Субтитры: {label}",
    "control.subtitles_toggle": "Субтитры  (клавиша V для переключения)",
    "control.aspect": "Соотношение сторон",
    "control.screenshot": "Снимок экрана  (S)",
    "control.info": "Сведения о потоке",
    "control.fullscreen": "Полноэкранный режим  (F)",
    "control.exit_fullscreen": "Выйти из полноэкранного режима  (F)",
    "control.live": "ПРЯМОЙ ЭФИР",
    "control.no_audio_tracks": "Аудиодорожек нет",
    "control.track_n": "Дорожка {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "По умолчанию (источник)",
    "aspect.stretch": "Растянуть на весь экран",
    "aspect.crop": "Обрезать по краям",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "Готово",
    "status.opening": "Открытие…",
    "status.buffering": "Буферизация…",
    "status.playing": "Воспроизведение",
    "status.paused": "Пауза",
    "status.reconnecting": "Переподключение…",
    "status.stopped": "Остановлено",
    "status.ended": "Завершено",
    "status.error": "Ошибка",
    "status.subtitles_off": "Субтитры: выключены",
    "status.subtitles_with": "Субтитры: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "Справа налево",
    "status.live": "ПРЯМОЙ ЭФИР",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "Сведения о потоке",
    "info.group.media": "Медиа",
    "info.group.video": "Видео",
    "info.group.audio": "Звук",
    "info.group.subtitles": "Субтитры",
    "info.group.playback": "Воспроизведение",
    "info.field.title": "Название",
    "info.field.transport": "Транспорт",
    "info.field.url": "Адрес",
    "info.field.duration": "Длительность",
    "info.field.live": "Прямой эфир",
    "info.field.seekable": "Перематывается",
    "info.field.resolution": "Разрешение",
    "info.field.frame_rate": "Частота кадров",
    "info.field.codec": "Кодек",
    "info.field.aspect": "Соотношение",
    "info.field.hardware_decoding": "Аппаратное декодирование",
    "info.field.channels": "Каналы",
    "info.field.sample_rate": "Частота дискретизации",
    "info.field.volume": "Громкость",
    "info.field.tracks": "Дорожки",
    "info.field.active": "Активная",
    "info.field.delay": "Задержка",
    "info.field.rtl": "Справа налево",
    "info.field.state": "Состояние",
    "info.field.bitrate": "Битрейт",
    "info.field.position": "Позиция",
    "info.field.speed": "Скорость",
    "info.field.dropped_frames": "Потерянные кадры",
    "info.yes": "Да",
    "info.no": "Нет",
    "info.off": "Выкл.",
    "info.muted_suffix": " (без звука)",
    "info.channels_value": "каналов: {count}",
    "info.sample_rate_value": "{value} кГц",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "Готово",
    "toast.warning": "Предупреждение",
    "toast.error": "Ошибка",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "Подключение…",
    "message.buffering": "Буферизация…",
    "message.playback_error_status": "Ошибка воспроизведения. Подробности в строке состояния.",
    "message.playback_finished": "Воспроизведение завершено.",
    "message.playlist_start": "Это уже начало списка воспроизведения.",
    "message.playlist_end": "Это уже конец списка воспроизведения.",
    "message.nothing_to_retry": "Повторять нечего — сначала введите адрес.",
    "message.screenshot_saved": "Снимок экрана сохранён в {name}",
    "message.screenshot_failed": "Не удалось сделать снимок экрана. Идёт ли воспроизведение?",
    "message.snapshot_saved": "Кадр сохранён: {name}",
    "message.subtitle_style": "Стиль субтитров: {label}",
    "message.subtitle_style_failed": "Не удалось применить стиль субтитров.",
    "message.load_stream_first": "Сначала загрузите поток, затем добавляйте субтитры.",
    "message.subtitle_load_failed": "Не удалось загрузить субтитры: {error}",
    "message.settings_saved": "Настройки сохранены.",
    "message.settings_failed": "Не удалось сохранить настройки: {error}",
    "message.audio_track": "Аудиодорожка: {label}",
    "message.language_changed": "Язык интерфейса: {language}",
    "message.stream_offline": "Похоже, этот поток окончательно перестал быть доступен.",
    "message.unable_to_play": "Не удалось воспроизвести поток.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "Открыть медиафайл",
    "dialog.open_media.filter": (
        "Медиафайлы (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;Все файлы (*)"
    ),
    "dialog.load_subtitle.title": "Загрузить субтитры",
    "dialog.load_subtitle.filter": (
        "Файлы субтитров (*.srt *.ass *.ssa *.vtt *.sub);;Все файлы (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "Не удалось воспроизвести поток",
    "error_dialog.reasons_title": "Возможные причины:",
    "error_dialog.reason.url": "Адрес неверен или неполон",
    "error_dialog.reason.network": "Сеть недоступна",
    "error_dialog.reason.offline": "Поток отключён или недоступен",
    "error_dialog.reason.format": "Этот формат не поддерживается системой",
    "error_dialog.show_details": "Показать технические подробности",
    "error_dialog.hide_details": "Скрыть технические подробности",
    "error_dialog.retry": "Повторить",
    "error_dialog.copy": "Скопировать сведения об ошибке",
    "error_dialog.copied": "Скопировано ✓",
    "dialog.cancel": "Отмена",
    "dialog.close": "Закрыть",
    "error_dialog.clipboard_separator": "--- технические подробности ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "О программе {name}",
    "about.version": "Версия {version}",
    "about.tagline": "Модульный проигрыватель потоков на PySide6 и libVLC.",
    "about.section.application": "Приложение",
    "about.section.engine": "Мультимедийный движок",
    "about.section.environment": "Среда",
    "about.section.storage": "Хранилище",
    "about.section.diagnostics": "Диагностика",
    "about.row.name": "Название",
    "about.row.version": "Версия",
    "about.row.interface": "Интерфейс",
    "about.row.architecture": "Архитектура",
    "about.row.backend": "Движок воспроизведения",
    "about.row.engine_version": "Версия движка",
    "about.row.library": "Библиотека",
    "about.row.plugins": "Плагины",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "Аппаратное декодирование",
    "about.row.available": "Доступно",
    "about.row.python": "Python",
    "about.row.executable": "Исполняемый файл",
    "about.row.os": "Операционная система",
    "about.row.qt_platform": "Платформа Qt",
    "about.row.events_recorded": "Записано событий",
    "about.row.warnings": "Предупреждения",
    "about.row.errors": "Ошибки",
    "about.row.crashes": "Сбои",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "Модульная: движок, субтитры, службы и интерфейс независимы",
    "about.not_detected": "не обнаружено",
    "about.not_found": "не найдено",
    "about.unknown": "неизвестно",
    "about.note": (
        "Субтитры отрисовывает сам libVLC (libass для ASS/SSA, FreeType для текстовых "
        "форматов), поэтому они остаются корректными при перемотке, переходе в "
        "полноэкранный режим и аппаратно-ускоренном воспроизведении."
    ),
    "about.open_logs": "Открыть папку журналов",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "Настройки",
    "settings.subtitle": "Изменения вступают в силу сразу после нажатия «Применить»",
    "settings.restore_defaults": "Вернуть значения по умолчанию",
    "settings.apply": "Применить",
    "settings.export_dialog_title": "Экспорт диагностики",

    "settings.page.playback": "Воспроизведение",
    "settings.page.subtitles": "Субтитры",
    "settings.page.interface": "Интерфейс",
    "settings.page.network": "Сеть",
    "settings.page.advanced": "Дополнительно",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "Как проигрыватель открывает потоки, возобновляет их и подаёт данные декодеру."
    ),
    "settings.group.audio": "Звук",
    "settings.group.behaviour": "Поведение",
    "settings.group.video_decoding": "Видео и декодирование",
    "settings.group.buffering": "Буферизация",
    "settings.playback.volume": "Громкость по умолчанию",
    "settings.playback.muted": "Запускать без звука",
    "settings.playback.autoplay": "Начинать воспроизведение сразу",
    "settings.playback.seek_step": "Шаг перемотки",
    "settings.playback.seek_step_long": "Большой шаг перемотки",
    "settings.playback.loop_single": "Повторять текущий поток",
    "settings.playback.hardware_acceleration": "Аппаратное декодирование",
    "settings.playback.hwaccel.auto": "Автоматически (рекомендуется)",
    "settings.playback.hwaccel.disabled": "Отключено (программно)",
    "settings.playback.hardware_acceleration_hint": (
        "Аппаратное декодирование снижает нагрузку на процессор; отключите его при искажении изображения."
    ),
    "settings.playback.drop_late_frames": "Отбрасывать опоздавшие кадры",
    "settings.playback.network_caching": "Сетевой буфер",
    "settings.playback.network_caching_hint": (
        "Большие значения сглаживают колебания нестабильного соединения ценой задержки."
    ),
    "settings.playback.file_caching": "Буфер файла",
    "settings.playback.low_latency": "Режим низкой задержки",
    "settings.playback.low_latency_hint": (
        "Сводит к минимуму задержку прямых источников; на слабом соединении возможны рывки."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "Субтитры отрисовывает сам libVLC, поэтому они сохраняются при перемотке, переходе в "
        "полноэкранный режим и аппаратно-ускоренном воспроизведении."
    ),
    "settings.group.style": "Стиль",
    "settings.group.rtl": "Справа налево (персидский, арабский, иврит)",
    "settings.subtitles.enabled": "Включить субтитры",
    "settings.subtitles.auto_load": "Автоматически загружать файлы субтитров",
    "settings.subtitles.auto_load_hint": (
        "Находит файлы вроде movie.fa.srt рядом с локальным видеофайлом."
    ),
    "settings.subtitles.preferred": "Предпочитаемые языки",
    "settings.subtitles.preferred_hint": (
        "Коды через запятую, в порядке приоритета. Используются для выбора дорожки по умолчанию."
    ),
    "settings.subtitles.forced_only": "Предпочитать принудительные субтитры",
    "settings.subtitles.scan_depth": "Искать во вложенных папках",
    "settings.subtitles.preset": "Предустановка",
    "settings.subtitles.custom": "Своя",
    "settings.subtitles.font_family": "Шрифт",
    "settings.subtitles.font_size": "Размер шрифта",
    "settings.subtitles.font_weight": "Начертание",
    "settings.subtitles.weight.bold": "Полужирное",
    "settings.subtitles.weight.normal": "Обычное",
    "settings.subtitles.text_color": "Цвет текста",
    "settings.subtitles.outline_color": "Цвет обводки",
    "settings.subtitles.outline_thickness": "Толщина обводки",
    "settings.subtitles.shadow_thickness": "Толщина тени",
    "settings.subtitles.background_enabled": "Фоновая плашка",
    "settings.subtitles.background_color": "Цвет плашки",
    "settings.subtitles.background_opacity": "Непрозрачность плашки",
    "settings.subtitles.alignment": "Положение",
    "settings.subtitles.alignment.bottom": "Внизу (кинематографично)",
    "settings.subtitles.alignment.middle": "По центру",
    "settings.subtitles.alignment.top": "Вверху",
    "settings.subtitles.alignment_hint": (
        "Положения, отличные от «Внизу», используют созданный файл ASS для точного размещения."
    ),
    "settings.subtitles.margin_vertical": "Вертикальный отступ",
    "settings.subtitles.margin_horizontal": "Горизонтальный отступ",
    "settings.subtitles.rtl_hint": (
        "Официальные сборки libVLC уже правильно формируют и переставляют арабское письмо. "
        "Параметры ниже — запасной вариант для сборок без такой поддержки; включение их в "
        "современной сборке приведёт к двойной обработке текста."
    ),
    "settings.subtitles.rtl_autodetect": "Распознавать текст справа налево",
    "settings.subtitles.rtl_autodetect_hint": (
        "Также приводит арабские похожие знаки к их персидским формам."
    ),
    "settings.subtitles.arabic_shaping": "Применять соединение арабских букв",
    "settings.subtitles.arabic_shaping_hint": (
        "Соединяет буквы в контекстные формы. Требуется только без HarfBuzz."
    ),
    "settings.subtitles.force_rtl": "Принудительный порядок справа налево",
    "settings.subtitles.force_rtl_hint": (
        "Переставляет текст для отрисовки. Требуется только без FriBidi."
    ),

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "Внешний вид и поведение самого окна.",
    "settings.group.appearance": "Внешний вид",
    "settings.group.layout": "Разметка",
    "settings.group.notifications": "Уведомления",
    "settings.ui.theme": "Тема",
    "settings.ui.accent_color": "Акцентный цвет",
    "settings.ui.animate_transitions": "Анимировать переходы",
    "settings.ui.animate_transitions_hint": (
        "Отключите для более отзывчивого интерфейса или в сеансе удалённого рабочего стола."
    ),
    "settings.ui.language": "Язык",
    "settings.ui.language_hint": "Применяется сразу во всех открытых окнах.",
    "settings.ui.show_status_bar": "Показывать строку состояния",
    "settings.ui.remember_window_geometry": "Запоминать размер окна",
    "settings.ui.control_bar_auto_hide": "Скрывать панель управления в полноэкранном режиме через",
    "settings.ui.control_bar_auto_hide_hint": "Значение 0 оставляет панель всегда видимой.",
    "settings.ui.show_toasts": "Показывать уведомления",
    "settings.ui.toast_duration": "Длительность уведомления",
    "settings.ui.remember_last_url": "Запоминать последний адрес",
    "settings.ui.osd_on_seek": "Показывать время при перемотке",
    "settings.ui.confirm_on_exit": "Спрашивать перед закрытием во время воспроизведения",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "Поведение проигрывателя при ненадёжном соединении.",
    "settings.group.reconnection": "Автоматическое переподключение",
    "settings.group.stall_detection": "Обнаружение зависаний",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "Переподключаться автоматически",
    "settings.network.max_attempts": "Максимум попыток",
    "settings.network.initial_delay": "Задержка первой попытки",
    "settings.network.backoff_factor": "Коэффициент увеличения",
    "settings.network.backoff_factor_hint": "Каждая попытка ждёт во столько раз дольше предыдущей.",
    "settings.network.max_delay": "Максимальная задержка попытки",
    "settings.network.watchdog_interval": "Проверять каждые",
    "settings.network.stall_threshold": "Считать зависшим после",
    "settings.network.stall_threshold_hint": (
        "Поток, не продвинувшийся за это время, переподключается."
    ),
    "settings.network.timeout": "Тайм-аут подключения",
    "settings.network.user_agent": "User-Agent",
    "settings.network.referrer": "HTTP-реферрер",
    "settings.network.referrer_hint": "Некоторые CDN требуют определённый реферрер.",
    "settings.network.referrer_placeholder": "Необязательно",
    "settings.export_filter": "Текстовые файлы (*.txt)",
    "settings.network.proxy": "Прокси",
    "settings.network.verify_ssl": "Проверять сертификаты TLS",
    "settings.playback.rtsp_transport": "Транспорт RTSP",
    "settings.rtsp.auto": "Автоматически",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP надёжнее проходит через межсетевые экраны; у UDP задержка ниже.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "Журналирование, сохранённые данные и средства диагностики.",
    "settings.group.logging": "Журналирование",
    "settings.group.storage": "Хранилище",
    "settings.group.diagnostics": "Диагностика",
    "settings.logging.level": "Уровень журнала",
    "settings.logging.console": "Выводить журнал в консоль",
    "settings.logging.file": "Записывать журнал в файл",
    "settings.logging.capture_vlc_logs": "Включать сообщения libVLC",
    "settings.logging.rotation": "Сменять файл при",
    "settings.logging.retention": "Хранить файлов",
    "settings.clear_cache": "Очистить кэш субтитров",
    "settings.open_data_folder": "Открыть папку данных",
    "settings.export_diagnostics": "Экспорт диагностики",
    "settings.cache_summary": "Кэш субтитров: {cache}\nПапка данных: {folder}",
    "settings.cache_cleared": "Удалено созданных файлов субтитров: {count}",
    "settings.diagnostics_summary": (
        "События: {total}  ·  Предупреждения: {warnings}  ·  Ошибки: {errors}  ·  Сбои: {crashes}"
    ),
    "settings.diagnostics_exported": "Записей журнала экспортировано: {count} → {name}",
    "settings.cache_files": "Файлов: {files} — {size} МиБ",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "Трассировка",
    "log_level.debug": "Отладка",
    "log_level.info": "Сведения",
    "log_level.success": "Успех",
    "log_level.warning": "Предупреждение",
    "log_level.error": "Ошибка",
    "log_level.critical": "Критично",
    "theme.dark": "Тёмная",
    "theme.light": "Светлая",
    "theme.midnight": "Полночь",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "Дорожки субтитров не найдены",
    "subtitle_menu.disable": "Отключить",
    "subtitle_menu.synchronisation": "Синхронизация: {delay}",
    "subtitle_menu.back": "−{step} с   (H)",
    "subtitle_menu.forward": "+{step} с   (G)",
    "subtitle_menu.coarse": "Грубая настройка",
    "subtitle_menu.coarse_back": "−{step} с",
    "subtitle_menu.coarse_forward": "+{step} с",
    "subtitle_menu.reset_sync": "Сбросить синхронизацию",
    "subtitle_menu.style": "Стиль субтитров",
    "subtitle_menu.settings": "Настройки субтитров…",
    "subtitle_menu.load_file": "Загрузить файл субтитров…",
    "subtitle_menu.load_file_tooltip": (
        "Прикрепить файл .srt, .ass, .ssa, .vtt или .sub к текущему потоку"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "Кино (белый с чёрной обводкой)",
    "preset.broadcast": "Телеэфир (толстая обводка, тень)",
    "preset.minimal": "Минимальный (тонкая обводка, без тени)",
    "preset.high_contrast": "Высокий контраст (жёлтый на чёрном)",
    "preset.accessibility": "Доступность (крупный, в плашке)",
    "preset.karaoke": "Караоке (полужирный, насыщенный)",

    # -- Stream kinds ------------------------------------------------------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "Локальный файл",
    "stream_kind.unknown": "Неизвестно",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "Дорожка {id}",
    "track.external": "· внешняя",
    "track.audio_mono": "моно",
    "track.audio_stereo": "стерео",
    "track.audio_channels": "каналов: {count}",
    "track.video_audio_subtitle_summary": (
        "видео: {video} · звук: {audio} · субтитры: {subtitles}"
    ),
    "track.summary_external": " (внешних: {count})",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "Не удалось переключить дорожку субтитров.",
    "subtitle.notice.selected": "Субтитры: {label}",
    "subtitle.notice.disabled": "Субтитры отключены",
    "subtitle.notice.file_missing": "Файл субтитров не найден: {name}",
    "subtitle.notice.read_failed": "Не удалось прочитать файл субтитров: {name}",
    "subtitle.notice.no_usable": "В файле {name} нет пригодных субтитров",
    "subtitle.notice.vlc_rejected": "libVLC не смог загрузить {name}",
    "subtitle.notice.loaded": "Субтитры загружены: {name}",
    "subtitle.notice.converted": " (преобразовано из {encoding})",
    "subtitle.notice.styled": " · оформлено",
    "subtitle.notice.delay": "Задержка субтитров {delay}",
    "subtitle.notice.delay_reset": "Задержка субтитров сброшена на 0,0 с",
    "subtitle.active.off": "Выкл.",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "Не удалось переподключиться после {count} попыток.",
    "watchdog.reconnecting": "Переподключение… попытка {attempt} из {total}",
    "watchdog.reconnected": "Соединение восстановлено — воспроизведение продолжается",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "Адрес потока не указан.",
    "error.media_create": "Не удалось создать элемент медиа для {uri}.",
    "error.play_refused": "libVLC отказался начать воспроизведение.",
    "error.screenshot_capture": "Не удалось сделать снимок экрана.",
    "error.screenshot_detail": "Возможно, видеовыход ещё не готов.",
    "error.select_audio_track": "Не удалось выбрать аудиодорожку {id}.",
    "error.select_subtitle_track": "Не удалось выбрать дорожку субтитров {id}.",
    "error.subtitle_file_missing": "Файл субтитров не найден: {path}",
    "error.subtitle_path_invalid": "Неверный путь к субтитрам: {path}",
    "error.subtitle_rejected": "libVLC отклонил внешний файл субтитров.",
    "error.stream_failed": "Не удалось воспроизвести поток.",
    "error.could_not_play": "Не удалось воспроизвести {uri}",
    "error.stream_failed_detail": (
        "Сервер отклонил подключение, адрес неверен либо формат потока не поддерживается."
    ),
    "error.media_failed_detail": "Не удалось открыть медиа.",
    "error.track_failed_detail": "Не удалось выполнить операцию с дорожкой.",
    "error.unsupported_detail": "Эта операция не поддерживается текущим движком.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "Продолжить просмотр?",
    "resume.subtitle": "Продолжить с {time}",
    "resume.continue": "Продолжить",
    "resume.restart": "С начала",
    "resume.continue_tooltip": "Продолжить с места остановки",
    "resume.restart_tooltip": "Воспроизвести видео с начала",
}
