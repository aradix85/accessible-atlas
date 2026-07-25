"""Shared test fixtures.

The geo stack is imported lazily. Importing it here at module level
would make every test run require geopandas and the map layers, which
defeats test_architecture.py and test_gui_structure.py: those are pure
text and AST checks meant to run anywhere, including on a machine where
nothing is installed yet.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def _load_layers():
    """Load map layers once, for the tests that actually query them."""
    from accessibleatlas.core import geo
    geo.preload()


def has_geonames() -> bool:
    from accessibleatlas.data import places
    return places.available()


def has_water() -> bool:
    from accessibleatlas.data import water
    return water.available()


def _safely(check) -> bool:
    """A missing geo stack means the data is unavailable, not an error."""
    try:
        return check()
    except ImportError:
        return False


needs_geonames = pytest.mark.skipif(
    not _safely(has_geonames), reason="GeoNames not installed")

needs_water = pytest.mark.skipif(
    not _safely(has_water), reason="water layers not installed")
