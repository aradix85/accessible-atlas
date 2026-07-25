"""The data layer: places, elevation, water, coverage."""

from __future__ import annotations

import pytest

from accessibleatlas.core import geo
from accessibleatlas.data import elevation, places, sources, water

needs_geonames = pytest.mark.skipif(
    not places.available(), reason="GeoNames not installed")
needs_water = pytest.mark.skipif(
    not water.available(), reason="water layers not installed")


@needs_geonames
class TestPlaces:

    def test_districts_are_filtered(self):
        """The Schildersbuurt problem: PPLX are neighbourhoods."""
        found = places.near(52.0705, 4.3007, n=5)
        names = {p.name for p in found}
        assert "Schildersbuurt" not in names
        assert "Schilderswijk" not in names

    def test_the_hague_is_found(self):
        found = places.near(52.0705, 4.3007, n=3)
        assert any("Hague" in p.name for p in found)

    def test_only_allowed_fcodes(self):
        for place in places.near(52.0705, 4.3007, n=10):
            assert place.fcode in places.KEEP_FCODES
            assert place.fcode not in places.DROP_FCODES

    def test_no_duplicates(self):
        found = places.near(52.0705, 4.3007, n=8)
        names = [p.name.lower() for p in found]
        assert len(names) == len(set(names))

    def test_sorted_by_distance(self):
        found = places.near(52.10, 5.80, n=5)
        distances = [p.distance_m for p in found]
        assert distances == sorted(distances)

    def test_min_pop_filters(self):
        small = places.near(52.10, 5.80, n=1, min_pop=0)
        large = places.near(52.10, 5.80, n=1, min_pop=100_000)
        assert small and large
        assert large[0].distance_m >= small[0].distance_m

    def test_min_pop_dropped_when_nothing_qualifies(self):
        """In empty regions you must get something back, not nothing."""
        found = places.near(52.10, 5.80, n=1, min_pop=50_000_000)
        assert found

    def test_search_exact(self):
        hits = places.search("Otterlo", 3)
        assert hits and hits[0].name == "Otterlo"

    def test_search_largest_first(self):
        hits = places.search("a", 10)
        populations = [h.population or 0 for h in hits]
        assert populations == sorted(populations, reverse=True)

    def test_search_local_name(self):
        """GeoNames stores English primary names; Den Haag must resolve
        through alternatenames."""
        hits = places.search("den haag", 2)
        assert hits
        assert "Hague" in hits[0].name

    def test_empty_search(self):
        assert places.search("", 5) == []
        assert places.search("   ", 5) == []

    def test_nonsense_search(self):
        assert places.search("qzxwvbnmqzxw", 5) == []

    def test_min_pop_per_step_increases(self):
        steps = sorted(places.MIN_POP_BY_STEP)
        values = [places.min_pop_for_step(step) for step in steps]
        assert values == sorted(values)

    def test_min_pop_at_the_edges(self):
        assert places.min_pop_for_step(1) == 0
        assert places.min_pop_for_step(10**9) == 500_000


class TestElevation:

    def test_sea_level_at_the_coast(self):
        reading = elevation.get(52.0705, 4.3007)
        assert reading.value is not None
        assert -5 < reading.value < 30

    def test_dead_sea_is_negative(self):
        reading = elevation.get(31.5, 35.5)
        assert reading.value is not None
        assert reading.value < -300

    def test_high_mountains_are_high(self):
        reading = elevation.get(27.9881, 86.9250)     # Everest
        assert reading.value is not None
        assert reading.value > 7000

    def test_source_always_reported(self):
        reading = elevation.get(52.07, 4.30)
        assert reading.source
        assert reading.resolution

    def test_fine_layer_wins(self):
        """Where a Copernicus tile exists it must be used."""
        reading = elevation.get(52.0705, 4.3007)
        if elevation.tile_count():
            assert reading.source == "Copernicus DEM"

    def test_fallback_to_world_layer(self):
        """Without a tile you must still get an answer."""
        reading = elevation.get(-15.0, -60.0)         # Amazon, no tile
        assert reading.value is not None
        assert reading.source == "ETOPO 2022"

    def test_tile_name_format(self):
        name = elevation.Elevation.tile_name(52.3, 4.9)
        assert name == "Copernicus_DSM_COG_30_N52_00_E004_00_DEM"

    def test_tile_name_south_west(self):
        name = elevation.Elevation.tile_name(-15.5, -60.5)
        assert "S16" in name and "W061" in name

    def test_batch_returns_same_count(self):
        coords = [(52.0, 4.0), (49.0, 36.0), (0.0, 0.0)]
        assert len(elevation.batch(coords)) == len(coords)

    def test_reading_truthiness(self):
        assert bool(elevation.Reading(100, "x"))
        assert not bool(elevation.Reading(None, "none"))

    def test_world_resolution_reported(self):
        resolution = elevation.world_resolution()
        assert resolution in ("1 km", "2 km", None)


@needs_water
class TestWater:

    def test_river_near_the_veluwe(self):
        found = water.rivers_near(52.10, 5.80, n=3)
        names = {w.name for w in found}
        assert names & {"Nederrijn", "IJssel", "Rhine"}

    def test_sea_recognised(self):
        found = water.sea_here(54.5, 3.5)
        assert found is not None
        assert "North Sea" in found.name
        assert found.contains

    def test_no_sea_on_land(self):
        assert water.sea_here(52.10, 5.80) is None

    def test_smallest_sea_area_wins(self):
        """A bay is more specific than the ocean around it."""
        found = water.sea_here(50.5, 1.5)
        assert found is not None
        assert "Channel" in found.name       # not 'Atlantic Ocean'

    def test_ijsselmeer_is_not_alkaline(self):
        """Natural Earth carries a classification from before 1932."""
        found = water.lakes_near(52.5, 5.4, n=2)
        matches = [w for w in found if "IJsselmeer" in w.name]
        if matches:
            assert matches[0].kind == "lake"

    def test_water_in_describe(self):
        described = geo.describe(52.10, 5.80, n_places=1, want_water=True)
        assert described.water_features

    def test_water_off_when_not_requested(self):
        described = geo.describe(52.10, 5.80, n_places=1, want_water=False)
        assert described.water_features == []


class TestCoverage:
    """Thinly mapped areas must be audible.

    A sighted user sees an empty map and knows data is missing. Someone
    hearing the map hears only silence, and silence sounds exactly like
    emptiness.
    """

    def test_congo_warns(self):
        warning = sources.coverage_warning("CD")
        assert warning and "thinly mapped" in warning

    def test_netherlands_does_not_warn(self):
        assert sources.coverage_warning("NL") is None

    def test_nonsense_input(self):
        assert sources.coverage_warning(None) is None
        assert sources.coverage_warning("") is None
        assert sources.coverage_warning("XYZ") is None

    def test_warning_contains_a_factor(self):
        warning = sources.coverage_warning("SS")      # South Sudan
        assert any(char.isdigit() for char in warning)
