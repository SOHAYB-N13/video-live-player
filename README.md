# LiveStreamer

**LiveStreamer** is a Windows desktop player for live streams, direct-link video and local
media files, built on **PySide6** for the interface and **libVLC** for playback.

Paste a direct `http(s)` link, drag a file onto the window, or open a local file — the player
handles the transport, renders the video into a native Windows surface, and gives you a
custom control bar with fullscreen, seeking, subtitle and audio controls.

- **Version:** 1.0.0
- **Platform:** Windows 10 (64-bit) and Windows 11 (64-bit)
- **Interface:** English, فارسی, العربية, Türkçe, Deutsch, Français, Español, Русский

---

## Table of contents

- [What it is](#what-it-is)
- [Architecture](#architecture)
- [Features](#features)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Runtime requirements](#runtime-requirements)
- [Installation](#installation)
- [Running from source](#running-from-source)
- [Building the Windows application](#building-the-windows-application)
- [Subtitle support](#subtitle-support)
- [Resume Playback and where data is stored](#resume-playback-and-where-data-is-stored)
- [Supported languages](#supported-languages)
- [Tests](#tests)
- [Repository layout](#repository-layout)
- [License](#license)

---

## What it is

LiveStreamer plays a stream from a URL or a file. It is not a browser and it is not a VLC
front-end that launches `vlc.exe`: it **embeds libVLC in-process** and renders into a child
window of its own Qt window, which is what lets the video surface, the controller overlay and
fullscreen behave like a native media player.

The application is designed around a few ideas that the code takes seriously:

- **The transport clock is the only clock.** Playback position, seeking and resume all read
  from libVLC's own clock rather than from a UI-side timer, so the interface cannot drift out
  of sync with what is actually playing.
- **A slow network is not an error.** Opening a stream over a high-latency CDN, a stalled
  connection mid-playback and a dead URL are three different situations and are handled
  differently (see [Features](#features)).
- **Never move the viewer backwards.** A recovery after a transport failure returns to the
  last position that was *actually* confirmed, not to the position libVLC reports while it is
  re-initialising an input.

## Architecture

| Package | Responsibility |
| --- | --- |
| `app/` | Application object, lifecycle, logging and exception handling, runtime path resolution |
| `ui/` | Main window, custom widgets, dialogs, themes, generated icons |
| `ui/widgets/video_surface.py`, `ui/win32_window.py` | Native Windows (HWND) video embedding and window handling |
| `player/` | Playback engine, libVLC backend, Qt bridge, state machine, watchdog, renderer |
| `services/` | Stream classification, resume history, subtitles, events, screenshots |
| `subtitles/` | Subtitle parsing, track selection, RTL/bidi shaping, styling and rendering |
| `config/` | Settings model (pydantic) and the configuration manager |
| `database/` | SQLite persistence: playback history and resume positions |
| `i18n/` | Translation catalogs and locale modules |
| `installer/` | Inno Setup script and its readme |
| `tools/` | Build-time helpers (icon/resource generation, bundle audit) |
| `tests/` | Pytest suite |

The player layer is deliberately independent of the UI: `player/` has no Qt widget code, and
the UI talks to it through `player/controls.py` and `player/qt_bridge.py`. That is what makes
the playback logic testable without a screen.

### Native video surface

The video is not painted by Qt. `ui/widgets/video_surface.py` creates a child window and hands
its handle to libVLC, so decoding and presentation happen on the native surface while Qt keeps
ownership of the surrounding chrome. Fullscreen resizes that surface together with the window,
and the controller overlay floats above it.

## Features

**Playback**

- Direct `http` / `https` links, local files, and drag-and-drop onto the window.
- Protocol-aware transport: HLS, DASH, RTSP, RTMP, MMS, UDP, plain HTTP and local files.
- Smooth seeking with a drag preview: the timeline shows the target position while you drag,
  and the real seek is issued once, on release.
- Fullscreen with an auto-hiding controller overlay, plus always-on-top and frameless-window
  handling on Windows.
- Audio track selection and playback-rate control.

**Resilience**

- **Transient vs fatal errors are distinguished.** If libVLC reports an error but the clock is
  still advancing, the error is counted and logged and playback continues untouched.
- **A stall is nudged, not restarted.** The player re-issues a seek to force the HTTP access
  module to drop the dead connection and open a fresh byte range — no media reload, no
  re-buffering — and only escalates if that fails.
- **Recovery returns to the right place.** After a transport failure the viewer is returned to
  the last confirmed position, and a resume is re-armed only when the transport actually
  supports it.
- **Reload and recover are different operations.** *Reload* restarts the current stream from
  the beginning (a user action); *recover* returns the viewer to where they were (the
  watchdog). Conflating them is how a player restarts from `00:00` after a hiccup.

**Interface**

- Frameless main window with a custom title area, a URL bar and a status bar.
- Three themes — dark, midnight and light — with a configurable accent colour.
- Timeline with the current time above the track, a hover position bubble and a live
  drag-preview bubble.
- Toasts for notices, an info panel, an empty state, and a resume prompt card.
- Eight interface languages, including right-to-left layout for Persian and Arabic.

**Other**

- Screenshot capture to a configurable folder.
- Settings, playback history, resume positions and logs persisted between runs.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `Space` | Play / pause |
| `Left` / `Right` | Seek −10 s / +10 s |
| `Shift+Left` / `Shift+Right` | Long seek −60 s / +60 s (both steps are configurable) |
| `Up` / `Down` | Volume +5 / −5 |
| `M` | Mute |
| `F` | Toggle fullscreen |
| `Escape` | Leave fullscreen / close overlay |
| `S` | Save a screenshot |
| `V` | Toggle subtitles on/off |
| `G` / `H` | Subtitle delay −0.5 s / +0.5 s |
| `Ctrl+O` | Open a local file |
| `Ctrl+L` | Focus the URL bar |
| `Ctrl+,` | Settings |
| `Ctrl+Q` | Quit |

## Runtime requirements

The **installed application has no external runtime requirements.** It ships with its own copy
of the Python interpreter, the Qt 6 runtime and libVLC 3.x, so the end user needs neither
Python nor a VLC installation.

- Windows 10 64-bit or Windows 11 64-bit.
- No administrator rights to *run* the application. Only the installer needs elevation.
- A GPU/driver combination that libVLC can use for video output.

## Installation

1. Download `LiveStreamer-Setup.exe` from the release directory.
2. Run it. The installer offers a machine-wide install (the default,
   `C:\Program Files\LiveStreamer\`) or a per-user install without elevation.
3. Optionally create a Desktop shortcut; a Start Menu entry is always created.

Installing a newer version over an older one is treated as an **upgrade**: the installer
detects a running instance and asks you to close it rather than failing halfway through.

Uninstalling removes the application and the Start Menu entry. Your settings, playback history
and resume positions are kept by default — the uninstaller asks first, and only removes
`%APPDATA%\LiveStreamer` if you explicitly choose to.

## Running from source

The project directory *is* the `LiveStreamer` package, so the folder name matters: `main.py`
puts the folder's **parent** on `sys.path` and then imports `LiveStreamer`. Clone the
repository into a directory called `LiveStreamer`, or rename it afterwards.

```bash
git clone https://github.com/SOHAYB-N13/video-live-player.git LiveStreamer
cd LiveStreamer

# 1. A virtual environment with the runtime dependencies
python -m venv .venv
.venv\Scripts\activate

# 2. Runtime dependencies
pip install -r requirements.txt

# 3. libVLC — install VLC 3.x (64-bit), or point the app at an existing copy
#    via the VLC_DIR setting / LIVESTREAMER_VLC_DIR environment variable.

# 4. Run it
python main.py
```

(If you are already inside the project folder, `python main.py` is enough — `main.py` adds the
parent directory itself. The `python LiveStreamer\main.py` form works too, from the parent.)

`requirements.txt` covers the runtime only:

| Package | Used for |
| --- | --- |
| `PySide6>=6.5.0` | Interface, widgets, theming |
| `python-vlc>=3.0.18` | libVLC bindings |
| `pydantic>=2.0` | Settings model and validation |

Verified against Python 3.12, PySide6 6.11.2, python-vlc 3.0.21203 and libVLC 3.0.23.

## Building the Windows application

Building the standalone release additionally needs:

| Tool | Used for |
| --- | --- |
| PyInstaller | Freezing the application into a one-directory bundle |
| Inno Setup 6 | Compiling the installer (`ISCC.exe` must be on `PATH`) |
| VLC 3.x (64-bit) | The source of the bundled libVLC runtime |

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

The script performs a clean build — it does not build on top of a previous `dist/` — and
produces everything in `release/`:

| Artefact | Description |
| --- | --- |
| `release\LiveStreamer-Setup.exe` | The installer |
| `release\LiveStreamer-Portable.zip` | The same bundle, zipped for portable use |
| `release\README.txt` | Short notes shipped with the release |

Two configuration files drive the build and are part of the repository:

- **`LiveStreamer.spec`** — the PyInstaller recipe. It collects the Qt plugins, the translation
  catalogs and the whole libVLC payload (`libvlc.dll`, `libvlccore.dll`, `plugins/`, `lua/`),
  writes the executable's version resource and icon, and builds a **windowed** binary (no
  console). It refuses to build if libVLC cannot be located, rather than silently producing an
  executable that cannot play anything.
- **`installer/LiveStreamer.iss`** — the Inno Setup script: install location, Start Menu entry,
  optional Desktop shortcut, upgrade behaviour, and an uninstaller that asks before removing
  user data.

The version number comes from a single place, `__version__` in `LiveStreamer/__init__.py`, and
the build script passes it to both PyInstaller and the installer so the application, the
executable metadata and the installer always agree.

### Portable use

Extract `LiveStreamer-Portable.zip` anywhere and run `LiveStreamer.exe`. To keep settings and
history inside that folder instead of `%APPDATA%`, create an empty file named
`LiveStreamer.portable` next to the executable. Portable mode is opt-in; without the marker the
application uses the normal per-user locations.

## Subtitle support

Subtitles are handled by a dedicated subsystem rather than delegated entirely to libVLC, so
that track selection, RTL text and styling are consistent.

- **Embedded subtitles** in the container are enumerated and can be switched at any time.
- **External subtitle files** can be loaded from the subtitle menu. The extensions the
  application will offer are `.srt`, `.ass`, `.ssa`, `.vtt`, `.sub`, `.smi` and `.txt`.
- **Sibling files are discovered automatically.** A file named `movie.mkv` will offer
  `movie.fa.srt` and `movie.en.srt` from the same folder, ranked by your preferred subtitle
  languages so the right one is offered first.
- **Text encoding is detected and converted** when a file is not valid UTF-8, and the
  conversion is reported to you rather than happening silently.
- **ASS / SSA styling** is supported through libass, and text-based formats can be rendered
  with the application's own styling.
- **Right-to-left text** — Persian and Arabic — is shaped and bidi-ordered correctly, which is
  what makes the text readable rather than reversed.
- **Delay adjustment** by keyboard (`G` / `H`) or from the subtitle menu, with fine and coarse
  steps and a reset.
- **Subtitles survive seeking**, and they render in fullscreen.

## Resume Playback and where data is stored

When you stop watching a stream, the position is recorded and offered back the next time you
open the same stream — as a resume prompt, so you decide whether to continue or start over.
Resume is armed only for transports where it can be honoured reliably, and the same confirmed
position is what recovery uses after a transport failure.

Playback history and resume positions are stored in a local SQLite database; settings are
stored separately. **None of this lives beside the installed executable**, because that
directory is not writable by a normal user:

| Data | Location |
| --- | --- |
| Settings, history, resume positions, logs, subtitle cache | `%APPDATA%\LiveStreamer` |
| Portable mode (opt-in, via the `LiveStreamer.portable` marker) | Beside the executable |
| Override for development and testing | The `LIVESTREAMER_HOME` environment variable |

Logs are written to a user-writable directory rather than to a console, since the released
executable has no console window. Unhandled exceptions are logged with a full traceback and
surfaced to the user instead of being swallowed.

## Supported languages

The interface ships with eight languages, selectable at runtime from the header:

English · فارسی · العربية · Türkçe · Deutsch · Français · Español · Русский

Persian and Arabic switch the interface to right-to-left, while URLs, timecodes and numeric
readouts stay left-to-right.

## Tests

The suite is run from inside the project folder, with the folder's **parent** on `PYTHONPATH`
(for the same reason as above — `tests/` imports `LiveStreamer.*`):

```powershell
# from inside the LiveStreamer folder
$env:PYTHONPATH = ".."
python -m pytest tests/ -q
```

It covers the database and resume logic, subtitle parsing/loading/styling, RTL handling, the
i18n catalogs and their use in the UI, theming, and the playback watchdog.

## Repository layout

```
LiveStreamer/
├── main.py                  # entry point
├── LiveStreamer.spec        # PyInstaller recipe
├── build_windows.ps1        # full release build (bundle + installer)
├── build.py                 # quick PyInstaller build, for development
├── requirements.txt         # runtime dependencies
├── app/                     # application object, lifecycle, paths
├── config/                  # settings model and manager
├── database/                # SQLite models and repositories
├── i18n/                    # translation catalogs and locales
├── installer/               # Inno Setup script and release readme
├── player/                  # libVLC engine, state, watchdog, Qt bridge
├── resources/               # application icon (logo.ico, logo.svg)
├── services/                # stream, resume, subtitle, event, screenshot services
├── subtitles/               # parsing, tracks, RTL, styling, rendering
├── tests/                   # pytest suite
├── tools/                   # build-time helpers and bundle audit
└── ui/                      # main window, widgets, dialogs, themes, icons
```

## License

MIT — see [LICENSE](LICENSE).

Security issues: please report them privately rather than in a public issue; see
[SECURITY.md](SECURITY.md).
