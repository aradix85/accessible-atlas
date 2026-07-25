"""How data becomes text.

The output must work with a screen reader and a braille display, which
constrains things ordinary formatting does not worry about.
"""

from __future__ import annotations

from accessibleatlas.core import geo
from accessibleatlas.ui import phrasing


class TestNumbers:

    def test_short_distance_in_metres(self):
        assert "metres" in phrasing.format_distance(400)

    def test_long_distance_in_kilometres(self):
        assert "kilometres" in phrasing.format_distance(5000)

    def test_below_sea_level(self):
        assert "sea level" in phrasing.format_elevation(-5)

    def test_unknown_elevation(self):
        assert "unknown" in phrasing.format_elevation(None)

    def test_population_abbreviated(self):
        assert "million" in phrasing.format_population(1_500_000)
        assert "thousand" in phrasing.format_population(45_000)
        assert phrasing.format_population(None) == ""
        assert phrasing.format_population(0) == ""

    def test_coordinates_name_the_hemisphere(self):
        assert "north" in phrasing.format_coordinate(52.0, True)
        assert "south" in phrasing.format_coordinate(-52.0, True)
        assert "east" in phrasing.format_coordinate(5.0, False)
        assert "west" in phrasing.format_coordinate(-5.0, False)


class TestLines:

    def test_brief_line_is_brief(self):
        described = geo.describe(52.0705, 4.3007, n_places=1)
        line = phrasing.line_brief(described)
        assert len(line) < phrasing.BRIEF_LINE_LIMIT
        assert "\n" not in line

    def test_standing_on_a_place_omits_direction(self):
        """Zero metres north is nonsense; you hear 'in The Hague'."""
        described = geo.describe(52.0767, 4.2986, n_places=1)
        line = phrasing.line_brief(described)
        if "Hague" in line:
            assert "0 metres" not in line

    def test_full_block_is_separate_lines(self):
        described = geo.describe(52.0705, 4.3007, n_places=3)
        block = phrasing.block_full(described)
        assert isinstance(block, list)
        assert all(isinstance(line, str) for line in block)
        # separate lines so a braille display can step through them
        assert all("\n" not in line for line in block)

    def test_full_block_names_the_source(self):
        described = geo.describe(52.0705, 4.3007, n_places=2)
        text = " ".join(phrasing.block_full(described))
        assert "Source" in text

    def test_water_is_reported(self):
        described = geo.describe(54.5, 3.5, n_places=1)
        text = " ".join(phrasing.block_full(described)).lower()
        assert "water" in text

    def test_no_empty_lines(self):
        described = geo.describe(52.0705, 4.3007, n_places=3)
        block = phrasing.block_full(described)
        assert all(line.strip() for line in block)


class TestBlocks:

    def test_empty_area(self):
        lines = phrasing.block_area([], 50)
        assert "No places" in lines[0]

    def test_empty_history(self):
        assert "Nowhere" in phrasing.block_history([])[0]

    def test_empty_bookmarks(self):
        lines = phrasing.block_bookmarks([])
        assert "No bookmarks" in lines[0]

    def test_empty_look(self):
        lines = phrasing.block_look([], "north", 100_000)
        assert "nothing notable" in lines[0]

    def test_profile_without_data(self):
        lines = phrasing.block_profile([(0, 0, None)], "north")
        assert "No elevation" in lines[0]

    def test_profile_flat(self):
        profile = [(52.0, 5.0 + i * 0.01, 10.0) for i in range(10)]
        lines = phrasing.block_profile(profile, "east")
        assert any("flat" in line.lower() for line in lines)

    def test_neighbours_mentions_imprecision(self):
        """Border lengths run low; that must be stated."""
        lines = phrasing.block_neighbours(
            "Ukraine", [{"neighbour": "Russia", "length_m": 1_670_000}])
        assert any("Natural Earth" in line for line in lines)
