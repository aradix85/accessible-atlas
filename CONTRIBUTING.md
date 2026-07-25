# Contributing

Thanks for considering it.

## Accessibility feedback is the most valuable kind

This tool is built for screen reader users, and no single person can
test every combination of reader, braille display, platform and
language. If output reads awkwardly, a braille display behaves oddly, or
a key conflicts with your reader's own shortcuts, that is worth an issue
even if nothing is technically broken.

Useful details: which screen reader and version, which braille display
if any, which platform, and what you expected to hear.

## Setting up

```
git clone https://github.com/aradix85/accessible-atlas
cd accessible-atlas
python -m venv .venv
.venv\Scripts\activate          # macOS: source .venv/bin/activate
pip install -e ".[all,dev]"
atlas-data --minimal
pytest
```

The minimal data set is about 500 MB and enough for the test suite.

## Before opening a pull request

```
ruff check .
mypy .
pytest
```

All three run in CI as well.

`tests/test_architecture.py`, `tests/test_gui_structure.py` and
`tests/test_parity.py` need neither the data nor geopandas, so they run
on a fresh checkout. They compare lists that are kept by hand: every
public `Session` member against what the interface actually reaches, and
the menu bar against the key table in the README, both ways. Every bug
they were written for was drift rather than logic — a capability that
was built, tested, documented and unreachable, and a key table four
commands out of date.

## Design principles

Some choices here are deliberate and worth understanding before changing
them.

**Layers are separated on purpose.** `data` modules know nothing about
each other or about higher layers, so a source can be swapped out in
isolation. `core` returns pure data and contains no network code. `ui`
receives data and does not fetch it. Tests enforce all of this.

**Sources are always attributed.** Every number carries where it came
from and at what resolution. A user who cannot see the map has no other
way to judge how solid an answer is, and 273 metres from a 2 km grid
sounds exactly as confident as 315 metres from a 90 m grid.

**Silence is dangerous.** The failure mode this tool is most vulnerable
to is a *plausible wrong answer*: no crash, no error, just a number that
sounds like any other number. When something is missing, uncertain or
politically contested, say so rather than falling back quietly.

**Brevity while moving.** One line per movement. Details are something
the user asks for. A screen reader reads serially, so every superfluous
sentence costs real time.

**`ui/phrasing.py` is meant to be rewritten.** That is where the actual
design work lives. Changes there are welcome and low risk. Every string a
user sees lives there, including dialog prompts and the console help,
and a test asserts that neither interface phrases anything itself.

**One session, one interface.** `ui/session.py` is the tool; `ui/gui.py`
maps keys and widgets onto it and owns nothing else. There used to be a
console as well, which began as a first test and ended up holding a
second copy of the position, the step ladder, the history, the zoom and
the wording, so the two answered the same question differently. It has
been removed rather than kept in sync.

A capability that lives in `Session` and no key reaches is not a
capability. `tests/test_parity.py` asserts that the interface reaches
every public member, with a short list of documented exceptions; adding
to that list should cost a line of justification.

**A step size is not a setting.** It decides which settlements are worth
naming, how far a landform must rise to count, and which road classes
are not noise. Those ladders live with their data and `core/scale.py`
reads them together, so the answer and the explanation of the answer
come from one table. If you add a threshold that varies with scale, it
belongs there and in `Ctrl+Y`.

**Anything the tool decides silently must be askable.** Filtering is not
a detail. A sighted reader tells an empty map from an unmapped one at a
glance; read aloud they are the same silence. `Ctrl+Y` exists to make
the rule visible at the moment it applied.

**The GUI uses real controls only.** No custom drawing, no invented
widgets, nothing that intercepts keys a screen reader needs. Arrow keys
move the map only while the map pane has focus; inside the observations
list they must keep behaving normally. `tests/test_gui_structure.py`
enforces these rules without needing wxPython installed.

## Translations

The interface is English. Contributions adding other languages are
welcome; `ui/phrasing.py` is deliberately the only module producing
user-facing text, which should make this tractable.

## Licence

Contributions are accepted under GPL-3.0-or-later, matching the project.
