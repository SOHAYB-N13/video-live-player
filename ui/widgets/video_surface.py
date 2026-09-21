"""The video render target and its letterboxing container.

The architectural problem
-------------------------
libVLC paints into a native window handle, not into a Qt paint event.  Two consequences
shape this module:

**Qt must not try to paint the video widget.**  The surface is created as a native window
with a black background and opaque painting, and Qt is told nothing else about it.  Anything
the application wants to *draw* over the video therefore cannot be a child of this widget —
on Windows, a Qt child widget placed over a native child window is painted underneath it.
That is why the control bar is a sibling in the layout and notifications are separate
top-level windows, and it is also why subtitles must be rendered by libVLC itself.

**Aspect ratio cannot be a layout constraint.**  Because libVLC fills whatever rectangle it
was given, letterboxing is achieved by *sizing the surface* rather than by scaling the
picture.  :class:`VideoContainer` does exactly that, using the arithmetic in
:mod:`LiveStreamer.player.renderer`, which keeps the behaviour testable and identical at
every window size.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QSizePolicy, QWidget

from LiveStreamer.player.renderer import AspectRatioMode, Rect, compute_viewport
from LiveStreamer.ui import win32_window
from LiveStreamer.ui.themes.palettes import Palette

__all__ = ["VideoSurface", "VideoContainer"]

logger = logging.getLogger(__name__)

#: The video container must absorb all spare space in the layout.
_EXPANDING = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)


def _black_palette(widget: QWidget) -> None:
    """Force every colour role the platform style might use onto black.

    This is the letterbox guarantee: any surface the widget is asked to fill (window
    background, base, alternate rows) is black, so there is never a white edge around the
    video — in windowed mode, during the fullscreen transition, or after a resize.
    """
    qt_palette = widget.palette()
    for role in (
        QPalette.ColorRole.Window,
        QPalette.ColorRole.Base,
        QPalette.ColorRole.AlternateBase,
        QPalette.ColorRole.Button,
        QPalette.ColorRole.Highlight,
        QPalette.ColorRole.ToolTipBase,
    ):
        qt_palette.setColor(role, QColor("#000000"))
    widget.setPalette(qt_palette)


class VideoSurface(QWidget):
    """The native window libVLC renders into.

    Signals
    -------
    mouse_moved:
        Emitted on every mouse move.  The main window uses it to reveal the fullscreen
        controls and to restart the auto-hide timer.
    clicked / double_clicked:
        Used to toggle pause and fullscreen respectively.  A single click is reported
        after a short delay when a second click may still arrive, so a double-click never
        also produces a phantom pause toggle.
    wheel_scrolled:
        The wheel delta, so the wheel can adjust volume while over the video.
    """

    mouse_moved = Signal(QPoint)
    clicked = Signal()
    double_clicked = Signal()
    wheel_scrolled = Signal(int)

    #: Grace period in which a second click upgrades the first into a double-click.
    _DOUBLE_CLICK_WINDOW_MS = 260

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("VideoSurface")
        self._attached_handle = 0

        # A native window is mandatory: libVLC needs a real handle, and Qt must not
        # composite its own painting over the video.
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
        self.setAutoFillBackground(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(160, 90)
        _black_palette(self)

        # Single-click vs double-click arbitration: without this, a double-click to enter
        # fullscreen would first deliver two single-clicks and toggle pause twice.
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(self._DOUBLE_CLICK_WINDOW_MS)
        self._click_timer.timeout.connect(self._emit_single_click)
        self._pending_click = False

    # ==================================================================================
    # Engine binding
    # ==================================================================================
    def attach(self, engine: object) -> int:
        """Bind the engine's video output to this widget and return the window handle.

        The handle is only valid once the widget is a native window, which is why this is
        called after the window is shown rather than during construction.
        """
        handle = int(self.winId())
        self._attached_handle = handle
        try:
            engine.attach_video_window(handle)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - a backend failure must not crash the UI
            logger.exception("could not attach the video output to the surface")
        return handle

    def detach(self, engine: object) -> None:
        """Release the video output binding."""
        self._attached_handle = 0
        try:
            engine.attach_video_window(0)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            logger.debug("could not detach the video output", exc_info=True)

    @property
    def handle(self) -> int:
        """The native window handle, or ``0`` when not yet attached."""
        return self._attached_handle or int(self.winId())

    @property
    def is_attached(self) -> bool:
        """Whether the engine is currently rendering into this surface."""
        return self._attached_handle != 0

    # ==================================================================================
    # Click arbitration
    # ==================================================================================
    def _emit_single_click(self) -> None:
        """Fire the deferred single click when no second click arrived in time."""
        if self._pending_click:
            self._pending_click = False
            self.clicked.emit()

    # ==================================================================================
    # Events
    # ==================================================================================
    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.mouse_moved.emit(event.position().toPoint())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # Consume all button presses so the native window never forwards them to libVLC
        # (libVLC mouse input is already disabled at the backend; this is belt and braces).
        event.accept()
        # super() is deliberately not called: QWidget's default press handling can steal
        # mouse grab and break the subsequent release/double-click detection.

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            # Defer: if a second click lands within the window, mouseDoubleClickEvent
            # cancels this timer and no pause toggle is emitted.
            self._pending_click = True
            self._click_timer.start()
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self._pending_click = False
            self._click_timer.stop()
            self.double_clicked.emit()
        event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # angleDelta is in eighths of a degree; 120 units is one notch.
        self.wheel_scrolled.emit(event.angleDelta().y())
        event.accept()

    def apply_palette(self, palette: Palette) -> None:
        """The video surface is always black regardless of theme.

        Implemented so the theme walk does not need to special-case it; a themed video
        backdrop would tint the picture.
        """
        _black_palette(self)


class VideoContainer(QWidget):
    """Black letterbox area that positions the video surface inside it.

    The container is the widget the layout sees, and it owns the aspect-ratio decision.  When
    the mode changes or the window resizes, it recomputes the surface geometry with
    :func:`~LiveStreamer.player.renderer.compute_viewport` and repositions the surface — the
    picture is never stretched by Qt.
    """

    #: Emitted when the video area is resized, so the main window can persist geometry.
    resized = Signal(QSize)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("VideoSurface")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(True)
        _black_palette(self)
        self.setMinimumSize(240, 135)
        self.setSizePolicy(_EXPANDING)

        self.surface = VideoSurface(self)
        self.surface.move(0, 0)

        self._mode = AspectRatioMode.AUTO
        self._video_size = QSize(0, 0)
        self._empty_state: QWidget | None = None
        self._overlays: list[QWidget] = []
        #: overlay → the translucent backdrop window that sits directly behind it.
        self._glass: dict[QWidget, QWidget] = {}
        #: overlay → the requested ``(colour, opacity, radius)``, kept so the native half of the
        #: effect can be re-applied whenever Qt recreates a window handle.
        self._glass_spec: dict[QWidget, tuple[str, float, int]] = {}
        #: overlays whose backdrop already has a native repaint queued for this event-loop turn.
        self._glass_repaint_pending: set[QWidget] = set()

    # ==================================================================================
    # Floating overlays
    # ==================================================================================
    def add_overlay(self, widget: QWidget) -> None:
        """Float *widget* over the video, outside every layout.

        The overlay is repositioned manually on resize and NEVER participates in the
        geometry of the video surface: showing or hiding it must not resize, re-fit or
        move the video by a single pixel.  The widget is made a native window so it can
        reliably stack above the (also native) video surface on Windows.
        """
        widget.setParent(self)
        widget.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._overlays.append(widget)
        self._position_overlays()
        widget.raise_()

    # ==================================================================================
    # Glass backdrops
    # ==================================================================================
    def add_glass_backdrop(
        self, overlay: QWidget, *, colour: str, opacity: float, radius: int = 0
    ) -> QWidget:
        """Float a translucent backdrop directly behind *overlay*.

        A Qt child window **cannot** per-pixel composite over libVLC's native render
        surface: a stylesheet ``rgba()`` background is flattened onto the window's own
        opaque surface, so the video never shows through (measured: a 20 % background
        rendered as solid black).  The backdrop is therefore a *separate* native window
        that Windows itself blends — ``WS_EX_LAYERED`` + ``LWA_ALPHA`` — stacked above the
        video and below the overlay, while the overlay's own flat background is punched out
        with a colour key so it contributes only its content.  The result is a genuine
        glass panel whose text and icons stay fully opaque and crisp.

        *radius* rounds the panel.  Uniform alpha cannot follow a rounded shape, so the
        radius is applied by clipping both native windows to a rounded region — without it
        the tint would show as a square of colour beyond the rounded border.

        The window-manager half of that is applied asynchronously — see
        :meth:`_schedule_glass` for why it must never run inside a constructor.

        Because the backdrop is a native sibling that sits *below* an opaque native sibling of
        identical geometry, Qt will never paint it on its own (see
        :func:`~LiveStreamer.ui.win32_window.paint_window_background`), so its surface is written
        directly: once here, and again after every paint of the overlay it belongs to.  Without
        that, Windows keeps re-seeding the surface with the controller as it looked a moment
        earlier — the ghost controller.

        From here on the backdrop mirrors the overlay's geometry and visibility.
        """
        backdrop = QWidget(self)
        backdrop.setObjectName("GlassBackdrop")
        backdrop.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        backdrop.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        backdrop.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        backdrop.setVisible(False)
        backdrop.lower()

        self._glass[overlay] = backdrop
        overlay.installEventFilter(self)
        backdrop.installEventFilter(self)
        self._paint_glass(overlay, colour, opacity, radius)
        self._position_overlays()

        if overlay.isVisible():
            backdrop.setVisible(True)
            self._raise_overlays()
        self._schedule_glass(overlay)
        return backdrop

    def _paint_glass(
        self, overlay: QWidget, colour: str, opacity: float, radius: int | None = None
    ) -> None:
        """Apply the Qt-side half: the flat backdrop colour and the remembered spec."""
        backdrop = self._glass.get(overlay)
        if backdrop is None:
            return
        previous = self._glass_spec.get(overlay)
        if radius is None:
            radius = previous[2] if previous else 0
        self._glass_spec[overlay] = (colour, float(opacity), int(radius))
        backdrop.setStyleSheet(
            f"QWidget#GlassBackdrop {{ background-color: {colour}; }}"
        )

    def _schedule_glass(self, overlay: QWidget) -> None:
        """Queue the native half of the glass effect for the next event-loop turn.

        ``SetWindowLongPtrW``/``SetLayeredWindowAttributes`` mutate the extended style of a
        window Qt owns.  Running that *during* ``MainWindow.__init__`` — before the
        top-level window has been realised and painted — corrupts Qt's window state, and
        the process dies with an access violation a few statements later (reproduced
        deterministically: 100 % crash inside ``_wire_events``).  Deferring by a single
        event-loop turn is completely stable, so the native calls are never allowed to run
        synchronously from a constructor.

        The timer is bound to ``self`` so it is cancelled if the container dies first.
        """
        QTimer.singleShot(0, self, lambda: self._apply_glass_native(overlay))

    def _apply_glass_native(self, overlay: QWidget) -> None:
        """Hand the translucency (and the rounded outline) to the window manager."""
        try:
            backdrop = self._glass.get(overlay)
            spec = self._glass_spec.get(overlay)
            if backdrop is None or spec is None:
                return
            colour, opacity, radius = spec
            backdrop_hwnd = int(backdrop.winId())
            overlay_hwnd = int(overlay.winId())
            win32_window.set_window_alpha(backdrop_hwnd, opacity)
            win32_window.set_window_colour_key(overlay_hwnd, colour)
            if radius > 0:
                # Physical pixels: the region is expressed in the window's own coordinates,
                # which are device pixels, while the radius is a logical design token.
                scale = float(overlay.devicePixelRatioF() or 1.0)
                physical = max(1, int(round(radius * scale)))
                # Both windows are clipped, not just the backdrop: the overlay's corner
                # pixels are outside its rounded stylesheet background and would otherwise
                # show as opaque squares over the rounded tint.
                win32_window.set_window_round_region(backdrop_hwnd, physical)
                win32_window.set_window_round_region(overlay_hwnd, physical)

            # Qt will never paint the backdrop, so its surface has to be written here instead.
            # The backdrop is a native child window sharing its rectangle with the overlay, which
            # Qt treats as an opaque sibling *above* it; the repaint manager therefore considers
            # the backdrop permanently obscured and skips it — ``update()``, ``repaint()``,
            # ``WA_OpaquePaintEvent`` and the transparency attributes are all measured no-ops.
            # Windows owns the surface as a result, and seeds every invalidated region from the
            # screen, capturing the controller *before* the overlay repaints.  Each handle
            # movement therefore left a frozen copy of the previous handle behind the live one —
            # the ghost, and they accumulated.  Filling the surface with the tint colour directly
            # is the only way to make its contents deterministic (``UpdateLayeredWindow``, the
            # principled answer, is refused for child windows).
            win32_window.paint_window_background(backdrop_hwnd, colour)
        except Exception:  # noqa: BLE001 - a cosmetic effect must never break the UI
            logger.debug("could not apply the glass backdrop", exc_info=True)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        """Keep a glass backdrop in lock-step with the overlay it sits behind."""
        kind = event.type()
        backdrop = self._glass.get(obj)
        if backdrop is not None:
            if kind == QEvent.Type.Show:
                backdrop.setVisible(True)
                self._raise_overlays()
                # A freshly shown backdrop can carry a surface seeded before it was visible, so
                # re-run the glass pass once the event loop has settled.  Deferred for the same
                # reason as everywhere else: the native calls must never run synchronously while
                # a window is being realised.
                self._schedule_glass(obj)
            elif kind == QEvent.Type.Hide:
                backdrop.setVisible(False)
            elif kind == QEvent.Type.Paint:
                # Windows re-seeds the backdrop's surface from the screen every time the overlay
                # invalidates the rectangle they share, and the seed is the controller as it
                # looked *before* this paint — i.e. the ghost.  Rewriting the surface after each
                # of the overlay's own paints is what keeps it deterministic.  This is driven by
                # the overlay's real repaints (a value change, the timer ticking, a resize), so it
                # is not a repaint loop and it costs one flat rectangle fill.
                self._schedule_glass_repaint(obj)
            elif kind == QEvent.Type.WinIdChange:
                # Qt recreated the native window, so WS_EX_LAYERED went with the old one.
                self._schedule_glass(obj)
        elif kind == QEvent.Type.WinIdChange:
            for overlay, candidate in self._glass.items():
                if candidate is obj:
                    self._schedule_glass(overlay)
                    break
        return super().eventFilter(obj, event)

    def _schedule_glass_repaint(self, overlay: QWidget) -> None:
        """Queue a native rewrite of *overlay*'s backdrop surface for the next event-loop turn.

        Coalesced deliberately: dragging the volume slider, the timeline ticking and a resize can
        all repaint the overlay within one turn, and one fill is enough for all of them.
        """
        if overlay in self._glass_repaint_pending:
            return
        self._glass_repaint_pending.add(overlay)
        QTimer.singleShot(0, self, lambda: self._flush_glass_repaint(overlay))

    def _flush_glass_repaint(self, overlay: QWidget) -> None:
        """Rewrite the backdrop's surface with the tint colour, undoing any screen seeding."""
        self._glass_repaint_pending.discard(overlay)
        backdrop = self._glass.get(overlay)
        spec = self._glass_spec.get(overlay)
        if backdrop is None or spec is None or not backdrop.isVisible():
            return
        win32_window.paint_window_background(int(backdrop.winId()), spec[0])

    def _position_overlays(self) -> None:
        """Pin every overlay (and its glass backdrop) to the bottom edge of the container."""
        inset = 8
        for overlay in self._overlays:
            hint = overlay.sizeHint()
            width = max(0, self.width() - inset * 2)
            height = hint.height()
            rect = QRect(inset, max(0, self.height() - height - inset), width, height)
            previous = overlay.geometry()
            # ``setGeometry`` is called unconditionally (the overlay must follow the
            # container even when only its origin moved), so "did anything change?" has to be
            # answered from the rectangles rather than from within the branch.
            changed = rect != previous
            resized = rect.size() != previous.size()
            overlay.setGeometry(rect)
            backdrop = self._glass.get(overlay)
            if backdrop is not None:
                # Exactly the overlay's rectangle: the two are one visual surface.
                backdrop.setGeometry(rect)
                if changed:
                    # The backdrop's surface is a real window that Windows seeds from the
                    # screen, and it is written only by the native glass pass — so *any*
                    # change to the rectangle it occupies has to be followed by a rewrite,
                    # not just a size change.  The rounded region is expressed in the
                    # window's own coordinates, so ``_schedule_glass`` is what rebuilds it;
                    # it also re-fills the surface, which is what stops a moved backdrop
                    # from leaving its old tint behind (measured: a fullscreen transition
                    # followed by the deferred ``_sync_video_surface`` relayout left the
                    # controller's tint at the pre-transition rectangle — the second,
                    # buttonless "controller" that appeared in fullscreen).
                    self._schedule_glass(overlay)

    def _raise_overlays(self) -> None:
        """Keep overlays stacked above the video surface after any raise of the surface.

        Each glass backdrop is raised first so it ends up *below* its own overlay.
        """
        for overlay in self._overlays:
            backdrop = self._glass.get(overlay)
            if backdrop is not None:
                backdrop.raise_()
            overlay.raise_()

    # ==================================================================================
    # Empty state
    # ==================================================================================
    def set_empty_state(self, overlay: QWidget) -> None:
        """Install the empty-state overlay painted across this container.

        The overlay is a child widget *behind* the native video surface: while media is
        loaded the surface (hidden or black) owns the area, and the overlay is only made
        visible when there is nothing to render, at which point the surface is hidden so a
        native window can never paint over it.
        """
        self._empty_state = overlay
        overlay.setParent(self)
        overlay.setGeometry(0, 0, self.width(), self.height())
        overlay.lower()
        overlay.setVisible(False)
        self.surface.raise_()
        self._raise_overlays()
        self.set_empty(True)

    # ==================================================================================
    # Aspect ratio
    # ==================================================================================
    @property
    def aspect_mode(self) -> AspectRatioMode:
        """The active aspect-ratio mode."""
        return self._mode

    def set_aspect_mode(self, mode: AspectRatioMode) -> None:
        """Change how the picture is fitted and re-lay out immediately."""
        if mode == self._mode:
            return
        self._mode = mode
        self._relayout()

    def set_video_size(self, width: int, height: int) -> None:
        """Inform the container of the source resolution.

        Called when the engine reports the stream's dimensions, so that "default" mode can
        letterbox correctly instead of assuming 16:9.
        """
        new_size = QSize(max(0, width), max(0, height))
        if new_size == self._video_size:
            return
        self._video_size = new_size
        self._relayout()

    def set_empty(self, empty: bool) -> None:
        """Show the empty-state artwork and hide the render target while nothing plays."""
        if self._empty_state is not None:
            self._empty_state.setVisible(empty)
        # Hide the native window while idle: it is black anyway, and hiding it guarantees
        # it cannot composite over the empty-state artwork on any platform.
        self.surface.setVisible(not empty)
        if not empty:
            self.surface.raise_()
            self._raise_overlays()

    @property
    def video_size(self) -> QSize:
        """The known source resolution, or a null size before it is reported."""
        return QSize(self._video_size)

    def viewport(self) -> Rect:
        """The rectangle the video currently occupies, relative to this container."""
        return compute_viewport(
            self.width(),
            self.height(),
            self._video_size.width(),
            self._video_size.height(),
            self._mode,
        )

    # ==================================================================================
    # Layout
    # ==================================================================================
    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        if self._empty_state is not None:
            self._empty_state.setGeometry(0, 0, self.width(), self.height())
        self._relayout()
        # Overlay repositioning is triggered by the *container* resizing — the only
        # legitimate trigger.  Overlay show/hide never reaches this method.
        self._position_overlays()
        self.resized.emit(event.size())

    def _relayout(self) -> None:
        """Reposition the surface to the computed viewport."""
        rect = self.viewport()
        if rect.is_empty:
            # Unknown video size: fill the container completely rather than showing a
            # grey/unpainted gap.  libVLC letterboxes internally when it knows the ratio.
            self.surface.setGeometry(0, 0, self.width(), self.height())
            return

        if self._mode is AspectRatioMode.CROP:
            # "Crop to fill" produces a rectangle larger than the container; the surface is
            # clipped to the container bounds so the overflow is cut off rather than shown.
            target = QRect(
                max(0, rect.x),
                max(0, rect.y),
                min(rect.width, self.width()),
                min(rect.height, self.height()),
            )
        else:
            target = QRect(rect.x, rect.y, rect.width, rect.height)

        if target != self.surface.geometry():
            self.surface.setGeometry(target)

    def apply_palette(self, palette: Palette) -> None:
        """Keep the letterbox black; see :mod:`video_surface` module docs."""
        _black_palette(self)
        self.surface.apply_palette(palette)
        # The glass colour and its opacity are palette tokens, so a theme change has to
        # reach the native window styles too.
        for overlay in list(self._glass):
            self._paint_glass(
                overlay,
                palette.control_glass,
                palette.control_glass_opacity,
                palette.radius_large,
            )
            self._schedule_glass(overlay)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Re-arm the glass once the container is realised.

        The window handles only exist after the top-level window is shown, so this is the
        first moment the native half can safely run; it is still deferred one turn because
        a show event can be delivered while the window is only half-built.
        """
        super().showEvent(event)
        for overlay in list(self._glass):
            self._schedule_glass(overlay)
