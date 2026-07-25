"""Describing points, disputed territories and searching."""

from __future__ import annotations

from accessibleatlas.core import geo
from accessibleatlas.ui import phrasing


class TestDescribe:

    def test_the_hague(self):
        described = geo.describe(52.0705, 4.3007)
        assert described.country == "Netherlands"
        assert described.admin1 == "Zuid-Holland"
        assert described.elevation_m is not None
        assert -5 < described.elevation_m < 30        # lowland
        assert not described.is_water

    def test_kharkiv(self):
        described = geo.describe(49.9935, 36.2304)
        assert described.country == "Ukraine"
        assert "Kharkiv" in (described.admin1 or "")

    def test_kharkiv_border_with_russia(self):
        """Kharkiv sits about 30 km from the Russian border."""
        described = geo.describe(49.9935, 36.2304)
        assert described.nearest_border is not None
        assert described.nearest_border.neighbour == "Russia"
        km = described.nearest_border.bearing.distance_m / 1000
        assert 20 < km < 45
        assert described.nearest_border.bearing.compass.startswith("N")

    def test_open_water(self):
        described = geo.describe(54.5, 3.5, n_places=1)
        assert described.is_water
        assert described.country is None

    def test_elevation_always_has_a_source(self):
        for lat, lon in [(52.07, 4.30), (49.99, 36.23), (0.0, 0.0)]:
            described = geo.describe(lat, lon, n_places=0)
            if described.elevation_m is not None:
                assert described.elevation_source
                assert described.elevation_resolution

    def test_places_sorted_by_distance(self):
        described = geo.describe(52.0705, 4.3007, n_places=4)
        distances = [p.bearing.distance_m for p in described.nearest_places]
        assert distances == sorted(distances)

    def test_n_places_respected(self):
        for count in (1, 2, 3, 5):
            described = geo.describe(52.0705, 4.3007, n_places=count)
            assert len(described.nearest_places) <= count

    def test_flags_skip_work(self):
        described = geo.describe(
            52.07, 4.30, n_places=0, want_elevation=False,
            want_border=False)
        assert described.nearest_places == []
        assert described.elevation_m is None
        assert described.nearest_border is None
        assert described.country == "Netherlands"     # still works


class TestDisputedTerritories:
    """The data silently picks a side; the tool must say so.

    This is not politics but transparency: on a visual map you see
    hatching and a legend, in spoken data that disappears.
    """

    def test_crimea_reported_as_disputed(self):
        described = geo.describe(44.95, 34.10, n_places=1)
        assert described.disputed is not None
        assert "Crimea" in described.disputed.name

    def test_note_mentions_both_parties(self):
        described = geo.describe(44.95, 34.10, n_places=1)
        note = (described.disputed.note or "").lower()
        assert "russia" in note
        assert "ukraine" in note

    def test_ordinary_area_is_not_disputed(self):
        described = geo.describe(52.0705, 4.3007, n_places=1)
        assert described.disputed is None

    def test_output_warns_about_side_taking(self):
        described = geo.describe(44.95, 34.10, n_places=1)
        text = " ".join(phrasing.block_full(described)).lower()
        assert "disputed" in text
        assert "picks a side" in text or "other sources" in text


class TestSearch:

    def test_country_exact(self):
        hit = geo.find_country("Ukraine")
        assert hit and hit.name == "Ukraine"

    def test_country_partial(self):
        hit = geo.find_country("nether")
        assert hit and hit.name == "Netherlands"

    def test_country_unknown(self):
        assert geo.find_country("Atlantis") is None

    def test_country_point_is_inside(self):
        """representative_point must fall within the country."""
        hit = geo.find_country("Ukraine")
        described = geo.describe(
            hit.lat, hit.lon, n_places=0, want_elevation=False,
            want_border=False)
        assert described.country == "Ukraine"

    def test_place(self):
        hits = geo.find_place("Kharkiv", 3)
        assert hits
        assert any("Kharkiv" in hit.name for hit in hits)

    def test_place_unknown(self):
        assert geo.find_place("qzxwvbnm", 3) == []
