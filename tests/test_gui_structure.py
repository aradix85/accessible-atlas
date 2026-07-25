"""GUI structure, checked without wxPython.

wxPython cannot be installed everywhere, and a GUI cannot be driven
headlessly without more machinery than it is worth. What can be checked
is the wiring: that every menu entry has a handler, that shortcuts do
not collide, and that the accessibility rules the design depends on are
still followed.

Those are exactly the things that break silently during a refactor.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

GUI = Path(__file__).resolve().parents[1] / \
    "src" / "accessibleatlas" / "ui" / "gui.py"
SOURCE = GUI.read_text()


class TestWiring:

    def test_parses(self):
        ast.parse(SOURCE)

    def test_every_menu_id_has_a_handler(self):
        """A menu entry without a handler does nothing when chosen, and
        nothing tells the user why."""
        declared = set(re.findall(r"^\s+(ID_[A-Z_]+),", SOURCE, re.M))
        declared |= set(re.findall(r"\(\n\s+(ID_[A-Z_]+)", SOURCE))
        # ids appearing in the tuple unpacking
        block = SOURCE[SOURCE.index("ID_BASE = 4000"):SOURCE.index("MENU_DIRECTIONS")]
        declared = set(re.findall(r"ID_[A-Z_]+", block)) - {"ID_BASE"}

        handled = set(re.findall(r"(ID_[A-Z_]+): lambda", SOURCE))
        handled |= set(re.findall(r"(ID_[A-Z_]+): [0-9.]+", SOURCE))

        missing = declared - handled
        assert not missing, f"menu ids without a handler: {missing}"

    def test_every_appended_id_is_declared(self):
        appended = set(re.findall(r"\.Append\((ID_[A-Z_]+)", SOURCE))
        block = SOURCE[SOURCE.index("ID_BASE = 4000"):SOURCE.index("MENU_DIRECTIONS")]
        declared = set(re.findall(r"ID_[A-Z_]+", block)) - {"ID_BASE"}
        assert appended <= declared

    def test_no_duplicate_shortcuts(self):
        """Two menu entries with the same shortcut means one is
        unreachable, and which one is undefined."""
        shortcuts = re.findall(r'\\t([^"\']+)', SOURCE)
        normalised = [s.strip().lower() for s in shortcuts]
        duplicates = {s for s in normalised if normalised.count(s) > 1}
        assert not duplicates, f"duplicate shortcuts: {duplicates}"

    def test_eight_movement_directions(self):
        directions = re.findall(r"ID_(?:NORTH|EAST|SOUTH|WEST)[A-Z]*: "
                                r"([0-9.]+)", SOURCE)
        assert len(directions) == 8
        assert len(set(directions)) == 8


class TestAccessibilityRules:
    """The design depends on these; breaking one is easy and quiet."""

    def test_controls_have_accessible_names(self):
        """Without SetName a screen reader announces 'list box' rather
        than what the list is for."""
        assert 'self.observations.SetName(' in SOURCE
        assert 'self.details.SetName(' in SOURCE
        assert 'self.map_view.SetName(' in SOURCE

    def test_map_name_carries_the_position(self):
        """Tabbing back to the map should read where you are, not
        'text field'."""
        assert "map_accessible_name(summary)" in SOURCE

    def test_arrows_are_not_bound_globally(self):
        """Arrow keys must keep working normally inside the list, so
        they may only be handled while the map has focus."""
        assert "self.map_view.Bind(wx.EVT_KEY_DOWN" in SOURCE
        assert "self.Bind(wx.EVT_KEY_DOWN" not in SOURCE

    def test_text_fields_are_read_only(self):
        """An editable field would let a screen reader user type into
        output, and swallow the movement keys."""
        map_field = SOURCE[SOURCE.index("self.map_view = "):]
        map_field = map_field[:map_field.index(")")]
        assert "TE_READONLY" in map_field

        details = SOURCE[SOURCE.index("self.details = "):]
        details = details[:details.index(")")]
        assert "TE_READONLY" in details

    def test_observations_are_selected_when_added(self):
        """Selecting is what makes the screen reader announce an item."""
        observe = SOURCE[SOURCE.index("def observe("):
                         SOURCE.index("def run_lines(")]
        assert "SetSelection" in observe
        assert "EnsureVisible" in observe

    def test_reading_the_list_does_not_move_the_map(self):
        """Arrowing through observations must never change position;
        travelling is a separate deliberate action."""
        assert "def travel_to_selection" in SOURCE
        # the list only reacts to Enter, not to selection changes
        assert "EVT_LISTBOX," not in SOURCE

    def test_search_moves_the_selection_rather_than_rebuilding(self):
        """Filtering would rebuild the list and lose your place in it.

        With a screen reader, losing your place in a long list is the
        expensive thing: the trace is read in circles as often as end to
        end. Selecting a match keeps every line where it was.
        """
        search = SOURCE[SOURCE.index("def _select_match("):
                        SOURCE.index("def save_session(")]
        assert "SetSelection" in search
        assert "EnsureVisible" in search
        for rebuilding in ("Clear()", "Delete(", "Set(", "InsertItems"):
            assert rebuilding not in search, \
                f"searching rebuilds the list with {rebuilding}"

    def test_what_the_cap_dropped_is_counted(self):
        """A saved trace that quietly starts in the middle would be read
        as the whole session."""
        assert "self.dropped += 1" in SOURCE
        assert "self.dropped)" in SOURCE

    def test_no_custom_drawing(self):
        """Custom-drawn widgets are invisible to screen readers."""
        for forbidden in ("wx.PaintDC", "EVT_PAINT", "wx.GraphicsContext",
                          "OnPaint"):
            assert forbidden not in SOURCE

    def test_focus_shortcuts_exist(self):
        """A user must be able to reach each pane without tabbing
        through everything."""
        for key in ("F6", "F7", "F8"):
            assert key in SOURCE


class TestSharedLogic:
    """The GUI must not reimplement what the console already does."""

    def test_uses_session(self):
        assert "from accessibleatlas.ui.session import Session" in SOURCE
        assert "self.session = Session(" in SOURCE

    def test_does_not_duplicate_step_sizes(self):
        assert "STEPS = [" not in SOURCE

    def test_phrasing_is_not_reimplemented(self):
        """User-facing wording belongs in phrasing.py, so it can be
        changed or translated in one place."""
        assert "kilometres" not in SOURCE
        assert "metres to the" not in SOURCE

    def test_import_of_wx_is_optional(self):
        """Importing the package must not fail when wxPython is
        missing; only running the GUI should."""
        assert "except ImportError" in SOURCE
        assert "wx = None" in SOURCE
