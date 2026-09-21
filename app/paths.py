"""Runtime path resolution for a source checkout *and* a frozen Windows build.

Two environments must both work, and they disagree about almost everything:

* **A source checkout** — ``python main.py`` from the project directory.  The payload sits
  next to the code, and ``__file__``-relative paths happen to resolve.
* **A frozen build** — ``LiveStreamer.exe`` produced by PyInstaller.  The payload is
  unpacked under ``sys._MEIPASS``, the process working directory is whatever the shell or
  the Start Menu shortcut happened to set, and ``__file__`` for a module inside the PYZ
  archive points at a synthetic path that must not be walked with ``..``.

Anything resolved relative to the working directory breaks in the installed build (a
shortcut launched from the Start Menu inherits ``C:\\Windows\\System32``), and anything
resolved relative to the *package* directory breaks in the other direction.  This module is
the single answer to both questions:

* :func:`bundle_root` — where the bundled payload lives (``vlc/``, the package directory).
* :func:`resource_path` — where a specific bundled file lives.

Both are pure and dependency-free so they can be imported by the build script and by the
test-suite without side effects.
"""

from __future__ import annotations

import sys
from pathlib import Path

__all__ = [
    "is_frozen",
    "bundle_root",
    "package_root",
    "resource_path",
    "bundled_vlc_dir",
    "executable_path",
]


def is_frozen() -> bool:
    """Whether this process is a PyInstaller bundle rather than a source checkout.

    ``sys.frozen`` is set by the bootloader; ``sys._MEIPASS`` is the extraction directory
    and is the more reliable of the two because it survives ``sys.frozen`` being cleared by
    a third-party library (some do exactly that).
    """
    return bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")


def bundle_root() -> Path:
    """Root directory of the application payload.

    * Frozen: ``sys._MEIPASS`` — for a one-directory build this is the folder holding
      ``LiveStreamer.exe``, the ``LiveStreamer`` package and the bundled ``vlc`` tree.
    * From source: the directory that *contains* the ``LiveStreamer`` package, i.e. the
      parent of the project directory.

    Frozen detection is deliberately first: a frozen module's ``__file__`` is a synthetic
    path under the extraction directory, so the ``..`` walk below would land outside it.
    """
    extraction = getattr(sys, "_MEIPASS", None)
    if extraction:
        return Path(extraction).resolve()
    # .../<parent>/LiveStreamer/app/paths.py -> .../<parent>
    return Path(__file__).resolve().parents[2]


def package_root() -> Path:
    """Directory of the ``LiveStreamer`` package itself.

    Frozen: ``<bundle_root>/LiveStreamer`` — the payload mirrors the source layout so that
    ``__file__``-relative lookups inside the package keep working unchanged.
    """
    extraction = getattr(sys, "_MEIPASS", None)
    if extraction:
        return Path(extraction).resolve() / "LiveStreamer"
    return Path(__file__).resolve().parents[1]


def resource_path(*parts: str) -> Path:
    """Absolute path of a file bundled inside the package, e.g. ``("ui", "themes", "base.qss")``."""
    return package_root().joinpath(*parts)


def bundled_vlc_dir() -> Path:
    """Directory holding the bundled libVLC distribution (``libvlc.dll`` + ``plugins/``).

    This is the authoritative location for a release build.  It is checked *before* any
    system installation so that an installed build always uses its own copy of libVLC and
    can never be broken by an unrelated VLC install (or the absence of one).
    """
    return bundle_root() / "vlc"


def executable_path() -> Path:
    """The running executable, or ``python.exe`` when interpreted."""
    return Path(sys.executable).resolve()
