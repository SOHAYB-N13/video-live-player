"""Isolated Win32 helpers for native frameless window resizing.

Every ctypes definition in the application lives in this module and nowhere else.
The rest of the codebase calls the small typed functions below; nothing global
leaks (no module-level ``user32 = windll.user32`` hand-rolled signatures), so a
structure defined here can never collide with another module's definitions.

Why this exists
---------------
``Qt.FramelessWindowHint`` creates a ``WS_POPUP`` window that has **no**
``WS_THICKFRAME``.  Without that style bit Windows refuses to resize the window
even when ``WM_NCHITTEST`` returns ``HTLEFT``/``HTRIGHT``/etc. — which is why the
hit-test codes alone did not produce a resize cursor.  The fix is to enable
``WS_THICKFRAME`` (plus ``WS_CAPTION`` for the standard animation/maximize
behaviour) and then strip the visible frame by handling ``WM_NCCALCSIZE``,
returning 0 so the client area occupies the entire window rectangle.  This is the
standard technique used by every polished frameless application.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import sys

__all__ = [
    "HTBOTTOM",
    "HTBOTTOMLEFT",
    "HTBOTTOMRIGHT",
    "HTCLIENT",
    "HTLEFT",
    "HTRIGHT",
    "HTTOP",
    "HTTOPLEFT",
    "HTTOPRIGHT",
    "HTTRANSPARENT",
    "WM_NCCALCSIZE",
    "WM_NCHITTEST",
    "enable_native_resize_frame",
    "is_windows",
    "physical_screen_rect",
    "root_hwnd",
    "set_window_alpha",
    "set_window_colour_key",
    "set_window_round_region",
    "clear_window_layered",
    "paint_window_background",
]

logger = logging.getLogger(__name__)

is_windows = sys.platform.startswith("win")

# -- Constants (plain integers only; no structures, no global signatures) ----------
WM_NCHITTEST = 0x0084
WM_NCCALCSIZE = 0x0083

HTCLIENT = 1
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17
#: Returned for a child HWND that covers the top-level's resize strip: makes
#: Windows re-run the hit test against the window underneath (the top level).
HTTRANSPARENT = -1

_GWL_STYLE = -16
_GWL_EXSTYLE = -20
_WS_THICKFRAME = 0x00040000
_WS_CAPTION = 0x00C00000
_WS_MAXIMIZEBOX = 0x00010000
_WS_MINIMIZEBOX = 0x00020000
_WS_EX_CLIENTEDGE = 0x00000200
_WS_EX_LAYERED = 0x00080000
_LWA_COLORKEY = 0x00000001
_LWA_ALPHA = 0x00000002
_SM_CXSIZEFRAME = 32     # == SM_CXFRAME
_SM_CYPAGEFRAME = 33     # == SM_CYFRAME
_SM_CXPADDEDBORDER = 92


def _user32():
    """Resolve ``user32`` lazily so importing this module never requires Windows."""
    user32 = ctypes.windll.user32
    # Explicit 64-bit-correct signatures: LONG_PTR results/params, otherwise a
    # default 32-bit return truncates the style on 64-bit Windows.
    user32.GetWindowLongPtrW.restype = ctypes.c_longlong
    user32.GetWindowLongPtrW.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_longlong
    user32.SetWindowLongPtrW.argtypes = [
        ctypes.wintypes.HWND, ctypes.c_int, ctypes.c_longlong
    ]
    user32.GetWindowRect.argtypes = [ctypes.wintypes.HWND, ctypes.c_void_p]
    user32.GetWindowRect.restype = ctypes.wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        ctypes.wintypes.HWND, ctypes.wintypes.HWND,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = ctypes.wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    return user32


def enable_native_resize_frame(hwnd: int) -> bool:
    """Add the native styles Windows needs to resize a frameless window.

    Enables ``WS_THICKFRAME`` (the resize frame), ``WS_CAPTION`` (needed for the
    standard maximize/restore animation), and the min/max box bits (needed so the
    taskbar and the system treat the window as sizeable) — without making anything
    visible: ``MainWindow`` answers ``WM_NCCALCSIZE`` with 0, which removes the
    entire non-client area, so the window stays visually frameless.

    Returns ``True`` when the styles were applied.
    """
    if not is_windows or not hwnd:
        return False
    try:
        user32 = _user32()
        style = user32.GetWindowLongPtrW(hwnd, _GWL_STYLE)
        new_style = (
            style | _WS_THICKFRAME | _WS_CAPTION | _WS_MAXIMIZEBOX | _WS_MINIMIZEBOX
        )
        if new_style == style:
            return True
        user32.SetWindowLongPtrW(hwnd, _GWL_STYLE, new_style)
        # SWP_FRAMECHANGED forces Windows to recompute the non-client area, which
        # is what makes the new style take effect immediately.
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_FRAMECHANGED = 0x0020
        user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
        )
        logger.info("native resize frame enabled for HWND %X", hwnd)
        return True
    except Exception:  # noqa: BLE001 - a style failure must not break startup
        logger.exception("could not enable the native resize frame")
        return False


def frame_border_thickness(hwnd: int) -> int:
    """The resize-border thickness Windows expects, in physical pixels.

    Used when answering ``WM_NCCALCSIZE`` for a *maximised* window: Windows sizes a
    maximised window to the work area **plus** the (now invisible) frame on every
    side, so the client rect must be inset by exactly this amount or the window
    edges hang off-screen.  Respects DPI scaling via the per-monitor system metrics.
    """
    if not is_windows:
        return 0
    try:
        user32 = _user32()
        # Per-monitor DPI: metrics must be queried for the window's own monitor.
        dpi = user32.GetDpiForWindow(hwnd) if hasattr(user32, "GetDpiForWindow") else 0
        if dpi > 0:
            # 100 % = 96 DPI.
            scale = dpi / 96.0
            base = user32.GetSystemMetrics(_SM_CXSIZEFRAME)
            padded = user32.GetSystemMetrics(_SM_CXPADDEDBORDER)
            return int(round((base + padded) * scale))
        return user32.GetSystemMetrics(_SM_CXSIZEFRAME) + user32.GetSystemMetrics(
            _SM_CXPADDEDBORDER
        )
    except Exception:  # noqa: BLE001
        return 0


def root_hwnd(hwnd: int) -> int:
    """Return the top-level ancestor of ``hwnd`` (``GetAncestor(GA_ROOT)``).

    Used to decide whether a ``WM_NCHITTEST`` aimed at some native child window
    (VLC surface, container bars) belongs to our top-level window's tree.
    """
    if not is_windows or not hwnd:
        return 0
    try:
        user32 = _user32()
        user32.GetAncestor.restype = ctypes.c_void_p
        user32.GetAncestor.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint]
        GA_ROOT = 2
        root = user32.GetAncestor(hwnd, GA_ROOT) or hwnd  # a top-level is its own root
        return int(root or 0)
    except Exception:  # noqa: BLE001
        return 0


def physical_screen_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """Return the window's rectangle in *physical* screen pixels (left, top, right, bottom).

    ``WM_NCHITTEST`` delivers physical coordinates; comparing them against Qt's
    logical ``frameGeometry()`` silently breaks at every DPI scale above 100 %.
    ``GetWindowRect`` returns the same physical space, so the comparison is exact
    on every monitor arrangement.
    """
    if not is_windows or not hwnd:
        return None

    class RECT(ctypes.Structure):  # local to this function: cannot collide
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    try:
        rect = RECT()
        if not _user32().GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        return rect.left, rect.top, rect.right, rect.bottom
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------------------
# Layered windows — the only way a window can be genuinely see-through on Windows
# --------------------------------------------------------------------------------------
def _layered_user32():
    """``user32`` with the layered-window signatures declared once."""
    user32 = _user32()
    user32.SetLayeredWindowAttributes.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.wintypes.DWORD,   # COLORREF colour key
        ctypes.c_ubyte,          # alpha 0-255
        ctypes.wintypes.DWORD,   # LWA_* flags
    ]
    user32.SetLayeredWindowAttributes.restype = ctypes.wintypes.BOOL
    return user32


def _make_layered(hwnd: int) -> bool:
    """Add ``WS_EX_LAYERED`` to *hwnd*, returning ``True`` when it is now layered."""
    user32 = _layered_user32()
    ex_style = user32.GetWindowLongPtrW(hwnd, _GWL_EXSTYLE)
    if not ex_style & _WS_EX_LAYERED:
        user32.SetWindowLongPtrW(hwnd, _GWL_EXSTYLE, ex_style | _WS_EX_LAYERED)
    return True


def set_window_alpha(hwnd: int, opacity: float) -> bool:
    """Make an entire window uniformly translucent (``LWA_ALPHA``).

    ``opacity`` is 0.0 (invisible) to 1.0 (opaque).  Everything the window draws — its
    background *and* its content — is scaled by the same alpha, so this is the right tool
    for a window that paints nothing but a backdrop, and the wrong one for a window whose
    text and icons must stay crisp.

    Works on child windows too (Windows 8 and later), which is what makes it usable for an
    overlay that has to sit above libVLC's native render surface.
    """
    if not is_windows or not hwnd:
        return False
    try:
        user32 = _layered_user32()
        _make_layered(hwnd)
        alpha = max(0, min(255, int(round(opacity * 255))))
        return bool(user32.SetLayeredWindowAttributes(hwnd, 0, alpha, _LWA_ALPHA))
    except Exception:  # noqa: BLE001 - a cosmetic effect must never break the UI
        logger.exception("could not set window alpha on HWND %X", hwnd)
        return False


def set_window_colour_key(hwnd: int, colour: str) -> bool:
    """Make every pixel of *colour* fully transparent (``LWA_COLORKEY``).

    Unlike :func:`set_window_alpha` this leaves the window's other pixels completely
    opaque, so a window can punch out its flat background while keeping crisp, fully
    opaque content.  ``colour`` is ``#RRGGBB``; Windows compares it exactly.
    """
    if not is_windows or not hwnd:
        return False
    try:
        text = (colour or "").strip().lstrip("#")
        if len(text) != 6:
            return False
        red, green, blue = (int(text[i:i + 2], 16) for i in (0, 2, 4))
        # COLORREF is 0x00BBGGRR.
        colorref = red | (green << 8) | (blue << 16)
        user32 = _layered_user32()
        _make_layered(hwnd)
        return bool(
            user32.SetLayeredWindowAttributes(hwnd, colorref, 0, _LWA_COLORKEY)
        )
    except Exception:  # noqa: BLE001
        logger.exception("could not set colour key on HWND %X", hwnd)
        return False


def set_window_round_region(hwnd: int, radius_px: int) -> bool:
    """Clip *hwnd* to a rounded rectangle (``SetWindowRgn``).

    Needed because ``SetLayeredWindowAttributes`` can only apply a *uniform* alpha: a
    translucent surface cannot have rounded corners unless the window's own region is
    clipped as well, and an unclipped corner shows up as a square of tint beyond the
    panel's rounded border.

    ``radius_px`` is in the window's physical pixels, so the caller scales it by the device
    pixel ratio; the window's size is read from ``GetWindowRect`` for the same reason.

    Returns ``True`` when the region was applied.
    """
    if not is_windows or not hwnd or radius_px <= 0:
        return False
    try:
        rect = physical_screen_rect(hwnd)
        if rect is None:
            return False
        left, top, right, bottom = rect
        width = max(1, right - left)
        height = max(1, bottom - top)

        gdi32 = ctypes.windll.gdi32
        gdi32.CreateRoundRectRgn.restype = ctypes.c_void_p
        gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
        gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
        gdi32.DeleteObject.restype = ctypes.wintypes.BOOL

        # +1 on right/bottom: a GDI region excludes its final row and column.
        ellipse = max(2, int(radius_px) * 2)
        region = gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, ellipse, ellipse)
        if not region:
            return False

        user32 = _user32()
        user32.SetWindowRgn.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.c_void_p,
            ctypes.wintypes.BOOL,
        ]
        user32.SetWindowRgn.restype = ctypes.c_int
        if not user32.SetWindowRgn(hwnd, region, True):
            # Ownership of the region was *not* transferred, so it must be released here
            # or it leaks on every resize.
            gdi32.DeleteObject(region)
            return False
        return True
    except Exception:  # noqa: BLE001 - a cosmetic effect must never break the UI
        logger.exception("could not set a rounded region on HWND %X", hwnd)
        return False


def clear_window_layered(hwnd: int) -> bool:
    """Remove ``WS_EX_LAYERED`` so the window is drawn normally again."""
    if not is_windows or not hwnd:
        return False
    try:
        user32 = _user32()
        ex_style = user32.GetWindowLongPtrW(hwnd, _GWL_EXSTYLE)
        if ex_style & _WS_EX_LAYERED:
            user32.SetWindowLongPtrW(hwnd, _GWL_EXSTYLE, ex_style & ~_WS_EX_LAYERED)
        return True
    except Exception:  # noqa: BLE001
        return False


def paint_window_background(hwnd: int, colour: str) -> bool:
    """Fill *hwnd*'s client area with *colour* through GDI, bypassing Qt entirely.

    This exists for exactly one caller: the glass backdrop behind the control bar.  That window is
    a ``WS_EX_LAYERED`` native child sitting directly underneath the overlay, which Qt believes is
    an opaque native sibling occupying the *same* rectangle.  Qt's repaint manager therefore treats
    the backdrop as permanently obscured and never paints it — measured on Windows 11 with Qt 6.11,
    ``QWidget.update()``, ``QWidget.repaint()``, ``WA_OpaquePaintEvent``, ``setAutoFillBackground``
    and the various transparency attributes are all no-ops for it.

    Because Qt never paints it, Windows owns that surface, and Windows fills it with whatever is on
    screen whenever the overlay invalidates the shared region — which is the controller *as it was
    before the overlay repainted*.  So every handle movement leaves a frozen copy of the previous
    handle in the backdrop, composited beneath the live overlay and dimmed by the backdrop's own
    alpha: the ghost.  Measured, they accumulate — after visiting 80 %, 100 % and 30 % the backdrop
    held three handles.

    Invalidating the window does not help: that only makes Windows re-seed from the screen again.
    ``UpdateLayeredWindow`` would be the principled answer, but Windows refuses it for a child
    window (measured: it returns ``FALSE``).  Painting the surface directly is therefore the only
    way to make its contents deterministic: a plain ``FillRect`` of the tint colour, which is
    exactly what Qt would have painted had it ever been asked.

    The call is cheap (one flat rectangle) and the caller only makes it when the overlay actually
    repaints, never on a timer.
    """
    if not is_windows or not hwnd:
        return False
    try:
        value = colour.lstrip("#")
        red, green, blue = (int(value[i: i + 2], 16) for i in (0, 2, 4))

        user32 = _user32()
        gdi32 = ctypes.windll.gdi32
        user32.GetDC.argtypes = [ctypes.wintypes.HWND]
        user32.GetDC.restype = ctypes.wintypes.HDC
        user32.ReleaseDC.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HDC]
        user32.GetClientRect.argtypes = [
            ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.RECT)
        ]
        user32.FillRect.argtypes = [
            ctypes.wintypes.HDC, ctypes.c_void_p, ctypes.wintypes.HANDLE
        ]
        gdi32.CreateSolidBrush.argtypes = [ctypes.wintypes.DWORD]
        gdi32.CreateSolidBrush.restype = ctypes.wintypes.HANDLE
        gdi32.DeleteObject.argtypes = [ctypes.wintypes.HANDLE]

        client = ctypes.wintypes.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(client)):
            return False
        hdc = user32.GetDC(hwnd)
        if not hdc:
            return False
        try:
            # COLORREF is 0x00BBGGRR, the reverse of the CSS hex order.
            brush = gdi32.CreateSolidBrush((blue << 16) | (green << 8) | red)
            if not brush:
                return False
            try:
                user32.FillRect(hdc, ctypes.byref(client), brush)
            finally:
                gdi32.DeleteObject(brush)
        finally:
            user32.ReleaseDC(hwnd, hdc)
        return True
    except Exception:  # noqa: BLE001 - a cosmetic effect must never break the UI
        logger.debug("could not paint the native surface of HWND %X", hwnd, exc_info=True)
        return False
