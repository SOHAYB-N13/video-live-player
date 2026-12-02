<div align="center">

<img src="resources/logo.svg" width="96" height="96" alt="LiveStreamer" />

# LiveStreamer

**Live streams, direct links and local video — in a native Windows window.**

A desktop media player built on **PySide6** with **libVLC embedded in-process**. No browser
chrome, no external VLC launch, no page pretending to be a player.

[![Release 1.0.0](https://img.shields.io/badge/release-1.0.0-3B82F6?style=flat-square)](https://github.com/SOHAYB-N13/video-live-player/releases/tag/v1.0.0)
[![Windows 10 / 11 x64](https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-0078D6?style=flat-square&logo=windows&logoColor=white)](#system-requirements)
[![PySide6 + libVLC](https://img.shields.io/badge/PySide6-libVLC%203.x-0f172a?style=flat-square)](#architecture)
[![MIT License](https://img.shields.io/badge/license-MIT-64748b?style=flat-square)](LICENSE)

</div>

<p align="center">
  <img src="docs/screenshots/playing.png" alt="LiveStreamer playing a direct HTTP video with the custom controller overlay" width="100%">
</p>

<p align="center"><sub>Playing a direct HTTP video — Big Buck Bunny from archive.org — with the custom controller overlay.</sub></p>

## Download

| File | Size | What it is |
| --- | --- | --- |
| [**LiveStreamer-Setup.exe**](https://github.com/SOHAYB-N13/video-live-player/releases/latest/download/LiveStreamer-Setup.exe) | 76.5 MB | **Recommended.** Windows installer. |
| [SHA256SUMS.txt](https://github.com/SOHAYB-N13/video-live-player/releases/latest/download/SHA256SUMS.txt) | 166 B | SHA-256 checksums for the published files. |
| [README.txt](https://github.com/SOHAYB-N13/video-live-player/releases/latest/download/README.txt) | 5.6 KB | Short notes shipped with the release. |

Latest release: **[LiveStreamer 1.0.0](https://github.com/SOHAYB-N13/video-live-player/releases/tag/v1.0.0)**.

**SHA-256 for the installer**

```text
0bc3f4cb5444eb6b2b260710cb415a2c7e9df8b2438cf4853ef3095ed3176aef
```

The binaries are not code-signed, so Windows SmartScreen may warn on first run. Verify the
checksum before choosing **Run anyway**.

## What it is

LiveStreamer opens a stream from a URL or a file and renders it into a child window of its own
Qt window. libVLC is embedded **in-process**; the application does not launch `vlc.exe`, and it
is not a web page wrapped in a browser.

That design is what lets the video surface, the floating controller and fullscreen behave like a
native media player — and it keeps playback logic independent of the UI, so it can be tested
without a screen.

## Features

**Playback**

- Direct `http` / `https` links, local files and drag-and-drop.
- Protocol-aware transport: **HLS, DASH, RTSP, RTMP, MMS, UDP**, plain HTTP and local files.
- Smooth seeking with a drag preview: the timeline shows the target position while you drag,
  and the real seek is issued once, on release.
- Fullscreen with an auto-hiding controller, always-on-top and a native video surface.
- Audio-track selection, playback-rate control and volume control.

**Resilience**

- **Transient and fatal errors are handled differently.** If libVLC reports an error while the
  clock is still advancing, playback continues and the event is logged.
- **A stall is nudged, not restarted.** The player re-issues a seek to force a fresh byte range
  before escalating to a full recovery.
- **Recovery returns to the last confirmed position**, not to a position reported while libVLC
  is reinitialising.
- **Reload and recover are separate actions.** Reload starts over; recovery returns you to where
  you were.

**Subtitles**

- Embedded subtitle tracks, switchable at any time.
- External `.srt`, `.ass`, `.ssa`, `.vtt`, `.sub`, `.smi` and `.txt` files.
- Automatic sibling discovery — `movie.mkv` offers `movie.fa.srt`, `movie.en.srt`, and so on.
- Encoding detection and conversion, reported rather than done silently.
- ASS / SSA styling through libass, plus the application's own text styling.
- Correct Persian and Arabic rendering with RTL shaping and bidi ordering.
- Delay adjustment with fine and coarse steps, plus reset. Subtitles survive seeking and render
  in fullscreen.

**Interface**

- Dark, midnight and light themes with a configurable accent colour.
- Eight interface languages: **English · فارسی · العربية · Türkçe · Deutsch · Français · Español · Русский**.
  Persian and Arabic switch the layout to RTL while URLs, timecodes and numbers stay LTR.
- Resume prompt when you reopen a stream, with **Restart** or **Continue**.
- Screenshot capture, playback history and a local SQLite database.

<p align="center">
  <img src="docs/screenshots/settings.png" alt="LiveStreamer settings — playback options for volume, seeking, hardware decoding and behaviour" width="680">
</p>

## Install

1. Download **`LiveStreamer-Setup.exe`**.
2. Run it. Choose a machine-wide install (default) or a per-user install without elevation.
3. Optionally create a Desktop shortcut. A Start Menu entry is always created.
4. Launch **LiveStreamer**.

**Upgrade:** run a newer installer over the existing installation. A running instance is
detected and closed rather than failing halfway through.

**Uninstall:** use *Apps & features* or the Start Menu entry. Your settings, playback history
and resume positions are kept by default; the uninstaller asks before removing
`%APPDATA%\LiveStreamer`.

## Quick start

1. Paste a direct video or stream URL into the address bar and press **Play**.
2. Or drag a local file onto the window, or use **Open** (`Ctrl+O`).
3. Move the pointer over the video to reveal the controller; it hides again when idle.
4. Press `F` for fullscreen, `Space` to pause, and `Esc` to leave fullscreen.

| Key | Action |
| --- | --- |
| `Space` | Play / pause |
| `Left` / `Right` | Seek −10 s / +10 s |
| `Shift+Left` / `Shift+Right` | Long seek −60 s / +60 s |
| `Up` / `Down` | Volume +5 / −5 |
| `M` | Mute |
| `F` | Toggle fullscreen |
| `Esc` | Leave fullscreen / close overlay |
| `S` | Save a screenshot |
| `V` | Toggle subtitles |
| `G` / `H` | Subtitle delay −0.5 s / +0.5 s |
| `Ctrl+O` | Open a local file |
| `Ctrl+L` | Focus the URL bar |
| `Ctrl+,` | Settings |
| `Ctrl+Q` | Quit |

## System requirements

- **Windows 10 (64-bit)** or **Windows 11 (64-bit)**.
- No Python, no VLC installation and no administrator rights required to run.
- A GPU/driver combination libVLC can use for video output.

The installer ships its own Python runtime, Qt 6 and a complete libVLC 3.x payload, including
plugins. Settings, history and logs are written to `%APPDATA%\LiveStreamer`, never beside the
installed executable.

## Verify your download

```powershell
Get-FileHash .\LiveStreamer-Setup.exe -Algorithm SHA256
```

The result should match the checksum above, or the corresponding line in `SHA256SUMS.txt`.

## Architecture

| Layer | Responsibility |
| --- | --- |
| `ui/` | Main window, widgets, dialogs, themes and the native video surface |
| `player/` | Playback engine, libVLC backend, Qt bridge, state machine and watchdog |
| `services/` | Stream classification, resume history, subtitles, screenshots |
| `subtitles/` | Parsing, track selection, RTL/bidi shaping, styling and rendering |
| `config/`, `database/` | Settings, playback history and resume positions |
| `i18n/` | Translation catalogs and locale modules |

The player layer contains no Qt widget code. The UI talks to it through a thin controller and a
Qt bridge. Video is decoded and presented on a native Windows surface while Qt keeps ownership
of the surrounding window.

## Run from source

The project directory **is** the `LiveStreamer` package, so the folder name matters.

```powershell
git clone https://github.com/SOHAYB-N13/video-live-player.git LiveStreamer
cd LiveStreamer
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Install VLC 3.x (64-bit), or point the app at an existing copy with
# the VLC_DIR setting or LIVESTREAMER_VLC_DIR environment variable.
python main.py
```

Runtime dependencies: PySide6, python-vlc and pydantic. Verified against Python 3.12,
PySide6 6.11.2, python-vlc 3.0.21203 and libVLC 3.0.23.

## Build the Windows application

Building the standalone release additionally needs **PyInstaller**, **Inno Setup 6** and
**VLC 3.x (64-bit)**.

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

The script writes the installer, a portable ZIP and release notes into `release/`. Extract the
portable ZIP anywhere and run `LiveStreamer.exe`; create an empty `LiveStreamer.portable` file
next to the executable to keep settings and history inside that folder.

## Data locations

| Data | Location |
| --- | --- |
| Settings, history, resume positions, logs, subtitle cache | `%APPDATA%\LiveStreamer` |
| Portable mode (opt-in) | Beside the executable |
| Development override | `LIVESTREAMER_HOME` environment variable |

## Known limitations

- **Unsigned binaries.** There is no code-signing certificate, so SmartScreen may warn on first
  run. The published checksums let you verify the installer independently.
- **Windows 10 compatibility is declared, not physically tested.** The installer targets
  Windows 10 and the bundled binaries support it, but the release was installed, launched and
  uninstalled end-to-end on Windows 11 only.
- **Playback depends on the source server.** A high-latency or misbehaving CDN affects how
  quickly a stream opens; that is a property of the server, not the player.

## License and security

MIT © 2026 LiveStreamer Project — see [LICENSE](LICENSE).

Report security issues privately rather than in a public issue — see [SECURITY.md](SECURITY.md).

---

<div dir="rtl" align="right">

## خلاصه فارسی

**LiveStreamer** یک پخش‌کننده دسکتاپ ویندوز برای پخش زنده، لینک مستقیم ویدیو و فایل‌های محلی است.
libVLC به‌صورت درون‌فرآیندی در برنامه جاسازی شده و رابط کاربری با PySide6 ساخته شده است.

- **نصب:** [LiveStreamer-Setup.exe](https://github.com/SOHAYB-N13/video-live-player/releases/latest/download/LiveStreamer-Setup.exe)
- **انتشار:** [LiveStreamer 1.0.0](https://github.com/SOHAYB-N13/video-live-player/releases/tag/v1.0.0)
- **امکانات:** زیرنویس داخلی و خارجی با پشتیبانی فارسی و عربی، ادامه پخش، تمام‌صفحه،
  هشت زبان رابط کاربری و پوسته‌های تاریک، نیمه‌شب و روشن.
- **نیازمندی:** ویندوز ۱۰ یا ۱۱ (۶۴ بیتی) — بدون نیاز به نصب Python یا VLC.
- **هشدار:** فایل نصب امضای دیجیتال ندارد؛ پیش از اجرا checksum را بررسی کنید.

</div>
