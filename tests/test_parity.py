"""The two interfaces, the help, and the README must agree.

Every problem this file guards against was real, and all of them were
the same shape: two lists of the same thing, kept by hand, drifting.

  - ``t`` was a command with no prompt behind it, so pressing it on
    Windows ended the session with a traceback
  - following a river was built, documented in the README and announced
    in the CHANGELOG, and no interface could reach it
  - the README's key table was missing four commands, one of them the
    transect the README itself is organised around
  - the console had its own copy of the whole tool, so the same question
    gave different answers depending on which interface was open

None of those show up as a failing assertion about behaviour. They only
show up when you compare two lists, which is what these tests do.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "accessibleatlas"
GUI = (SRC / "ui" / "gui.py").read_text()
CONSOLE = (SRC / "ui" / "explorer.py").read_text()
PHRASING = (SRC / "ui" / "phrasing.py").read_text()
SESSION = (SRC / "ui" / "session.py").read_text()
README = (ROOT / "README.md").read_text()

# Read statically, like the other structural tests. These are exactly
# the checks worth having on a fresh checkout, before geopandas or five
# gigabytes of map data are anywhere near the machine.


def _literal(source: str, name: str):
    """The value of a module-level assignment, without importing."""
    for node in ast.parse(source).body:
        if (isinstance(node, ast.Assign)
                and getattr(node.targets[0], "id", None) == name):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found")


def _dict_keys(source: str, function: str) -> set[str]:
    """Constant keys of the dict a function returns."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == function:
            for inner in ast.walk(node):
                if isinstance(inner, ast.Dict):
                    return {key.value for key in inner.keys
                            if isinstance(key, ast.Constant)
                            and isinstance(key.value, str)}
    raise AssertionError(f"{function} returns no dict")


ARGUMENT_HINTS = _literal(PHRASING, "ARGUMENT_HINTS")
HELP = _literal(PHRASING, "HELP")
SIMPLE_KEYS = _dict_keys(CONSOLE, "_commands")
ARGUMENT_KEYS = _dict_keys(CONSOLE, "_with_argument")
MOVEMENT_KEYS = _literal(SESSION, "MOVEMENT_KEYS")


def console_keys() -> set[str]:
    """Every key the console accepts."""
    return SIMPLE_KEYS | ARGUMENT_KEYS | set(MOVEMENT_KEYS)


# --------------------------------------------------------- the console

class TestConsoleKeys:

    def test_every_argument_command_has_a_prompt(self):
        """A command with no prompt behind it used to be a crash.

        run_keys looked the prompt up in a second table, and a key
        present in one and absent from the other raised KeyError in the
        middle of the input loop, with no console to show it in.
        """
        missing = ARGUMENT_KEYS - set(ARGUMENT_HINTS)
        assert not missing, \
            f"take an argument but have nothing to ask: {missing}"
        for letter in ARGUMENT_KEYS:
            prompt, hint = ARGUMENT_HINTS[letter]
            assert prompt and hint

    def test_no_prompt_without_a_command(self):
        extra = set(ARGUMENT_HINTS) - ARGUMENT_KEYS
        assert not extra, f"prompts for commands that do not exist: {extra}"

    def test_every_key_is_in_the_help(self):
        """A command nobody can find is a command nobody has."""
        listed = set(re.findall(r"^\s{2}(\S+)", "\n".join(HELP), re.M))
        # The help groups the eight movement keys and the two step keys
        # as sets, and names enter and x in prose.
        listed |= set("wasdqezc") | {"+", "-", "=", "_", ",", ".", "?"}
        missing = console_keys() - listed
        assert not missing, f"commands missing from the help: {missing}"

    def test_help_lists_nothing_imaginary(self):
        listed = set(re.findall(r"^\s{2}(\S)\s{2,}", "\n".join(HELP),
                                re.M))
        imaginary = listed - console_keys() - {"h", "x"}
        assert not imaginary, f"help lists non-commands: {imaginary}"


# ---------------------------------------------- the two interfaces

# The questions the tool answers. Both interfaces have to reach every
# one of them: a capability wired to only one of them is how the console
# ended up unable to follow a river while the session could, and how the
# relief threshold went missing from one landmark query and not the
# other. Add a question here and both interfaces fail until they carry
# it.
CAPABILITIES = [
    "summary", "details", "why", "scale_report",
    "move", "jump", "back", "forward", "change_step", "toggle_zoom",
    "look_ahead", "profile", "water", "landmarks", "within",
    "neighbours", "transect_to", "distance_to", "follow",
    "find_country", "find_places",
    "set_bookmark", "bookmark_list", "history_list",
    "coverage_report", "data_status", "inspect_point",
]


def _is_self_session(node) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "session"
            and isinstance(node.value, ast.Name)
            and node.value.id == "self")


def session_calls(source: str) -> set[str]:
    """Which Session members an interface actually touches.

    Follows a local alias too: writing ``state = self.session`` once and
    then ``state.why()`` is the same reach, and a check that missed it
    would be satisfied by a rename.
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


@pytest.mark.parametrize("capability", CAPABILITIES)
def test_both_interfaces_reach(capability):
    for name, source in (("console", CONSOLE), ("interface", GUI)):
        assert capability in session_calls(source), \
            f"the {name} cannot reach session.{capability}()"


class TestSharedLogic:
    """Neither interface may reimplement what Session already does.

    The graphical side has been checked for this since it was written.
    The console was the one that had a second copy, and nothing looked.
    """

    def test_console_uses_session(self):
        assert "from accessibleatlas.ui.session import" in CONSOLE
        assert "self.session = Session(" in CONSOLE

    def test_console_keeps_no_position_of_its_own(self):
        """Two positions is two answers to "where am I"."""
        for forbidden in ("self.lat", "self.lon", "self.step_index",
                          "self.history", "self.bookmarks"):
            assert forbidden not in CONSOLE, \
                f"the console keeps its own {forbidden}"

    def test_console_does_not_duplicate_step_sizes(self):
        assert "STEPS = [" not in CONSOLE

    def test_no_interface_phrases_anything_itself(self):
        """Every user-facing string lives in phrasing.py.

        The README has promised this from the start, so that rewording
        or translating happens in one place. It was true of the
        graphical interface and not of the console, which held 84
        strings of its own, including its entire help.
        """
        for name, source in (("console", CONSOLE), ("interface", GUI)):
            for forbidden in ("kilometres", "metres to the",
                              "Give a ", "not found:"):
                assert forbidden not in source, \
                    f"the {name} phrases '{forbidden}' itself"


# ---------------------------------------------------------- the README

class TestDocumentation:
    """The README's key table has to be the key table.

    It listed neither the transect, nor landmarks, nor zoom, nor the
    coverage report. Four commands, one of them the third of the three
    questions the README is organised around.
    """

    def readme_keys(self) -> set[str]:
        table = README[README.index("| Key |"):]
        table = table[:table.index("\n\n")]
        keys: set[str] = set()
        for row in table.splitlines()[2:]:
            cell = row.split("|")[1]
            keys.update(re.findall(r"`([^`]+)`", cell))
        return {k.split()[0] for k in keys if len(k.split()[0]) == 1}

    def test_readme_lists_every_command(self):
        documented = self.readme_keys() | set("wasdqezc") | {"=", "_", "?"}
        missing = console_keys() - documented
        assert not missing, f"commands missing from the README: {missing}"

    def test_readme_invents_nothing(self):
        invented = self.readme_keys() - console_keys() - {"h", "x"}
        assert not invented, f"README documents non-commands: {invented}"

    def test_readme_states_the_real_step_range(self):
        """It said 1 km to 1000 km. The floor has been 250 m since the
        town zoom was added."""
        steps = _literal((SRC / "core" / "scale.py").read_text(), "STEPS")
        assert f"{min(steps)} m" in README
        assert f"{max(steps) // 1000} km" in README

    def test_the_fetcher_is_named_as_installed(self):
        """The coverage report tells you to run it, so it has to exist
        after a pip install, and be called what it is called."""
        assert "atlas-data" in README
        assert "scripts/fetch_data.py" not in README
