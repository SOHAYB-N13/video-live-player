"""Configuration loading, validation, migration and atomic persistence.

The :class:`ConfigManager` is the single source of truth for runtime settings.  It is
deliberately dependency-light (Pydantic + stdlib) so that it can be imported by the
build script, the test-suite and the UI alike.

Key behaviours
--------------
* **Atomic writes** – the settings file is written to a temporary sibling and then
  replaced, so a crash mid-write can never corrupt the user's configuration.
* **Corruption recovery** – a malformed JSON file is quarantined as
  ``settings.json.corrupt-<timestamp>`` and defaults are restored instead of crashing
  the application on start-up.
* **Schema migration** – ``_migrate_document`` upgrades older documents before
  validation, keeping forward compatibility simple.
* **Observer hooks** – interested subsystems can subscribe to change notifications
  without the config layer knowing anything about them.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from LiveStreamer.config.settings import (
    ApplicationSettings,
    LoggingSettings,
    RootSettings,
    UISettings,
)

__all__ = ["ConfigManager", "get_config_manager", "SettingsChangedCallback"]

SettingsChangedCallback = Callable[[RootSettings], None]

CONFIG_FILENAME = "settings.json"
SCHEMA_VERSION = 2

#: Accent values the UI shipped with before the "premium dark navy / blue" redesign.  A
#: stored value equal to one of these is a *default*, not a choice the user made, so the
#: migration is free to replace it.  A value the user picked by hand is left untouched.
_LEGACY_DEFAULT_ACCENTS = frozenset({"#E0344A", "#F04D62", "#C2263B", "#33202A"})

#: The accent a fresh installation should use.  Read from the settings model rather than
#: duplicated here, so the two can never drift apart.
_DEFAULT_ACCENT = str(UISettings.model_fields["accent_color"].default)


class ConfigManager:
    """Owns the on-disk configuration document and its runtime representation."""

    def __init__(self, app_name: str = "LiveStreamer", base_dir: Path | None = None) -> None:
        self._app_name = app_name
        self._lock = threading.RLock()
        self._observers: list[SettingsChangedCallback] = []
        self._base_dir = Path(base_dir) if base_dir else self._discover_base_dir(app_name)
        self._config_path = self._base_dir / CONFIG_FILENAME
        self._document: RootSettings = RootSettings()
        self._path_model_ready = False

    # ----------------------------------------------------------------------------------
    # Construction / discovery
    # ----------------------------------------------------------------------------------
    @staticmethod
    def _discover_base_dir(app_name: str) -> Path:
        """Return the directory that holds configuration and data.

        The location follows each platform's convention so the application behaves like
        a native citizen: ``%APPDATA%`` on Windows, ``~/Library/Application Support`` on
        macOS and ``$XDG_CONFIG_HOME`` elsewhere.

        Two overrides exist, in this order:

        ``LIVESTREAMER_HOME``
            An explicit environment variable.  The test-suite uses it to give every harness
            a private data directory; a portable launcher may set it too.
        ``<executable directory>/<app_name>.portable``
            An opt-in marker file.  A portable build must be able to leave nothing behind on
            the host, and the only way to arrange that is to keep the data beside the
            executable — but that is exactly what an *installed* build must never do, because
            its directory is under ``C:\\Program Files`` and is not writable without
            elevation.  A marker file makes the choice explicit instead of guessing it from
            the install location.
        """
        override = os.environ.get("LIVESTREAMER_HOME")
        if override:
            return Path(override).expanduser().resolve()

        try:
            from LiveStreamer.app.paths import executable_path

            executable_dir = executable_path().parent
        except Exception:  # noqa: BLE001 - path discovery must never block start-up
            executable_dir = Path(sys.executable).resolve().parent

        if (executable_dir / f"{app_name}.portable").is_file():
            return executable_dir / "data"

        system = platform.system()
        home = Path.home()
        if system == "Windows":
            root = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
            return root / app_name
        if system == "Darwin":
            return home / "Library" / "Application Support" / app_name
        root = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
        return root / app_name

    # ----------------------------------------------------------------------------------
    # Properties
    # ----------------------------------------------------------------------------------
    @property
    def base_dir(self) -> Path:
        """Directory containing the settings file and the application database."""
        return self._base_dir

    @property
    def config_path(self) -> Path:
        """Absolute path of ``settings.json``."""
        return self._config_path

    @property
    def settings(self) -> RootSettings:
        """Immutable-by-convention view of the current configuration document."""
        return self._document

    @property
    def application(self) -> ApplicationSettings:
        """Shortcut to the user-facing settings sections."""
        return self._document.application

    @property
    def logging(self) -> LoggingSettings:
        """Shortcut to the logging section."""
        return self._document.logging

    # ----------------------------------------------------------------------------------
    # Lifecycle
    # ----------------------------------------------------------------------------------
    def load(self) -> RootSettings:
        """Load and validate the configuration, creating defaults when necessary."""
        with self._lock:
            self._base_dir.mkdir(parents=True, exist_ok=True)
            raw: dict[str, Any] = {}
            if self._config_path.exists():
                try:
                    raw = json.loads(self._config_path.read_text(encoding="utf-8"))
                    if not isinstance(raw, dict):
                        raise ValueError("configuration root must be a JSON object")
                except (json.JSONDecodeError, OSError, ValueError) as exc:
                    self._quarantine_corrupt_file(exc)
                    raw = {}

            raw = self._migrate_document(raw)
            try:
                self._document = RootSettings.model_validate(raw)
            except ValidationError:
                # A structurally valid JSON with invalid values: keep the good parts.
                self._document = self._salvage(raw)

            self._resolve_paths()
            self._path_model_ready = True
            return self._document

    def save(self) -> None:
        """Atomically persist the current configuration document."""
        with self._lock:
            self._base_dir.mkdir(parents=True, exist_ok=True)
            payload = self._document.model_dump(mode="json")
            # PathSettings is derived state; never bake machine-specific paths into the
            # user's configuration file or the file becomes non-portable.
            payload.get("application", {}).pop("paths", None)
            serialized = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False)

            fd, tmp_name = tempfile.mkstemp(
                prefix=".settings-", suffix=".tmp", dir=str(self._base_dir)
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(serialized)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_name, self._config_path)
            except BaseException:
                Path(tmp_name).unlink(missing_ok=True)
                raise

    def update(self, **sections: Any) -> RootSettings:
        """Merge top-level sections, persist the result and notify observers."""
        with self._lock:
            document = self._document.model_dump(mode="python")
            for key, value in sections.items():
                if key not in document:
                    raise KeyError(f"unknown configuration section: {key!r}")
                if isinstance(document[key], dict) and isinstance(value, dict):
                    document[key].update(value)
                else:
                    document[key] = value
            self._document = RootSettings.model_validate(document)
            self._resolve_paths()
            self.save()
        self._notify()
        return self._document

    def reload(self) -> RootSettings:
        """Re-read the settings file from disk and notify observers."""
        document = self.load()
        self._notify()
        return document

    def reset_to_defaults(self) -> RootSettings:
        """Restore factory defaults while keeping the resolved runtime paths."""
        with self._lock:
            paths = self._document.application.paths
            self._document = RootSettings()
            self._document.application.paths = paths
            self.save()
        self._notify()
        return self._document

    # ----------------------------------------------------------------------------------
    # Observers
    # ----------------------------------------------------------------------------------
    def subscribe(self, callback: SettingsChangedCallback) -> Callable[[], None]:
        """Register *callback* and return an unsubscribe function."""
        self._observers.append(callback)

        def _unsubscribe() -> None:
            try:
                self._observers.remove(callback)
            except ValueError:  # pragma: no cover - already removed
                pass

        return _unsubscribe

    def _notify(self) -> None:
        for callback in list(self._observers):
            try:
                callback(self._document)
            except Exception:  # noqa: BLE001 - a bad observer must not break settings
                # Logging is not available at this layer; swallow and continue.
                continue

    # ----------------------------------------------------------------------------------
    # Paths
    # ----------------------------------------------------------------------------------
    def _resolve_paths(self) -> None:
        """Populate ``application.paths`` with concrete directories and create them."""
        paths = self._document.application.paths
        paths.data_dir = str(self._base_dir)
        paths.config_file = str(self._config_path)
        paths.database_file = str(self._base_dir / "livestreamer.db")
        paths.logs_dir = str(self._base_dir / "logs")
        paths.cache_dir = str(self._base_dir / "cache")
        paths.screenshots_dir = str(Path.home() / "Pictures" / self._app_name)
        paths.subtitles_dir = str(self._base_dir / "subtitles")

        for directory in (
            paths.data_dir,
            paths.logs_dir,
            paths.cache_dir,
            paths.screenshots_dir,
            paths.subtitles_dir,
        ):
            try:
                Path(directory).mkdir(parents=True, exist_ok=True)
            except OSError:
                # A read-only home directory must not prevent the application from
                # starting; the affected feature degrades gracefully.
                continue

    # ----------------------------------------------------------------------------------
    # Recovery helpers
    # ----------------------------------------------------------------------------------
    def _quarantine_corrupt_file(self, error: Exception) -> None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = self._config_path.with_suffix(f".json.corrupt-{stamp}")
        try:
            shutil.move(str(self._config_path), str(target))
        except OSError:
            try:
                self._config_path.unlink()
            except OSError:
                pass
        self._last_error = error

    def _salvage(self, raw: dict[str, Any]) -> RootSettings:
        """Build a valid document from partially invalid input.

        Sections that fail validation fall back to defaults while the remaining,
        well-formed sections are preserved.
        """
        defaults = RootSettings()
        salvaged: dict[str, Any] = {"version": SCHEMA_VERSION}
        for section in ("application", "logging"):
            candidate = raw.get(section)
            if not isinstance(candidate, dict):
                continue
            try:
                merged = defaults.model_dump(mode="python")[section]
                merged.update(candidate)
                # Validate the whole document with only this section replaced.
                parsed = RootSettings.model_validate({section: merged})
                salvaged[section] = parsed.model_dump(mode="python")[section]
            except ValidationError:
                continue
        return RootSettings.model_validate(salvaged)

    @staticmethod
    def _migrate_document(raw: dict[str, Any]) -> dict[str, Any]:
        """Upgrade an on-disk document to the current schema version."""
        document = dict(raw)
        version = int(document.get("version", 0) or 0)

        # v0 -> v1: the original flat schema nested ``player``/``subtitles`` directly at
        # the root; fold them into ``application``.
        if version < 1:
            application = document.setdefault("application", {})
            if isinstance(application, dict):
                for legacy_key in ("player", "subtitle", "interface", "network"):
                    if legacy_key in document:
                        application.setdefault(legacy_key, document.pop(legacy_key))
            document["version"] = 1

        # v1 -> v2: the interface was redesigned around a blue/violet identity.  Earlier
        # versions pinned the accent to a red default which was *always* applied as an
        # override, so every existing installation would keep rendering the old red no
        # matter what the palette said.  Rewriting only the known legacy defaults keeps a
        # genuinely user-chosen colour intact.
        if version < 2:
            application = document.get("application")
            if isinstance(application, dict):
                ui = application.get("ui")
                if isinstance(ui, dict):
                    stored = str(ui.get("accent_color") or "").strip().upper()
                    if stored in _LEGACY_DEFAULT_ACCENTS:
                        ui["accent_color"] = _DEFAULT_ACCENT
            document["version"] = 2

        return document

    # ----------------------------------------------------------------------------------
    # Convenience helpers used across the code base
    # ----------------------------------------------------------------------------------
    def export_to(self, destination: str | Path) -> Path:
        """Write a copy of the configuration to *destination* (used by the UI)."""
        destination = Path(destination)
        destination.write_text(
            json.dumps(self._document.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return destination

    def import_from(self, source: str | Path) -> RootSettings:
        """Validate and apply a configuration document from an external file."""
        raw = json.loads(Path(source).read_text(encoding="utf-8"))
        migrated = self._migrate_document(raw)
        document = RootSettings.model_validate(migrated)
        with self._lock:
            self._document = document
            self._resolve_paths()
            self.save()
        self._notify()
        return self._document


# --------------------------------------------------------------------------------------
# Process-wide singleton
# --------------------------------------------------------------------------------------
_manager: ConfigManager | None = None
_manager_lock = threading.Lock()


def get_config_manager(app_name: str = "LiveStreamer") -> ConfigManager:
    """Return the process-wide :class:`ConfigManager`, creating and loading it once."""
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = ConfigManager(app_name=app_name)
            _manager.load()
        return _manager
