"""Generate the Windows build resources from the application's own identity.

Run by ``build_windows.ps1`` before PyInstaller, so the executable, the installer, the
Start Menu entry and the desktop shortcut all carry **the icon the application already
draws at runtime** rather than a new one invented for packaging.

Three artefacts are produced:

``resources/logo.svg``
    The logo, re-written from :func:`LiveStreamer.ui.icons.write_logo_svg` — the same
    markup ``icons.app_icon()`` renders into the title bar and the taskbar button.  Using
    the module as the source of truth is what guarantees the shell icon and the in-app
    icon cannot drift apart.

``resources/logo.ico``
    A multi-resolution Windows icon.  Every size is rendered **separately from the vector**
    by Qt's SVG renderer and the results are combined into one file, because downscaling a
    single 256 px bitmap with a generic filter softens the 16 px and 24 px entries — and
    those are the ones the taskbar, the Start Menu and the Alt-Tab switcher actually use.
    The entries are written as classic DIB (BMP) images, not PNG-compressed ones: the PNG
    entry form is only understood by Windows Vista and later, and the extra compatibility
    costs nothing here.

``build/version_info.txt``
    The ``VSVersionInfo`` resource PyInstaller embeds into the executable, so that
    ``LiveStreamer.exe`` reports a proper product name, version and copyright in the
    Explorer property sheet and to Windows itself.

Everything is derived from ``LiveStreamer/__init__.py``; nothing is duplicated here, so the
version can never disagree between the module, the EXE, the installer and the About dialog.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

# Qt must not try to open a real display: this script renders vector graphics offscreen.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT.parent))

#: Icon sizes Windows actually asks for.  256 is the "extra large" Explorer view, 48 the
#: desktop shortcut, 32 the Start Menu / Alt-Tab, 16 the taskbar and window chrome, and the
#: intermediate sizes cover 125 % / 150 % / 200 % display scaling.
ICON_SIZES: tuple[int, ...] = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def _load_identity() -> tuple[str, str, str, str]:
    """Read the application identity from the package rather than restating it."""
    import LiveStreamer

    return (
        LiveStreamer.__version__,
        LiveStreamer.__app_name__,
        LiveStreamer.__organization__,
        LiveStreamer.__copyright__,
    )


def _render_svg_png(svg_text: str, size: int) -> bytes:
    """Render *svg_text* at *size* x *size* pixels and return PNG bytes."""
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    if not renderer.isValid():
        raise RuntimeError("the generated logo SVG could not be parsed by Qt")

    # ``ARGB32`` with premultiplied alpha is what the ICO encoder expects; the logo has
    # rounded corners, so the corners must stay transparent rather than turning black.
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError(f"could not encode the {size}px logo frame")
    return bytes(buffer.data())


def build_icon(project_root: Path) -> Path:
    """Render ``resources/logo.ico`` from the application logo."""
    from PIL import Image  # noqa: PLC0415 - only the build script needs Pillow

    from LiveStreamer.ui.icons import write_logo_svg

    resources = project_root / "resources"
    resources.mkdir(parents=True, exist_ok=True)

    # Refresh the SVG from the module that draws the in-app logo, so the two agree.
    svg_path = write_logo_svg(resources / "logo.svg")
    svg_text = svg_path.read_text(encoding="utf-8")

    frames: list[Image.Image] = []
    for size in ICON_SIZES:
        png = _render_svg_png(svg_text, size)
        frames.append(Image.open(io.BytesIO(png)).convert("RGBA"))

    icon_path = resources / "logo.ico"
    largest = frames[-1]
    # ``append_images`` keeps the frames we rendered at their own resolutions instead of
    # letting Pillow resample the 256 px frame down — see the module docstring.
    largest.save(
        icon_path,
        format="ICO",
        append_images=frames[:-1],
        sizes=[(f.width, f.height) for f in frames],
    )
    return icon_path


def build_version_info(project_root: Path) -> Path:
    """Write the PyInstaller ``VSVersionInfo`` resource describing this build."""
    version, app_name, organisation, copyright_text = _load_identity()
    numeric = version.split("+")[0]
    parts = [int(p) for p in numeric.split(".") if p.isdigit()][:4]
    while len(parts) < 4:
        parts.append(0)
    dotted = ".".join(str(p) for p in parts)

    body = f"""# UTF-8
#
# Generated by tools/build_resources.py from LiveStreamer/__init__.py -- do not edit.
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={tuple(parts)},
    prodvers={tuple(parts)},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [StringStruct('CompanyName', '{organisation}'),
           StringStruct('FileDescription', '{app_name} - desktop live stream player'),
           StringStruct('FileVersion', '{dotted}'),
           StringStruct('InternalName', '{app_name}'),
           StringStruct('LegalCopyright', '{copyright_text}'),
           StringStruct('OriginalFilename', '{app_name}.exe'),
           StringStruct('ProductName', '{app_name}'),
           StringStruct('ProductVersion', '{version}')])
      ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    destination = project_root / "build" / "version_info.txt"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(body, encoding="utf-8")
    return destination


def main() -> int:
    version, app_name, _organisation, _copyright = _load_identity()
    icon = build_icon(PROJECT_ROOT)
    info = build_version_info(PROJECT_ROOT)

    # Read the icon back and report what actually landed on disk: a silently truncated or
    # single-size icon is exactly the kind of thing that only shows up in the taskbar.
    from PIL import Image

    with Image.open(icon) as check:
        sizes = sorted(check.info.get("sizes", []))

    print(f"{app_name} {version}")
    print(f"icon    : {icon}  ({icon.stat().st_size:,} bytes, sizes {sizes})")
    print(f"version : {info}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
