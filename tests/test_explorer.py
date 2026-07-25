"""The explorer itself.

This is the layer users touch, so failures here must not stay quiet.
All output is captured so we can check what would be spoken.
"""

from __future__ import annotations

import pytest

from accessibleatlas.core import navigate as nav
from accessibleatlas.ui import explorer


@pytest.fixture
def app():
    """An explorer that records output instead of printing."""
    instance = explorer.Explorer(52.0705, 4.3007)
    instance.output = []
    instance.say = lambda text: instance.output.append(text)
    instance.say_lines = lambda lines: instance.output.extend(lines)
    return instance


def spoken(app) -> str:
    return " ".join(app.output)


class TestMovement:

    def test_north_raises_latitude(self, app):
        start = app.lat
        app.handle("w")
        assert app.lat > start

    def test_south_lowers_latitude(self, app):
        start = app.lat
        app.handle("s")
        assert app.lat < start

    def test_east_raises_longitude(self, app):
        start = app.lon
        app.handle("d")
        assert app.lon > start

    def test_west_lowers_longitude(self, app):
        start = app.lon
        app.handle("a")
        assert app.lon < start

    def test_diagonals(self, app):
        lat, lon = app.lat, app.lon
        app.handle("e")                       # northeast
        assert app.lat > lat and app.lon > lon

    def test_eight_directions_available(self):
        assert len(explorer.MOVEMENT_KEYS) == 8

    def test_east_west_reversible(self, app):
        """The drift bug must not return through the UI."""
        lat, lon = app.lat, app.lon
        for _ in range(20):
            app.handle("d")
            app.handle("a")
        assert abs(app.lat - lat) < 1e-9
        assert abs(app.lon - lon) < 1e-9

    def test_movement_produces_one_line(self, app):
        """While moving you want brief, not a whole block."""
        app.handle("w")
        assert len(app.output) == 1

    def test_position_stays_valid(self, app):
        for command in ["w"] * 60 + ["d"] * 60:
            app.handle(command)
        assert -90 <= app.lat <= 90
        assert -180 <= app.lon <= 180


class TestStepSize:

    def test_plus_increases(self, app):
        start = app.step
        app.handle("+")
        assert app.step > start

    def test_minus_decreases(self, app):
        app.handle("+")
        app.handle("+")
        start = app.step
        app.handle("-")
        assert app.step < start

    def test_clamped_at_the_edges(self, app):
        for _ in range(30):
            app.handle("+")
        assert app.step == max(explorer.STEPS)
        for _ in range(30):
            app.handle("-")
        assert app.step == min(explorer.STEPS)

    def test_edge_is_announced(self, app):
        for _ in range(30):
            app.handle("-")
        app.output.clear()
        app.handle("-")
        assert "smallest" in spoken(app).lower()

    def test_min_pop_follows_the_step(self, app):
        small = app.min_pop
        for _ in range(5):
            app.handle("+")
        assert app.min_pop > small


class TestHistoryAndBookmarks:

    def test_back_after_moving(self, app):
        lat, lon = app.lat, app.lon
        app.handle("d")
        app.handle(",")
        assert abs(app.lat - lat) < 1e-6
        assert abs(app.lon - lon) < 1e-6

    def test_forward_after_back(self, app):
        app.handle("d")
        lat, lon = app.lat, app.lon
        app.handle(",")
        app.handle(".")
        assert abs(app.lat - lat) < 1e-6
        assert abs(app.lon - lon) < 1e-6

    def test_back_at_the_start(self, app):
        app.output.clear()
        app.handle(",")
        assert "no earlier" in spoken(app).lower()

    def test_show_history(self, app):
        app.handle("d")
        app.handle("d")
        app.output.clear()
        app.handle("H")
        assert "visited" in spoken(app).lower()

    def test_bookmark_round_trip(self, app, tmp_path):
        app.bookmarks = nav.Bookmarks(tmp_path / "bm.json")
        app.handle("m here")
        lat, lon = app.lat, app.lon
        app.handle("d")
        app.handle("d")
        app.handle("j here")
        assert abs(app.lat - lat) < 1e-6
        assert abs(app.lon - lon) < 1e-6

    def test_bookmark_without_name(self, app, tmp_path):
        app.bookmarks = nav.Bookmarks(tmp_path / "bm.json")
        app.output.clear()
        app.handle("m")
        assert "name" in spoken(app).lower()


class TestJumping:

    def test_to_country(self, app):
        app.handle("g Ukraine")
        assert 44 < app.lat < 53
        assert 22 < app.lon < 41

    def test_to_unknown_country(self, app):
        lat = app.lat
        app.handle("g Atlantis")
        assert app.lat == lat
        assert "not found" in spoken(app).lower()

    def test_to_place(self, app):
        app.handle("p Kharkiv")
        assert 49 < app.lat < 51
        assert 35 < app.lon < 37

    def test_to_unknown_place(self, app):
        lat = app.lat
        app.handle("p qzxwvbnm")
        assert app.lat == lat
        assert "not found" in spoken(app).lower()

    def test_jumping_describes_the_new_spot(self, app):
        app.handle("g Ukraine")
        assert len(app.output) >= 2


class TestCommands:

    def test_empty_input_gives_full_description(self, app):
        app.handle("")
        assert len(app.output) > 3
        assert "Position" in spoken(app)

    def test_help(self, app):
        app.handle("h")
        text = spoken(app).lower()
        assert "moving" in text
        assert "quit" in text

    def test_question_mark_is_help(self, app):
        app.handle("?")
        assert "moving" in spoken(app).lower()

    def test_quit(self, app):
        assert app.running
        app.handle("x")
        assert not app.running

    def test_unknown_command(self, app):
        app.handle("!!")
        assert "unknown" in spoken(app).lower()

    def test_uppercase_movement_works(self, app):
        start = app.lat
        app.handle("W")
        assert app.lat > start

    def test_neighbours(self, app):
        app.handle("g Ukraine")
        app.output.clear()
        app.handle("n")
        text = spoken(app)
        assert "Russia" in text
        assert "Poland" in text

    def test_neighbours_at_sea(self, app):
        app.lat, app.lon = 54.5, 3.5
        app.handle("n")
        assert "not in a country" in spoken(app).lower()

    def test_look(self, app):
        app.handle("d")
        app.output.clear()
        app.handle("l")
        assert "looking" in spoken(app).lower()

    def test_profile(self, app):
        app.output.clear()
        app.handle("v")
        assert "profile" in spoken(app).lower()

    def test_distance_to_place(self, app):
        app.output.clear()
        app.handle("f Kharkiv")
        assert "kilometres" in spoken(app).lower()

    def test_distance_to_nonsense(self, app):
        app.output.clear()
        app.handle("f qzxwvbnm")
        assert "not found" in spoken(app).lower()

    def test_radius(self, app):
        app.lat, app.lon = 52.10, 5.80
        app.output.clear()
        app.handle("r 30")
        assert "kilometres" in spoken(app).lower()

    def test_water(self, app):
        app.lat, app.lon = 52.10, 5.80
        app.output.clear()
        app.handle("k")
        text = spoken(app).lower()
        assert "river" in text or "not downloaded" in text \
            or "no water" in text

    def test_follow_border(self, app):
        app.handle("g Ukraine")
        app.output.clear()
        app.handle("b Russia")
        text = spoken(app)
        assert "Kharkiv" in text or "Sumy" in text

    def test_follow_border_without_one(self, app):
        app.handle("g Netherlands")
        app.output.clear()
        app.handle("b Australia")
        text = spoken(app).lower()
        assert "no border" in text or "not found" in text

    def test_bare_argument_command_prompts(self, app):
        app.output.clear()
        app.handle("g")
        assert "give a country" in spoken(app).lower()


class TestOutputShape:
    """Output must work with a screen reader and braille display."""

    def test_no_newlines_inside_lines(self, app):
        app.handle("")
        assert all("\n" not in line for line in app.output)

    def test_movement_lines_are_short(self, app):
        for command in ("w", "s", "a", "d"):
            app.output.clear()
            app.handle(command)
            assert len(app.output[0]) < 120

    def test_no_empty_lines(self, app):
        app.handle("")
        assert all(line.strip() for line in app.output)
