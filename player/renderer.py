"""Video surface geometry: aspect-ratio handling and letterbox computation.

Because libVLC renders directly into a native window handle, the application cannot rely
on a Qt layout to letterbox the video — the backend paints into whatever rectangle the
window occupies.  This module owns the arithmetic that keeps the picture correctly
proportioned: it computes the exact viewport rectangle for the current aspect-ratio mode,
which the UI then applies with ``setAspectRatio`` / window sizing and which the tests
verify numerically.

Keeping the maths here (rather than inline in a widget) means the behaviour is testable
without a display server and identical across platforms.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from LiveStreamer.i18n import t

__all__ = [
    "AspectRatioMode",
    "Rect",
    "compute_viewport",
    "mode_requires_crop",
    "snap_to_supported_ratio",
]

#: Catalog key per mode that has a *translatable* label.  The fixed ratios are absent on
#: purpose: ``16:9`` is written identically in every language.
_ASPECT_KEYS: dict["AspectRatioMode", str] = {}


class AspectRatioMode(str, Enum):
    """How the picture is fitted into the available surface."""

    #: Preserve the source aspect ratio, letterboxing as needed (the default).
    AUTO = "auto"
    #: Stretch to fill, ignoring the source ratio (distorts the picture).
    STRETCH = "stretch"
    #: Fill the surface completely, cropping the overflow (no letterbox, no distortion).
    CROP = "crop"
    RATIO_16_9 = "16:9"
    RATIO_4_3 = "4:3"
    RATIO_21_9 = "21:9"
    RATIO_1_1 = "1:1"

    @property
    def label(self) -> str:
        """Human readable menu label, in the active language.

        The numeric ratios are written the same way everywhere and stay literal.
        """
        key = _ASPECT_KEYS.get(self)
        return t(key) if key else self.value

    @property
    def fixed_ratio(self) -> float | None:
        """The ratio this mode forces, or ``None`` when it follows the source."""
        return {
            AspectRatioMode.RATIO_16_9: 16 / 9,
            AspectRatioMode.RATIO_4_3: 4 / 3,
            AspectRatioMode.RATIO_21_9: 21 / 9,
            AspectRatioMode.RATIO_1_1: 1.0,
        }.get(self)


#: Populated after the class exists, so the enum members can be referenced directly.
_ASPECT_KEYS.update(
    {
        AspectRatioMode.AUTO: "aspect.auto",
        AspectRatioMode.STRETCH: "aspect.stretch",
        AspectRatioMode.CROP: "aspect.crop",
    }
)


@dataclass(frozen=True, slots=True)
class Rect:
    """An integer rectangle, mirroring the semantics of ``QRect`` without the dependency."""

    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0

    @property
    def is_empty(self) -> bool:
        return self.width <= 0 or self.height <= 0

    @property
    def ratio(self) -> float:
        return (self.width / self.height) if self.height else 0.0

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.width, self.height)


def compute_viewport(
    container_width: int,
    container_height: int,
    video_width: int,
    video_height: int,
    mode: AspectRatioMode = AspectRatioMode.AUTO,
) -> Rect:
    """Return the rectangle the video should occupy inside the container.

    Parameters
    ----------
    container_width, container_height:
        Size of the surface the video must fit into, in device pixels.
    video_width, video_height:
        Native size of the video stream.  When either is unknown the source ratio falls
        back to 16:9, which is the least surprising default for modern content.
    mode:
        Fitting strategy.

    Returns
    -------
    Rect
        The target rectangle, centred within the container.  Always at least 1x1 for a
        non-degenerate container, so callers never have to guard against empty geometry.

    Examples
    --------
    A 1920x1080 stream in a 1000x1000 surface letterboxes with bars top and bottom:

    >>> compute_viewport(1000, 1000, 1920, 1080).as_tuple()
    (0, 219, 1000, 562)
    """
    if container_width <= 0 or container_height <= 0:
        return Rect()

    source_ratio = _effective_ratio(video_width, video_height, mode)
    container_ratio = container_width / container_height

    if mode is AspectRatioMode.STRETCH:
        # Distortion is the point of this mode: fill the container exactly.
        return Rect(0, 0, container_width, container_height)

    if mode is AspectRatioMode.CROP:
        # Fill the container and let the overflow be clipped.  The rectangle is therefore
        # *larger* than the container on one axis; the caller is responsible for clipping.
        if source_ratio > container_ratio:
            width = round(container_height * source_ratio)
            height = container_height
        else:
            width = container_width
            height = round(container_width / source_ratio)
        return Rect(
            x=(container_width - width) // 2,
            y=(container_height - height) // 2,
            width=max(1, width),
            height=max(1, height),
        )

    # Letterbox / pillarbox: fit inside while preserving the ratio.
    if source_ratio > container_ratio:
        width = container_width
        height = round(container_width / source_ratio)
    else:
        height = container_height
        width = round(container_height * source_ratio)

    width = max(1, min(width, container_width))
    height = max(1, min(height, container_height))
    return Rect(
        x=(container_width - width) // 2,
        y=(container_height - height) // 2,
        width=width,
        height=height,
    )


def _effective_ratio(
    video_width: int, video_height: int, mode: AspectRatioMode
) -> float:
    """Resolve the ratio to fit, honouring a forced mode over the source."""
    forced = mode.fixed_ratio
    if forced is not None:
        return forced
    if video_width > 0 and video_height > 0:
        return video_width / video_height
    return 16 / 9


def mode_requires_crop(mode: AspectRatioMode) -> bool:
    """Whether *mode* can produce a rectangle larger than the container."""
    return mode is AspectRatioMode.CROP


def snap_to_supported_ratio(width: int, height: int, tolerance: float = 0.03) -> AspectRatioMode:
    """Map a source resolution onto the closest preset ratio, for display in the UI.

    Used only for labelling ("this stream is 16:9"), never to change playback behaviour.
    """
    if width <= 0 or height <= 0:
        return AspectRatioMode.AUTO
    ratio = width / height
    for mode in (
        AspectRatioMode.RATIO_16_9,
        AspectRatioMode.RATIO_4_3,
        AspectRatioMode.RATIO_21_9,
        AspectRatioMode.RATIO_1_1,
    ):
        preset = mode.fixed_ratio
        if preset and abs(ratio - preset) / preset <= tolerance:
            return mode
    return AspectRatioMode.AUTO
