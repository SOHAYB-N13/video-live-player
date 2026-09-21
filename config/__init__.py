"""Configuration layer: application settings, persistence and path discovery.

This package is intentionally free of any UI or playback dependency so that it can be
imported from anywhere in the application (including tests and build scripts).
"""

from LiveStreamer.config.settings import (
    AppSettings,
    PlaybackSettings,
    SubtitleSettings,
    UISettings,
    NetworkSettings,
    PathSettings,
)
from LiveStreamer.config.manager import ConfigManager, get_config_manager

__all__ = [
    "AppSettings",
    "PlaybackSettings",
    "SubtitleSettings",
    "UISettings",
    "NetworkSettings",
    "PathSettings",
    "ConfigManager",
    "get_config_manager",
]
