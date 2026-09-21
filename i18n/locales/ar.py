"""العربية — Arabic catalog.

Modern Standard Arabic in the register used by Arabic-language media software: concise,
verb-first where the interface calls for an action, and consistent terminology throughout
(بث for stream, مسار for track, ترجمة for subtitle, تشغيل for playback).

Western Arabic numerals (0-9) are used rather than Eastern Arabic-Indic digits, matching
what Arabic users see in every current player, and keeping them consistent with the
dynamically formatted values the code interpolates.

Protocol names, codecs and product names remain in Latin script.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "شاهد البث دون تنزيل الملف كاملاً",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "الإنجليزية",
    "language.fa": "الفارسية",
    "language.ar": "العربية",
    "language.tr": "التركية",
    "language.de": "الألمانية",
    "language.fr": "الفرنسية",
    "language.es": "الإسبانية",
    "language.ru": "الروسية",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "العربية",
    "language_name.azerbaijani": "الأذربيجانية",
    "language_name.chinese": "الصينية",
    "language_name.czech": "التشيكية",
    "language_name.danish": "الدنماركية",
    "language_name.dutch": "الهولندية",
    "language_name.english": "الإنجليزية",
    "language_name.finnish": "الفنلندية",
    "language_name.french": "الفرنسية",
    "language_name.german": "الألمانية",
    "language_name.greek": "اليونانية",
    "language_name.hebrew": "العبرية",
    "language_name.hindi": "الهندية",
    "language_name.hungarian": "المجرية",
    "language_name.italian": "الإيطالية",
    "language_name.japanese": "اليابانية",
    "language_name.korean": "الكورية",
    "language_name.kurdish": "الكردية",
    "language_name.norwegian": "النرويجية",
    "language_name.persian": "الفارسية",
    "language_name.polish": "البولندية",
    "language_name.portuguese": "البرتغالية",
    "language_name.romanian": "الرومانية",
    "language_name.russian": "الروسية",
    "language_name.spanish": "الإسبانية",
    "language_name.swedish": "السويدية",
    "language_name.turkish": "التركية",
    "language_name.ukrainian": "الأوكرانية",
    "language_name.urdu": "الأردية",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "محرّك التشغيل غير متاح",
    "engine.unavailable.python_vlc": "حزمة «python-vlc» غير مثبّتة.",
    "engine.unavailable.python_vlc_detail": "ثبّتها بالأمر:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "لم يتم العثور على libVLC في هذا النظام.",
    "engine.unavailable.libvlc_detail": (
        "يحتاج LiveStreamer إلى إطار عمل VLC للوسائط (وليس إلى تطبيق VLC نفسه).\n"
        "ثبّته من https://www.videolan.org/vlc/ ثم أعد تشغيل LiveStreamer.\n"
        "المسارات التي تم البحث فيها: {paths}"
    ),
    "engine.unavailable.init_failed": "تم العثور على libVLC لكن تعذّر تهيئته.",
    "engine.unavailable.unknown_backend": "محرّك تشغيل غير معروف: {backend}",
    "engine.unavailable.supported_backends": "محرّكات التشغيل المدعومة: vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "الصق رابط البث للبدء",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "يدعم HTTP/HTTPS و‏HLS‏ (.m3u8) و‏DASH‏ (.mpd) و‏RTSP و‏RTMP والملفات المحلية."
    ),
    "url_bar.language_tooltip": "لغة الواجهة. يتم حفظ اختيارك وتطبيقه فوراً.",
    "url_bar.open_file": "فتح ملف محلي  (Ctrl+O)",
    "url_bar.stop_tooltip": "إيقاف التشغيل",
    "url_bar.stop_button": "إيقاف",
    "url_bar.load_tooltip": "تحميل وتشغيل  (Enter)",
    "url_bar.load_button": "تشغيل",
    "url_bar.loading_button": "جارٍ التحميل…",
    "url_bar.settings": "الإعدادات  (Ctrl+,)",
    "url_bar.minimize": "تصغير",
    "url_bar.maximize": "تكبير",
    "url_bar.restore": "استعادة",
    "url_bar.close": "إغلاق",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "أدخل رابط بث للبدء.",
    "validation.file_missing": "الملف غير موجود: {name}",
    "validation.local_file": "ملف محلي · {name}",
    "validation.unrecognised": "رابط غير معروف. استخدم http أو https أو rtsp أو rtmp أو مسار ملف.",
    "validation.no_host": "لا يحتوي الرابط على اسم مضيف.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "تعذّر تحويل اسم المضيف.",
    "validation.network_error.timeout": "انتهت مهلة الاتصال.",
    "validation.network_error.refused": "رفض الخادم الاتصال.",
    "validation.network_error.tls": "تعذّر إنشاء الاتصال الآمن.",
    "validation.network_error.generic": "تعذّر الوصول إلى البث.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "جاهز للتشغيل",
    "empty_state.hint": "أدخل رابط فيديو مباشراً في الأعلى ثم اضغط «تشغيل»",
    "empty_state.drop": "أفلِت ملف فيديو أو بثاً هنا",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "البث السابق",
    "control.play_pause": "تشغيل / إيقاف مؤقت  (Space)",
    "control.play": "تشغيل  (Space)",
    "control.pause": "إيقاف مؤقت  (Space)",
    "control.stop": "إيقاف",
    "control.reload": "إعادة تحميل البث",
    "control.next": "البث التالي",
    "control.mute": "كتم الصوت  (M)",
    "control.unmute": "إلغاء كتم الصوت  (M)",
    "control.volume": "مستوى الصوت",
    "control.speed": "سرعة التشغيل",
    "control.speed_normal": "{rate}x  (عادي)",
    "control.speed_reset": "إعادة إلى 1.0x",
    "control.audio": "المسارات الصوتية",
    "control.audio_with": "الصوت: {label}",
    "control.subtitles": "الترجمات",
    "control.subtitles_with": "الترجمات: {label}",
    "control.subtitles_toggle": "الترجمات  (مفتاح V للتبديل)",
    "control.aspect": "نسبة العرض إلى الارتفاع",
    "control.screenshot": "لقطة شاشة  (S)",
    "control.info": "معلومات البث",
    "control.fullscreen": "ملء الشاشة  (F)",
    "control.exit_fullscreen": "الخروج من ملء الشاشة  (F)",
    "control.live": "مباشر",
    "control.no_audio_tracks": "لا توجد مسارات صوتية",
    "control.track_n": "المسار {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "افتراضي (المصدر)",
    "aspect.stretch": "تمديد لملء الشاشة",
    "aspect.crop": "قصّ لملء الشاشة",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "جاهز",
    "status.opening": "جارٍ الفتح…",
    "status.buffering": "جارٍ التخزين المؤقت…",
    "status.playing": "قيد التشغيل",
    "status.paused": "متوقف مؤقتاً",
    "status.reconnecting": "جارٍ إعادة الاتصال…",
    "status.stopped": "متوقف",
    "status.ended": "انتهى",
    "status.error": "خطأ",
    "status.subtitles_off": "الترجمات: معطّلة",
    "status.subtitles_with": "الترجمات: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "من اليمين إلى اليسار",
    "status.live": "مباشر",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "معلومات البث",
    "info.group.media": "الوسائط",
    "info.group.video": "الفيديو",
    "info.group.audio": "الصوت",
    "info.group.subtitles": "الترجمات",
    "info.group.playback": "التشغيل",
    "info.field.title": "العنوان",
    "info.field.transport": "بروتوكول النقل",
    "info.field.url": "الرابط",
    "info.field.duration": "المدة",
    "info.field.live": "مباشر",
    "info.field.seekable": "قابل للتقديم والتأخير",
    "info.field.resolution": "الدقة",
    "info.field.frame_rate": "معدل الإطارات",
    "info.field.codec": "الترميز",
    "info.field.aspect": "النسبة",
    "info.field.hardware_decoding": "فك الترميز العتادي",
    "info.field.channels": "القنوات",
    "info.field.sample_rate": "معدل العينات",
    "info.field.volume": "مستوى الصوت",
    "info.field.tracks": "المسارات",
    "info.field.active": "النشط",
    "info.field.delay": "التأخير",
    "info.field.rtl": "من اليمين إلى اليسار",
    "info.field.state": "الحالة",
    "info.field.bitrate": "معدل البت",
    "info.field.position": "الموضع",
    "info.field.speed": "السرعة",
    "info.field.dropped_frames": "الإطارات المفقودة",
    "info.yes": "نعم",
    "info.no": "لا",
    "info.off": "معطّل",
    "info.muted_suffix": " (مكتوم)",
    "info.channels_value": "{count} قناة",
    "info.sample_rate_value": "{value} كيلوهرتز",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "تم بنجاح",
    "toast.warning": "تحذير",
    "toast.error": "خطأ",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "جارٍ الاتصال…",
    "message.buffering": "جارٍ التخزين المؤقت…",
    "message.playback_error_status": "خطأ في التشغيل. التفاصيل في شريط الحالة.",
    "message.playback_finished": "انتهى التشغيل.",
    "message.playlist_start": "أنت في بداية قائمة التشغيل.",
    "message.playlist_end": "وصلت إلى نهاية قائمة التشغيل.",
    "message.nothing_to_retry": "لا شيء لإعادة المحاولة — أدخل رابطاً أولاً.",
    "message.screenshot_saved": "تم حفظ اللقطة في {name}",
    "message.screenshot_failed": "فشل التقاط اللقطة. هل الفيديو قيد التشغيل؟",
    "message.snapshot_saved": "تم حفظ اللقطة: {name}",
    "message.subtitle_style": "نمط الترجمة: {label}",
    "message.subtitle_style_failed": "تعذّر تطبيق نمط الترجمة.",
    "message.load_stream_first": "حمّل بثاً قبل إضافة الترجمات.",
    "message.subtitle_load_failed": "تعذّر تحميل الترجمة: {error}",
    "message.settings_saved": "تم حفظ الإعدادات.",
    "message.settings_failed": "تعذّر حفظ الإعدادات: {error}",
    "message.audio_track": "المسار الصوتي: {label}",
    "message.language_changed": "لغة الواجهة: {language}",
    "message.stream_offline": "يبدو أن هذا البث غير متصل نهائياً.",
    "message.unable_to_play": "تعذّر تشغيل البث.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "فتح ملف وسائط",
    "dialog.open_media.filter": (
        "ملفات الوسائط (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;كل الملفات (*)"
    ),
    "dialog.load_subtitle.title": "تحميل ترجمة",
    "dialog.load_subtitle.filter": (
        "ملفات الترجمة (*.srt *.ass *.ssa *.vtt *.sub);;كل الملفات (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "تعذّر تشغيل البث",
    "error_dialog.reasons_title": "الأسباب المحتملة:",
    "error_dialog.reason.url": "الرابط غير صالح أو غير مكتمل",
    "error_dialog.reason.network": "الشبكة غير متاحة",
    "error_dialog.reason.offline": "البث غير متصل أو يتعذّر الوصول إليه",
    "error_dialog.reason.format": "هذا النظام لا يدعم هذا التنسيق",
    "error_dialog.show_details": "عرض التفاصيل التقنية",
    "error_dialog.hide_details": "إخفاء التفاصيل التقنية",
    "error_dialog.retry": "إعادة المحاولة",
    "error_dialog.copy": "نسخ تفاصيل الخطأ",
    "error_dialog.copied": "تم النسخ ✓",
    "dialog.cancel": "إلغاء",
    "dialog.close": "إغلاق",
    "error_dialog.clipboard_separator": "--- التفاصيل التقنية ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "حول {name}",
    "about.version": "الإصدار {version}",
    "about.tagline": "مشغّل بث مباشر معياري مبني على PySide6 و‏libVLC.",
    "about.section.application": "التطبيق",
    "about.section.engine": "محرّك الوسائط المتعددة",
    "about.section.environment": "البيئة",
    "about.section.storage": "التخزين",
    "about.section.diagnostics": "التشخيص",
    "about.row.name": "الاسم",
    "about.row.version": "الإصدار",
    "about.row.interface": "الواجهة",
    "about.row.architecture": "البنية",
    "about.row.backend": "محرّك التشغيل",
    "about.row.engine_version": "إصدار المحرّك",
    "about.row.library": "المكتبة",
    "about.row.plugins": "الإضافات",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "فك الترميز العتادي",
    "about.row.available": "متاح",
    "about.row.python": "Python",
    "about.row.executable": "الملف التنفيذي",
    "about.row.os": "نظام التشغيل",
    "about.row.qt_platform": "منصة Qt",
    "about.row.events_recorded": "الأحداث المسجّلة",
    "about.row.warnings": "التحذيرات",
    "about.row.errors": "الأخطاء",
    "about.row.crashes": "الأعطال",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "معياري: المحرّك والترجمات والخدمات والواجهة مستقلة عن بعضها",
    "about.not_detected": "لم يتم اكتشافه",
    "about.not_found": "غير موجود",
    "about.unknown": "غير معروف",
    "about.note": (
        "تتولّى libVLC عرض الترجمات (libass لصيغ ASS/SSA و‏FreeType للصيغ النصية)، لذلك تبقى "
        "صحيحة أثناء التقديم والتأخير والانتقال إلى ملء الشاشة والتشغيل المعجّل عتادياً."
    ),
    "about.open_logs": "فتح مجلد السجلات",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "الإعدادات",
    "settings.subtitle": "تُطبَّق التغييرات فوراً بعد الضغط على «تطبيق»",
    "settings.restore_defaults": "استعادة الإعدادات الافتراضية",
    "settings.apply": "تطبيق",
    "settings.export_dialog_title": "تصدير التشخيص",

    "settings.page.playback": "التشغيل",
    "settings.page.subtitles": "الترجمات",
    "settings.page.interface": "الواجهة",
    "settings.page.network": "الشبكة",
    "settings.page.advanced": "متقدّم",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "كيف يفتح المشغّل عمليات البث ويستأنفها ويغذّي بها وحدة فك الترميز."
    ),
    "settings.group.audio": "الصوت",
    "settings.group.behaviour": "السلوك",
    "settings.group.video_decoding": "الفيديو وفك الترميز",
    "settings.group.buffering": "التخزين المؤقت",
    "settings.playback.volume": "مستوى الصوت الافتراضي",
    "settings.playback.muted": "البدء مكتوم الصوت",
    "settings.playback.autoplay": "بدء التشغيل فوراً",
    "settings.playback.seek_step": "خطوة التقديم",
    "settings.playback.seek_step_long": "خطوة التقديم الطويلة",
    "settings.playback.loop_single": "تكرار البث الحالي",
    "settings.playback.hardware_acceleration": "فك الترميز العتادي",
    "settings.playback.hwaccel.auto": "تلقائي (موصى به)",
    "settings.playback.hwaccel.disabled": "معطّل (برمجي)",
    "settings.playback.hardware_acceleration_hint": (
        "يقلّل فك الترميز العتادي استهلاك المعالج؛ عطّله إذا ظهر تشويش في الصورة."
    ),
    "settings.playback.drop_late_frames": "إسقاط الإطارات المتأخرة",
    "settings.playback.network_caching": "ذاكرة الشبكة المؤقتة",
    "settings.playback.network_caching_hint": (
        "القيم الأكبر تمتصّ تقلّب الاتصال غير المستقر مقابل زيادة التأخير."
    ),
    "settings.playback.file_caching": "ذاكرة الملف المؤقتة",
    "settings.playback.low_latency": "وضع التأخير المنخفض",
    "settings.playback.low_latency_hint": (
        "يقلّل التأخير في المصادر المباشرة؛ قد يسبّب تقطيعاً على اتصال ضعيف."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "تتولّى libVLC نفسها عرض الترجمات، لذلك تبقى سليمة عند التقديم وملء الشاشة والتشغيل "
        "المعجّل عتادياً."
    ),
    "settings.group.style": "النمط",
    "settings.group.rtl": "من اليمين إلى اليسار (الفارسية، العربية، العبرية)",
    "settings.subtitles.enabled": "تفعيل الترجمات",
    "settings.subtitles.auto_load": "تحميل ملفات الترجمة تلقائياً",
    "settings.subtitles.auto_load_hint": "يبحث عن ملفات مثل movie.fa.srt بجوار ملف الفيديو المحلي.",
    "settings.subtitles.preferred": "اللغات المفضّلة",
    "settings.subtitles.preferred_hint": (
        "رموز مفصولة بفواصل، مرتّبة حسب الأولوية. تُستخدم لاختيار المسار الافتراضي."
    ),
    "settings.subtitles.forced_only": "تفضيل الترجمات الإلزامية",
    "settings.subtitles.scan_depth": "البحث في المجلدات الفرعية",
    "settings.subtitles.preset": "إعداد مسبق",
    "settings.subtitles.custom": "مخصّص",
    "settings.subtitles.font_family": "الخط",
    "settings.subtitles.font_size": "حجم الخط",
    "settings.subtitles.font_weight": "سماكة الخط",
    "settings.subtitles.weight.bold": "عريض",
    "settings.subtitles.weight.normal": "عادي",
    "settings.subtitles.text_color": "لون النص",
    "settings.subtitles.outline_color": "لون الحد الخارجي",
    "settings.subtitles.outline_thickness": "سماكة الحد الخارجي",
    "settings.subtitles.shadow_thickness": "سماكة الظل",
    "settings.subtitles.background_enabled": "صندوق خلفي",
    "settings.subtitles.background_color": "لون الصندوق",
    "settings.subtitles.background_opacity": "شفافية الصندوق",
    "settings.subtitles.alignment": "الموضع",
    "settings.subtitles.alignment.bottom": "أسفل (سينمائي)",
    "settings.subtitles.alignment.middle": "الوسط",
    "settings.subtitles.alignment.top": "أعلى",
    "settings.subtitles.alignment_hint": (
        "المواضع غير «أسفل» تستخدم ملف ASS مولَّداً لتحديد المكان بدقة."
    ),
    "settings.subtitles.margin_vertical": "الهامش الرأسي",
    "settings.subtitles.margin_horizontal": "الهامش الأفقي",
    "settings.subtitles.rtl_hint": (
        "إصدارات libVLC الرسمية تشكّل النص العربي وترتّبه بشكل صحيح أصلاً. الخيارات أدناه "
        "بديل للإصدارات التي تفتقر إلى هذه الدعم؛ وتفعيلها على إصدار حديث يعني معالجة النص مرتين."
    ),
    "settings.subtitles.rtl_autodetect": "اكتشاف النص من اليمين إلى اليسار",
    "settings.subtitles.rtl_autodetect_hint": "يُعيد أيضاً الحروف الشبيهة بالعربية إلى صيغها الفارسية.",
    "settings.subtitles.arabic_shaping": "تطبيق تشكيل الحروف العربية",
    "settings.subtitles.arabic_shaping_hint": (
        "يصل الحروف بأشكالها السياقية. لا يلزم إلا في غياب HarfBuzz."
    ),
    "settings.subtitles.force_rtl": "فرض الترتيب من اليمين إلى اليسار",
    "settings.subtitles.force_rtl_hint": "يعيد ترتيب النص للعرض. لا يلزم إلا في غياب FriBidi.",

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "المظهر وسلوك النافذة نفسها.",
    "settings.group.appearance": "المظهر",
    "settings.group.layout": "التخطيط",
    "settings.group.notifications": "الإشعارات",
    "settings.ui.theme": "السمة",
    "settings.ui.accent_color": "لون التمييز",
    "settings.ui.animate_transitions": "تحريك الانتقالات",
    "settings.ui.animate_transitions_hint": (
        "عطّله لاستجابة أسرع أو عند العمل عبر سطح مكتب بعيد."
    ),
    "settings.ui.language": "اللغة",
    "settings.ui.language_hint": "تُطبَّق فوراً في كل النوافذ المفتوحة.",
    "settings.ui.show_status_bar": "إظهار شريط الحالة",
    "settings.ui.remember_window_geometry": "تذكّر حجم النافذة",
    "settings.ui.control_bar_auto_hide": "إخفاء أدوات التحكم في ملء الشاشة بعد",
    "settings.ui.control_bar_auto_hide_hint": "القيمة 0 تُبقي أدوات التحكم ظاهرة دائماً.",
    "settings.ui.show_toasts": "إظهار الإشعارات",
    "settings.ui.toast_duration": "مدة عرض الإشعار",
    "settings.ui.remember_last_url": "تذكّر آخر رابط",
    "settings.ui.osd_on_seek": "إظهار الوقت أثناء التقديم",
    "settings.ui.confirm_on_exit": "التأكيد قبل الإغلاق أثناء التشغيل",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "سلوك المشغّل على اتصال غير موثوق.",
    "settings.group.reconnection": "إعادة الاتصال التلقائية",
    "settings.group.stall_detection": "اكتشاف التوقّف",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "إعادة الاتصال تلقائياً",
    "settings.network.max_attempts": "أقصى عدد محاولات",
    "settings.network.initial_delay": "تأخير أول محاولة",
    "settings.network.backoff_factor": "معامل التزايد",
    "settings.network.backoff_factor_hint": "كل محاولة تنتظر هذا القدر أكثر من المحاولة السابقة.",
    "settings.network.max_delay": "أقصى تأخير للمحاولة",
    "settings.network.watchdog_interval": "التحقّق كل",
    "settings.network.stall_threshold": "يُعتبر متوقفاً بعد",
    "settings.network.stall_threshold_hint": "يُعاد الاتصال بأي بث لم يتقدّم خلال هذه المدة.",
    "settings.network.timeout": "مهلة الاتصال",
    "settings.network.user_agent": "وكيل المستخدم",
    "settings.network.referrer": "مُحيل HTTP",
    "settings.network.referrer_hint": "بعض شبكات CDN تشترط مُحيلاً محدّداً.",
    "settings.network.referrer_placeholder": "اختياري",
    "settings.export_filter": "ملفات نصية (*.txt)",
    "settings.network.proxy": "الوكيل",
    "settings.network.verify_ssl": "التحقّق من شهادات TLS",
    "settings.playback.rtsp_transport": "نقل RTSP",
    "settings.rtsp.auto": "تلقائي",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP أكثر موثوقية عبر جدران الحماية؛ UDP أقل تأخيراً.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "التسجيل والبيانات المخزّنة وأدوات التشخيص.",
    "settings.group.logging": "التسجيل",
    "settings.group.storage": "التخزين",
    "settings.group.diagnostics": "التشخيص",
    "settings.logging.level": "مستوى التسجيل",
    "settings.logging.console": "التسجيل في الطرفية",
    "settings.logging.file": "التسجيل في ملف",
    "settings.logging.capture_vlc_logs": "تضمين رسائل libVLC",
    "settings.logging.rotation": "التدوير عند",
    "settings.logging.retention": "عدد الملفات المحفوظة",
    "settings.clear_cache": "مسح ذاكرة الترجمة المؤقتة",
    "settings.open_data_folder": "فتح مجلد البيانات",
    "settings.export_diagnostics": "تصدير التشخيص",
    "settings.cache_summary": "ذاكرة الترجمة المؤقتة: {cache}\nمجلد البيانات: {folder}",
    "settings.cache_cleared": "تم حذف ملفات الترجمة المولَّدة: {count}",
    "settings.diagnostics_summary": (
        "الأحداث: {total}  ·  التحذيرات: {warnings}  ·  الأخطاء: {errors}  ·  الأعطال: {crashes}"
    ),
    "settings.diagnostics_exported": "تم تصدير مدخلات السجل: {count} ← {name}",
    "settings.cache_files": "الملفات: {files} — {size} MiB",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "تتبّع",
    "log_level.debug": "تنقيح",
    "log_level.info": "معلومات",
    "log_level.success": "نجاح",
    "log_level.warning": "تحذير",
    "log_level.error": "خطأ",
    "log_level.critical": "حرج",
    "theme.dark": "داكن",
    "theme.light": "فاتح",
    "theme.midnight": "منتصف الليل",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "لم يتم العثور على مسارات ترجمة",
    "subtitle_menu.disable": "تعطيل",
    "subtitle_menu.synchronisation": "المزامنة: {delay}",
    "subtitle_menu.back": "−{step} ث   (H)",
    "subtitle_menu.forward": "+{step} ث   (G)",
    "subtitle_menu.coarse": "ضبط تقريبي",
    "subtitle_menu.coarse_back": "−{step} ث",
    "subtitle_menu.coarse_forward": "+{step} ث",
    "subtitle_menu.reset_sync": "إعادة ضبط المزامنة",
    "subtitle_menu.style": "نمط الترجمة",
    "subtitle_menu.settings": "إعدادات الترجمة…",
    "subtitle_menu.load_file": "تحميل ملف ترجمة…",
    "subtitle_menu.load_file_tooltip": (
        "إرفاق ملف ‎.srt أو ‎.ass أو ‎.ssa أو ‎.vtt أو ‎.sub بالبث الحالي"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "سينمائي (أبيض بحدّ أسود)",
    "preset.broadcast": "بثّي (حدّ سميك وظل)",
    "preset.minimal": "بسيط (حدّ رفيع بلا ظل)",
    "preset.high_contrast": "تباين عالٍ (أصفر على أسود)",
    "preset.accessibility": "إتاحة (كبير، داخل صندوق)",
    "preset.karaoke": "كاريوكي (عريض، مشبع)",

    # -- Stream kinds (protocol names stay in Latin script) ----------------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "ملف محلي",
    "stream_kind.unknown": "غير معروف",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "المسار {id}",
    "track.external": "· خارجي",
    "track.audio_mono": "أحادي",
    "track.audio_stereo": "ستيريو",
    "track.audio_channels": "{count} قناة",
    "track.video_audio_subtitle_summary": (
        "{video} فيديو · {audio} صوت · {subtitles} ترجمة"
    ),
    "track.summary_external": " ({count} خارجي)",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "تعذّر تبديل مسار الترجمة.",
    "subtitle.notice.selected": "الترجمات: {label}",
    "subtitle.notice.disabled": "تم تعطيل الترجمات",
    "subtitle.notice.file_missing": "ملف الترجمة غير موجود: {name}",
    "subtitle.notice.read_failed": "تعذّرت قراءة ملف الترجمة: {name}",
    "subtitle.notice.no_usable": "لا توجد ترجمة صالحة في {name}",
    "subtitle.notice.vlc_rejected": "تعذّر على libVLC تحميل {name}",
    "subtitle.notice.loaded": "تم تحميل الترجمة: {name}",
    "subtitle.notice.converted": " (محوّل من {encoding})",
    "subtitle.notice.styled": " · منسّق",
    "subtitle.notice.delay": "تأخير الترجمة {delay}",
    "subtitle.notice.delay_reset": "أُعيد تأخير الترجمة إلى 0.0 ث",
    "subtitle.active.off": "معطّل",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "تعذّرت إعادة الاتصال بعد {count} محاولة.",
    "watchdog.reconnecting": "جارٍ إعادة الاتصال… المحاولة {attempt} من {total}",
    "watchdog.reconnected": "تمت إعادة الاتصال — يستأنف التشغيل",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "لم يتم إدخال رابط بث.",
    "error.media_create": "تعذّر إنشاء عنصر وسائط لـ {uri}.",
    "error.play_refused": "رفضت libVLC بدء التشغيل.",
    "error.screenshot_capture": "تعذّر التقاط لقطة شاشة.",
    "error.screenshot_detail": "قد لا يكون خرج الفيديو جاهزاً بعد.",
    "error.select_audio_track": "تعذّر اختيار المسار الصوتي {id}.",
    "error.select_subtitle_track": "تعذّر اختيار مسار الترجمة {id}.",
    "error.subtitle_file_missing": "ملف الترجمة غير موجود: {path}",
    "error.subtitle_path_invalid": "مسار ترجمة غير صالح: {path}",
    "error.subtitle_rejected": "رفضت libVLC ملف الترجمة الخارجي.",
    "error.stream_failed": "تعذّر تشغيل البث.",
    "error.could_not_play": "تعذّر تشغيل {uri}",
    "error.stream_failed_detail": (
        "رفض الخادم الاتصال، أو الرابط غير صالح، أو تنسيق البث غير مدعوم."
    ),
    "error.media_failed_detail": "تعذّر فتح الوسائط.",
    "error.track_failed_detail": "تعذّر إتمام عملية المسار.",
    "error.unsupported_detail": "هذه العملية غير مدعومة في محرّك التشغيل الحالي.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "متابعة المشاهدة؟",
    "resume.subtitle": "المتابعة من {time}",
    "resume.continue": "متابعة",
    "resume.restart": "من البداية",
    "resume.continue_tooltip": "تابع من حيث توقّفت",
    "resume.restart_tooltip": "شغّل هذا الفيديو من البداية",
}
