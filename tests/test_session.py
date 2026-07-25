"""The session: everything the tool can answer.

Testable without wxPython, which is the point of keeping it separate,
and the reason there is nothing left in the interface worth testing for
behaviour. When there were two interfaces this file's twin drove the
console and tested the logic through it; now the logic is tested where
it lives.
"""

from __future__ import annotations

from accessibleatlas.core import navigate as nav
from accessibleatlas.ui import session
from conftest import needs_geonames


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
        assert any("Elevation" in line for line in details)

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


class TestExplainingItself:
    """The tool has to be able to say why an answer looked like that.

    These are the newest capabilities and the least worn in. What they
    check is shape rather than wording: that the explanation names the
    scale it applied, and that changing the scale says what changed
    rather than only the new number.
    """

    def test_scale_report_names_the_step(self):
        state = session.Session(52.0705, 4.3007)
        lines = state.scale_report()
        assert lines
        assert "step" in lines[0].lower()

    def test_scale_report_names_every_threshold(self):
        state = session.Session(52.0705, 4.3007)
        text = " ".join(state.scale_report()).lower()
        for threshold in ("places", "relief", "roads"):
            assert threshold in text

    def test_scale_report_changes_with_the_step(self):
        state = session.Session(52.0705, 4.3007)
        coarse = state.scale_report()
        for _ in range(4):
            state.change_step(-1)
        assert state.scale_report() != coarse

    def test_step_change_says_what_changed(self):
        """"Step: 10 kilometres" reports the number and hides the
        effect. What moved is a threshold."""
        state = session.Session(52.0705, 4.3007)
        line = state.change_step(-2)
        assert "step" in line.lower()
        assert len(line) > len("Step 10 kilometres")

    def test_why_explains_the_last_answer(self):
        state = session.Session(52.0705, 4.3007)
        state.summary()
        lines = state.why()
        assert lines[0].lower().startswith("why")
        assert len(lines) > 3

    def test_why_names_the_thresholds_it_applied(self):
        state = session.Session(52.0705, 4.3007)
        text = " ".join(state.why()).lower()
        assert "places" in text
        assert "elevation" in text

    def test_why_survives_open_water(self):
        """No country, no region, no elevation: the one place an
        explanation built from a description would fall over."""
        state = session.Session(54.5, 3.5)
        assert state.why()

    def test_why_costs_no_movement(self):
        state = session.Session(52.0705, 4.3007)
        lat, lon = state.lat, state.lon
        state.why()
        assert (state.lat, state.lon) == (lat, lon)


class TestDataViews:
    """Where the data runs out is a question the tool has to answer."""

    def test_data_status_lists_what_is_installed(self):
        state = session.Session()
        assert state.data_status()

    def test_inspect_point_reports_layer_by_layer(self):
        state = session.Session(52.0705, 4.3007)
        lines = state.inspect_point()
        text = " ".join(lines).lower()
        assert "elevation" in text
        assert "source" in text

    def test_coverage_report_is_never_silent(self):
        state = session.Session(52.0705, 4.3007)
        state.summary()
        assert state.coverage_report()


class TestFollowing:

    def test_follow_a_border(self):
        state = session.Session()
        hit = state.find_country("Ukraine")
        state.jump(hit.lat, hit.lon, hit.name)
        text = " ".join(o.text for o in state.follow("Russia"))
        assert "Border" in text

    def test_follow_nothing_by_that_name(self):
        state = session.Session(52.10, 5.80)
        text = " ".join(o.text for o in state.follow("Atlantis")).lower()
        assert "nothing to follow" in text

    def test_follow_points_carry_coordinates(self):
        """Enter on a line has to be able to travel there."""
        state = session.Session()
        hit = state.find_country("Ukraine")
        state.jump(hit.lat, hit.lon, hit.name)
        points = state.follow("Russia")[1:]
        assert points and all(p.lat is not None for p in points)


class TestZoom:

    @needs_geonames
    def test_zoom_in_then_out_returns_the_scale(self):
        state = session.Session(52.0705, 4.3007)
        step = state.step
        state.toggle_zoom()
        assert state.step < step
        state.toggle_zoom()
        assert state.step == step

    def test_zoom_out_works_without_zooming_in_first(self):
        """You can reach a town without having zoomed into it, and
        being unable to get back out would be absurd."""
        state = session.Session(52.0705, 4.3007)
        state.step_index = session.TOWN_STEP_INDEX
        state.toggle_zoom()
        assert state.step_index > session.TOWN_STEP_INDEX


class TestOutputShape:
    """Every line has to work in speech and on a braille display.

    These were the console's tests. They belong here: the shape of a
    line is decided by phrasing and session, not by whichever thing
    prints it.
    """

    def _every_line(self, state) -> list[str]:
        lines = [state.summary(full=True)]
        lines += state.details()
        lines += state.scale_report()
        lines += state.why()
        lines += state.neighbours()
        lines += [o.text for o in state.water()]
        lines += [o.text for o in state.within(30)]
        return lines

    def test_no_newlines_inside_a_line(self):
        state = session.Session(52.10, 5.80)
        assert all("\n" not in line for line in self._every_line(state))

    def test_no_empty_lines(self):
        state = session.Session(52.10, 5.80)
        assert all(line.strip() for line in self._every_line(state))

    def test_movement_lines_fit_a_braille_display(self):
        from accessibleatlas.ui.phrasing import BRIEF_LINE_LIMIT

        state = session.Session(52.0705, 4.3007)
        for azimuth in (0.0, 90.0, 180.0, 270.0):
            assert len(state.move(azimuth)) < BRIEF_LINE_LIMIT


class TestDetailDepth:
    """Thirty lines at once is a lot when you wanted one thing.

    The same key goes deeper instead. What these check is that it does
    deepen, that it stops, that it says there is more, and that moving
    starts over: a depth chosen for one spot is not a setting.
    """

    def test_first_ask_is_short(self):
        state = session.Session(52.0705, 4.3007)
        assert len(state.details()) < 12

    def test_asking_again_goes_deeper(self):
        state = session.Session(52.0705, 4.3007)
        first = state.details()
        second = state.details()
        assert len(second) > len(first)

    def test_the_deepest_level_carries_the_record(self):
        from accessibleatlas.ui.phrasing import DETAIL_LEVELS

        state = session.Session(52.0705, 4.3007)
        for _ in range(DETAIL_LEVELS):
            deepest = state.details()
        assert any("Position" in line for line in deepest)

    def test_it_stops_deepening(self):
        from accessibleatlas.ui.phrasing import DETAIL_LEVELS

        state = session.Session(52.0705, 4.3007)
        for _ in range(DETAIL_LEVELS + 4):
            state.details()
        assert state.detail_level == DETAIL_LEVELS

    def test_every_level_but_the_last_says_there_is_more(self):
        """Hiding the rest behind a key you are never told about is
        the same as not having it."""
        from accessibleatlas.ui.phrasing import DETAIL_LEVELS, MESSAGES

        state = session.Session(52.0705, 4.3007)
        for level in range(1, DETAIL_LEVELS + 1):
            lines = state.details()
            says_more = MESSAGES["more_detail"] in lines
            assert says_more == (level < DETAIL_LEVELS)

    def test_moving_starts_over(self):
        state = session.Session(52.0705, 4.3007)
        state.details()
        state.details()
        state.move(0)
        state.details()
        assert state.detail_level == 1

    def test_the_shallow_level_still_answers_where_am_i(self):
        state = session.Session(52.0705, 4.3007)
        text = " ".join(state.details())
        assert "Netherlands" in text
        assert "Elevation" in text
