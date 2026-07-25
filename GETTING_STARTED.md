# Getting started

Short version of the README, for anyone who just unpacked this.

## 1. Install

You need Python 3.11 or newer. From the folder containing
`pyproject.toml`:

```
pip install -e ".[all]"
```

That pulls in geopandas, shapely, pyproj, rasterio, netCDF4 and
wxPython. The last one is a large download but installs from a wheel on
Windows without needing a compiler.

wxPython is the interface, so it is not optional. It installs from a
wheel on Windows and macOS without needing a compiler. On Linux there
are no wheels on PyPI and it has to be built from source.

## 2. Fetch the data

Nothing works until this runs. Start small:

```
atlas-data --minimal --dem NL BE
```

That is roughly 500 MB: borders and rivers worldwide, place names for
six European countries, world elevation at 2 km, and 90 m elevation
tiles for the Netherlands and Belgium.

For the whole world, drop `--minimal`. That is about 2.6 GB, mostly the
12 million GeoNames place names.

Add more countries later at any time:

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
- `Ctrl+D` for the full description of where you are
- `Ctrl+G` then "Ukraine" to jump to a country
- `Ctrl+B` to follow a border, a river or a road
- `F7` to move into the observations list, then arrow back through
  everything that has been said

The menu bar is the map of the tool. The middle three menus are the
three questions it is built around: where am I, what is around me, how
does this connect. Everything is in one of them, with its shortcut
shown.

If an answer surprises you, `Ctrl+Y` first and the Data menu second.
Between them they say which threshold applied, which source answered,
and what is not installed.

## If something goes wrong

Run `atlas-doctor` first; it catches most installation problems.

GeoNames downloads over plain HTTP rather than HTTPS, because HTTPS
fails with a TLS error on some networks. If the download stalls, that is
worth knowing.

The data directory is `./data` next to this file when running from an
unpacked copy. Override it with the `ATLAS_DATA_DIR` environment
variable.
