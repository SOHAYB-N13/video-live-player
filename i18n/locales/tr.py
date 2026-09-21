"""Türkçe — Turkish catalog.

Native Turkish UI terminology, following the conventions Turkish users already know from
VLC and other media software (yayın, altyazı, parça, arabellek, tam ekran).

Turkish is agglutinative, so a few English phrasings become longer in translation
("Hide controls in fullscreen after" → "Tam ekranda denetimleri şu süre sonra gizle").
The affected settings rows use the dialog's fixed-width label column, which the layout
handles without truncation.

Protocol names, codecs and product names remain unchanged.
"""

from __future__ import annotations

TRANSLATIONS: dict[str, str] = {
    # -- Application identity ----------------------------------------------------------
    "app.name": "LiveStreamer",
    "app.tagline": "Dosyanın tamamını indirmeden yayın izleyin",
    "window.title": "LiveStreamer",
    "window.title_with_media": "{name} — LiveStreamer",

    # ==================================================================================
    # Language names, as shown in the header's language selector
    # ==================================================================================
    "language.en": "İngilizce",
    "language.fa": "Farsça",
    "language.ar": "Arapça",
    "language.tr": "Türkçe",
    "language.de": "Almanca",
    "language.fr": "Fransızca",
    "language.es": "İspanyolca",
    "language.ru": "Rusça",

    # ==================================================================================
    # Names of content languages, as shown for a subtitle or audio track
    # ==================================================================================
    "language_name.arabic": "Arapça",
    "language_name.azerbaijani": "Azerice",
    "language_name.chinese": "Çince",
    "language_name.czech": "Çekçe",
    "language_name.danish": "Danca",
    "language_name.dutch": "Felemenkçe",
    "language_name.english": "İngilizce",
    "language_name.finnish": "Fince",
    "language_name.french": "Fransızca",
    "language_name.german": "Almanca",
    "language_name.greek": "Yunanca",
    "language_name.hebrew": "İbranice",
    "language_name.hindi": "Hintçe",
    "language_name.hungarian": "Macarca",
    "language_name.italian": "İtalyanca",
    "language_name.japanese": "Japonca",
    "language_name.korean": "Korece",
    "language_name.kurdish": "Kürtçe",
    "language_name.norwegian": "Norveççe",
    "language_name.persian": "Farsça",
    "language_name.polish": "Lehçe",
    "language_name.portuguese": "Portekizce",
    "language_name.romanian": "Rumence",
    "language_name.russian": "Rusça",
    "language_name.spanish": "İspanyolca",
    "language_name.swedish": "İsveççe",
    "language_name.turkish": "Türkçe",
    "language_name.ukrainian": "Ukraynaca",
    "language_name.urdu": "Urduca",

    # -- Engine availability -----------------------------------------------------------
    "engine.unavailable.title": "Oynatma Motoru Kullanılamıyor",
    "engine.unavailable.python_vlc": "«python-vlc» paketi kurulu değil.",
    "engine.unavailable.python_vlc_detail": "Kurmak için:  pip install python-vlc",
    "engine.unavailable.libvlc_missing": "Bu sistemde libVLC bulunamadı.",
    "engine.unavailable.libvlc_detail": (
        "LiveStreamer, VLC medya altyapısına ihtiyaç duyar (VLC uygulamasının kendisine değil).\n"
        "https://www.videolan.org/vlc/ adresinden kurup LiveStreamer'ı yeniden başlatın.\n"
        "Aranan yollar: {paths}"
    ),
    "engine.unavailable.init_failed": "libVLC bulundu ancak başlatılamadı.",
    "engine.unavailable.unknown_backend": "Bilinmeyen oynatma motoru: {backend}",
    "engine.unavailable.supported_backends": "Desteklenen motorlar: vlc",

    # -- URL bar -----------------------------------------------------------------------
    "url_bar.subtitle_empty": "Başlamak için bir yayın adresi yapıştırın",
    "url_bar.placeholder": (
        "https://example.com/live/index.m3u8   ·   rtsp://…   ·   /path/to/video.mkv"
    ),
    "url_bar.tooltip": (
        "HTTP/HTTPS, HLS (.m3u8), DASH (.mpd), RTSP, RTMP ve yerel dosyaları destekler."
    ),
    "url_bar.language_tooltip": "Arayüz dili. Seçiminiz hatırlanır ve hemen uygulanır.",
    "url_bar.open_file": "Yerel dosya aç  (Ctrl+O)",
    "url_bar.stop_tooltip": "Oynatmayı durdur",
    "url_bar.stop_button": "Durdur",
    "url_bar.load_tooltip": "Yükle ve oynat  (Enter)",
    "url_bar.load_button": "Oynat",
    "url_bar.loading_button": "Yükleniyor…",
    "url_bar.settings": "Ayarlar  (Ctrl+,)",
    "url_bar.minimize": "Simge durumuna küçült",
    "url_bar.maximize": "Ekranı kapla",
    "url_bar.restore": "Geri yükle",
    "url_bar.close": "Kapat",

    # -- URL validation ----------------------------------------------------------------
    "validation.empty": "Başlamak için bir yayın adresi girin.",
    "validation.file_missing": "Dosya bulunamadı: {name}",
    "validation.local_file": "Yerel dosya · {name}",
    "validation.unrecognised": "Tanınmayan adres. http, https, rtsp, rtmp veya bir dosya yolu kullanın.",
    "validation.no_host": "Adreste ana makine adı yok.",
    "validation.ok": "{kind} · {host}",
    "validation.network_error.dns": "Ana makine adı çözümlenemedi.",
    "validation.network_error.timeout": "Bağlantı zaman aşımına uğradı.",
    "validation.network_error.refused": "Sunucu bağlantıyı reddetti.",
    "validation.network_error.tls": "Güvenli bağlantı kurulamadı.",
    "validation.network_error.generic": "Yayına ulaşılamadı.",

    # -- Empty state -------------------------------------------------------------------
    "empty_state.title": "Oynatmaya hazır",
    "empty_state.hint": "Yukarıya doğrudan bir video bağlantısı girip Oynat'a basın",
    "empty_state.drop": "Bir video veya yayını buraya sürükleyip bırakın",

    # -- Media controller --------------------------------------------------------------
    "control.previous": "Önceki yayın",
    "control.play_pause": "Oynat / Duraklat  (Space)",
    "control.play": "Oynat  (Space)",
    "control.pause": "Duraklat  (Space)",
    "control.stop": "Durdur",
    "control.reload": "Yayını yeniden yükle",
    "control.next": "Sonraki yayın",
    "control.mute": "Sesi kapat  (M)",
    "control.unmute": "Sesi aç  (M)",
    "control.volume": "Ses düzeyi",
    "control.speed": "Oynatma hızı",
    "control.speed_normal": "{rate}x  (normal)",
    "control.speed_reset": "1.0x'e sıfırla",
    "control.audio": "Ses parçaları",
    "control.audio_with": "Ses: {label}",
    "control.subtitles": "Altyazılar",
    "control.subtitles_with": "Altyazılar: {label}",
    "control.subtitles_toggle": "Altyazılar  (açıp kapatmak için V)",
    "control.aspect": "En-boy oranı",
    "control.screenshot": "Ekran görüntüsü  (S)",
    "control.info": "Yayın bilgileri",
    "control.fullscreen": "Tam ekran  (F)",
    "control.exit_fullscreen": "Tam ekrandan çık  (F)",
    "control.live": "CANLI",
    "control.no_audio_tracks": "Ses parçası yok",
    "control.track_n": "Parça {id}",
    "control.track_language_suffix": "  ({language})",

    # -- Aspect ratio ------------------------------------------------------------------
    "aspect.auto": "Varsayılan (kaynak)",
    "aspect.stretch": "Doldurmak için uzat",
    "aspect.crop": "Doldurmak için kırp",

    # -- Status bar --------------------------------------------------------------------
    "status.idle": "Hazır",
    "status.opening": "Açılıyor…",
    "status.buffering": "Arabelleğe alınıyor…",
    "status.playing": "Oynatılıyor",
    "status.paused": "Duraklatıldı",
    "status.reconnecting": "Yeniden bağlanılıyor…",
    "status.stopped": "Durduruldu",
    "status.ended": "Tamamlandı",
    "status.error": "Hata",
    "status.subtitles_off": "Altyazılar: kapalı",
    "status.subtitles_with": "Altyazılar: {label}",
    "status.subtitles_delay_suffix": "  ({delay})",
    "status.rtl": "Sağdan sola",
    "status.live": "CANLI",

    # -- Stream information panel ------------------------------------------------------
    "info.section": "Yayın bilgileri",
    "info.group.media": "Ortam",
    "info.group.video": "Görüntü",
    "info.group.audio": "Ses",
    "info.group.subtitles": "Altyazılar",
    "info.group.playback": "Oynatma",
    "info.field.title": "Başlık",
    "info.field.transport": "Taşıma",
    "info.field.url": "Adres",
    "info.field.duration": "Süre",
    "info.field.live": "Canlı",
    "info.field.seekable": "Atlanabilir",
    "info.field.resolution": "Çözünürlük",
    "info.field.frame_rate": "Kare hızı",
    "info.field.codec": "Kodlayıcı",
    "info.field.aspect": "Oran",
    "info.field.hardware_decoding": "Donanım kod çözme",
    "info.field.channels": "Kanallar",
    "info.field.sample_rate": "Örnekleme hızı",
    "info.field.volume": "Ses düzeyi",
    "info.field.tracks": "Parçalar",
    "info.field.active": "Etkin",
    "info.field.delay": "Gecikme",
    "info.field.rtl": "Sağdan sola",
    "info.field.state": "Durum",
    "info.field.bitrate": "Bit hızı",
    "info.field.position": "Konum",
    "info.field.speed": "Hız",
    "info.field.dropped_frames": "Düşürülen kareler",
    "info.yes": "Evet",
    "info.no": "Hayır",
    "info.off": "Kapalı",
    "info.muted_suffix": " (sessiz)",
    "info.channels_value": "{count} kanal",
    "info.sample_rate_value": "{value} kHz",

    # -- Notifications -----------------------------------------------------------------
    "toast.success": "Başarılı",
    "toast.warning": "Uyarı",
    "toast.error": "Hata",

    # -- Main-window messages ----------------------------------------------------------
    "message.connecting": "Bağlanıyor…",
    "message.buffering": "Arabelleğe alınıyor…",
    "message.playback_error_status": "Oynatma hatası. Ayrıntılar durum çubuğunda.",
    "message.playback_finished": "Oynatma tamamlandı.",
    "message.playlist_start": "Oynatma listesinin başındasınız.",
    "message.playlist_end": "Oynatma listesinin sonuna geldiniz.",
    "message.nothing_to_retry": "Yeniden denenecek bir şey yok — önce bir adres girin.",
    "message.screenshot_saved": "Ekran görüntüsü {name} konumuna kaydedildi",
    "message.screenshot_failed": "Ekran görüntüsü alınamadı. Video oynatılıyor mu?",
    "message.snapshot_saved": "Görüntü kaydedildi: {name}",
    "message.subtitle_style": "Altyazı stili: {label}",
    "message.subtitle_style_failed": "Altyazı stili uygulanamadı.",
    "message.load_stream_first": "Altyazı eklemeden önce bir yayın yükleyin.",
    "message.subtitle_load_failed": "Altyazı yüklenemedi: {error}",
    "message.settings_saved": "Ayarlar kaydedildi.",
    "message.settings_failed": "Ayarlar kaydedilemedi: {error}",
    "message.audio_track": "Ses parçası: {label}",
    "message.language_changed": "Arayüz dili: {language}",
    "message.stream_offline": "Bu yayın kalıcı olarak çevrimdışı görünüyor.",
    "message.unable_to_play": "Yayın oynatılamıyor.",

    # -- File dialogs ------------------------------------------------------------------
    "dialog.open_media.title": "Ortam Dosyası Aç",
    "dialog.open_media.filter": (
        "Ortam dosyaları (*.mkv *.mp4 *.avi *.mov *.ts *.m3u8 *.mpd);;Tüm dosyalar (*)"
    ),
    "dialog.load_subtitle.title": "Altyazı Yükle",
    "dialog.load_subtitle.filter": (
        "Altyazı dosyaları (*.srt *.ass *.ssa *.vtt *.sub);;Tüm dosyalar (*)"
    ),

    # -- Error dialog ------------------------------------------------------------------
    "error_dialog.title": "Yayın oynatılamıyor",
    "error_dialog.reasons_title": "Olası nedenler:",
    "error_dialog.reason.url": "Adres geçersiz veya eksik",
    "error_dialog.reason.network": "Ağ kullanılamıyor",
    "error_dialog.reason.offline": "Yayın çevrimdışı veya erişilemez durumda",
    "error_dialog.reason.format": "Bu biçim bu sistem tarafından desteklenmiyor",
    "error_dialog.show_details": "Teknik ayrıntıları göster",
    "error_dialog.hide_details": "Teknik ayrıntıları gizle",
    "error_dialog.retry": "Yeniden dene",
    "error_dialog.copy": "Hata ayrıntılarını kopyala",
    "error_dialog.copied": "Kopyalandı ✓",
    "dialog.cancel": "İptal",
    "dialog.close": "Kapat",
    "error_dialog.clipboard_separator": "--- teknik ayrıntılar ---",

    # -- About dialog ------------------------------------------------------------------
    "about.title": "{name} Hakkında",
    "about.version": "Sürüm {version}",
    "about.tagline": "PySide6 ve libVLC üzerine kurulu modüler bir canlı yayın oynatıcısı.",
    "about.section.application": "Uygulama",
    "about.section.engine": "Çoklu ortam motoru",
    "about.section.environment": "Ortam",
    "about.section.storage": "Depolama",
    "about.section.diagnostics": "Tanılama",
    "about.row.name": "Ad",
    "about.row.version": "Sürüm",
    "about.row.interface": "Arayüz",
    "about.row.architecture": "Mimari",
    "about.row.backend": "Oynatma motoru",
    "about.row.engine_version": "Motor sürümü",
    "about.row.library": "Kitaplık",
    "about.row.plugins": "Eklentiler",
    "about.row.python_vlc": "python-vlc",
    "about.row.hardware_decoding": "Donanım kod çözme",
    "about.row.available": "Kullanılabilir",
    "about.row.python": "Python",
    "about.row.executable": "Yürütülebilir dosya",
    "about.row.os": "İşletim sistemi",
    "about.row.qt_platform": "Qt platformu",
    "about.row.events_recorded": "Kaydedilen olaylar",
    "about.row.warnings": "Uyarılar",
    "about.row.errors": "Hatalar",
    "about.row.crashes": "Çökmeler",
    "about.interface_value": "PySide6 (Qt 6)",
    "about.architecture_value": "Modüler: motor, altyazılar, servisler ve arayüz birbirinden bağımsız",
    "about.not_detected": "algılanamadı",
    "about.not_found": "bulunamadı",
    "about.unknown": "bilinmiyor",
    "about.note": (
        "Altyazılar bizzat libVLC tarafından çizilir (ASS/SSA için libass, metin biçimleri "
        "için FreeType); bu sayede atlama, tam ekran geçişleri ve donanım hızlandırmalı "
        "oynatma sırasında doğru kalırlar."
    ),
    "about.open_logs": "Günlük klasörünü aç",

    # -- Settings chrome ---------------------------------------------------------------
    "settings.title": "Ayarlar",
    "settings.subtitle": "Değişiklikler «Uygula» düğmesine bastıktan sonra hemen geçerli olur",
    "settings.restore_defaults": "Varsayılanlara dön",
    "settings.apply": "Uygula",
    "settings.export_dialog_title": "Tanılamayı dışa aktar",

    "settings.page.playback": "Oynatma",
    "settings.page.subtitles": "Altyazılar",
    "settings.page.interface": "Arayüz",
    "settings.page.network": "Ağ",
    "settings.page.advanced": "Gelişmiş",

    # -- Playback page -----------------------------------------------------------------
    "settings.playback.description": (
        "Oynatıcının yayınları nasıl açtığı, sürdürdüğü ve kod çözücüye veri aktardığı."
    ),
    "settings.group.audio": "Ses",
    "settings.group.behaviour": "Davranış",
    "settings.group.video_decoding": "Görüntü ve kod çözme",
    "settings.group.buffering": "Arabellekleme",
    "settings.playback.volume": "Varsayılan ses düzeyi",
    "settings.playback.muted": "Sessiz başlat",
    "settings.playback.autoplay": "Hemen oynatmaya başla",
    "settings.playback.seek_step": "Atlama adımı",
    "settings.playback.seek_step_long": "Uzun atlama adımı",
    "settings.playback.loop_single": "Geçerli yayını yinele",
    "settings.playback.hardware_acceleration": "Donanım kod çözme",
    "settings.playback.hwaccel.auto": "Otomatik (önerilir)",
    "settings.playback.hwaccel.disabled": "Kapalı (yazılım)",
    "settings.playback.hardware_acceleration_hint": (
        "Donanım kod çözme işlemci kullanımını azaltır; görüntü bozulursa kapatın."
    ),
    "settings.playback.drop_late_frames": "Geciken kareleri düşür",
    "settings.playback.network_caching": "Ağ arabelleği",
    "settings.playback.network_caching_hint": (
        "Büyük değerler kararsız bağlantılardaki dalgalanmayı emer, karşılığında gecikme artar."
    ),
    "settings.playback.file_caching": "Dosya arabelleği",
    "settings.playback.low_latency": "Düşük gecikme kipi",
    "settings.playback.low_latency_hint": (
        "Canlı kaynaklarda gecikmeyi en aza indirir; zayıf bağlantıda takılmaya yol açabilir."
    ),

    # -- Subtitles page ----------------------------------------------------------------
    "settings.subtitles.description": (
        "Altyazıları libVLC'nin kendisi çizer; bu sayede atlama, tam ekran ve donanım "
        "hızlandırmalı oynatma sırasında bozulmazlar."
    ),
    "settings.group.style": "Stil",
    "settings.group.rtl": "Sağdan sola (Farsça, Arapça, İbranice)",
    "settings.subtitles.enabled": "Altyazıları etkinleştir",
    "settings.subtitles.auto_load": "Altyazı dosyalarını otomatik yükle",
    "settings.subtitles.auto_load_hint": "Yerel videonun yanındaki movie.fa.srt gibi dosyaları bulur.",
    "settings.subtitles.preferred": "Tercih edilen diller",
    "settings.subtitles.preferred_hint": (
        "Virgülle ayrılmış kodlar, öncelik sırasına göre. Varsayılan parçayı seçmek için kullanılır."
    ),
    "settings.subtitles.forced_only": "Zorunlu altyazıları yeğle",
    "settings.subtitles.scan_depth": "Alt klasörlerde ara",
    "settings.subtitles.preset": "Hazır ayar",
    "settings.subtitles.custom": "Özel",
    "settings.subtitles.font_family": "Yazı tipi",
    "settings.subtitles.font_size": "Yazı boyutu",
    "settings.subtitles.font_weight": "Yazı kalınlığı",
    "settings.subtitles.weight.bold": "Kalın",
    "settings.subtitles.weight.normal": "Normal",
    "settings.subtitles.text_color": "Metin rengi",
    "settings.subtitles.outline_color": "Dış çizgi rengi",
    "settings.subtitles.outline_thickness": "Dış çizgi kalınlığı",
    "settings.subtitles.shadow_thickness": "Gölge kalınlığı",
    "settings.subtitles.background_enabled": "Arka plan kutusu",
    "settings.subtitles.background_color": "Kutu rengi",
    "settings.subtitles.background_opacity": "Kutu saydamlığı",
    "settings.subtitles.alignment": "Konum",
    "settings.subtitles.alignment.bottom": "Alt (sinema)",
    "settings.subtitles.alignment.middle": "Orta",
    "settings.subtitles.alignment.top": "Üst",
    "settings.subtitles.alignment_hint": (
        "Alt dışındaki konumlar, tam yerleşim için oluşturulan bir ASS dosyası kullanır."
    ),
    "settings.subtitles.margin_vertical": "Dikey kenar boşluğu",
    "settings.subtitles.margin_horizontal": "Yatay kenar boşluğu",
    "settings.subtitles.rtl_hint": (
        "Resmî libVLC sürümleri Arap alfabesini zaten doğru biçimlendirir ve yeniden sıralar. "
        "Aşağıdaki seçenekler bu desteği olmayan sürümler içindir; güncel bir sürümde "
        "etkinleştirmek metni iki kez işler."
    ),
    "settings.subtitles.rtl_autodetect": "Sağdan sola metni algıla",
    "settings.subtitles.rtl_autodetect_hint": (
        "Ayrıca Arapça benzeri harfleri Farsça biçimlerine dönüştürür."
    ),
    "settings.subtitles.arabic_shaping": "Arapça harf biçimlendirmesini uygula",
    "settings.subtitles.arabic_shaping_hint": (
        "Harfleri bağlamsal biçimlerine birleştirir. Yalnızca HarfBuzz yoksa gerekir."
    ),
    "settings.subtitles.force_rtl": "Sağdan sola sıralamayı zorla",
    "settings.subtitles.force_rtl_hint": (
        "Metni çizim için yeniden sıralar. Yalnızca FriBidi yoksa gerekir."
    ),

    # -- Interface page ----------------------------------------------------------------
    "settings.interface.description": "Görünüm ve pencerenin kendi davranışı.",
    "settings.group.appearance": "Görünüm",
    "settings.group.layout": "Yerleşim",
    "settings.group.notifications": "Bildirimler",
    "settings.ui.theme": "Tema",
    "settings.ui.accent_color": "Vurgu rengi",
    "settings.ui.animate_transitions": "Geçişleri canlandır",
    "settings.ui.animate_transitions_hint": (
        "Daha çevik bir his veya uzak masaüstü oturumu için kapatın."
    ),
    "settings.ui.language": "Dil",
    "settings.ui.language_hint": "Açık olan her pencerede hemen uygulanır.",
    "settings.ui.show_status_bar": "Durum çubuğunu göster",
    "settings.ui.remember_window_geometry": "Pencere boyutunu hatırla",
    "settings.ui.control_bar_auto_hide": "Tam ekranda denetimleri şu süre sonra gizle",
    "settings.ui.control_bar_auto_hide_hint": "0 değeri denetimleri sürekli görünür tutar.",
    "settings.ui.show_toasts": "Bildirimleri göster",
    "settings.ui.toast_duration": "Bildirim süresi",
    "settings.ui.remember_last_url": "Son adresi hatırla",
    "settings.ui.osd_on_seek": "Atlamada süreyi göster",
    "settings.ui.confirm_on_exit": "Oynatma sırasında kapatmadan önce onayla",

    # -- Network page ------------------------------------------------------------------
    "settings.network.description": "Oynatıcının güvenilmez bir bağlantıdaki davranışı.",
    "settings.group.reconnection": "Otomatik yeniden bağlanma",
    "settings.group.stall_detection": "Takılma algılama",
    "settings.group.http": "HTTP",
    "settings.network.auto_reconnect": "Otomatik yeniden bağlan",
    "settings.network.max_attempts": "En fazla deneme",
    "settings.network.initial_delay": "İlk deneme gecikmesi",
    "settings.network.backoff_factor": "Artış çarpanı",
    "settings.network.backoff_factor_hint": "Her deneme bir öncekinden bu kadar fazla bekler.",
    "settings.network.max_delay": "En fazla deneme gecikmesi",
    "settings.network.watchdog_interval": "Denetleme aralığı",
    "settings.network.stall_threshold": "Şu süreden sonra takılmış say",
    "settings.network.stall_threshold_hint": (
        "Bu süre boyunca ilerlemeyen yayın yeniden bağlanır."
    ),
    "settings.network.timeout": "Bağlantı zaman aşımı",
    "settings.network.user_agent": "Kullanıcı aracısı",
    "settings.network.referrer": "HTTP yönlendiren",
    "settings.network.referrer_hint": "Bazı CDN'ler belirli bir yönlendiren ister.",
    "settings.network.referrer_placeholder": "İsteğe bağlı",
    "settings.export_filter": "Metin dosyaları (*.txt)",
    "settings.network.proxy": "Vekil sunucu",
    "settings.network.verify_ssl": "TLS sertifikalarını doğrula",
    "settings.playback.rtsp_transport": "RTSP taşıma",
    "settings.rtsp.auto": "Otomatik",
    "settings.rtsp.tcp": "TCP",
    "settings.rtsp.udp": "UDP",
    "settings.rtsp_transport_hint": "TCP güvenlik duvarlarından daha güvenilir geçer; UDP daha düşük gecikmelidir.",

    # -- Advanced page -----------------------------------------------------------------
    "settings.advanced.description": "Günlükleme, depolanan veriler ve tanılama araçları.",
    "settings.group.logging": "Günlükleme",
    "settings.group.storage": "Depolama",
    "settings.group.diagnostics": "Tanılama",
    "settings.logging.level": "Günlük düzeyi",
    "settings.logging.console": "Konsola günlükle",
    "settings.logging.file": "Dosyaya günlükle",
    "settings.logging.capture_vlc_logs": "libVLC iletilerini dahil et",
    "settings.logging.rotation": "Şu boyutta döndür",
    "settings.logging.retention": "Saklanacak dosya sayısı",
    "settings.clear_cache": "Altyazı önbelleğini temizle",
    "settings.open_data_folder": "Veri klasörünü aç",
    "settings.export_diagnostics": "Tanılamayı dışa aktar",
    "settings.cache_summary": "Altyazı önbelleği: {cache}\nVeri klasörü: {folder}",
    "settings.cache_cleared": "Oluşturulmuş altyazı dosyaları silindi: {count}",
    "settings.diagnostics_summary": (
        "Olaylar: {total}  ·  Uyarılar: {warnings}  ·  Hatalar: {errors}  ·  Çökmeler: {crashes}"
    ),
    "settings.diagnostics_exported": "Günlük kayıtları dışa aktarıldı: {count} → {name}",
    "settings.cache_files": "Dosyalar: {files} — {size} MiB",

    # -- Enum-derived labels -----------------------------------------------------------
    "log_level.trace": "İzleme",
    "log_level.debug": "Hata ayıklama",
    "log_level.info": "Bilgi",
    "log_level.success": "Başarılı",
    "log_level.warning": "Uyarı",
    "log_level.error": "Hata",
    "log_level.critical": "Kritik",
    "theme.dark": "Koyu",
    "theme.light": "Açık",
    "theme.midnight": "Gece yarısı",

    # -- Subtitle menu -----------------------------------------------------------------
    "subtitle_menu.no_tracks": "Altyazı parçası bulunamadı",
    "subtitle_menu.disable": "Kapat",
    "subtitle_menu.synchronisation": "Eşitleme: {delay}",
    "subtitle_menu.back": "−{step} sn   (H)",
    "subtitle_menu.forward": "+{step} sn   (G)",
    "subtitle_menu.coarse": "Kaba ayar",
    "subtitle_menu.coarse_back": "−{step} sn",
    "subtitle_menu.coarse_forward": "+{step} sn",
    "subtitle_menu.reset_sync": "Eşitlemeyi sıfırla",
    "subtitle_menu.style": "Altyazı stili",
    "subtitle_menu.settings": "Altyazı ayarları…",
    "subtitle_menu.load_file": "Altyazı dosyası yükle…",
    "subtitle_menu.load_file_tooltip": (
        "Geçerli yayına bir .srt, .ass, .ssa, .vtt veya .sub dosyası ekleyin"
    ),

    # -- Style presets -----------------------------------------------------------------
    "preset.cinema": "Sinema (siyah çerçeveli beyaz)",
    "preset.broadcast": "Yayın (kalın çerçeve, gölge)",
    "preset.minimal": "Yalın (ince çerçeve, gölgesiz)",
    "preset.high_contrast": "Yüksek karşıtlık (siyah üzerine sarı)",
    "preset.accessibility": "Erişilebilirlik (büyük, kutulu)",
    "preset.karaoke": "Karaoke (kalın, doygun)",

    # -- Stream kinds ------------------------------------------------------------------
    "stream_kind.hls": "HLS (m3u8)",
    "stream_kind.dash": "MPEG-DASH",
    "stream_kind.rtsp": "RTSP",
    "stream_kind.rtmp": "RTMP",
    "stream_kind.mms": "MMS",
    "stream_kind.http": "HTTP",
    "stream_kind.udp": "UDP/RTP",
    "stream_kind.local_file": "Yerel dosya",
    "stream_kind.unknown": "Bilinmiyor",

    # -- Track labels ------------------------------------------------------------------
    "track.n": "Parça {id}",
    "track.external": "· harici",
    "track.audio_mono": "tek kanal",
    "track.audio_stereo": "stereo",
    "track.audio_channels": "{count} kanal",
    "track.video_audio_subtitle_summary": (
        "{video} görüntü · {audio} ses · {subtitles} altyazı"
    ),
    "track.summary_external": " ({count} harici)",

    # -- Subtitle notices --------------------------------------------------------------
    "subtitle.notice.track_failed": "Altyazı parçası değiştirilemedi.",
    "subtitle.notice.selected": "Altyazılar: {label}",
    "subtitle.notice.disabled": "Altyazılar kapatıldı",
    "subtitle.notice.file_missing": "Altyazı dosyası bulunamadı: {name}",
    "subtitle.notice.read_failed": "Altyazı dosyası okunamadı: {name}",
    "subtitle.notice.no_usable": "{name} içinde kullanılabilir altyazı yok",
    "subtitle.notice.vlc_rejected": "libVLC {name} dosyasını yükleyemedi",
    "subtitle.notice.loaded": "Altyazı yüklendi: {name}",
    "subtitle.notice.converted": " ({encoding} biçiminden dönüştürüldü)",
    "subtitle.notice.styled": " · stillendirildi",
    "subtitle.notice.delay": "Altyazı gecikmesi {delay}",
    "subtitle.notice.delay_reset": "Altyazı gecikmesi 0.0 sn'ye sıfırlandı",
    "subtitle.active.off": "Kapalı",

    # -- Watchdog notices --------------------------------------------------------------
    "watchdog.reconnect_failed": "{count} denemeden sonra yeniden bağlanılamadı.",
    "watchdog.reconnecting": "Yeniden bağlanılıyor… deneme {attempt}/{total}",
    "watchdog.reconnected": "Yeniden bağlanıldı — oynatma sürüyor",

    # -- Playback errors ---------------------------------------------------------------
    "error.no_url": "Yayın adresi girilmedi.",
    "error.media_create": "{uri} için ortam öğesi oluşturulamadı.",
    "error.play_refused": "libVLC oynatmayı başlatmayı reddetti.",
    "error.screenshot_capture": "Ekran görüntüsü alınamadı.",
    "error.screenshot_detail": "Görüntü çıkışı henüz hazır olmayabilir.",
    "error.select_audio_track": "Ses parçası {id} seçilemedi.",
    "error.select_subtitle_track": "Altyazı parçası {id} seçilemedi.",
    "error.subtitle_file_missing": "Altyazı dosyası bulunamadı: {path}",
    "error.subtitle_path_invalid": "Geçersiz altyazı yolu: {path}",
    "error.subtitle_rejected": "libVLC harici altyazı dosyasını reddetti.",
    "error.stream_failed": "Yayın oynatılamadı.",
    "error.could_not_play": "{uri} oynatılamadı",
    "error.stream_failed_detail": (
        "Sunucu bağlantıyı reddetti, adres geçersiz ya da yayın biçimi desteklenmiyor."
    ),
    "error.media_failed_detail": "Ortam açılamadı.",
    "error.track_failed_detail": "Parça işlemi tamamlanamadı.",
    "error.unsupported_detail": "Bu işlem geçerli oynatma motoru tarafından desteklenmiyor.",

    # -- Resume playback ("continue watching?") -----------------------------------------
    "resume.title": "İzlemeye devam edilsin mi?",
    "resume.subtitle": "{time} konumundan devam et",
    "resume.continue": "Devam et",
    "resume.restart": "Baştan başlat",
    "resume.continue_tooltip": "Kaldığınız yerden devam edin",
    "resume.restart_tooltip": "Bu videoyu baştan oynat",
}
