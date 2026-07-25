# Getting started

The short version. The README has the full story.

## 1. Install

You need Python 3.11 or newer. From the folder containing
`pyproject.toml`:

```
python -m venv .venv
.venv\Scripts\activate          # macOS: source .venv/bin/activate
pip install -e ".[all]"
```

Activating matters. Without it `atlas-gui` and `atlas-data` below will
not be found.

That pulls in geopandas, shapely, pyproj, numpy and pandas, plus
wxPython for the interface, rasterio for the 90 m elevation tiles, and
netCDF4 for converting ETOPO while downloading. wxPython is a large
download but installs from a wheel on Windows and macOS without needing
a compiler. On Linux there are no wheels on PyPI and it has to be built
from source.

## 2. Fetch the data

Nothing works until this runs. Start small:

```
atlas-data --minimal --dem NL BE
```

That is roughly 500 MB: borders and rivers worldwide, place names for
six European countries, world elevation at 2 km, and 90 m elevation
tiles for the Netherlands and Belgium.

For the whole world, drop `--minimal`. That is about 2.6 GB, mostly the
12 million GeoNames place names. Adding fine elevation and a few
regional layers brings it to around 5 GB.

Add more countries later at any time, without refetching the rest:

```
atlas-data --dem DE FR UA
```

## 3. Check that it worked

```
atlas-doctor
```

This reports what is installed, what is missing, and whether the basics
behave. If something is odd later, `atlas-doctor 52.07 4.30` shows
exactly which source answered for that point.

## 4. Run it

```
atlas-gui
```

## First things to try

In the GUI, focus starts on the map. Try:

- Arrow keys or `w a s d` to move, `q e z c` for diagonals
- `Ctrl+Up` and `Ctrl+Down` to change step size. It says what changed
  about the scale, not only the number
- `Ctrl+Y` after any line, to hear why it said that: which settlement
  was named, how many closer ones this scale leaves out, which layer
  answered for height
- `Ctrl+K` for what the current scale shows, before you go looking
- `L` to look ahead in the direction you last moved
- `Ctrl+D` for where you are, again for what is arranged around you,
  again for the record
- `Ctrl+G` then "Ukraine" to jump to a country
- `Ctrl+B` to follow a border, a river or a road
- `F7` to move into the observations list, then arrow back through
  everything that has been said
- `Ctrl+S` to save that list to a file when you are done

The menu bar is the map of the tool. The middle three menus are the
three questions it is built around: where am I, what is around me, how
does this connect. Everything is in one of them, with its shortcut
shown.

If an answer surprises you, `Ctrl+Y` first and the Data menu second.
Between them they say which threshold applied, which source answered,
and what is not installed.

## If something goes wrong

Run `atlas-doctor` first; it catches most installation problems.

If a command is not found, the virtual environment is probably not
active. Run the activate line from step 1 again.

GeoNames downloads over plain HTTP rather than HTTPS, because HTTPS
fails with a TLS error on some networks. If the download stalls, that is
worth knowing.

The data directory is `./data` next to `pyproject.toml` when running
from a checkout. Override it with the `ATLAS_DATA_DIR` environment
variable; nothing is stored by absolute path, so moving the folder and
pointing that variable at it is enough.
