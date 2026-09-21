"""Entry point for LiveStreamer."""

from __future__ import annotations

import sys
from pathlib import Path

# When running main.py directly the package is not installed, so the parent directory (the
# folder that *contains* the LiveStreamer package) must be on sys.path for
# `import LiveStreamer` to resolve.
#
# This is deliberately skipped in a frozen build.  There the bootloader has already placed
# the bundled package on the import path, and `__file__` points at a synthetic location
# under the extraction directory, so walking up from it would put an unrelated directory at
# the front of sys.path — where it could shadow the bundled package with anything that
# happens to share the name (a `livestreamer` distribution installed in site-packages is
# found by that name on Windows, because its file system is case-insensitive).
if not getattr(sys, "frozen", False):
    _project_root = Path(__file__).resolve().parent.parent
    if str(_project_root) not in sys.path:
        sys.path.insert(0, str(_project_root))

from LiveStreamer.app.application import Application


def main() -> int:
    app = Application(sys.argv)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
