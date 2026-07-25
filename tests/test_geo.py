"""Distances, directions and movement.

Everything here is checkable against known values. With a tool you can
never inspect visually, a silent wrong answer is more dangerous than a
crash: if the distance to Kharkiv suddenly reads 300 km instead of 30,
you hear a number that sounds like any other number.
"""

from __future__ import annotations

import itertools

import pytest

from accessibleatlas.core import geo


class TestBearings:

    def test_amsterdam_to_paris(self):
        # roughly 430 km as the crow flies
        bearing = geo.bearing_to(52.3676, 4.9041, 48.8566, 2.3522)
        assert 425_000 < bearing.distance_m < 435_000

    def test_due_north(self):
        bearing = geo.bearing_to(52.0, 5.0, 53.0, 5.0)
        assert bearing.compass == "N"

    def test_due_east(self):
        bearing = geo.bearing_to(52.0, 5.0, 52.0, 6.0)
        assert 88 < bearing.azimuth_deg < 92
        assert bearing.compass == "E"

    def test_southwest(self):
        bearing = geo.bearing_to(52.0, 5.0, 51.0, 4.0)
        assert 200 < bearing.azimuth_deg < 230
        assert bearing.compass in ("SW", "SSW", "WSW")

    @pytest.mark.parametrize("azimuth,expected", [
        (0, "N"), (45, "NE"), (90, "E"), (135, "SE"),
        (180, "S"), (225, "SW"), (270, "W"), (315, "NW"),
    ])
    def test_compass_points(self, azimuth, expected):
        assert geo.Bearing(1000, azimuth, 0, 0).compass == expected


class TestMovement:

    def test_reversible(self):
        """Move and come back: you must land exactly where you started.

        This is not pedantry. Moving geodesically looks more correct but
        drifts: on an ellipsoid the reverse azimuth is not azimuth+180,
        so east-then-west shifted 501 metres every round trip. After
        fifty round trips you were 25 km south without noticing.
        """
        lat, lon = 52.0, 5.0
        for azimuth in (0, 90, 180, 270):
            moved_lat, moved_lon = geo.move(lat, lon, azimuth, 50_000)
            back_lat, back_lon = geo.move(
                moved_lat, moved_lon, (azimuth + 180) % 360, 50_000)
            assert abs(back_lat - lat) < 1e-9, f"latitude drift at {azimuth}"
            assert abs(back_lon - lon) < 1e-9, f"longitude drift at {azimuth}"

    def test_no_drift_east_west(self):
        lat, lon = 52.0, 5.0
        for _ in range(500):
            lat, lon = geo.move(lat, lon, 90, 50_000)
            lat, lon = geo.move(lat, lon, 270, 50_000)
        assert geo.bearing_to(52.0, 5.0, lat, lon).distance_m < 1.0

    def test_no_drift_north_south(self):
        lat, lon = 52.0, 5.0
        for _ in range(200):
            lat, lon = geo.move(lat, lon, 0, 50_000)
            lat, lon = geo.move(lat, lon, 180, 50_000)
        assert geo.bearing_to(52.0, 5.0, lat, lon).distance_m < 1.0

    def test_east_preserves_latitude(self):
        lat, _ = geo.move(52.0, 5.0, 90, 500_000)
        assert lat == 52.0

    def test_distance_is_right(self):
        """East and west follow the parallel, so slightly longer than
        the shortest path. At this latitude that is 0.2 percent, the
        price of a grid that is exactly reversible."""
        lat, lon = geo.move(52.0, 5.0, 90, 100_000)
        bearing = geo.bearing_to(52.0, 5.0, lat, lon)
        assert abs(bearing.distance_m - 100_000) < 500

    def test_diagonal_stays_geodesic(self):
        lat, lon = geo.move(52.0, 5.0, 45, 100_000)
        bearing = geo.bearing_to(52.0, 5.0, lat, lon)
        assert abs(bearing.distance_m - 100_000) < 100

    def test_wraps_at_date_line(self):
        _, lon = geo.move(0.0, 179.9, 90, 50_000)
        assert -180 <= lon <= 180
        assert lon < 0        # wrapped to the western hemisphere

    def test_longitude_scales_with_latitude(self):
        """100 km east is more degrees near the pole than at the
        equator."""
        _, at_equator = geo.move(0.0, 0.0, 90, 100_000)
        _, at_sixty = geo.move(60.0, 0.0, 90, 100_000)
        assert at_sixty > at_equator * 1.8

    def test_across_the_pole(self):
        lat, lon = geo.move(89.0, 0.0, 0, 300_000)
        assert -90 <= lat <= 90
        assert -180 <= lon <= 180


class TestEdgeCases:
    """Coordinates where things break if you are not careful."""

    @pytest.mark.parametrize("lat,lon", [
        (0.0, 0.0),          # Null Island
        (90.0, 0.0),         # north pole
        (-90.0, 0.0),        # south pole
        (0.0, 180.0),        # date line
        (0.0, -180.0),
        (89.9, 179.9),       # corner
    ])
    def test_extremes_do_not_crash(self, lat, lon):
        described = geo.describe(lat, lon, n_places=1)
        assert described.lat == lat

    def test_elevation_at_extremes(self):
        from accessibleatlas.data import elevation
        for lat, lon in [(90.0, 0.0), (-90.0, 0.0), (0.0, 180.0)]:
            reading = elevation.get(lat, lon)
            assert reading.source      # always a source, even when None


class TestProfile:

    def test_length(self):
        profile = geo.elevation_profile(52.0, 5.0, 90, 100_000, n=20)
        assert len(profile) == 20

    def test_runs_the_right_way(self):
        profile = geo.elevation_profile(52.0, 5.0, 90, 100_000, n=10)
        assert profile[-1][1] > profile[0][1]        # eastward

    def test_covers_requested_distance(self):
        profile = geo.elevation_profile(52.0, 5.0, 90, 100_000, n=10)
        bearing = geo.bearing_to(
            profile[0][0], profile[0][1], profile[-1][0], profile[-1][1])
        assert abs(bearing.distance_m - 100_000) < 1000

    @pytest.mark.slow
    def test_alps_have_relief(self):
        profile = geo.elevation_profile(46.5, 5.0, 90, 900_000, n=40)
        heights = [e for _, _, e in profile if e is not None]
        assert len(heights) > 30
        assert max(heights) - min(heights) > 1500


class TestBorders:

    def test_ukraine_neighbours(self):
        neighbours = {n["neighbour"]
                      for n in geo.border_neighbours("Ukraine")}
        assert {"Russia", "Poland", "Belarus", "Romania",
                "Hungary", "Slovakia", "Moldova"} <= neighbours

    def test_russia_is_longest(self):
        neighbours = geo.border_neighbours("Ukraine")
        assert neighbours[0]["neighbour"] == "Russia"

    def test_length_in_expected_range(self):
        """Natural Earth generalises: about 1670 km where the official
        figure is near 1974 km. Test the order of magnitude, not the
        precision. If this ever exceeds 2000 something changed."""
        shared = geo.shared_border("Ukraine", "Russia")
        km = shared["length_m"] / 1000
        assert 1500 < km < 1900

    def test_symmetric(self):
        forward = geo.shared_border("Ukraine", "Russia")["length_m"]
        reverse = geo.shared_border("Russia", "Ukraine")["length_m"]
        assert abs(forward - reverse) < 1000

    def test_unknown_country_raises(self):
        with pytest.raises(ValueError):
            geo.shared_border("Atlantis", "Russia")

    def test_non_neighbours(self):
        neighbours = {n["neighbour"]
                      for n in geo.border_neighbours("Netherlands")}
        assert "Russia" not in neighbours
        assert "Germany" in neighbours

    def test_merge_turns_fragments_into_lines(self):
        lines = geo.merged_border_lines("Ukraine", "Russia")
        assert 1 <= len(lines) <= 10       # no longer 615 pieces
        assert max(geo.geodesic_length(line) for line in lines) > 1_000_000

    def test_walk_gives_ordered_points(self):
        points = geo.walk_border("Ukraine", "Russia", step_m=200_000)
        assert len(points) >= 5
        for (lat1, lon1), (lat2, lon2) in itertools.pairwise(points):
            bearing = geo.bearing_to(lat1, lon1, lat2, lon2)
            assert bearing.distance_m < 600_000

    def test_walk_runs_north_to_south(self):
        points = geo.walk_border("Ukraine", "Russia", step_m=200_000)
        assert points[0][0] > points[-1][0]

    def test_walk_without_shared_border(self):
        """Must not crash on countries that do not touch."""
        assert geo.walk_border("Netherlands", "Australia") == []
