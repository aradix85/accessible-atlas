"""Where the data lives.

One place that decides this, so modules do not each compute their own
path from ``__file__``. Override with the ``ATLAS_DATA_DIR``
environment variable, which is what the tests use.
"""

from __future__ import annotations

import os
from pathlib import Path


def _default_data_dir() -> Path:
    """Data directory, in order of preference.

    1. ``ATLAS_DATA_DIR`` if set
    2. ``./data`` next to the project, when running from a checkout
    3. the platform user data directory
    """
    env = os.environ.get("ATLAS_DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()

    # src/accessibleatlas/paths.py -> up three levels is the project root.
    # Test for pyproject.toml, not for data/: on a fresh checkout the
    # data directory does not exist yet, and testing for it would send
    # the very first download to the platform directory instead, where
    # it would then stay forever.
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").exists():
        return root / "data"

    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData"))
        return base / "AtlasExplorer" / "data"
    return Path.home() / ".local" / "share" / "accessibleatlas"


DATA_DIR = _default_data_dir()
BOOKMARKS_FILE = DATA_DIR / "bookmarks.json"
MANIFEST_FILE = DATA_DIR / "manifest.json"


def ensure_data_dir() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR
