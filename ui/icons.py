"""Vector icon factory.

Why the icons are drawn rather than loaded
------------------------------------------
A player needs about forty icons at several sizes and in several colours (the theme accent,
the muted-text grey, the danger red).  Shipping PNGs would mean either a fixed colour baked
into each file or a large matrix of assets; shipping SVG files would add a runtime file
dependency and a parsing step.

Drawing them with :class:`QPainter` instead means every icon is resolution independent, can
be recoloured on demand to match the active theme, needs no files at all, and — most
importantly — is guaranteed to be geometrically correct because each shape is composed from
primitives rather than transcribed from a path string.

All icons are authored on a 24x24 grid and scaled to the requested size, so the drawing code
below reads as plain coordinates.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

__all__ = [
    "IconName",
    "icon",
    "pixmap",
    "app_icon",
    "multi_icon",
    "available_icons",
    "write_logo_svg",
    "clear_cache",
]

#: The grid every icon is authored on.
_GRID = 24.0


class IconName:
    """Names of the available icons, as constants to avoid typos at call sites."""

    PLAY = "play"
    PAUSE = "pause"
    STOP = "stop"
    PREVIOUS = "previous"
    NEXT = "next"
    RELOAD = "reload"
    FORWARD = "forward"
    BACKWARD = "backward"

    VOLUME_HIGH = "volume_high"
    VOLUME_LOW = "volume_low"
    VOLUME_MUTE = "volume_mute"

    FULLSCREEN = "fullscreen"
    FULLSCREEN_EXIT = "fullscreen_exit"
    SCREENSHOT = "screenshot"
    SETTINGS = "settings"
    SUBTITLES = "subtitles"
    AUDIO = "audio"
    SPEED = "speed"
    INFO = "info"
    ASPECT = "aspect"

    SEARCH = "search"
    ADD = "add"
    EDIT = "edit"
    DELETE = "delete"
    STAR = "star"
    STAR_FILLED = "star_filled"
    FOLDER = "folder"
    LINK = "link"
    CLOCK = "clock"
    LIST = "list"

    CLOSE = "close"
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"
    RESTORE = "restore"
    CHEVRON_DOWN = "chevron_down"
    CHEVRON_UP = "chevron_up"
    CHEVRON_LEFT = "chevron_left"
    CHEVRON_RIGHT = "chevron_right"

    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    INFO_CIRCLE = "info_circle"
    SYNC = "sync"

    DOWNLOAD = "download"
    UPLOAD = "upload"
    EXPORT = "export"
    IMPORT = "import"

    LOGO = "logo"


# --------------------------------------------------------------------------------------
# Drawing helpers
# --------------------------------------------------------------------------------------
def _pen(color: QColor, width: float = 2.0) -> QPen:
    """A round-capped, round-joined pen, which is what makes the icons look modern."""
    pen = QPen(color)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _stroke(painter: QPainter, color: QColor, width: float = 2.0) -> None:
    """Switch the painter to outline mode."""
    painter.setPen(_pen(color, width))
    painter.setBrush(Qt.BrushStyle.NoBrush)


def _fill(painter: QPainter, color: QColor) -> None:
    """Switch the painter to filled mode."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(color))


def _triangle(painter: QPainter, color: QColor, points: list[tuple[float, float]]) -> None:
    """Fill a polygon given as ``(x, y)`` pairs on the 24x24 grid."""
    _fill(painter, color)
    painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))


def _rounded(painter: QPainter, color: QColor, rect: tuple[float, float, float, float],
             radius: float = 2.0) -> None:
    """Fill a rounded rectangle given as ``(x, y, width, height)``."""
    _fill(painter, color)
    painter.drawRoundedRect(QRectF(*rect), radius, radius)


def _bar(painter: QPainter, color: QColor, x1: float, y1: float, x2: float, y2: float,
         width: float = 2.0) -> None:
    """Draw a single line segment."""
    painter.setPen(_pen(color, width))
    painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _circle(painter: QPainter, color: QColor, cx: float, cy: float, radius: float,
            filled: bool = True, width: float = 2.0) -> None:
    """Draw a circle, filled or outlined."""
    rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
    if filled:
        _fill(painter, color)
    else:
        _stroke(painter, color, width)
    painter.drawEllipse(rect)


def _arc(painter: QPainter, color: QColor, rect: tuple[float, float, float, float],
         start_deg: float, span_deg: float, width: float = 2.0) -> None:
    """Draw an elliptical arc.  Angles are in degrees, counter-clockwise from 3 o'clock."""
    _stroke(painter, color, width)
    path = QPainterPath()
    path.arcMoveTo(QRectF(*rect), start_deg)
    path.arcTo(QRectF(*rect), start_deg, span_deg)
    painter.drawPath(path)


# --------------------------------------------------------------------------------------
# Individual icons
# --------------------------------------------------------------------------------------
def _draw_play(painter: QPainter, color: QColor) -> None:
    _triangle(painter, color, [(8, 5), (19, 12), (8, 19)])


def _draw_pause(painter: QPainter, color: QColor) -> None:
    _rounded(painter, color, (7.5, 5, 3.6, 14), 1.4)
    _rounded(painter, color, (12.9, 5, 3.6, 14), 1.4)


def _draw_stop(painter: QPainter, color: QColor) -> None:
    _rounded(painter, color, (6.5, 6.5, 11, 11), 2.2)


def _draw_previous(painter: QPainter, color: QColor) -> None:
    """A bar plus a left-pointing triangle — the "previous track" glyph.

    The bar and the triangle apex are kept ~3 grid units apart.  They used to sit 1.1
    units apart, which is under one physical pixel at the 18 px the control bar renders,
    so the two shapes fused into an unreadable blob.
    """
    _rounded(painter, color, (4.1, 5.2, 2.3, 13.6), 1.0)
    _triangle(painter, color, [(19.7, 4.9), (19.7, 19.1), (9.4, 12.0)])


def _draw_next(painter: QPainter, color: QColor) -> None:
    """Mirror of :func:`_draw_previous`, with the same separation."""
    _triangle(painter, color, [(4.3, 4.9), (14.6, 12.0), (4.3, 19.1)])
    _rounded(painter, color, (17.6, 5.2, 2.3, 13.6), 1.0)


def _draw_reload(painter: QPainter, color: QColor) -> None:
    # An almost-closed circle with an arrowhead, the universal "refresh" glyph.
    _arc(painter, color, (4.5, 4.5, 15, 15), 60, 280)
    _triangle(painter, color, [(19.4, 4.2), (19.9, 10.4), (14.4, 7.0)])


def _draw_forward(painter: QPainter, color: QColor) -> None:
    _triangle(painter, color, [(5, 6), (12, 12), (5, 18)])
    _triangle(painter, color, [(12, 6), (19, 12), (12, 18)])


def _draw_backward(painter: QPainter, color: QColor) -> None:
    _triangle(painter, color, [(19, 6), (19, 18), (12, 12)])
    _triangle(painter, color, [(12, 6), (12, 18), (5, 12)])


def _speaker(painter: QPainter, color: QColor) -> None:
    """The body shared by the three volume icons."""
    _triangle(painter, color, [(4, 9.5), (8, 9.5), (12, 5.5), (12, 18.5), (8, 14.5), (4, 14.5)])


def _draw_volume_high(painter: QPainter, color: QColor) -> None:
    _speaker(painter, color)
    _arc(painter, color, (9.5, 7.5, 9, 9), -55, 110, 1.9)
    _arc(painter, color, (9.5, 4.5, 14, 15), -55, 110, 1.9)


def _draw_volume_low(painter: QPainter, color: QColor) -> None:
    _speaker(painter, color)
    _arc(painter, color, (9.5, 7.5, 9, 9), -55, 110, 1.9)


def _draw_volume_mute(painter: QPainter, color: QColor) -> None:
    _speaker(painter, color)
    _bar(painter, color, 15.0, 9.5, 20.5, 15.0, 2.0)
    _bar(painter, color, 20.5, 9.5, 15.0, 15.0, 2.0)


def _corner_brackets(painter: QPainter, color: QColor, inset: float, arm: float) -> None:
    """Draw four L-shaped corner brackets — the shared body of the fullscreen icons."""
    left, right = inset, _GRID - inset
    top, bottom = inset, _GRID - inset
    for x, y, dx, dy in (
        (left, top, 1, 1),
        (right, top, -1, 1),
        (left, bottom, 1, -1),
        (right, bottom, -1, -1),
    ):
        _bar(painter, color, x, y, x + arm * dx, y, 2.2)
        _bar(painter, color, x, y, x, y + arm * dy, 2.2)


def _draw_fullscreen(painter: QPainter, color: QColor) -> None:
    _corner_brackets(painter, color, inset=3.5, arm=5.5)


def _draw_fullscreen_exit(painter: QPainter, color: QColor) -> None:
    """Arrows pointing inward, the conventional "leave fullscreen" glyph."""
    for x1, y1, x2, y2, tip in (
        (4, 4, 9.5, 9.5, (4, 10.5)),
        (20, 4, 14.5, 9.5, (20, 10.5)),
        (4, 20, 9.5, 14.5, (4, 13.5)),
        (20, 20, 14.5, 14.5, (20, 13.5)),
    ):
        _bar(painter, color, x1, y1, x2, y2, 2.2)
    for points in (
        [(4.0, 3.6), (10.4, 3.6), (4.0, 10.0)],
        [(20.0, 3.6), (20.0, 10.0), (13.6, 3.6)],
        [(4.0, 20.4), (4.0, 14.0), (10.4, 20.4)],
        [(20.0, 20.4), (13.6, 20.4), (20.0, 14.0)],
    ):
        _triangle(painter, color, points)


def _draw_screenshot(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawRoundedRect(QRectF(3.0, 5.5, 18.0, 13.5), 2.6, 2.6)
    _circle(painter, color, 12.0, 12.2, 3.4, filled=False, width=2.0)
    # The viewfinder bump on top of the camera body.
    _rounded(painter, color, (8.6, 3.2, 5.2, 2.6), 1.0)


def _draw_settings(painter: QPainter, color: QColor) -> None:
    """A gear: a toothed wheel with a hub hole.

    Drawn as one *filled silhouette* — eight rounded teeth that deliberately overlap the
    hub, then the centre punched out.  The earlier version drew the teeth as detached
    spokes floating outside a thin ring, which left a visible gap between ring and teeth
    and read as a sun/spinner rather than a gear (worst at the 18 px the UI actually uses).
    A solid wheel is also the one form that stays unmistakable at that size.
    """
    _fill(painter, color)
    painter.save()
    painter.translate(12.0, 12.0)
    # Hub: radius 7.6 reaches well inside every tooth (teeth span radius 5.2 .. 10.9),
    # so the silhouette is a single connected shape.
    painter.drawEllipse(QRectF(-7.6, -7.6, 15.2, 15.2))
    for _ in range(8):
        painter.save()
        painter.rotate(45.0)
        painter.drawRoundedRect(QRectF(-1.9, -10.9, 3.8, 5.9), 1.2, 1.2)
        painter.restore()
        painter.rotate(45.0)
    painter.restore()

    # Punch the hub hole: without it the gear is just a cog-shaped disc.
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    painter.translate(12.0, 12.0)
    painter.drawEllipse(QRectF(-3.5, -3.5, 7.0, 7.0))
    painter.restore()


def _draw_subtitles(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawRoundedRect(QRectF(3.0, 5.0, 18.0, 14.0), 2.6, 2.6)
    _bar(painter, color, 6.5, 12.0, 11.5, 12.0, 1.9)
    _bar(painter, color, 13.8, 12.0, 17.5, 12.0, 1.9)
    _bar(painter, color, 6.5, 15.6, 15.5, 15.6, 1.9)


def _draw_audio(painter: QPainter, color: QColor) -> None:
    """A musical note, used to denote audio tracks."""
    _fill(painter, color)
    painter.drawEllipse(QRectF(5.4, 14.2, 5.2, 4.4))
    painter.drawEllipse(QRectF(13.4, 12.2, 5.2, 4.4))
    _rounded(painter, color, (9.4, 5.0, 1.9, 11.6), 0.8)
    _rounded(painter, color, (17.4, 3.0, 1.9, 11.6), 0.8)
    _rounded(painter, color, (9.4, 4.6, 9.9, 2.4), 0.8)


def _draw_speed(painter: QPainter, color: QColor) -> None:
    """A gauge with a needle, for playback speed."""
    _stroke(painter, color, 2.0)
    painter.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
    _bar(painter, color, 12.0, 12.0, 16.4, 7.6, 2.2)
    _circle(painter, color, 12.0, 12.0, 1.5)


def _draw_info(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
    _circle(painter, color, 12.0, 8.0, 1.25)
    _bar(painter, color, 12.0, 11.2, 12.0, 16.6, 2.1)


def _draw_aspect(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawRoundedRect(QRectF(2.6, 5.4, 18.8, 13.2), 2.2, 2.2)
    _bar(painter, color, 8.0, 5.6, 8.0, 18.4, 1.5)


def _draw_search(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.1)
    painter.drawEllipse(QRectF(4.2, 4.2, 11.6, 11.6))
    _bar(painter, color, 14.6, 14.6, 20.0, 20.0, 2.3)


def _draw_add(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 12.0, 5.0, 12.0, 19.0, 2.3)
    _bar(painter, color, 5.0, 12.0, 19.0, 12.0, 2.3)


def _draw_edit(painter: QPainter, color: QColor) -> None:
    """A pencil."""
    _triangle(painter, color, [(3.6, 20.4), (4.6, 15.6), (8.4, 19.4)])
    painter.save()
    painter.translate(12.0, 12.0)
    painter.rotate(-45.0)
    _rounded(painter, color, (-2.1, -8.4, 4.2, 14.4), 1.2)
    painter.restore()


def _draw_delete(painter: QPainter, color: QColor) -> None:
    """A waste bin."""
    _rounded(painter, color, (6.4, 7.4, 11.2, 12.6), 1.6)
    _rounded(painter, color, (4.0, 4.6, 16.0, 2.2), 1.0)
    _rounded(painter, color, (9.6, 2.6, 4.8, 1.8), 0.7)
    # Cut the two vertical slots out by painting them in the background is not possible here,
    # so they are drawn as lighter strokes using the painter's composition instead.
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    _rounded(painter, color, (10.3, 10.0, 1.5, 7.4), 0.7)
    _rounded(painter, color, (12.9, 10.0, 1.5, 7.4), 0.7)
    painter.restore()


def _star_points(cx: float, cy: float, outer: float, inner: float) -> list[tuple[float, float]]:
    """Compute the ten vertices of a five-pointed star."""
    import math

    points: list[tuple[float, float]] = []
    for index in range(10):
        radius = outer if index % 2 == 0 else inner
        # Start at the top (-90 degrees) so the star sits upright.
        angle = math.radians(-90 + index * 36)
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def _draw_star(painter: QPainter, color: QColor) -> None:
    _triangle(painter, color, _star_points(12.0, 12.4, 8.6, 3.6))


def _draw_star_filled(painter: QPainter, color: QColor) -> None:
    _triangle(painter, color, _star_points(12.0, 12.4, 8.9, 3.5))


def _draw_folder(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    path = QPainterPath()
    path.moveTo(3.2, 18.4)
    path.lineTo(3.2, 6.2)
    path.lineTo(9.4, 6.2)
    path.lineTo(11.4, 8.6)
    path.lineTo(20.8, 8.6)
    path.lineTo(20.8, 18.4)
    path.closeSubpath()
    painter.drawPath(path)


def _draw_link(painter: QPainter, color: QColor) -> None:
    """Two interlocking chain links, for "stream URL"."""
    _stroke(painter, color, 2.1)
    painter.drawRoundedRect(QRectF(2.8, 8.6, 9.4, 6.8), 3.4, 3.4)
    painter.drawRoundedRect(QRectF(11.8, 8.6, 9.4, 6.8), 3.4, 3.4)


def _draw_clock(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
    _bar(painter, color, 12.0, 7.0, 12.0, 12.4, 2.0)
    _bar(painter, color, 12.0, 12.4, 15.8, 14.6, 2.0)


def _draw_list(painter: QPainter, color: QColor) -> None:
    for index in range(3):
        y = 6.4 + index * 5.6
        _circle(painter, color, 5.4, y, 1.5)
        _rounded(painter, color, (8.8, y - 1.0, 11.6, 2.0), 1.0)


def _draw_close(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 6.0, 6.0, 18.0, 18.0, 2.3)
    _bar(painter, color, 18.0, 6.0, 6.0, 18.0, 2.3)


def _draw_minimize(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 6.0, 12.0, 18.0, 12.0, 2.3)


def _draw_maximize(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawRoundedRect(QRectF(5.5, 5.5, 13.0, 13.0), 1.6, 1.6)


def _draw_restore(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawRoundedRect(QRectF(5.5, 8.0, 10.5, 10.5), 1.6, 1.6)
    path = QPainterPath()
    path.moveTo(8.4, 8.0)
    path.lineTo(8.4, 5.5)
    path.lineTo(18.5, 5.5)
    path.lineTo(18.5, 15.6)
    path.lineTo(16.0, 15.6)
    painter.drawPath(path)


def _draw_chevron_down(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 6.5, 9.5, 12.0, 15.0, 2.2)
    _bar(painter, color, 12.0, 15.0, 17.5, 9.5, 2.2)


def _draw_chevron_up(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 6.5, 14.5, 12.0, 9.0, 2.2)
    _bar(painter, color, 12.0, 9.0, 17.5, 14.5, 2.2)


def _draw_chevron_left(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 14.5, 6.5, 9.0, 12.0, 2.2)
    _bar(painter, color, 9.0, 12.0, 14.5, 17.5, 2.2)


def _draw_chevron_right(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 9.5, 6.5, 15.0, 12.0, 2.2)
    _bar(painter, color, 15.0, 12.0, 9.5, 17.5, 2.2)


def _draw_success(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
    _bar(painter, color, 7.6, 12.4, 10.6, 15.6, 2.2)
    _bar(painter, color, 10.6, 15.6, 16.6, 8.8, 2.2)


def _draw_warning(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    path = QPainterPath()
    path.moveTo(12.0, 3.6)
    path.lineTo(21.4, 20.0)
    path.lineTo(2.6, 20.0)
    path.closeSubpath()
    painter.drawPath(path)
    _bar(painter, color, 12.0, 9.4, 12.0, 14.4, 2.1)
    _circle(painter, color, 12.0, 17.2, 1.15)


def _draw_error(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    painter.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
    _bar(painter, color, 8.8, 8.8, 15.2, 15.2, 2.2)
    _bar(painter, color, 15.2, 8.8, 8.8, 15.2, 2.2)


def _draw_info_circle(painter: QPainter, color: QColor) -> None:
    _draw_info(painter, color)


def _draw_sync(painter: QPainter, color: QColor) -> None:
    """Two opposed arrows, for subtitle synchronisation."""
    _arc(painter, color, (4.5, 4.5, 15, 15), 30, 130, 2.0)
    _triangle(painter, color, [(18.6, 3.8), (19.8, 9.4), (14.6, 7.2)])
    _arc(painter, color, (4.5, 4.5, 15, 15), 210, 130, 2.0)
    _triangle(painter, color, [(5.4, 20.2), (4.2, 14.6), (9.4, 16.8)])


def _draw_download(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 12.0, 3.6, 12.0, 14.6, 2.2)
    _triangle(painter, color, [(6.8, 11.0), (17.2, 11.0), (12.0, 17.2)])
    _bar(painter, color, 4.6, 20.0, 19.4, 20.0, 2.2)


def _draw_upload(painter: QPainter, color: QColor) -> None:
    _bar(painter, color, 12.0, 14.6, 12.0, 3.6, 2.2)
    _triangle(painter, color, [(6.8, 7.2), (17.2, 7.2), (12.0, 1.4)])
    _bar(painter, color, 4.6, 20.0, 19.4, 20.0, 2.2)


def _draw_export(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    path = QPainterPath()
    path.moveTo(14.4, 3.6)
    path.lineTo(20.4, 3.6)
    path.lineTo(20.4, 9.6)
    painter.drawPath(path)
    _bar(painter, color, 20.4, 3.6, 11.4, 12.6, 2.2)
    _bar(painter, color, 4.0, 8.4, 4.0, 20.4, 2.2)
    _bar(painter, color, 4.0, 20.4, 16.0, 20.4, 2.2)
    _bar(painter, color, 4.0, 8.4, 8.4, 8.4, 2.2)


def _draw_import(painter: QPainter, color: QColor) -> None:
    _stroke(painter, color, 2.0)
    path = QPainterPath()
    path.moveTo(3.6, 14.4)
    path.lineTo(3.6, 20.4)
    path.lineTo(9.6, 20.4)
    painter.drawPath(path)
    _bar(painter, color, 3.6, 20.4, 12.6, 11.4, 2.2)
    _bar(painter, color, 8.4, 4.0, 20.4, 4.0, 2.2)
    _bar(painter, color, 20.4, 4.0, 20.4, 16.0, 2.2)
    _bar(painter, color, 8.4, 4.0, 8.4, 8.4, 2.2)


def _draw_logo(painter: QPainter, color: QColor) -> None:
    """The application mark: a widescreen display with a play triangle, flanked by waves.

    The display is *landscape* (13.2 x 11.2 on the grid) — a portrait rounded rectangle
    reads as a phone or a tablet, which is the wrong product entirely.  The two broadcast
    arcs sit inside the canvas on both sides; a single arc clipped by the left edge, as an
    earlier revision had, reads as a smudge rather than a wave at 24 px.
    """
    # Broadcast waves first, so the display sits crisply on top of them.
    _arc(painter, color, (1.2, 8.6, 4.6, 6.8), 138, 84, 1.8)
    _arc(painter, color, (18.2, 8.6, 4.6, 6.8), -42, 84, 1.8)

    _stroke(painter, color, 1.9)
    painter.drawRoundedRect(QRectF(5.4, 6.4, 13.2, 11.2), 3.0, 3.0)
    _triangle(painter, color, [(10.6, 9.3), (15.4, 12.0), (10.6, 14.7)])


_ICONS: dict[str, Callable[[QPainter, QColor], None]] = {
    IconName.PLAY: _draw_play,
    IconName.PAUSE: _draw_pause,
    IconName.STOP: _draw_stop,
    IconName.PREVIOUS: _draw_previous,
    IconName.NEXT: _draw_next,
    IconName.RELOAD: _draw_reload,
    IconName.FORWARD: _draw_forward,
    IconName.BACKWARD: _draw_backward,
    IconName.VOLUME_HIGH: _draw_volume_high,
    IconName.VOLUME_LOW: _draw_volume_low,
    IconName.VOLUME_MUTE: _draw_volume_mute,
    IconName.FULLSCREEN: _draw_fullscreen,
    IconName.FULLSCREEN_EXIT: _draw_fullscreen_exit,
    IconName.SCREENSHOT: _draw_screenshot,
    IconName.SETTINGS: _draw_settings,
    IconName.SUBTITLES: _draw_subtitles,
    IconName.AUDIO: _draw_audio,
    IconName.SPEED: _draw_speed,
    IconName.INFO: _draw_info,
    IconName.ASPECT: _draw_aspect,
    IconName.SEARCH: _draw_search,
    IconName.ADD: _draw_add,
    IconName.EDIT: _draw_edit,
    IconName.DELETE: _draw_delete,
    IconName.STAR: _draw_star,
    IconName.STAR_FILLED: _draw_star_filled,
    IconName.FOLDER: _draw_folder,
    IconName.LINK: _draw_link,
    IconName.CLOCK: _draw_clock,
    IconName.LIST: _draw_list,
    IconName.CLOSE: _draw_close,
    IconName.MINIMIZE: _draw_minimize,
    IconName.MAXIMIZE: _draw_maximize,
    IconName.RESTORE: _draw_restore,
    IconName.CHEVRON_DOWN: _draw_chevron_down,
    IconName.CHEVRON_UP: _draw_chevron_up,
    IconName.CHEVRON_LEFT: _draw_chevron_left,
    IconName.CHEVRON_RIGHT: _draw_chevron_right,
    IconName.SUCCESS: _draw_success,
    IconName.WARNING: _draw_warning,
    IconName.ERROR: _draw_error,
    IconName.INFO_CIRCLE: _draw_info_circle,
    IconName.SYNC: _draw_sync,
    IconName.DOWNLOAD: _draw_download,
    IconName.UPLOAD: _draw_upload,
    IconName.EXPORT: _draw_export,
    IconName.IMPORT: _draw_import,
    IconName.LOGO: _draw_logo,
}


# --------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------
#: Rendered icons are cached because the UI asks for the same icon on every repaint.
_pixmap_cache: dict[tuple[str, str, int, float], QPixmap] = {}

#: Glyphs that encode a reading direction and therefore have to be swapped — not flipped —
#: in a right-to-left interface.  ``next`` is already drawn as the mirror of ``previous``,
#: so swapping the *name* is exactly equivalent to mirroring the artwork and keeps the
#: pixmap cache keyed on something meaningful.
#:
#: Deliberately a short list: play, pause, stop, reload, volume, screenshot and the
#: application mark carry no direction, and mirroring them would be wrong rather than
#: thorough.
_DIRECTIONAL_SWAPS: dict[str, str] = {
    IconName.PREVIOUS: IconName.NEXT,
    IconName.NEXT: IconName.PREVIOUS,
    IconName.FORWARD: IconName.BACKWARD,
    IconName.BACKWARD: IconName.FORWARD,
    IconName.CHEVRON_LEFT: IconName.CHEVRON_RIGHT,
    IconName.CHEVRON_RIGHT: IconName.CHEVRON_LEFT,
}


def directional(name: str, *, mirrored: bool) -> str:
    """The icon that points the right way for the current reading direction."""
    if not mirrored:
        return name
    return _DIRECTIONAL_SWAPS.get(name, name)


def pixmap(name: str, color: str = "#FFFFFF", size: int = 20, dpr: float = 1.0) -> QPixmap:
    """Render one icon to a :class:`QPixmap`.

    Parameters
    ----------
    name:
        Icon name, from :class:`IconName`.
    color:
        Any colour Qt understands, typically a hex string from the active theme.
    size:
        Logical size in pixels.
    dpr:
        Device pixel ratio, so the icon stays sharp on a high-DPI display.
    """
    key = (name, color, size, dpr)
    cached = _pixmap_cache.get(key)
    if cached is not None:
        return cached

    physical = max(1, int(round(size * dpr)))
    canvas = QPixmap(physical, physical)
    canvas.setDevicePixelRatio(dpr)
    canvas.fill(Qt.GlobalColor.transparent)

    draw = _ICONS.get(name)
    if draw is not None:
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        # Author on the 24x24 grid, then scale to the physical pixel size.
        painter.scale(physical / _GRID, physical / _GRID)
        try:
            draw(painter, QColor(color))
        finally:
            painter.end()

    _pixmap_cache[key] = canvas
    return canvas


def icon(name: str, color: str = "#FFFFFF", size: int = 20, dpr: float = 1.0) -> QIcon:
    """Build a :class:`QIcon` for *name*.

    The pixmap is rendered at the requested size and, when a device pixel ratio is supplied,
    a second copy is added at 2x so Qt can pick the sharp one automatically.
    """
    result = QIcon()
    result.addPixmap(pixmap(name, color, size, dpr))
    if dpr < 2.0:
        result.addPixmap(pixmap(name, color, size, 2.0))
    return result


def crisp_icon(name: str, color: str = "#FFFFFF", size: int = 20) -> QIcon:
    """Build a :class:`QIcon` that is sharp on the *current* screen's DPI.

    Standard call sites do not know the device pixel ratio, and a dpr-1 icon upscaled by a
    150% display looks soft.  This variant renders at the active screen's ratio (and 2x as a
    fallback for screens that differ), which is what every icon in the interface should use.
    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    dpr = screen.devicePixelRatio() if screen is not None else 1.0
    result = QIcon()
    result.addPixmap(pixmap(name, color, size, dpr))
    if abs(dpr - 2.0) > 1e-6:
        result.addPixmap(pixmap(name, color, size, 2.0))
    return result


def multi_icon(
    name: str,
    color: str = "#FFFFFF",
    sizes: tuple[int, ...] = (16, 20, 24, 32, 48, 64, 128, 256),
) -> QIcon:
    """Build a :class:`QIcon` carrying *name* at several sizes.

    Native window chrome (title bars, the taskbar, the Alt-Tab switcher) asks for a
    specific small size; an icon that only holds one large pixmap gets downscaled by the
    shell and looks soft.  Supplying the full ladder lets Windows pick the exact bitmap.
    """
    result = QIcon()
    for size in sizes:
        result.addPixmap(pixmap(name, color, size, 1.0))
    return result


def app_icon(color: str = "#3B82F6") -> QIcon:
    """The application icon, rendered at the standard window-icon sizes."""
    return multi_icon(IconName.LOGO, color)


def available_icons() -> list[str]:
    """Every registered icon name, used by the tests and the icon gallery."""
    return sorted(_ICONS)


def clear_cache() -> None:
    """Drop the rendered-pixmap cache, called when the theme accent colour changes."""
    _pixmap_cache.clear()


def write_logo_svg(destination: str | Path, color: str = "#3B82F6") -> Path:
    """Write the application logo as an SVG file.

    Needed by the build system: PyInstaller and the Windows shell require a real icon file
    for the executable, and an SVG is the only format that can be produced here without a
    binary asset.  :func:`build_ico` in the build script converts it to ``.ico``.
    """
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    svg = _logo_svg_markup(color)
    path.write_text(svg, encoding="utf-8")
    return path


def _logo_svg_markup(color: str) -> str:
    """Hand-written SVG for the logo, matching :func:`_draw_logo`.

    Written directly rather than serialised from QPainter because Qt has no SVG generator,
    and the shape is simple enough that hand-writing it is clearer than a conversion step.
    """
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" '
        'width="256" height="256">\n'
        "  <defs>\n"
        '    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">\n'
        '      <stop offset="0%" stop-color="#131A28"/>\n'
        '      <stop offset="100%" stop-color="#080C14"/>\n'
        "    </linearGradient>\n"
        "  </defs>\n"
        '  <rect width="256" height="256" rx="56" fill="url(#bg)"/>\n'
        f'  <g fill="none" stroke="{color}" stroke-width="19" stroke-linecap="round" '
        'opacity="0.6">\n'
        '    <path d="M34 96 A 40 40 0 0 0 34 160"/>\n'
        '    <path d="M222 96 A 40 40 0 0 1 222 160"/>\n'
        "  </g>\n"
        f'  <g fill="none" stroke="{color}" stroke-width="15" stroke-linecap="round" '
        'stroke-linejoin="round">\n'
        '    <rect x="58" y="68" width="140" height="120" rx="32"/>\n'
        '    <path d="M113 98 L164 128 L113 158 Z" fill="' + color + '" stroke="none"/>\n'
        "  </g>\n"
        "</svg>\n"
    )
