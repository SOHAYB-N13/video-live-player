"""Audit a packaged LiveStreamer build for the files it actually needs at runtime.

Run against the PyInstaller output *and* against an installed copy::

    python tools/audit_bundle.py dist/LiveStreamer
    python tools/audit_bundle.py "C:/Program Files/LiveStreamer"

The point of this script is that "the EXE launched" proves almost nothing about a
multimedia application.  A missing ``libgnutls_plugin.dll`` leaves a player that opens
local files perfectly and cannot reach an HTTPS stream; a missing
``libfreetype_plugin.dll`` leaves one that plays video with no subtitles at all.  Neither
shows up as a load error.  So every entry below is a file whose absence has a specific,
observed symptom, and the script names the symptom when it is missing.

Two structural facts about a PyInstaller 6 one-directory build shape what is checked:

* everything except the executable lives in ``_internal/``, which is also what
  ``sys._MEIPASS`` points at — so ``bundle_root()/vlc`` is ``_internal/vlc``;
* **pure Python modules are not on disk at all.**  They are compiled into the ``PYZ``
  archive embedded in ``LiveStreamer.exe``, so "is the package there?" has to be answered by
  reading that archive rather than by looking for ``.pyc`` files.  That matters here because
  the language catalogs are loaded with ``importlib.import_module`` and are the one part of
  the application that static analysis cannot see: a build that dropped them would still
  start, and would fall back to English for every user.

Exit status is 0 when every required file is present and 1 otherwise, so the build script
can fail a release instead of shipping a subtly broken one.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

#: ``(relative path, why it is required)`` — exact paths.
REQUIRED: tuple[tuple[str, str], ...] = (
    # -- The executable and the Python payload ------------------------------------------
    ("LiveStreamer.exe", "the application itself"),
    ("_internal/base_library.zip", "the frozen standard library"),
    ("_internal/_ctypes.pyd", "ctypes, which is how libVLC is bound"),
    ("_internal/_sqlite3.pyd", "SQLite: playback history and Resume Playback"),
    ("_internal/sqlite3.dll", "the SQLite native library"),
    ("_internal/unicodedata.pyd", "Unicode data: Persian and Arabic text handling"),
    ("_internal/_socket.pyd", "sockets: network media"),
    ("_internal/_ssl.pyd", "TLS for HTTPS streams"),
    ("_internal/select.pyd", "the selector used by the network stack"),
    ("_internal/LiveStreamer/ui/themes/base.qss", "the stylesheet template (a data file)"),
    # -- Qt -----------------------------------------------------------------------------
    ("_internal/PySide6/Qt6Core.dll", "Qt core"),
    ("_internal/PySide6/Qt6Gui.dll", "Qt GUI"),
    ("_internal/PySide6/Qt6Widgets.dll", "Qt widgets"),
    ("_internal/PySide6/plugins/platforms/qwindows.dll", "the Windows Qt platform plugin"),
    ("_internal/PySide6/plugins/styles/qmodernwindowsstyle.dll", "native window styling"),
    ("_internal/PySide6/plugins/imageformats/qico.dll", "icon decoding"),
    ("_internal/PySide6/plugins/iconengines/qsvgicon.dll", "SVG icon engine"),
    # -- libVLC itself ------------------------------------------------------------------
    ("_internal/vlc/libvlc.dll", "the libVLC API"),
    ("_internal/vlc/libvlccore.dll", "the libVLC engine"),
    ("_internal/vlc/plugins/plugins.dat", "the libVLC plugin cache"),
    # -- Access / network: without these the real test URL cannot be opened --------------
    ("_internal/vlc/plugins/access/libhttp_plugin.dll", "HTTP transport"),
    ("_internal/vlc/plugins/access/libhttps_plugin.dll", "HTTPS transport"),
    ("_internal/vlc/plugins/access/libtcp_plugin.dll", "raw TCP transport"),
    ("_internal/vlc/plugins/access/libfilesystem_plugin.dll", "local file playback"),
    (
        "_internal/vlc/plugins/misc/libgnutls_plugin.dll",
        "TLS: an HTTPS stream fails to open without it",
    ),
    ("_internal/vlc/plugins/misc/libxml_plugin.dll", "XML parsing for playlists and metadata"),
    ("_internal/vlc/plugins/stream_filter/libprefetch_plugin.dll", "read-ahead on a network stream"),
    ("_internal/vlc/plugins/stream_filter/libcache_read_plugin.dll", "the read cache"),
    # -- Demuxers: the real test file is Matroska ---------------------------------------
    ("_internal/vlc/plugins/demux/libmkv_plugin.dll", "Matroska (.mkv) demuxing"),
    ("_internal/vlc/plugins/demux/libmp4_plugin.dll", "MP4 demuxing"),
    ("_internal/vlc/plugins/demux/libadaptive_plugin.dll", "HLS / DASH streaming"),
    ("_internal/vlc/plugins/demux/libts_plugin.dll", "MPEG-TS demuxing"),
    ("_internal/vlc/plugins/demux/libes_plugin.dll", "raw elementary streams"),
    # -- Decoders -----------------------------------------------------------------------
    ("_internal/vlc/plugins/codec/libavcodec_plugin.dll", "H.264 / HEVC / AAC decoding"),
    ("_internal/vlc/plugins/codec/libdav1d_plugin.dll", "AV1 decoding"),
    ("_internal/vlc/plugins/codec/libfaad_plugin.dll", "AAC audio decoding"),
    ("_internal/vlc/plugins/codec/libflac_plugin.dll", "FLAC audio decoding"),
    ("_internal/vlc/plugins/codec/libmpg123_plugin.dll", "MPEG audio decoding"),
    ("_internal/vlc/plugins/codec/libvorbis_plugin.dll", "Vorbis audio decoding"),
    ("_internal/vlc/plugins/codec/libdxva2_plugin.dll", "DXVA2 hardware decoding"),
    ("_internal/vlc/plugins/codec/libd3d11va_plugin.dll", "D3D11 hardware decoding"),
    ("_internal/vlc/plugins/d3d11/libdirect3d11_filters_plugin.dll", "D3D11 video filters"),
    ("_internal/vlc/plugins/d3d9/libdirect3d9_filters_plugin.dll", "D3D9 video filters"),
    ("_internal/vlc/plugins/video_chroma/libi420_rgb_plugin.dll", "YUV to RGB conversion"),
    ("_internal/vlc/plugins/video_chroma/libi420_nv12_plugin.dll", "YUV to NV12 conversion"),
    ("_internal/vlc/plugins/packetizer/libpacketizer_h264_plugin.dll", "H.264 packetising"),
    ("_internal/vlc/plugins/packetizer/libpacketizer_hevc_plugin.dll", "HEVC packetising"),
    ("_internal/vlc/plugins/packetizer/libpacketizer_mpeg4audio_plugin.dll", "AAC packetising"),
    # -- Subtitles: the entire subtitle feature lives in these files --------------------
    # ``liblibass_plugin.dll`` really is spelled that way: VLC's module is named ``libass``
    # and the file name is ``lib`` + module + ``_plugin.dll``.
    ("_internal/vlc/plugins/codec/liblibass_plugin.dll", "ASS / SSA rendering"),
    ("_internal/vlc/plugins/codec/libsubsdec_plugin.dll", "SubRip / SSA / WebVTT decoding"),
    ("_internal/vlc/plugins/codec/libwebvtt_plugin.dll", "WebVTT decoding"),
    ("_internal/vlc/plugins/codec/libaribsub_plugin.dll", "ARIB subtitle decoding"),
    (
        "_internal/vlc/plugins/text_renderer/libfreetype_plugin.dll",
        "embedded subtitle rendering: without it no subtitle is ever drawn",
    ),
    ("_internal/vlc/plugins/spu/libsubsdelay_plugin.dll", "subtitle delay and synchronisation"),
    ("_internal/vlc/plugins/demux/libsubtitle_plugin.dll", "external .srt/.ass/.sub files"),
    # -- Output -------------------------------------------------------------------------
    ("_internal/vlc/plugins/audio_output/libdirectsound_plugin.dll", "DirectSound audio output"),
    ("_internal/vlc/plugins/audio_output/libmmdevice_plugin.dll", "WASAPI audio output"),
    ("_internal/vlc/plugins/audio_output/libwaveout_plugin.dll", "waveOut audio output"),
    ("_internal/vlc/plugins/video_output/libdirect3d11_plugin.dll", "Direct3D 11 video output"),
    ("_internal/vlc/plugins/video_output/libdirectdraw_plugin.dll", "DirectDraw video output"),
    ("_internal/vlc/plugins/video_output/libwingdi_plugin.dll", "GDI video output fallback"),
    ("_internal/vlc/plugins/audio_filter/libscaletempo_plugin.dll", "playback speed without pitch shift"),
    ("_internal/vlc/plugins/audio_filter/libequalizer_plugin.dll", "the equalizer presets in Settings"),
    ("_internal/vlc/plugins/audio_mixer/libfloat_mixer_plugin.dll", "audio mixing"),
    ("_internal/vlc/plugins/audio_mixer/libinteger_mixer_plugin.dll", "audio mixing (integer)"),
    # -- lua ----------------------------------------------------------------------------
    ("_internal/vlc/plugins/lua/liblua_plugin.dll", "Lua playlist and metadata scripts"),
    ("_internal/vlc/lua/modules/common.luac", "Lua runtime helpers"),
)

#: ``(glob relative to the bundle root, why it is required)``.
#:
#: Used where the file name carries the Python ABI tag or an ABI-versioned DLL name, which
#: changes with the interpreter version and must not be pinned to today's.
REQUIRED_GLOBS: tuple[tuple[str, str], ...] = (
    ("_internal/python3*.dll", "the bundled CPython runtime (no system Python is used)"),
    ("_internal/pydantic_core/_pydantic_core*.pyd", "settings validation"),
    ("_internal/shiboken6/*.pyd", "the Qt binding runtime"),
)

#: Modules that must be inside the executable's embedded ``PYZ`` archive.
#:
#: The language catalogs are the reason this check exists at all: they are reached through
#: ``importlib.import_module(f"LiveStreamer.i18n.locales.{code}")``, so a build that lost
#: them would start normally and silently serve English to a Persian user.
PYZ_MODULES: tuple[str, ...] = (
    "LiveStreamer",
    "LiveStreamer.app.application",
    "LiveStreamer.app.paths",
    "LiveStreamer.player.vlc_backend",
    "LiveStreamer.ui.main_window",
    "LiveStreamer.ui.themes.theme_manager",
    "LiveStreamer.i18n.catalog",
    "LiveStreamer.services.resume_service",
    "LiveStreamer.database.database",
    # Third-party runtime dependencies, all pure-Python modules and therefore inside the
    # archive rather than on disk.
    "pydantic",
    "pydantic.main",
    "typing_extensions",
    # python-vlc: imported lazily inside a function, so only an explicit hidden import
    # gets it into the archive.
    "vlc",
)

#: Language catalogs, imported dynamically.
LANGUAGES: tuple[str, ...] = ("en", "fa", "ar", "tr", "de", "fr", "es", "ru")


@dataclass
class Result:
    missing: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, object] = field(default_factory=dict)


def _pyz_module_names(exe: Path) -> set[str] | None:
    """Names of the modules compiled into *exe*'s embedded ``PYZ`` archive.

    Returns ``None`` when the archive cannot be read, which is treated as a failure by the
    caller rather than silently skipped: an unreadable archive is exactly the state in which
    the "is the package inside?" question cannot be answered.
    """
    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError:  # pragma: no cover - the build environment always has it
        return None
    try:
        archive = CArchiveReader(str(exe))
        pyz = archive.open_embedded_archive("PYZ.pyz")
        return set(pyz.toc)
    except Exception:  # noqa: BLE001 - any read failure means "cannot verify"
        return None


def audit(root: Path) -> Result:
    result = Result()

    for rel, why in REQUIRED:
        if not (root / rel).is_file():
            result.missing.append((rel, why))

    for pattern, why in REQUIRED_GLOBS:
        if not list(root.glob(pattern)):
            result.missing.append((pattern, why))

    exe = root / "LiveStreamer.exe"
    if exe.is_file():
        modules = _pyz_module_names(exe)
        if modules is None:
            result.missing.append(
                ("LiveStreamer.exe!PYZ", "the embedded module archive could not be read")
            )
        else:
            result.stats["pyz_modules"] = len(modules)
            for name in PYZ_MODULES:
                if name not in modules:
                    result.missing.append((f"PYZ:{name}", "an application module"))
            for code in LANGUAGES:
                if f"LiveStreamer.i18n.locales.{code}" not in modules:
                    result.missing.append(
                        (f"PYZ:LiveStreamer.i18n.locales.{code}", f"the {code} language catalog")
                    )

    plugins = root / "_internal/vlc/plugins"
    plugin_dlls = sorted(plugins.rglob("*.dll")) if plugins.is_dir() else []
    result.stats["vlc_plugins"] = len(plugin_dlls)
    if plugin_dlls and len(plugin_dlls) < 300:
        result.warnings.append(
            f"only {len(plugin_dlls)} libVLC plugin modules are present; a complete VLC 3.x "
            "installation ships several hundred. Some format will not play."
        )
    result.stats["vlc_plugin_categories"] = (
        sorted({p.parent.name for p in plugin_dlls}) if plugin_dlls else []
    )

    lua_dir = root / "_internal/vlc/lua"
    result.stats["lua_scripts"] = (
        sum(1 for p in lua_dir.rglob("*") if p.is_file()) if lua_dir.is_dir() else 0
    )

    result.stats["exe_bytes"] = exe.stat().st_size if exe.is_file() else 0
    result.stats["total_bytes"] = sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
    if exe.is_file():
        result.stats["exe_version"] = _file_version(exe)

    # Source, build and test debris must never reach a release payload.
    for unwanted in ("main.py", "LiveStreamer.spec", "requirements.txt", "__pycache__", ".venv"):
        if (root / unwanted).exists():
            result.warnings.append(f"{unwanted} should not be part of a release payload")

    # A console subsystem flag would make a GUI launch flash a black window.
    if exe.is_file() and _is_console_subsystem(exe):
        result.warnings.append(
            "LiveStreamer.exe is built as a console application; a black window would flash "
            "on every launch"
        )

    return result


def _is_console_subsystem(exe: Path) -> bool:
    """Whether the PE header marks the executable as a console application."""
    try:
        import struct

        with exe.open("rb") as handle:
            handle.seek(0x3C)
            (pe_offset,) = struct.unpack("<I", handle.read(4))
            handle.seek(pe_offset + 4 + 20 + 68)
            (subsystem,) = struct.unpack("<H", handle.read(2))
        return subsystem == 3
    except Exception:  # noqa: BLE001 - a diagnostic must never break the build
        return False


def _file_version(exe: Path) -> str:
    """Read the executable's embedded version resource without loading the file."""
    try:
        import ctypes
        from ctypes import wintypes

        version_dll = ctypes.WinDLL("version")
        size = version_dll.GetFileVersionInfoSizeW(str(exe), None)
        if not size:
            return ""
        buffer = ctypes.create_string_buffer(size)
        if not version_dll.GetFileVersionInfoW(str(exe), 0, size, buffer):
            return ""
        pointer = ctypes.c_void_p()
        length = wintypes.UINT()
        if not version_dll.VerQueryValueW(
            buffer, "\\", ctypes.byref(pointer), ctypes.byref(length)
        ):
            return ""
        # VS_FIXEDFILEINFO: signature and struct version, then four 16-bit version fields.
        fields = ctypes.cast(pointer, ctypes.POINTER(wintypes.DWORD))
        ms, ls = fields[2], fields[3]
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    except Exception:  # noqa: BLE001 - a diagnostic must never break the build
        return ""


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2

    root = Path(argv[1]).expanduser().resolve()
    if not root.is_dir():
        print(f"not a directory: {root}")
        return 2

    result = audit(root)
    print(f"auditing {root}")
    print(f"  executable        : {result.stats.get('exe_bytes', 0):,} bytes")
    if result.stats.get("exe_version"):
        print(f"  file version      : {result.stats['exe_version']}")
    print(f"  total payload     : {result.stats.get('total_bytes', 0):,} bytes")
    print(f"  frozen modules    : {result.stats.get('pyz_modules', 0)}")
    print(
        f"  libVLC plugins    : {result.stats.get('vlc_plugins', 0)} modules in "
        f"{len(result.stats.get('vlc_plugin_categories', []))} categories"
    )
    print(f"  lua scripts       : {result.stats.get('lua_scripts', 0)}")
    print()

    for warning in result.warnings:
        print(f"  WARN  {warning}")
    for rel, why in result.missing:
        print(f"  MISS  {rel}  --  {why}")

    checks = len(REQUIRED) + len(REQUIRED_GLOBS) + len(PYZ_MODULES) + len(LANGUAGES)
    if result.missing:
        print(f"\nFAILED: {len(result.missing)} of {checks} required item(s) missing")
        return 1
    print(f"OK: all {checks} required items present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
