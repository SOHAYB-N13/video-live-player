# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build description for LiveStreamer.

Reproducible entry point::

    .venv\\Scripts\\python.exe -m PyInstaller --noconfirm LiveStreamer.spec

or, for the whole release (clean, icon, version resource, bundle, installer)::

    powershell -ExecutionPolicy Bypass -File build_windows.ps1

Two decisions in this file are load-bearing and should not be "simplified".

**One directory, not one file.**  The application is not a single executable plus a few
data files; it is an executable plus a complete libVLC distribution — two core DLLs and a
plugin tree of several hundred modules that libvlccore discovers *by path*.  A one-file
build would unpack all of that into a fresh temporary directory on every launch (adding
seconds of startup time for ~140 MB of plugins) and then have to delete it again, and any
antivirus that interferes with that extraction takes the player down with it.  A
one-directory build is also what an installer is for: the installer is the single-file
artefact, not the executable.

**The VLC payload is described as data.**  ``libvlc.dll`` and its plugins are loaded by
libVLC itself through ``LoadLibrary`` with an explicit path — never by the Python import
machinery — so they are declared as ``datas``, which is what they are.

Be aware that PyInstaller will reclassify them regardless: ``Analysis`` inspects every
collected file, moves anything that is really a PE image into ``binaries``, and then runs
its dependency scanner over the result.  The *destination paths* survive that
reclassification untouched, so the tree still lands exactly where libVLC looks for it.  The
one side effect worth handling is a second copy of ``libvlccore.dll`` appearing at the
bundle root; it is removed in ``COLLECT`` at the bottom of this file, with the reasoning.
"""

import os
import sys
from pathlib import Path

# --------------------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------------------
SPEC_DIR = Path(SPECPATH).resolve()          # the project directory (also the package dir)
PACKAGE_PARENT = SPEC_DIR.parent             # what `import LiveStreamer` resolves against

APP_NAME = "LiveStreamer"
ICON_PATH = SPEC_DIR / "resources" / "logo.ico"
VERSION_INFO = SPEC_DIR / "build" / "version_info.txt"
QSS_TEMPLATE = SPEC_DIR / "ui" / "themes" / "base.qss"


# --------------------------------------------------------------------------------------
# The bundled libVLC distribution
# --------------------------------------------------------------------------------------
def _find_vlc_dir() -> Path:
    """Locate a 64-bit VLC installation to bundle.

    ``LIVESTREAMER_VLC_DIR`` lets a build machine point at a specific installation;
    otherwise the standard install locations are probed.  Nothing here is hard-coded to a
    developer's machine, and a missing libVLC stops the build with an explanation rather
    than producing an executable that cannot play anything.
    """
    candidates = []
    override = os.environ.get("LIVESTREAMER_VLC_DIR")
    if override:
        candidates.append(Path(override))
    candidates += [
        Path(r"C:\Program Files\VideoLAN\VLC"),
        Path(r"C:\Program Files (x86)\VideoLAN\VLC"),
    ]
    program_files = os.environ.get("ProgramFiles")
    if program_files:
        candidates.append(Path(program_files) / "VideoLAN" / "VLC")
    for candidate in candidates:
        if (candidate / "libvlc.dll").is_file() and (candidate / "plugins").is_dir():
            return candidate
    raise SystemExit(
        "libVLC was not found, so a standalone build is impossible.\n"
        "Install VLC 3.x (64-bit) or set LIVESTREAMER_VLC_DIR to its installation folder.\n"
        "Looked in:\n  " + "\n  ".join(str(c) for c in candidates)
    )


VLC_DIR = _find_vlc_dir()

#: The parts of the VLC installation that a libVLC *embedder* needs.
#:
#: ``libvlc.dll`` is the API, ``libvlccore.dll`` the engine, and ``plugins/`` holds every
#: access module (``libhttp_plugin`` for the network transport), demuxer (``libmkv_plugin``
#: for Matroska), decoder (``libavcodec_plugin``), subtitle module (``libsubsdec_plugin``,
#: ``libass_plugin``, and ``libfreetype_plugin`` under ``text_renderer``) and audio/video
#: output.  The **whole** tree is shipped rather than a hand-picked subset: a pruned plugin
#: set does not fail loudly, it degrades — the player starts, most files play, and one
#: format or one subtitle type silently does nothing.  ``lua/`` is included because
#: ``plugins/lua`` evaluates playlist and metadata scripts from it.
#:
#: Deliberately excluded: ``vlc.exe`` and the browser plug-ins (this application embeds
#: libVLC, it does not launch VLC), ``skins/`` (a VLC interface feature), and ``locale/`` —
#: 42 MB of translations for VLC's *own* interface, which is never shown here.
VLC_PAYLOAD = [
    (VLC_DIR / "libvlc.dll", "vlc"),
    (VLC_DIR / "libvlccore.dll", "vlc"),
    (VLC_DIR / "plugins", "vlc/plugins"),
    (VLC_DIR / "lua", "vlc/lua"),
]

for _source, _ in VLC_PAYLOAD:
    if not _source.exists():
        raise SystemExit(f"the libVLC payload is incomplete: {_source} does not exist")

# --------------------------------------------------------------------------------------
# Python-level bundling
# --------------------------------------------------------------------------------------
datas = [
    # The stylesheet is a data file, not an importable module, so nothing collects it
    # automatically.  It is placed at the same path the package uses in a source checkout
    # (``LiveStreamer/ui/themes/base.qss``) so ThemeManager's __file__-relative lookup keeps
    # working unchanged.
    (str(QSS_TEMPLATE), "LiveStreamer/ui/themes"),
]
datas += [(str(source), target) for source, target in VLC_PAYLOAD]

#: Modules the import graph cannot see.
hiddenimports = [
    # python-vlc is imported lazily inside a function (so that the rest of the application
    # stays importable without libVLC), which is exactly the pattern static analysis misses.
    "vlc",
    "LiveStreamer.player.vlc_backend",
]

#: Every language catalog is loaded with ``importlib.import_module(f"...locales.{code}")``,
#: so none of them appears in the import graph either.  They are listed from the
#: application's own language table rather than typed out here, so a language can never be
#: added to the interface and forgotten by the packaging.
sys.path.insert(0, str(PACKAGE_PARENT))
from LiveStreamer.i18n.catalog import LANGUAGES  # noqa: E402

hiddenimports += [f"LiveStreamer.i18n.locales.{code}" for code, _label in LANGUAGES]

#: Nothing in the application imports these; excluding them keeps stale development
#: dependencies out of the release and stops PyInstaller wandering into them.
#:
#: ``livestreamer`` deserves a note: it is an unrelated command-line stream downloader that
#: happens to be installed in this virtual environment, and its distribution name differs
#: from this project's package name only by case.  Windows file systems are
#: case-insensitive, so an unqualified ``import LiveStreamer`` could resolve to it.  The
#: exclusion makes that impossible rather than merely unlikely.
excludes = [
    "livestreamer",
    "livestreamer_cli",
    "PIL",
    "pytest",
    "numpy",
    "matplotlib",
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    # Qt modules the application never imports.  QtWebEngine alone is several hundred MB.
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickWidgets",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSerialPort",
    "PySide6.QtWebSockets",
    "PySide6.QtWebChannel",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    "PySide6.QtScxml",
    "PySide6.QtSensors",
    "PySide6.QtSpatialAudio",
    "PySide6.QtStateMachine",
    "PySide6.QtTextToSpeech",
    "PySide6.QtRemoteObjects",
    "PySide6.QtHttpServer",
    "PySide6.QtSql",
    "PySide6.QtTest",
]

# --------------------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------------------
a = Analysis(
    [str(SPEC_DIR / "main.py")],
    # The parent directory is what makes `import LiveStreamer` resolve to this project
    # rather than to anything else of a similar name (see ``excludes``).  PyInstaller puts
    # pathex at the front of its module search path.
    pathex=[str(PACKAGE_PARENT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX is disabled deliberately.  Compressing Qt and libVLC binaries is a well-known way
    # to produce a build that works on the machine that made it and fails elsewhere, and
    # UPX-packed executables are a standard heuristic for malware scanners — which, for an
    # unsigned release, is the difference between a clean install and a SmartScreen warning.
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    # No console window: this is a GUI application.  The absence of a console is also why
    # app/lifecycle.py guards its console log handler on sys.stdout actually existing.
    console=False,
    # Keep PyInstaller's own traceback dialog for a genuinely unhandled exception.  A
    # released desktop application must not die in silence; the application's own exception
    # hook writes the same traceback to the log file first.
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
    version=str(VERSION_INFO) if VERSION_INFO.is_file() else None,
)

def _without_stray_libvlccore(toc):
    """Drop the redundant ``libvlccore.dll`` that PyInstaller puts at the bundle root.

    Every libVLC plugin imports ``libvlccore.dll``, and PyInstaller's dependency scanner
    (see the module docstring) therefore concludes that the engine belongs beside the
    executable and collects a second copy there — 2.8 MB of duplication that also invites
    the two copies to drift apart on a future libVLC upgrade.

    Removing it is safe, and for the same reason a normal VLC installation works with
    ``libvlccore.dll`` beside ``vlc.exe`` and the plugins in a subdirectory: when the
    loader resolves a plugin's ``libvlccore.dll`` import it matches the **already-loaded**
    module by base name before it ever consults a search path.  ``libvlccore.dll`` is
    loaded from ``vlc/`` as a dependency of ``vlc/libvlc.dll``, which
    ``app/paths.bundled_vlc_dir()`` hands to libVLC by absolute path — so the copy under
    ``vlc/`` is the one every plugin binds to, and the root copy is never touched.

    Verified by playing a Matroska file with an embedded subtitle track against the
    stripped build: both the video and the subtitle track are still demuxed and rendered,
    which is only possible if the plugin tree loaded.
    """
    return [entry for entry in toc if entry[0].replace("\\", "/") != "libvlccore.dll"]


coll = COLLECT(
    exe,
    _without_stray_libvlccore(a.binaries),
    _without_stray_libvlccore(a.datas),
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)
