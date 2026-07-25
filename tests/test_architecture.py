"""Guard the layer separation.

These are easy to break by accident, and breaking them costs the offline
guarantee or makes a source impossible to swap out.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "accessibleatlas"
ROOT = Path(__file__).resolve().parents[1]

NETWORK_MARKERS = ("urllib.request", "import requests", "http://",
                   "https://")


class TestLayering:

    def test_query_side_has_no_network_code(self):
        """Offline operation must be a property, not a promise."""
        # data/fetch.py is deliberately absent: downloading is the one
        # thing that goes online, which is why it is one module and not
        # a capability spread through the query side.
        offline = [
            SRC / "core" / "geo.py",
            SRC / "core" / "navigate.py",
            SRC / "core" / "scale.py",
            SRC / "data" / "elevation.py",
            SRC / "data" / "places.py",
            SRC / "data" / "water.py",
            SRC / "ui" / "phrasing.py",
            SRC / "ui" / "session.py",
            SRC / "ui" / "explorer.py",
            SRC / "ui" / "gui.py",
        ]
        for path in offline:
            text = path.read_text()
            for marker in NETWORK_MARKERS:
                assert marker not in text, \
                    f"{path.name} contains network code: {marker}"

    def test_data_modules_are_standalone(self):
        """elevation, places and water must not depend on each other or
        on higher layers, so a source can be replaced in isolation."""
        for name in ("elevation.py", "places.py", "water.py"):
            text = (SRC / "data" / name).read_text()
            for forbidden in ("from accessibleatlas.core",
                              "from accessibleatlas.ui",
                              "from accessibleatlas.data import sources"):
                assert forbidden not in text, \
                    f"data/{name} depends on {forbidden}"

    def test_core_does_not_import_ui(self):
        for name in ("geo.py", "navigate.py", "scale.py"):
            text = (SRC / "core" / name).read_text()
            assert "from accessibleatlas.ui" not in text

    def test_phrasing_has_no_data_access(self):
        """The presentation layer receives data, it does not fetch it."""
        text = (SRC / "ui" / "phrasing.py").read_text()
        assert "from accessibleatlas.data" not in text


class TestCodeQuality:
    """Ruff and mypy as tests, so a regression shows up immediately.

    These find different things than the other tests: those check the
    paths you thought of, these find the paths you did not.
    """

    @staticmethod
    def _run(module: str, *args: str) -> subprocess.CompletedProcess:
        # Through this interpreter, not whatever is first on PATH. A
        # bare "ruff" or "mypy" can belong to a different environment
        # with different dependency versions, and would then check the
        # code against libraries the project never runs against.
        # S603: fixed literals below, not user input.
        return subprocess.run(  # noqa: S603
            [sys.executable, "-m", module, *args],
            cwd=ROOT, capture_output=True, text=True,
            timeout=300, check=False)

    @pytest.mark.slow
    def test_ruff(self):
        try:
            result = self._run("ruff", "check", ".",
                               "--output-format=concise")
        except (FileNotFoundError, OSError):
            pytest.skip("ruff not installed")
        if "No module named" in result.stderr:
            pytest.skip("ruff not installed")
        assert result.returncode == 0, f"ruff complains:\n{result.stdout}"

    @pytest.mark.slow
    def test_mypy(self):
        try:
            result = self._run("mypy", ".")
        except (FileNotFoundError, OSError):
            pytest.skip("mypy not installed")
        if "No module named" in result.stderr:
            pytest.skip("mypy not installed")
        assert result.returncode == 0, f"mypy complains:\n{result.stdout}"
