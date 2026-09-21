"""Per-language catalogs.

Each module in this package exposes a single ``TRANSLATIONS`` mapping of
``key -> text``.  ``en.py`` is the source of truth: every other catalog must define exactly
the same key set, which ``tests/test_i18n.py`` enforces so a half-translated language can
never ship.
"""
