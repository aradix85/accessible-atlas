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

If wxPython gives trouble, leave it out and use the console version:

```
pip install -e ".[elevation,fetch]"
```

## 2. Fetch the data

Nothing works until this runs. Start small:

```
python scripts/fetch_data.py --minimal --dem NL BE
```

That is roughly 500 MB: borders and rivers worldwide, place names for
six European countries, world elevation at 2 km, and 90 m elevation
tiles for the Netherlands and Belgium.

For the whole world, drop `--minimal`. That is about 2.6 GB, mostly the
12 million GeoNames place names.

Add more countries later at any time:

```
python scripts/fetch_data.py --dem DE FR UA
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
atlas-gui        graphical, recommended
atlas            console
```

## First things to try

In the GUI, focus starts on the map. Try:

- Arrow keys or `w a s d` to move, `q e z c` for diagonals
- `Ctrl+Up` and `Ctrl+Down` to change step size
- `L` to look ahead in the direction you last moved
- `Ctrl+D` for the full description of where you are
- `Ctrl+G` then "Ukraine" to jump to a country
- `Ctrl+B` to follow a border
- `F7` to move into the observations list, then arrow back through
  everything that has been said

Everything is also in the menus, with the shortcuts shown.

## If something goes wrong

Run `atlas-doctor` first; it catches most installation problems.

GeoNames downloads over plain HTTP rather than HTTPS, because HTTPS
fails with a TLS error on some networks. If the download stalls, that is
worth knowing.

The data directory is `./data` next to this file when running from an
unpacked copy. Override it with the `ATLAS_DATA_DIR` environment
variable.
