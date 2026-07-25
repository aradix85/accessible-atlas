"""Session state: shared by the console and the GUI.

Testable without wxPython, which is the point of keeping it separate.
"""

from __future__ import annotations

from accessibleatlas.core import navigate as nav
from accessibleatlas.ui import session


class TestMovement:

    def test_move_returns_a_summary(self):
        state = session.Session(52.0705, 4.3007)
        text = state.move(90)
        assert isinstance(text, str)
        assert len(text) > 5

    def test_east_west_reversible(self):
        """The drift bug must not return through this layer either."""
        state = session.Session(52.0705, 4.3007)
        lat, lon = state.lat, state.lon
        for _ in range(20):
            state.move(90)
            state.move(270)
        assert abs(state.lat - lat) < 1e-9
        assert abs(state.lon - lon) < 1e-9

    def test_step_clamped(self):
        state = session.Session()
        for _ in range(30):
            state.change_step(1)
        assert state.step == max(session.STEPS)
        for _ in range(30):
            state.change_step(-1)
        assert state.step == min(session.STEPS)

    def test_step_edge_is_announced(self):
        state = session.Session()
        for _ in range(30):
            state.change_step(-1)
        assert "smallest" in state.change_step(-1).lower()

    def test_min_pop_follows_step(self):
        state = session.Session()
        small = state.min_pop
        for _ in range(5):
            state.change_step(1)
        assert state.min_pop > small

    def test_back_and_forward(self):
        state = session.Session(52.0705, 4.3007)
        lat = state.lat
        state.move(90)
        assert state.back() is not None
        assert abs(state.lat - lat) < 1e-9
        assert state.forward() is not None

    def test_back_at_the_start(self):
        state = session.Session()
        assert state.back() is None

    def test_eight_directions(self):
        assert len(session.MOVEMENT_KEYS) == 8


class TestOutput:

    def test_summary_is_one_line(self):
        state = session.Session(52.0705, 4.3007)
        summary = state.summary()
        assert "\n" not in summary
        assert len(summary) < 120

    def test_details_are_lines(self):
        state = session.Session(52.0705, 4.3007)
        details = state.details()
        assert isinstance(details, list)
        assert all("\n" not in line for line in details)
        assert any("Position" in line for line in details)

    def test_look_ahead(self):
        state = session.Session(52.10, 5.80)
        state.move(90)
        lines = state.look_ahead()
        assert lines
        assert "east" in lines[0].lower()

    def test_profile(self):
        state = session.Session(52.10, 5.80)
        lines = state.profile()
        assert any("Profile" in line for line in lines)

    def test_neighbours(self):
        state = session.Session(52.10, 5.80)
        lines = state.neighbours()
        assert any("Germany" in line for line in lines)

    def test_neighbours_at_sea(self):
        state = session.Session(54.5, 3.5)
        lines = state.neighbours()
        assert "not in a country" in lines[0].lower()


class TestObservationsCarryPositions:
    """Observations know what they refer to, so an interface can offer
    'travel there' without re-parsing text."""

    def test_water_carries_coordinates(self):
        state = session.Session(52.10, 5.80)
        found = state.water()
        located = [o for o in found if o.lat is not None]
        if len(found) > 1:
            assert located

    def test_within_carries_coordinates(self):
        state = session.Session(52.10, 5.80)
        found = state.within(30)
        located = [o for o in found if o.lat is not None]
        assert located

    def test_within_empty(self):
        state = session.Session(0.0, -140.0)      # middle of the Pacific
        found = state.within(1)
        assert found
        assert "No places" in found[0].text or found[0].lat is None


class TestSearching:

    def test_find_country(self):
        state = session.Session()
        assert state.find_country("Ukraine") is not None

    def test_find_places(self):
        state = session.Session()
        hits = state.find_places("Kharkiv")
        assert hits

    def test_follow_options_include_borders(self):
        state = session.Session(52.10, 5.80)
        assert "Germany" in [name for name, _ in state.follow_options()]

    def test_follow_options_carry_a_kind(self):
        """A river and a border have to be told apart by ear."""
        state = session.Session(52.10, 5.80)
        kinds = {kind for _, kind in state.follow_options()}
        assert "border" in kinds

    def test_follow_options_at_sea(self):
        state = session.Session(54.5, 3.5)
        assert all(kind != "border"
                   for _, kind in state.follow_options())

    def test_distance_to_place(self):
        state = session.Session(52.0705, 4.3007)
        text = state.distance_to("Kharkiv")
        assert "kilometres" in text.lower()

    def test_distance_to_nonsense(self):
        state = session.Session()
        assert "not found" in state.distance_to("qzxwvbnm").lower()


class TestBookmarks:

    def test_set_and_go(self, tmp_path):
        marks = nav.Bookmarks(tmp_path / "bm.json")
        state = session.Session(52.0705, 4.3007, bookmarks=marks)
        lat, lon = state.lat, state.lon
        state.set_bookmark("here")
        state.move(90)
        assert state.goto_bookmark("here") is not None
        assert abs(state.lat - lat) < 1e-9
        assert abs(state.lon - lon) < 1e-9

    def test_unknown_bookmark(self, tmp_path):
        marks = nav.Bookmarks(tmp_path / "bm.json")
        state = session.Session(bookmarks=marks)
        assert state.goto_bookmark("nowhere") is None

    def test_nameless_bookmark(self, tmp_path):
        marks = nav.Bookmarks(tmp_path / "bm.json")
        state = session.Session(bookmarks=marks)
        assert "name" in state.set_bookmark("  ").lower()
