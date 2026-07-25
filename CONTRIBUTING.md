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
cd atlas-explorer
pip install -e ".[all,dev]"
python scripts/fetch_data.py --minimal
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
user sees lives there, including dialog prompts.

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
