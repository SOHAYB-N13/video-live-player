"""فارسی — Persian catalog.

Written as native, professional Persian rather than a literal rendering of the English.
Where a term has an established form in Iranian media software it is used (مکث، زیرنویس،
ترک صوتی، تمام‌صفحه); where the English word is what users actually say, a transliteration is
used instead of an invented coinage (استریم، کدک، بافر).

Technical identifiers — protocol names, codec names, ``python-vlc``, ``PySide6`` — stay in
their original form, as they do in every Persian-language technical interface.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "پخش استریم بدون دانلود کل فایل",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "انگلیسی",
    "language.fa": "فارسی",
    "language.ar": "عربی",
    "language.tr": "ترکی",
    "language.de": "آلمانی",
    "language.fr": "فرانسوی",
    "language.es": "اسپانیایی",
    "language.ru": "روسی",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "عربی",
    "language_name.azerbaijani": "آذربایجانی",
    "language_name.chinese": "چینی",
    "language_name.czech": "چکی",
    "language_name.danish": "دانمارکی",
    "language_name.dutch": "هلندی",
    "language_name.english": "انگلیسی",
    "language_name.finnish": "فنلاندی",
    "language_name.french": "فرانسوی",
    "language_name.german": "آلمانی",
    "language_name.greek": "یونانی",
    "language_name.hebrew": "عبری",
    "language_name.hindi": "هندی",
    "language_name.hungarian": "مجاری",
    "language_name.italian": "ایتالیایی",
    "language_name.japanese": "ژاپنی",
    "language_name.korean": "کره‌ای",
    "language_name.kurdish": "کردی",
    "language_name.norwegian": "نروژی",
    "language_name.persian": "فارسی",
    "language_name.polish": "لهستانی",
    "language_name.portuguese": "پرتغالی",
    "language_name.romanian": "رومانیایی",
    "language_name.russian": "روسی",
    "language_name.spanish": "اسپانیایی",
    "language_name.swedish": "سوئدی",
    "language_name.turkish": "ترکی",
    "language_name.ukrainian": "اوکراینی",
    "language_name.urdu": "اردو",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "موتور پخش در دسترس نیست",
    "engine.unavailable.python_vlc": "بستهٔ «python-vlc» نصب نیست.",
    "engine.unavailable.python_vlc_detail": "برای نصب:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "libVLC روی این سیستم پیدا نشد.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer به چارچوب رسانه‌ای VLC نیاز دارد (نه به خود برنامهٔ VLC).\n"
        "آن را از https://www.videolan.org/vlc/ نصب کنید و LiveStreamer را دوباره اجرا کنید.\n"
        "مسیرهای بررسی‌شده: {paths}"
    ),
    "engine.unavailable.init_failed": "libVLC پیدا شد اما راه‌اندازی نشد.",
    "engine.unavailable.unknown_backend": "موتور پخش ناشناخته: {backend}",
    "engine.unavailable.supported_backends": "موتورهای پشتیبانی‌شده: vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "برای شروع، نشانی استریم را جای‌گذاری کنید",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "از HTTP/HTTPS، ‏HLS‏ (.m3u8)، ‏DASH‏ (.mpd)، ‏RTSP، ‏RTMP و فایل‌های محلی پشتیبانی می‌کند."
    ),
    "url_bar.language_tooltip": "زبان رابط کاربری. انتخاب شما ذخیره و بی‌درنگ اعمال می‌شود.",
    "url_bar.open_file": "باز کردن فایل محلی  (Ctrl+O)",
    "url_bar.stop_tooltip": "توقف پخش",
    "url_bar.stop_button": "توقف",
    "url_bar.load_tooltip": "بارگذاری و پخش  (Enter)",
    "url_bar.load_button": "پخش",
    "url_bar.loading_button": "در حال بارگذاری…",
    "url_bar.settings": "تنظیمات  (Ctrl+,)",
    "url_bar.minimize": "کوچک کردن",
    "url_bar.maximize": "بزرگ کردن",
    "url_bar.restore": "بازگرداندن",
    "url_bar.close": "بستن",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "برای شروع، نشانی استریم را وارد کنید.",
    "validation.file_missing": "فایل پیدا نشد: {name}",
    "validation.local_file": "فایل محلی · {name}",
    "validation.unrecognised": "نشانی ناشناخته. از http، https، rtsp، rtmp یا مسیر فایل استفاده کنید.",
    "validation.no_host": "نشانی میزبان در این آدرس وجود ندارد.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "نام میزبان قابل تشخیص نبود.",
    "validation.network_error.timeout": "زمان اتصال به پایان رسید.",
    "validation.network_error.refused": "سرور از برقراری اتصال خودداری کرد.",
    "validation.network_error.tls": "اتصال امن برقرار نشد.",
    "validation.network_error.generic": "دسترسی به استریم ممکن نشد.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "آمادهٔ پخش",
    "empty_state.hint": "نشانی مستقیم ویدیو را بالا وارد کنید و «پخش» را بزنید",
    "empty_state.drop": "ویدیو یا استریم را همین‌جا رها کنید",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "استریم قبلی",
    "control.play_pause": "پخش / مکث  (Space)",
    "control.play": "پخش  (Space)",
    "control.pause": "مکث  (Space)",
    "control.stop": "توقف",
    "control.reload": "بارگذاری دوبارهٔ استریم",
    "control.next": "استریم بعدی",
    "control.mute": "بی‌صدا  (M)",
    "control.unmute": "باصدا  (M)",
    "control.volume": "صدا",
    "control.speed": "سرعت پخش",
    "control.speed_normal": "{rate}x  (معمولی)",
    "control.speed_reset": "بازگشت به 1.0x",
    "control.audio": "ترک‌های صوتی",
    "control.audio_with": "صدا: {label}",
    "control.subtitles": "زیرنویس",
    "control.subtitles_with": "زیرنویس: {label}",
    "control.subtitles_toggle": "زیرنویس  (کلید V برای روشن/خاموش)",
    "control.aspect": "نسبت تصویر",
    "control.screenshot": "عکس‌برداری  (S)",
    "control.info": "اطلاعات استریم",
    "control.fullscreen": "تمام‌صفحه  (F)",
    "control.exit_fullscreen": "خروج از تمام‌صفحه  (F)",
    "control.live": "زنده",
    "control.no_audio_tracks": "ترک صوتی وجود ندارد",
    "control.track_n": "ترک {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "پیش‌فرض (منبع)",
    "aspect.stretch": "کشیده تا پر شدن",
    "aspect.crop": "برش تا پر شدن",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "آماده",
    "status.opening": "در حال باز کردن…",
    "status.buffering": "در حال بافر کردن…",
    "status.playing": "در حال پخش",
    "status.paused": "مکث",
    "status.reconnecting": "در حال اتصال دوباره…",
    "status.stopped": "متوقف",
    "status.ended": "پایان‌یافته",
    "status.error": "خطا",
    "status.subtitles_off": "زیرنویس: خاموش",
    "status.subtitles_with": "زیرنویس: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "راست‌به‌چپ",
    "status.live": "زنده",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "اطلاعات استریم",
    "info.group.media": "رسانه",
    "info.group.video": "تصویر",
    "info.group.audio": "صدا",
    "info.group.subtitles": "زیرنویس",
    "info.group.playback": "پخش",
    "info.field.title": "عنوان",
    "info.field.transport": "پروتکل",
    "info.field.url": "نشانی",
    "info.field.duration": "مدت",
    "info.field.live": "زنده",
    "info.field.seekable": "قابل جابه‌جایی",
    "info.field.resolution": "رزولوشن",
    "info.field.frame_rate": "نرخ فریم",
    "info.field.codec": "کدک",
    "info.field.aspect": "نسبت",
    "info.field.hardware_decoding": "رمزگشایی سخت‌افزاری",
    "info.field.channels": "کانال‌ها",
    "info.field.sample_rate": "نرخ نمونه‌برداری",
    "info.field.volume": "صدا",
    "info.field.tracks": "ترک‌ها",
    "info.field.active": "فعال",
    "info.field.delay": "تأخیر",
    "info.field.rtl": "راست‌به‌چپ",
    "info.field.state": "وضعیت",
    "info.field.bitrate": "نرخ بیت",
    "info.field.position": "موقعیت",
    "info.field.speed": "سرعت",
    "info.field.dropped_frames": "فریم‌های افتاده",
    "info.yes": "بله",
    "info.no": "خیر",
    "info.off": "خاموش",
    "info.muted_suffix": " (بی‌صدا)",
    "info.channels_value": "{count} کانال",
    "info.sample_rate_value": "{value} کیلوهرتز",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "انجام شد",
    "toast.warning": "هشدار",
    "toast.error": "خطا",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "در حال اتصال…",
    "message.buffering": "در حال بافر کردن…",
    "message.playback_error_status": "خطای پخش. جزئیات در نوار وضعیت است.",
    "message.playback_finished": "پخش به پایان رسید.",
    "message.playlist_start": "در آغاز فهرست پخش هستید.",
    "message.playlist_end": "به پایان فهرست پخش رسیدید.",
    "message.nothing_to_retry": "چیزی برای تلاش دوباره نیست — نخست نشانی را وارد کنید.",
    "message.screenshot_saved": "عکس در {name} ذخیره شد",
    "message.screenshot_failed": "عکس‌برداری انجام نشد. آیا ویدیو در حال پخش است؟",
    "message.snapshot_saved": "تصویر ذخیره شد: {name}",
    "message.subtitle_style": "سبک زیرنویس: {label}",
    "message.subtitle_style_failed": "اعمال سبک زیرنویس ممکن نشد.",
    "message.load_stream_first": "پیش از افزودن زیرنویس، یک استریم بارگذاری کنید.",
    "message.subtitle_load_failed": "بارگذاری زیرنویس ممکن نشد: {error}",
    "message.settings_saved": "تنظیمات ذخیره شد.",
    "message.settings_failed": "ذخیرهٔ تنظیمات ممکن نشد: {error}",
    "message.audio_track": "ترک صوتی: {label}",
    "message.language_changed": "زبان رابط کاربری: {language}",
    "message.stream_offline": "به نظر می‌رسد این استریم برای همیشه آفلاین است.",
    "message.unable_to_play": "پخش استریم ممکن نیست.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "باز کردن فایل رسانه‌ای",
    "dialog.open_media.filter": (
        "فایل‌های رسانه‌ای (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;همهٔ فایل‌ها (*)"
    ),
    "dialog.load_subtitle.title": "بارگذاری زیرنویس",
    "dialog.load_subtitle.filter": (
        "فایل‌های زیرنویس (*.srt *.ass *.ssa *.vtt *.sub);;همهٔ فایل‌ها (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "پخش استریم ممکن نیست",
    "error_dialog.reasons_title": "دلایل احتمالی:",
    "error_dialog.reason.url": "نشانی نامعتبر یا ناقص است",
    "error_dialog.reason.network": "شبکه در دسترس نیست",
    "error_dialog.reason.offline": "استریم آفلاین یا غیرقابل‌دسترسی است",
    "error_dialog.reason.format": "این سیستم از این قالب پشتیبانی نمی‌کند",
    "error_dialog.show_details": "نمایش جزئیات فنی",
    "error_dialog.hide_details": "پنهان کردن جزئیات فنی",
    "error_dialog.retry": "تلاش دوباره",
    "error_dialog.copy": "کپی جزئیات خطا",
    "error_dialog.copied": "کپی شد ✓",
    "dialog.cancel": "انصراف",
    "dialog.close": "بستن",
    "error_dialog.clipboard_separator": "--- جزئیات فنی ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "دربارهٔ {name}",
    "about.version": "نسخهٔ {version}",
    "about.tagline": "یک پخش‌کنندهٔ ماژولار استریم، ساخته‌شده بر پایهٔ PySide6 و libVLC.",
    "about.section.application": "برنامه",
    "about.section.engine": "موتور چندرسانه‌ای",
    "about.section.environment": "محیط",
    "about.section.storage": "فضای ذخیره‌سازی",
    "about.section.diagnostics": "عیب‌یابی",
    "about.row.name": "نام",
    "about.row.version": "نسخه",
    "about.row.interface": "رابط کاربری",
    "about.row.architecture": "معماری",
    "about.row.backend": "موتور پخش",
    "about.row.engine_version": "نسخهٔ موتور",
    "about.row.library": "کتابخانه",
    "about.row.plugins": "افزونه‌ها",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "رمزگشایی سخت‌افزاری",
    "about.row.available": "در دسترس",
    "about.row.python": "Python",
    "about.row.executable": "فایل اجرایی",
    "about.row.os": "سیستم عامل",
    "about.row.qt_platform": "سکوی Qt",
    "about.row.events_recorded": "رویدادهای ثبت‌شده",
    "about.row.warnings": "هشدارها",
    "about.row.errors": "خطاها",
    "about.row.crashes": "خرابی‌ها",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "ماژولار: موتور، زیرنویس، سرویس‌ها و رابط کاربری مستقل‌اند",
    "about.not_detected": "شناسایی نشد",
    "about.not_found": "یافت نشد",
    "about.unknown": "نامشخص",
    "about.note": (
        "زیرنویس‌ها را خود libVLC رندر می‌کند (برای ASS/SSA از libass و برای قالب‌های "
        "متنی از FreeType)، بنابراین هنگام جابه‌جایی زمانی، تغییر به تمام‌صفحه و پخش "
        "سخت‌افزاری درست می‌مانند."
    ),
    "about.open_logs": "باز کردن پوشهٔ گزارش‌ها",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "تنظیمات",
    "settings.subtitle": "تغییرات پس از زدن «اعمال» بی‌درنگ اثر می‌کنند",
    "settings.restore_defaults": "بازگردانی پیش‌فرض‌ها",
    "settings.apply": "اعمال",
    "settings.export_dialog_title": "خروجی عیب‌یابی",

    "settings.page.playback": "پخش",
    "settings.page.subtitles": "زیرنویس",
    "settings.page.interface": "رابط کاربری",
    "settings.page.network": "شبکه",
    "settings.page.advanced": "پیشرفته",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "این‌که پخش‌کننده چگونه استریم‌ها را باز و ادامه می‌دهد و داده را به رمزگشا می‌رساند."
    ),
    "settings.group.audio": "صدا",
    "settings.group.behaviour": "رفتار",
    "settings.group.video_decoding": "تصویر و رمزگشایی",
    "settings.group.buffering": "بافر",
    "settings.playback.volume": "صدای پیش‌فرض",
    "settings.playback.muted": "شروع بی‌صدا",
    "settings.playback.autoplay": "شروع پخش بی‌درنگ",
    "settings.playback.seek_step": "گام جابه‌جایی",
    "settings.playback.seek_step_long": "گام جابه‌جایی بلند",
    "settings.playback.loop_single": "تکرار استریم جاری",
    "settings.playback.hardware_acceleration": "رمزگشایی سخت‌افزاری",
    "settings.playback.hwaccel.auto": "خودکار (پیشنهادی)",
    "settings.playback.hwaccel.disabled": "غیرفعال (نرم‌افزاری)",
    "settings.playback.hardware_acceleration_hint": (
        "رمزگشایی سخت‌افزاری مصرف پردازنده را کم می‌کند؛ اگر تصویر خراب شد آن را غیرفعال کنید."
    ),
    "settings.playback.drop_late_frames": "حذف فریم‌های دیررسیده",
    "settings.playback.network_caching": "بافر شبکه",
    "settings.playback.network_caching_hint": (
        "مقدار بیشتر، لرزش اتصال‌های ناپایدار را جبران می‌کند اما تأخیر را بالا می‌برد."
    ),
    "settings.playback.file_caching": "بافر فایل",
    "settings.playback.low_latency": "حالت کم‌تأخیر",
    "settings.playback.low_latency_hint": (
        "تأخیر منابع زنده را کم می‌کند؛ ممکن است روی اتصال ضعیف پرش ایجاد کند."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "زیرنویس‌ها را خود libVLC رندر می‌کند، بنابراین هنگام جابه‌جایی زمانی، تمام‌صفحه و "
        "پخش سخت‌افزاری سالم می‌مانند."
    ),
    "settings.group.style": "سبک",
    "settings.group.rtl": "راست‌به‌چپ (فارسی، عربی، عبری)",
    "settings.subtitles.enabled": "فعال بودن زیرنویس",
    "settings.subtitles.auto_load": "بارگذاری خودکار فایل‌های زیرنویس",
    "settings.subtitles.auto_load_hint": "فایل‌هایی مانند movie.fa.srt را کنار ویدیوی محلی پیدا می‌کند.",
    "settings.subtitles.preferred": "زبان‌های ترجیحی",
    "settings.subtitles.preferred_hint": (
        "کدهای جداشده با ویرگول، به ترتیب اولویت. برای انتخاب ترک پیش‌فرض به کار می‌رود."
    ),
    "settings.subtitles.forced_only": "ترجیح زیرنویس‌های اجباری",
    "settings.subtitles.scan_depth": "جست‌وجو در زیرپوشه‌ها",
    "settings.subtitles.preset": "پیش‌تنظیم",
    "settings.subtitles.custom": "سفارشی",
    "settings.subtitles.font_family": "قلم",
    "settings.subtitles.font_size": "اندازهٔ قلم",
    "settings.subtitles.font_weight": "ضخامت قلم",
    "settings.subtitles.weight.bold": "ضخیم",
    "settings.subtitles.weight.normal": "معمولی",
    "settings.subtitles.text_color": "رنگ متن",
    "settings.subtitles.outline_color": "رنگ خط دور",
    "settings.subtitles.outline_thickness": "ضخامت خط دور",
    "settings.subtitles.shadow_thickness": "ضخامت سایه",
    "settings.subtitles.background_enabled": "کادر پس‌زمینه",
    "settings.subtitles.background_color": "رنگ کادر",
    "settings.subtitles.background_opacity": "شفافیت کادر",
    "settings.subtitles.alignment": "موقعیت",
    "settings.subtitles.alignment.bottom": "پایین (سینمایی)",
    "settings.subtitles.alignment.middle": "میانه",
    "settings.subtitles.alignment.top": "بالا",
    "settings.subtitles.alignment_hint": (
        "موقعیت‌هایی جز «پایین» برای جای‌گیری دقیق از یک فایل ASS ساخته‌شده استفاده می‌کنند."
    ),
    "settings.subtitles.margin_vertical": "حاشیهٔ عمودی",
    "settings.subtitles.margin_horizontal": "حاشیهٔ افقی",
    "settings.subtitles.rtl_hint": (
        "نسخه‌های رسمی libVLC خط عربی را از پیش درست شکل‌دهی و بازچینی می‌کنند. گزینه‌های "
        "زیر فقط برای نسخه‌های بدون این پشتیبانی‌اند؛ فعال کردن آن‌ها روی نسخه‌های امروزی "
        "باعث پردازش دوبارهٔ متن می‌شود."
    ),
    "settings.subtitles.rtl_autodetect": "تشخیص متن راست‌به‌چپ",
    "settings.subtitles.rtl_autodetect_hint": "حروف شبیه عربی را هم به شکل فارسی آن‌ها برمی‌گرداند.",
    "settings.subtitles.arabic_shaping": "اعمال شکل‌دهی حروف عربی",
    "settings.subtitles.arabic_shaping_hint": (
        "حروف را به شکل‌های آغازی/میانی/پایانی می‌چسباند. تنها بدون HarfBuzz لازم است."
    ),
    "settings.subtitles.force_rtl": "تحمیل ترتیب راست‌به‌چپ",
    "settings.subtitles.force_rtl_hint": "متن را برای رندر بازچینی می‌کند. تنها بدون FriBidi لازم است.",

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "ظاهر و رفتار خود پنجره.",
    "settings.group.appearance": "ظاهر",
    "settings.group.layout": "چیدمان",
    "settings.group.notifications": "اعلان‌ها",
    "settings.ui.theme": "پوسته",
    "settings.ui.accent_color": "رنگ تأکیدی",
    "settings.ui.animate_transitions": "انیمیشن گذارها",
    "settings.ui.animate_transitions_hint": (
        "برای واکنش سریع‌تر یا در میزکار از راه دور، آن را خاموش کنید."
    ),
    "settings.ui.language": "زبان",
    "settings.ui.language_hint": "بی‌درنگ و در همهٔ پنجره‌های باز اعمال می‌شود.",
    "settings.ui.show_status_bar": "نمایش نوار وضعیت",
    "settings.ui.remember_window_geometry": "به‌خاطر سپردن اندازهٔ پنجره",
    "settings.ui.control_bar_auto_hide": "پنهان کردن کنترل‌ها در تمام‌صفحه پس از",
    "settings.ui.control_bar_auto_hide_hint": "مقدار ۰ یعنی کنترل‌ها همیشه پیدا باشند.",
    "settings.ui.show_toasts": "نمایش اعلان‌ها",
    "settings.ui.toast_duration": "مدت نمایش اعلان",
    "settings.ui.remember_last_url": "به‌خاطر سپردن آخرین نشانی",
    "settings.ui.osd_on_seek": "نمایش زمان هنگام جابه‌جایی",
    "settings.ui.confirm_on_exit": "تأیید پیش از بستن در حین پخش",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "رفتار پخش‌کننده روی اتصال‌های ناپایدار.",
    "settings.group.reconnection": "اتصال دوبارهٔ خودکار",
    "settings.group.stall_detection": "تشخیص توقف",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "اتصال دوباره به‌صورت خودکار",
    "settings.network.max_attempts": "حداکثر تلاش‌ها",
    "settings.network.initial_delay": "تأخیر نخستین تلاش",
    "settings.network.backoff_factor": "ضریب افزایش تأخیر",
    "settings.network.backoff_factor_hint": "هر تلاش به این نسبت بیشتر از تلاش پیشین صبر می‌کند.",
    "settings.network.max_delay": "حداکثر تأخیر تلاش",
    "settings.network.watchdog_interval": "بررسی هر",
    "settings.network.stall_threshold": "توقف‌یافته پس از",
    "settings.network.stall_threshold_hint": (
        "استریمی که این مدت پیش نرفته باشد، دوباره وصل می‌شود."
    ),
    "settings.network.timeout": "مهلت اتصال",
    "settings.network.user_agent": "عامل کاربر",
    "settings.network.referrer": "ارجاع‌دهندهٔ HTTP",
    "settings.network.referrer_hint": "برخی CDNها به ارجاع‌دهندهٔ مشخصی نیاز دارند.",
    "settings.network.referrer_placeholder": "اختیاری",
    "settings.export_filter": "فایل‌های متنی (*.txt)",
    "settings.network.proxy": "پروکسی",
    "settings.network.verify_ssl": "بررسی گواهی‌های TLS",
    "settings.playback.rtsp_transport": "پروتکل انتقال RTSP",
    "settings.rtsp.auto": "خودکار",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP از دیوار آتش مطمئن‌تر می‌گذرد؛ UDP تأخیر کمتری دارد.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "گزارش‌گیری، داده‌های ذخیره‌شده و ابزارهای عیب‌یابی.",
    "settings.group.logging": "گزارش‌گیری",
    "settings.group.storage": "فضای ذخیره‌سازی",
    "settings.group.diagnostics": "عیب‌یابی",
    "settings.logging.level": "سطح گزارش",
    "settings.logging.console": "گزارش در کنسول",
    "settings.logging.file": "گزارش در فایل",
    "settings.logging.capture_vlc_logs": "افزودن پیام‌های libVLC",
    "settings.logging.rotation": "چرخش در",
    "settings.logging.retention": "نگه‌داشتن فایل‌ها",
    "settings.clear_cache": "پاک کردن حافظهٔ نهان زیرنویس",
    "settings.open_data_folder": "باز کردن پوشهٔ داده‌ها",
    "settings.export_diagnostics": "خروجی عیب‌یابی",
    "settings.cache_summary": "حافظهٔ نهان زیرنویس: {cache}\nپوشهٔ داده‌ها: {folder}",
    "settings.cache_cleared": "فایل‌های زیرنویس تولیدشده حذف شد: {count}",
    "settings.diagnostics_summary": (
        "رویدادها: {total}  ·  هشدارها: {warnings}  ·  خطاها: {errors}  ·  خرابی‌ها: {crashes}"
    ),
    "settings.diagnostics_exported": "ورودی‌های گزارش صادر شد: {count} → {name}",
    "settings.cache_files": "فایل‌ها: {files} — {size} MiB",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "ردیابی",
    "log_level.debug": "اشکال‌زدایی",
    "log_level.info": "اطلاع",
    "log_level.success": "موفق",
    "log_level.warning": "هشدار",
    "log_level.error": "خطا",
    "log_level.critical": "بحرانی",
    "theme.dark": "تیره",
    "theme.light": "روشن",
    "theme.midnight": "نیمه‌شب",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "ترک زیرنویسی پیدا نشد",
    "subtitle_menu.disable": "خاموش",
    "subtitle_menu.synchronisation": "هم‌زمان‌سازی: {delay}",
    "subtitle_menu.back": "−{step} ثانیه   (H)",
    "subtitle_menu.forward": "+{step} ثانیه   (G)",
    "subtitle_menu.coarse": "تنظیم درشت",
    "subtitle_menu.coarse_back": "−{step} ثانیه",
    "subtitle_menu.coarse_forward": "+{step} ثانیه",
    "subtitle_menu.reset_sync": "بازنشانی هم‌زمان‌سازی",
    "subtitle_menu.style": "سبک زیرنویس",
    "subtitle_menu.settings": "تنظیمات زیرنویس…",
    "subtitle_menu.load_file": "بارگذاری فایل زیرنویس…",
    "subtitle_menu.load_file_tooltip": (
        "افزودن فایل .srt، .ass، .ssa، .vtt یا .sub به استریم جاری"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "سینمایی (سفید با خط دور مشکی)",
    "preset.broadcast": "پخشی (خط دور ضخیم، سایه)",
    "preset.minimal": "مینیمال (خط دور نازک، بدون سایه)",
    "preset.high_contrast": "کنتراست بالا (زرد روی مشکی)",
    "preset.accessibility": "دسترس‌پذیری (بزرگ، کادردار)",
    "preset.karaoke": "کارائوکه (ضخیم، پررنگ)",

    # -- Stream kinds (protocol names stay in their original form) ---------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "فایل محلی",
    "stream_kind.unknown": "نامشخص",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "ترک {id}",
    "track.external": "· خارجی",
    "track.audio_mono": "تک‌کانال",
    "track.audio_stereo": "استریو",
    "track.audio_channels": "{count} کانال",
    "track.video_audio_subtitle_summary": (
        "{video} تصویر · {audio} صدا · {subtitles} زیرنویس"
    ),
    "track.summary_external": " ({count} خارجی)",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "تغییر ترک زیرنویس ممکن نشد.",
    "subtitle.notice.selected": "زیرنویس: {label}",
    "subtitle.notice.disabled": "زیرنویس خاموش شد",
    "subtitle.notice.file_missing": "فایل زیرنویس پیدا نشد: {name}",
    "subtitle.notice.read_failed": "خواندن فایل زیرنویس ممکن نشد: {name}",
    "subtitle.notice.no_usable": "زیرنویس قابل استفاده‌ای در {name} نیست",
    "subtitle.notice.vlc_rejected": "libVLC نتوانست {name} را بارگذاری کند",
    "subtitle.notice.loaded": "زیرنویس بارگذاری شد: {name}",
    "subtitle.notice.converted": " (تبدیل‌شده از {encoding})",
    "subtitle.notice.styled": " · سبک‌دار",
    "subtitle.notice.delay": "تأخیر زیرنویس {delay}",
    "subtitle.notice.delay_reset": "تأخیر زیرنویس به 0.0 ثانیه بازگشت",
    "subtitle.active.off": "خاموش",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "پس از {count} تلاش، اتصال دوباره ممکن نشد.",
    "watchdog.reconnecting": "اتصال دوباره… تلاش {attempt} از {total}",
    "watchdog.reconnected": "اتصال دوباره برقرار شد — پخش ادامه می‌یابد",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "نشانی استریمی وارد نشده است.",
    "error.media_create": "ساخت آیتم رسانه برای {uri} ممکن نشد.",
    "error.play_refused": "libVLC از آغاز پخش خودداری کرد.",
    "error.screenshot_capture": "عکس‌برداری ممکن نشد.",
    "error.screenshot_detail": "شاید خروجی تصویر هنوز آماده نیست.",
    "error.select_audio_track": "انتخاب ترک صوتی {id} ممکن نشد.",
    "error.select_subtitle_track": "انتخاب ترک زیرنویس {id} ممکن نشد.",
    "error.subtitle_file_missing": "فایل زیرنویس پیدا نشد: {path}",
    "error.subtitle_path_invalid": "مسیر زیرنویس نامعتبر است: {path}",
    "error.subtitle_rejected": "libVLC فایل زیرنویس خارجی را نپذیرفت.",
    "error.stream_failed": "پخش استریم ممکن نشد.",
    "error.could_not_play": "پخش {uri} ممکن نشد",
    "error.stream_failed_detail": (
        "سرور از برقراری اتصال خودداری کرد، نشانی نامعتبر است، یا قالب استریم پشتیبانی نمی‌شود."
    ),
    "error.media_failed_detail": "رسانه باز نشد.",
    "error.track_failed_detail": "عملیات ترک انجام نشد.",
    "error.unsupported_detail": "این عملیات با موتور پخش فعلی پشتیبانی نمی‌شود.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "ادامهٔ تماشا؟",
    "resume.subtitle": "ادامه از {time}",
    "resume.continue": "ادامه",
    "resume.restart": "از ابتدا",
    "resume.continue_tooltip": "از همان‌جایی که رها کردید ادامه دهید",
    "resume.restart_tooltip": "این ویدیو را از ابتدا پخش کن",
}
