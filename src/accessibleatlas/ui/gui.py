"""Graphical interface, built for screen readers.

Why a GUI at all? In a console the braille display follows the review
cursor, which works while you read at your own pace. It breaks down as
soon as you move quickly: new lines overwrite what you were reading, and
there is no way back through your observations.

Here every observation is a separate list item. That gives you three
things a console cannot:

  - normal screen reader navigation works: arrow through the list, jump
    to top or bottom, read the current item again
  - braille gets a clean line per item instead of a scrolling stream
  - you can read back through where you have been without the map moving

Design rules throughout:

  - real Win32 controls only, no custom drawing, so the screen reader
    already knows how to handle everything
  - arrow keys move the map only while the map view has focus; inside
    the list they keep doing what the reader expects
  - every action is in a menu with a shortcut, so nothing has to be
    memorised in order to be discoverable

Requires wxPython:  pip install wxPython
"""

from __future__ import annotations

import sys

try:
    import wx
    import wx.adv
except ImportError:  # pragma: no cover - handled in main()
    wx = None  # type: ignore[assignment]

from accessibleatlas.core import geo
from accessibleatlas.ui import phrasing
from accessibleatlas.ui.session import Session

# Menu ids, explicit so accelerators and handlers cannot drift apart.
ID_BASE = 4000
(
    ID_NORTH, ID_NORTHEAST, ID_EAST, ID_SOUTHEAST,
    ID_SOUTH, ID_SOUTHWEST, ID_WEST, ID_NORTHWEST,
    ID_STEP_UP, ID_STEP_DOWN, ID_BACK, ID_FORWARD,
    ID_DETAILS, ID_LOOK, ID_PROFILE, ID_WATER, ID_WITHIN,
    ID_NEIGHBOURS, ID_GOTO_COUNTRY, ID_GOTO_PLACE, ID_DISTANCE,
    ID_FOLLOW_BORDER, ID_BOOKMARK_SET, ID_BOOKMARK_GO,
    ID_BOOKMARK_LIST, ID_HISTORY, ID_FOCUS_MAP, ID_FOCUS_LIST,
    ID_FOCUS_DETAILS, ID_SAY_POSITION, ID_TRAVEL_TO, ID_CLEAR,
    ID_TRANSECT, ID_ZOOM_IN, ID_LANDMARKS, ID_COMMANDS, ID_COVERAGE,
) = range(ID_BASE, ID_BASE + 37)

MENU_DIRECTIONS = {
    ID_NORTH: 0.0, ID_NORTHEAST: 45.0, ID_EAST: 90.0,
    ID_SOUTHEAST: 135.0, ID_SOUTH: 180.0, ID_SOUTHWEST: 225.0,
    ID_WEST: 270.0, ID_NORTHWEST: 315.0,
}

MAX_OBSERVATIONS = 500


class AtlasFrame(wx.Frame if wx else object):  # type: ignore[misc]
    """Main window.

    Tab order, and why:

        1. Map           where you spend most of your time, so it comes
                         first. Movement keys work here.
        2. Observations  one item per thing said. Read back through it
                         without the map moving.
        3. Details       full description of the current spot.
    """

    def __init__(self, lat: float = 52.0705, lon: float = 4.3007) -> None:
        super().__init__(None, title="Atlas Explorer", size=(900, 650))

        self.session = Session(lat, lon)
        self.positions: list[tuple[float, float] | None] = []

        self._build_layout()
        self._build_menu()

        self.CreateStatusBar(2)
        self.SetStatusWidths([-2, -1])

        self.map_view.SetFocus()
        self.refresh()

    # ----------------------------------------------------------- layout
    def _build_layout(self) -> None:
        panel = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)

        outer.Add(wx.StaticText(panel, label="&Map"), 0,
                  wx.LEFT | wx.TOP, 8)
        self.map_view = wx.TextCtrl(
            panel,
            style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_NO_VSCROLL,
            size=(-1, 56))
        self.map_view.Bind(wx.EVT_KEY_DOWN, self.on_map_key)
        outer.Add(self.map_view, 0, wx.EXPAND | wx.ALL, 8)

        columns = wx.BoxSizer(wx.HORIZONTAL)

        left = wx.BoxSizer(wx.VERTICAL)
        left.Add(wx.StaticText(panel, label="&Observations"), 0,
                 wx.BOTTOM, 4)
        self.observations = wx.ListBox(panel, style=wx.LB_SINGLE)
        self.observations.SetName("Observations")
        self.observations.Bind(wx.EVT_KEY_DOWN, self.on_list_key)
        left.Add(self.observations, 1, wx.EXPAND)
        columns.Add(left, 3, wx.EXPAND | wx.RIGHT, 8)

        right = wx.BoxSizer(wx.VERTICAL)
        right.Add(wx.StaticText(panel, label="&Details"), 0, wx.BOTTOM, 4)
        self.details = wx.TextCtrl(
            panel, style=wx.TE_READONLY | wx.TE_MULTILINE)
        self.details.SetName("Details")
        right.Add(self.details, 1, wx.EXPAND)
        columns.Add(right, 2, wx.EXPAND)

        outer.Add(columns, 1, wx.EXPAND | wx.ALL, 8)
        panel.SetSizer(outer)

    def _build_menu(self) -> None:
        bar = wx.MenuBar()

        move = wx.Menu()
        move.Append(ID_NORTH, "&North\tW")
        move.Append(ID_NORTHEAST, "North&east\tE")
        move.Append(ID_EAST, "&East\tD")
        move.Append(ID_SOUTHEAST, "South&east\tC")
        move.Append(ID_SOUTH, "&South\tS")
        move.Append(ID_SOUTHWEST, "South&west\tZ")
        move.Append(ID_WEST, "&West\tA")
        move.Append(ID_NORTHWEST, "North&west\tQ")
        move.AppendSeparator()
        move.Append(ID_STEP_UP, "&Larger step\tCtrl+Up")
        move.Append(ID_STEP_DOWN, "S&maller step\tCtrl+Down")
        move.AppendSeparator()
        move.Append(ID_BACK, "Go &back\tAlt+Left")
        move.Append(ID_FORWARD, "Go &forward\tAlt+Right")
        bar.Append(move, "&Move")

        look = wx.Menu()
        look.Append(ID_DETAILS, "&Full description\tCtrl+D")
        look.Append(ID_LOOK, "&Look ahead\tL")
        look.Append(ID_PROFILE, "Elevation &profile\tV")
        look.Append(ID_WATER, "&Water nearby\tK")
        look.Append(ID_LANDMARKS, "Landmarks nearby\tU")
        look.Append(ID_WITHIN, "Places within &radius...\tR")
        look.Append(ID_NEIGHBOURS, "&Neighbouring countries\tN")
        look.AppendSeparator()
        look.Append(ID_ZOOM_IN, "Zoom &in or out\tCtrl+Enter")
        bar.Append(look, "&Look")

        go = wx.Menu()
        go.Append(ID_GOTO_COUNTRY, "Go to &country...\tCtrl+G")
        go.Append(ID_GOTO_PLACE, "Go to &place...\tCtrl+P")
        go.Append(ID_DISTANCE, "&Distance to place...\tCtrl+F")
        # Ctrl+I for "in between": Ctrl+T, which would match the console
        # key, is taken by travel-to-selection.
        go.Append(ID_TRANSECT, "What lies &in between...\tCtrl+I")
        go.Append(ID_FOLLOW_BORDER, "Follow &border...\tCtrl+B")
        bar.Append(go, "&Go")

        marks = wx.Menu()
        marks.Append(ID_BOOKMARK_SET, "&Set bookmark...\tCtrl+M")
        marks.Append(ID_BOOKMARK_GO, "&Go to bookmark...\tCtrl+J")
        marks.Append(ID_BOOKMARK_LIST, "&List bookmarks")
        marks.AppendSeparator()
        marks.Append(ID_HISTORY, "Where have I &been\tCtrl+H")
        bar.Append(marks, "&Bookmarks")

        view = wx.Menu()
        view.Append(ID_COVERAGE,
                    "Data &coverage of where I have been")
        view.Append(ID_COMMANDS, "All &commands...\tCtrl+Shift+P")
        view.AppendSeparator()
        view.Append(ID_SAY_POSITION, "Say &position\tCtrl+Space")
        view.Append(ID_TRAVEL_TO, "&Travel to selected observation\tCtrl+T")
        view.AppendSeparator()
        view.Append(ID_FOCUS_MAP, "Focus &map\tF6")
        view.Append(ID_FOCUS_LIST, "Focus &observations\tF7")
        view.Append(ID_FOCUS_DETAILS, "Focus &details\tF8")
        view.AppendSeparator()
        view.Append(ID_CLEAR, "&Clear observations")
        bar.Append(view, "&View")

        help_menu = wx.Menu()
        help_menu.Append(wx.ID_ABOUT, "&About")
        help_menu.Append(wx.ID_EXIT, "E&xit\tCtrl+Q")
        bar.Append(help_menu, "&Help")

        self.SetMenuBar(bar)

        for menu_id, azimuth in MENU_DIRECTIONS.items():
            self.Bind(wx.EVT_MENU,
                      lambda _evt, a=azimuth: self.move(a), id=menu_id)

        handlers = {
            ID_STEP_UP: lambda _e: self.change_step(1),
            ID_STEP_DOWN: lambda _e: self.change_step(-1),
            ID_BACK: lambda _e: self.go_back(),
            ID_FORWARD: lambda _e: self.go_forward(),
            ID_DETAILS: lambda _e: self.show_details(),
            ID_LOOK: lambda _e: self.run_lines(self.session.look_ahead),
            ID_PROFILE: lambda _e: self.run_lines(self.session.profile),
            ID_WATER: lambda _e: self.run_observations(self.session.water),
            ID_LANDMARKS: lambda _e: self.run_observations(
                self.session.landmarks),
            ID_ZOOM_IN: lambda _e: self.zoom(),
            ID_WITHIN: lambda _e: self.ask_radius(),
            ID_NEIGHBOURS: lambda _e: self.run_lines(
                self.session.neighbours),
            ID_GOTO_COUNTRY: lambda _e: self.ask_country(),
            ID_GOTO_PLACE: lambda _e: self.ask_place(),
            ID_DISTANCE: lambda _e: self.ask_distance(),
            ID_TRANSECT: lambda _e: self.ask_transect(),
            ID_FOLLOW_BORDER: lambda _e: self.ask_border(),
            ID_BOOKMARK_SET: lambda _e: self.ask_bookmark_name(),
            ID_BOOKMARK_GO: lambda _e: self.ask_bookmark(),
            ID_BOOKMARK_LIST: lambda _e: self.run_lines(
                self.session.bookmark_list),
            ID_HISTORY: lambda _e: self.run_lines(self.session.history_list),
            ID_COMMANDS: lambda _e: self.show_commands(),
            ID_COVERAGE: lambda _e: self.run_observations(
                self.session.coverage_report),
            ID_SAY_POSITION: lambda _e: self.say_position(),
            ID_TRAVEL_TO: lambda _e: self.travel_to_selection(),
            ID_FOCUS_MAP: lambda _e: self.map_view.SetFocus(),
            ID_FOCUS_LIST: lambda _e: self.observations.SetFocus(),
            ID_FOCUS_DETAILS: lambda _e: self.details.SetFocus(),
            ID_CLEAR: lambda _e: self.clear_observations(),
            wx.ID_ABOUT: lambda _e: self.show_about(),
            wx.ID_EXIT: lambda _e: self.Close(),
        }
        for menu_id, handler in handlers.items():
            self.Bind(wx.EVT_MENU, handler, id=menu_id)

    # ----------------------------------------------------------- output
    def observe(self, text: str,
                position: tuple[float, float] | None = None,
                *, announce: bool = True) -> None:
        """Add one observation, select it, and say it out loud.

        Selecting the line is what announces it while the observation
        list has focus. While you are moving, focus is on the map, and
        there what actually gets spoken is the accessible name of the
        focused control changing. Both paths are needed: without the
        second, every command that does not move you happens in silence,
        which is how changing the step size used to give no feedback at
        all.

        ``announce=False`` is for refresh(), which sets a longer name of
        its own straight after. Two name changes in a row can be spoken
        twice.
        """
        self.observations.Append(text)
        self.positions.append(position)
        if self.observations.GetCount() > MAX_OBSERVATIONS:
            self.observations.Delete(0)
            self.positions.pop(0)
        last = self.observations.GetCount() - 1
        self.observations.SetSelection(last)
        self.observations.EnsureVisible(last)
        if announce and self.map_view.HasFocus():
            self.map_view.SetName(text)

    def run_lines(self, producer) -> None:
        """Run something that returns plain lines."""
        for line in producer():
            self.observe(line)

    def run_observations(self, producer) -> None:
        """Run something returning Observation objects with coordinates."""
        for item in producer():
            position = None if item.lat is None else (item.lat, item.lon)
            self.observe(item.text, position)

    def refresh(self) -> None:
        summary = self.session.summary()
        self.map_view.ChangeValue(summary)
        self.SetStatusText(summary, 0)
        self.SetStatusText(phrasing.step_status(self.session.step), 1)
        # The title carries the position too. A sighted user tells two
        # windows apart by glancing at them; in a window list read aloud,
        # "Atlas Explorer" twice tells you nothing.
        self.SetTitle(f"{summary} - Atlas Explorer")
        self.observe(summary, (self.session.lat, self.session.lon),
                     announce=False)
        # Last, and the only name change for a move: it both announces
        # the new position and means that tabbing back to the map later
        # reads where you are rather than the last message.
        self.map_view.SetName(phrasing.map_accessible_name(summary))

    def clear_observations(self) -> None:
        self.observations.Clear()
        self.positions.clear()
        self.observe(phrasing.MESSAGES["cleared"])

    def say_position(self) -> None:
        # Always the whole line: this is the command you reach for
        # when the thread is lost, so a difference is no use.
        self.observe(self.session.summary(full=True),
                     (self.session.lat, self.session.lon))

    # --------------------------------------------------------- movement
    def move(self, azimuth: float) -> None:
        self.session.move(azimuth)
        self.refresh()

    def zoom(self) -> None:
        """In or out, whichever the current scale calls for."""
        self.observe(self.session.toggle_zoom())
        self.refresh()

    def change_step(self, delta: int) -> None:
        self.observe(self.session.change_step(delta))
        self.SetStatusText(phrasing.step_status(self.session.step), 1)

    def go_back(self) -> None:
        if self.session.back() is None:
            self.observe(phrasing.MESSAGES["no_earlier"])
            return
        self.refresh()

    def go_forward(self) -> None:
        if self.session.forward() is None:
            self.observe(phrasing.MESSAGES["no_later"])
            return
        self.refresh()

    def travel_to_selection(self) -> None:
        """Move the map to whatever the selected observation refers to.

        Reading the list never moves you; this is the deliberate step
        that does.
        """
        index = self.observations.GetSelection()
        if index == wx.NOT_FOUND:
            self.observe(phrasing.MESSAGES["nothing_selected"])
            return
        position = self.positions[index]
        if position is None:
            self.observe(phrasing.MESSAGES["no_location"])
            return
        self.session.jump(position[0], position[1])
        self.refresh()

    def show_details(self) -> None:
        self.details.ChangeValue("\n".join(self.session.details()))
        self.details.SetInsertionPoint(0)
        self.details.SetFocus()

    # ---------------------------------------------------------- dialogs
    def _ask(self, prompt: str, title: str) -> str | None:
        with wx.TextEntryDialog(self, prompt, title) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return None
            return dialog.GetValue().strip()

    def _choose(self, prompt: str, title: str,
                options: list[str]) -> int | None:
        with wx.SingleChoiceDialog(self, prompt, title, options) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return None
            return dialog.GetSelection()

    def ask_country(self) -> None:
        name = self._ask(*phrasing.PROMPTS["country"])
        if not name:
            return
        hit = self.session.find_country(name)
        if not hit:
            self.observe(phrasing.country_not_found(name))
            return
        self.observe(phrasing.going_to(hit.name))
        self.session.jump(hit.lat, hit.lon, hit.name)
        self.refresh()

    def ask_place(self) -> None:
        name = self._ask(*phrasing.PROMPTS["place"])
        if not name:
            return
        hits = self.session.find_places(name, limit=10)
        if not hits:
            self.observe(phrasing.place_not_found(name))
            return

        hit = hits[0]
        if len(hits) > 1:
            # Offer the choice rather than silently taking the largest:
            # "Springfield" should not quietly become the one in Missouri.
            labels = [
                phrasing.place_choice_label(
                    candidate.name, candidate.detail, candidate.population)
                for candidate in hits
            ]
            index = self._choose(*phrasing.PROMPTS["choose_place"], labels)
            if index is None:
                return
            hit = hits[index]

        self.observe(phrasing.going_to(hit.name, hit.detail))
        self.session.jump(hit.lat, hit.lon, hit.name)
        self.refresh()

    def ask_distance(self) -> None:
        name = self._ask(*phrasing.PROMPTS["distance"])
        if not name:
            return
        self.observe(self.session.distance_to(name))

    def show_commands(self) -> None:
        """Every command in one list, with its shortcut.

        Deliberately a plain choice dialog and not a filter-as-you-type
        palette. A palette keeps focus in a text field and moves the
        selection in a list that does not have focus, and a selection
        change in an unfocused list is not announced. A choice dialog has
        focus in the list itself, so arrow keys and first-letter jumping
        both work and every entry is read.
        """
        entries: list[tuple[str, int]] = []
        bar = self.GetMenuBar()
        for index in range(bar.GetMenuCount()):
            heading = bar.GetMenuLabelText(index)
            for item in bar.GetMenu(index).GetMenuItems():
                if item.IsSeparator():
                    continue
                label = item.GetItemLabel().replace("&", "")
                shortcut = ""
                if "\t" in label:
                    label, shortcut = label.split("\t", 1)
                    shortcut = f"  [{shortcut}]"
                entries.append((f"{heading}: {label}{shortcut}",
                                item.GetId()))
        if not entries:
            return
        with wx.SingleChoiceDialog(
                self, *phrasing.PROMPTS["commands"],
                [text for text, _ in entries]) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            chosen = entries[dialog.GetSelection()][1]
        # Fire it as if the menu had been used, so there is one path.
        self.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, chosen))

    def ask_transect(self) -> None:
        name = self._ask(*phrasing.PROMPTS["transect"])
        if not name:
            return
        self.run_observations(lambda: self.session.transect_to(name))

    def ask_radius(self) -> None:
        value = self._ask(*phrasing.PROMPTS["radius"])
        if not value:
            return
        try:
            radius = float(value)
        except ValueError:
            self.observe(phrasing.MESSAGES["not_a_number"])
            return
        self.run_observations(lambda: self.session.within(radius))

    def ask_border(self) -> None:
        options = self.session.border_options()
        if not options:
            self.observe(phrasing.MESSAGES["no_borders"])
            return
        index = self._choose(*phrasing.PROMPTS["follow_border"], options)
        if index is None:
            return
        self.run_observations(
            lambda: self.session.follow_border(options[index]))

    def ask_bookmark_name(self) -> None:
        name = self._ask(*phrasing.PROMPTS["bookmark_name"])
        if not name:
            return
        self.observe(self.session.set_bookmark(name))

    def ask_bookmark(self) -> None:
        marks = self.session.bookmarks.all()
        if not marks:
            self.observe(phrasing.MESSAGES["no_bookmarks"])
            return
        labels = [mark.label for mark in marks]
        index = self._choose(*phrasing.PROMPTS["bookmark_go"], labels)
        if index is None:
            return
        mark = marks[index]
        self.observe(phrasing.going_to(mark.label))
        self.session.jump(mark.lat, mark.lon, mark.label)
        self.refresh()

    def show_about(self) -> None:
        info = wx.adv.AboutDialogInfo()
        info.SetName("Atlas Explorer")
        info.SetDescription(
            "A keyboard-driven world atlas for screen reader users.\n\n"
            "In the map view, move with the arrow keys or W A S D, with "
            "the diagonals on Q E Z C. Everything is also in the menus.\n\n"
            "F6, F7 and F8 move focus between the map, the observations "
            "and the details.")
        info.SetLicence("GPL-3.0-or-later")
        wx.adv.AboutBox(info, self)

    # ----------------------------------------------------------- events
    def on_map_key(self, event) -> None:
        """Movement keys, handled only while the map has focus.

        Bound here rather than globally so the arrows keep behaving
        normally inside the observations list, where the screen reader
        needs them.
        """
        code = event.GetKeyCode()
        if event.HasAnyModifiers():
            event.Skip()
            return

        arrows = {
            wx.WXK_UP: 0.0, wx.WXK_DOWN: 180.0,
            wx.WXK_LEFT: 270.0, wx.WXK_RIGHT: 90.0,
            wx.WXK_NUMPAD_UP: 0.0, wx.WXK_NUMPAD_DOWN: 180.0,
            wx.WXK_NUMPAD_LEFT: 270.0, wx.WXK_NUMPAD_RIGHT: 90.0,
            wx.WXK_NUMPAD_HOME: 315.0, wx.WXK_NUMPAD_PAGEUP: 45.0,
            wx.WXK_NUMPAD_END: 225.0, wx.WXK_NUMPAD_PAGEDOWN: 135.0,
        }
        if code in arrows:
            self.move(arrows[code])
            return
        if code == wx.WXK_RETURN:
            self.show_details()
            return
        event.Skip()

    def on_list_key(self, event) -> None:
        """Enter on an observation travels there."""
        if event.GetKeyCode() == wx.WXK_RETURN:
            self.travel_to_selection()
            return
        event.Skip()


def main() -> None:
    if wx is None:
        print("wxPython is not installed. Install it with:")
        print("    pip install wxPython")
        print("Or use the console version: atlas")
        sys.exit(1)

    app = wx.App()
    # One window only. Two instances keep separate positions, separate
    # observation lists and separate bookmark files, and with a screen
    # reader you cannot see which of them has focus: keys go to one
    # window while you are listening to the other.
    guard = wx.SingleInstanceChecker("atlas-explorer-" + wx.GetUserId())
    if guard.IsAnotherRunning():
        wx.MessageBox(
            "Atlas Explorer is already running. Switch to that window "
            "instead: two copies keep separate positions and separate "
            "bookmarks.",
            "Already running", wx.OK | wx.ICON_INFORMATION)
        return

    if sys.stdout is not None:
        # gui-scripts are bound to pythonw.exe, which on some setups has
        # no stdout at all, and then print() raises before the window
        # appears with no console to show the traceback in.
        print("Loading layers...", flush=True)
    geo.preload()
    frame = AtlasFrame()
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
