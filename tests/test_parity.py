"""The interface, the session and the README must agree.

There is one interface now, so the class of bug this file was written
for has changed shape. It has not gone away. What is left is the more
useful half:

  - a capability can exist, be tested, be documented and be unreachable.
    Following a river was all four for two releases: the session could
    do it, and the only dialog that called it offered neighbouring
    countries, so no key anywhere led to it.
  - the README's key table drifted four commands out of date, one of
    them the transect the README is organised around.

Both are found by comparing two lists that are kept by hand. Neither
shows up as a failing assertion about behaviour, which is why they
survived a suite that passed.

Read statically, so this runs on a fresh checkout with neither wxPython
nor five gigabytes of map data anywhere near the machine.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "accessibleatlas"
GUI = (SRC / "ui" / "gui.py").read_text()
SESSION = (SRC / "ui" / "session.py").read_text()
README = (ROOT / "README.md").read_text()


def _literal(source: str, name: str):
    """The value of a module-level assignment, without importing."""
    for node in ast.parse(source).body:
        if (isinstance(node, ast.Assign)
                and getattr(node.targets[0], "id", None) == name):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found")


# --------------------------------------------------- reaching the tool

# Session members the interface is not expected to call. Everything else
# it must, because a question the tool can answer and no key asks is a
# question the tool does not have. Adding to this list is a decision to
# leave something unreachable, which is the point: it should cost a line
# of justification rather than pass as an oversight.
NOT_A_COMMAND = {
    "describe",          # every answer goes through summary or details
    "forget_previous",   # jump does this
    "zoom_into_town",    # toggle_zoom picks the direction
    "zoom_out",          # likewise
    "where_am_i",        # a label for transect headings
    "scale",             # scale_report is the readable form
    "min_pop",           # part of scale
    "detail_level",      # how deep details() went; read by tests
}


def session_members() -> set[str]:
    """Everything Session offers, ignoring privates."""
    for node in ast.walk(ast.parse(SESSION)):
        if isinstance(node, ast.ClassDef) and node.name == "Session":
            return {
                item.name for item in node.body
                if isinstance(item, ast.FunctionDef)
                and not item.name.startswith("_")
            }
    raise AssertionError("Session not found")


def _is_self_session(node) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "session"
            and isinstance(node.value, ast.Name)
            and node.value.id == "self")


def session_calls(source: str) -> set[str]:
    """Which Session members the interface actually touches.

    Follows a local alias too: ``state = self.session`` and then
    ``state.why()`` is the same reach, and a check that missed it would
    be satisfied by a rename.
    """
    tree = ast.parse(source)
    aliases = {
        target.id
        for node in ast.walk(tree) if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name) and _is_self_session(node.value)
    }
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        if (_is_self_session(node.value)
                or (isinstance(node.value, ast.Name)
                    and node.value.id in aliases)):
            found.add(node.attr)
    return found


@pytest.mark.parametrize(
    "capability", sorted(session_members() - NOT_A_COMMAND))
def test_every_capability_is_reachable(capability):
    """Built, tested, documented and unreachable is a real state."""
    assert capability in session_calls(GUI), \
        f"nothing in the interface reaches session.{capability}()"


def test_the_exception_list_is_honest():
    """An entry for something Session no longer has is a stale excuse,
    and would quietly stop guarding whatever replaced it."""
    stale = NOT_A_COMMAND - session_members()
    assert not stale, f"excused members that do not exist: {stale}"


# ------------------------------------------------------ one interface

class TestOneInterface:
    """The console was a second implementation and is gone.

    It kept its own position, step ladder, history, zoom and wording,
    which is why for a while `p Springfield` asked which one here and
    quietly took the largest there, and why landmarks were queried
    without the relief threshold on one side and with it on the other.
    Merging the two was the fix; having one is what stops it recurring.
    """

    def test_no_second_interface(self):
        assert not (SRC / "ui" / "explorer.py").exists()

    def test_the_interface_uses_session(self):
        assert "from accessibleatlas.ui.session import Session" in GUI
        assert "self.session = Session(" in GUI

    def test_the_interface_keeps_no_state_of_its_own(self):
        """Two positions is two answers to "where am I"."""
        for forbidden in ("self.lat", "self.lon", "self.step_index",
                          "self.history", "STEPS = ["):
            assert forbidden not in GUI, \
                f"the interface keeps its own {forbidden}"

    def test_the_interface_phrases_nothing_itself(self):
        """Every user-facing string lives in phrasing.py, so rewording
        or translating happens in one place."""
        for forbidden in ("kilometres", "metres to the", "Give a ",
                          "not found:"):
            assert forbidden not in GUI, \
                f"the interface phrases '{forbidden}' itself"

    def test_slow_commands_announce_before_they_work(self):
        """A wx handler holds the event loop until it returns, so a
        notice added at the top of a slow command is spoken after it.
        Looking ahead walks forty points; silence reads as a freeze."""
        assert "def run_slowly" in GUI
        assert "wx.CallAfter" in GUI
        slow_calls = set()
        for node in ast.walk(ast.parse(GUI)):
            if not (isinstance(node, ast.Call)
                    and getattr(node.func, "attr", "") == "run_slowly"):
                continue
            slow_calls |= session_calls(ast.unparse(node))
        for slow in ("look_ahead", "profile", "transect_to", "follow"):
            assert slow in slow_calls, f"{slow} works in silence"


# --------------------------------------------------------- the README

class TestDocumentation:

    def menu_shortcuts(self) -> set[str]:
        """Every shortcut the menu bar declares."""
        return {found.strip() for found in re.findall(r'\\t([^"\']+)"', GUI)}

    def readme_shortcuts(self) -> set[str]:
        table = README[README.index("| Shortcut |"):]
        table = table[:table.index("\n\n")]
        found: set[str] = set()
        for row in table.splitlines()[2:]:
            cells = row.split("|")
            if len(cells) > 2:
                found.update(re.findall(r"`([^`]+)`", cells[1]))
        return found

    def test_readme_documents_every_shortcut(self):
        # The eight directions are a diagram and the focus keys are in
        # the pane table, both above the key table.
        grouped = set("WEDCSZAQ") | {"F6", "F7", "F8"}
        missing = self.menu_shortcuts() - self.readme_shortcuts() - grouped
        assert not missing, f"shortcuts missing from the README: {missing}"

    def test_readme_invents_no_shortcuts(self):
        invented = self.readme_shortcuts() - self.menu_shortcuts()
        assert not invented, f"README documents non-shortcuts: {invented}"

    def test_readme_states_the_real_step_range(self):
        """It said 1 km to 1000 km. The floor has been 250 m since the
        town zoom was added."""
        steps = _literal((SRC / "core" / "scale.py").read_text(), "STEPS")
        assert f"{min(steps)} m" in README
        assert f"{max(steps) // 1000} km" in README

    def test_the_fetcher_is_named_as_installed(self):
        """The coverage report tells you to run it, so it has to exist
        after a pip install and be called what it is called."""
        assert "atlas-data" in README
        assert "scripts/fetch_data.py" not in README
