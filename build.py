"""PyInstaller build script for LiveStreamer.

Usage::

    python build.py

The resulting executable is written to ``dist/LiveStreamer.exe`` (Windows) or
``dist/LiveStreamer`` (macOS / Linux).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    import PyInstaller.__main__
except ImportError as exc:
    print(f"PyInstaller is not installed: {exc}")
    sys.exit(1)


def build() -> None:
    root = Path(__file__).resolve().parent
    main_script = root / "main.py"
    icon_path = root / "resources" / "logo.ico"
    qss_path = root / "ui" / "themes" / "base.qss"

    if not main_script.exists():
        print(f"main.py not found at {main_script}")
        sys.exit(1)

    args: list[str] = [
        str(main_script),
        "--name=LiveStreamer",
        "--windowed",
        "--onefile",
        "--clean",
        "--noconfirm",
    ]

    if icon_path.exists():
        args.append(f"--icon={icon_path}")

    # Bundle the QSS template so the theme manager can find it at runtime.
    if qss_path.exists():
        sep = os.pathsep
        args.append(f"--add-data={qss_path}{sep}ui/themes")

    # Hidden imports that PyInstaller may miss because they are loaded lazily.
    args.extend([
        "--hidden-import=vlc",
        "--hidden-import=LiveStreamer.player.vlc_backend",
    ])

    print("Running PyInstaller with args:")
    for arg in args:
        print(f"  {arg}")

    PyInstaller.__main__.run(args)


if __name__ == "__main__":
    build()
