"""Fetch all data for offline use.

Usage:
    atlas-data                      full set (about 2.6 GB)
    atlas-data --minimal            core Europe (~500 MB)
    atlas-data --dem NL DE          extra fine elevation
    atlas-data --osm europe/netherlands    roads and railways
    atlas-data --fine-elevation     world elevation at 1 km
    atlas-data --check              look for updates, download nothing
    atlas-data --update             download newer versions, rebuild caches
    atlas-data --rebuild            clear the parsed caches, keep downloads
    atlas-data --status             what is installed

This lives inside the package rather than in scripts/, because a pip
install does not install scripts/. Nothing works until the data is
fetched, and the fetcher was the one thing an installed copy did not
have. The coverage report even printed the command to run it, naming a
file that was not there.

What you get:
    Natural Earth        27 MB    borders, provinces, rivers, seas
    GeoNames            1.9 GB    12 million place names
    ETOPO 2022          467 MB    elevation worldwide, 2 km
    Copernicus DEM      per country   elevation at 90 m

Everything works without a network afterwards. The update check is the
only thing that goes online, and it downloads nothing by itself.
"""

from __future__ import annotations

import argparse
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from accessibleatlas.data import sources
from accessibleatlas.paths import DATA_DIR

DEM_DIR = DATA_DIR / "dem"

NE_CULTURAL = [
    "ne_10m_admin_0_countries",
    "ne_10m_admin_1_states_provinces",
    "ne_10m_populated_places",
    "ne_10m_admin_0_disputed_areas",
]

# rivers, lakes and seas: 5 MB together
NE_PHYSICAL = [
    "ne_10m_rivers_lake_centerlines",
    "ne_10m_lakes",
    "ne_10m_geography_marine_polys",
]

MINIMAL_COUNTRIES = ["NL", "BE", "DE", "FR", "GB", "UA"]

COPERNICUS_URL = "https://copernicus-dem-90m.s3.amazonaws.com"


def human(size: float) -> str:
    return sources.human_size(size)


def download(url: str, destination: Path, label: str) -> bool:
    """Download with progress. Skips files that already exist."""
    if destination.exists() and destination.stat().st_size > 1000:
        print(f"  {label}: already present "
              f"({human(destination.stat().st_size)})")
        return True

    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    print(f"  {label}: downloading...", end=" ", flush=True)
    try:
        last = [0]

        def progress(blocks: int, block_size: int, total: int) -> None:
            if total <= 0:
                return
            percent = int(blocks * block_size / total * 100)
            if last[0] + 10 <= percent <= 100:
                last[0] = percent
                print(f"{percent}%", end=" ", flush=True)

        urllib.request.urlretrieve(url, partial, reporthook=progress)
        partial.replace(destination)
        print(f"done ({human(destination.stat().st_size)})")
        return True
    except (urllib.error.URLError, OSError) as exc:
        print(f"FAILED: {exc}")
        partial.unlink(missing_ok=True)
        return False
    except KeyboardInterrupt:
        print("interrupted")
        partial.unlink(missing_ok=True)
        raise


def unzip(archive: Path, member: str | None = None) -> None:
    with zipfile.ZipFile(archive) as bundle:
        names = [member] if member else bundle.namelist()
        for name in names:
            target = DATA_DIR / Path(name).name
            if target.exists() and target.stat().st_size > 1000:
                continue
            print(f"  extracting {name}...", end=" ", flush=True)
            with bundle.open(name) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            print(human(target.stat().st_size))


# ---------------------------------------------------------------- steps

def fetch_natural_earth() -> None:
    print("\nNatural Earth (borders, provinces, disputed areas)")
    base = "https://naciscdn.org/naturalearth/10m/cultural/"
    for layer in NE_CULTURAL:
        destination = DATA_DIR / f"{layer}.zip"
        if download(f"{base}{layer}.zip", destination, layer):
            sources.record_download(layer, destination)

    print("\nNatural Earth (rivers, lakes, seas)")
    base = "https://naciscdn.org/naturalearth/10m/physical/"
    for layer in NE_PHYSICAL:
        destination = DATA_DIR / f"{layer}.zip"
        if download(f"{base}{layer}.zip", destination, layer):
            sources.record_download(layer, destination)


def fetch_geonames(minimal: bool) -> None:
    print("\nGeoNames place names")
    # The second administrative level is a code in the place records, not
    # a name: "US.TX.453" rather than "Travis County". The names live in
    # this separate file, which is small. Without it a country like the
    # United States or India loses a whole rung of its ladder.
    codes = DATA_DIR / "admin2Codes.txt"
    url = "http://download.geonames.org/export/dump/admin2Codes.txt"
    download(url, codes, "admin2 names (counties, districts)")

    if minimal:
        for code in MINIMAL_COUNTRIES:
            destination = DATA_DIR / f"{code}.zip"
            url = f"http://download.geonames.org/export/dump/{code}.zip"
            if download(url, destination, code):
                unzip(destination)
        return

    destination = DATA_DIR / "allCountries.zip"
    url = "http://download.geonames.org/export/dump/allCountries.zip"
    if download(url, destination, "allCountries (400 MB, becomes 1.9 GB)"):
        sources.record_download("allCountries", destination)
        unzip(destination, "allCountries.txt")


def _convert_etopo(netcdf: Path, output: Path) -> bool:
    """netCDF to int16 numpy, in blocks.

    Reading the whole array at once needs about 4 GB of memory, which
    many machines do not have to spare.
    """
    print("  converting to int16...", end=" ", flush=True)
    try:
        import netCDF4
        import numpy as np
    except ImportError:
        print("FAILED: netCDF4 required. pip install netCDF4")
        return False

    dataset = netCDF4.Dataset(netcdf)
    variable = dataset.variables["z"]
    rows, cols = variable.shape
    array = np.lib.format.open_memmap(
        output, mode="w+", dtype=np.int16, shape=(rows, cols))
    for start in range(0, rows, 500):
        end = min(start + 500, rows)
        array[start:end, :] = np.round(variable[start:end, :]).astype(
            np.int16)
    array.flush()
    del array
    dataset.close()
    print(f"done ({human(output.stat().st_size)})")
    return True


def fetch_etopo(fine: bool = False) -> None:
    """World elevation. 60s is 2 km and 467 MB, 30s is 1 km and 1.9 GB.

    Measured mean error across eight reference points: 60s 205 metres,
    30s 120 metres. The gain is mostly in hill country; on mountain
    peaks even 30s stays hundreds of metres low because the peak is
    averaged away. For real accuracy you need Copernicus tiles.
    """
    resolution = "30s" if fine else "60s"
    label = "1 km, fine" if fine else "2 km"
    print(f"\nETOPO 2022 world elevation ({label})")

    output = DATA_DIR / f"etopo{resolution[:2]}_int16.npy"
    if output.exists() and output.stat().st_size > 1000:
        print(f"  already present ({human(output.stat().st_size)})")
        return

    netcdf = DATA_DIR / f"etopo{resolution[:2]}.nc"
    size = "1.6 GB" if fine else "457 MB"
    url = (f"https://www.ngdc.noaa.gov/thredds/fileServer/global/"
           f"ETOPO2022/{resolution}/{resolution}_surface_elev_netcdf/"
           f"ETOPO_2022_v1_{resolution}_N90W180_surface.nc")
    if not download(url, netcdf, f"ETOPO {resolution} ({size})"):
        return
    if _convert_etopo(netcdf, output):
        sources.record_download(f"etopo{resolution[:2]}", output)
        netcdf.unlink()
        print("  source netCDF removed (no longer needed)")


def tiles_for_country(code_or_name: str) -> list[str]:
    """Which Copernicus tiles cover this country?

    Derived from the Natural Earth country geometry rather than a
    hand-maintained list of rectangles. That avoids downloading empty
    ocean tiles and works for every country.
    """
    from shapely.geometry import box

    from accessibleatlas.core import geo

    countries = geo._countries()
    query = code_or_name.strip().lower()
    matches = countries[countries.ADM0_A3.str.lower() == query]
    if not len(matches) and len(query) == 2:
        # The two-letter ISO code, which is what the documentation uses.
        # Natural Earth leaves this at "-99" for a few territories.
        matches = countries[countries.ISO_A2.str.lower() == query]
    if not len(matches):
        matches = countries[countries.ADMIN.str.lower() == query]
    if not len(matches):
        # Loose match, last resort. Silently taking the first hit is how
        # "NL" used to fetch Finland and "BE" fetched Belarus, so refuse
        # rather than guess when more than one country matches.
        loose = countries[countries.ADMIN.str.lower().str.contains(
            query, na=False, regex=False)]
        if len(loose) > 1:
            options = ", ".join(sorted(loose.ADMIN)[:5])
            print(f"  {code_or_name}: ambiguous, matches {options}. "
                  f"Use the full country name.")
            return []
        matches = loose
    if not len(matches):
        return []

    geometry = matches.iloc[0].geometry
    lon0, lat0, lon1, lat1 = geometry.bounds
    names = []
    for lat in range(int(lat0 // 1), int(lat1 // 1) + 1):
        for lon in range(int(lon0 // 1), int(lon1 // 1) + 1):
            if not geometry.intersects(box(lon, lat, lon + 1, lat + 1)):
                continue
            ns = "N" if lat >= 0 else "S"
            ew = "E" if lon >= 0 else "W"
            names.append(f"Copernicus_DSM_COG_30_{ns}{abs(lat):02d}_00_"
                         f"{ew}{abs(lon):03d}_00_DEM")
    return sorted(set(names))


def fetch_dem(countries: list[str]) -> None:
    """Copernicus 90 m tiles for the given countries."""
    print(f"\nCopernicus DEM 90 m for: {', '.join(countries)}")
    DEM_DIR.mkdir(parents=True, exist_ok=True)

    wanted: list[str] = []
    for code in countries:
        tiles = tiles_for_country(code)
        if not tiles:
            print(f"  {code}: country not found, skipping")
            continue
        print(f"  {code}: {len(tiles)} tiles")
        wanted.extend(tiles)
    wanted = sorted(set(wanted))
    if not wanted:
        return

    print(f"  {len(wanted)} unique tiles, downloading...")
    fetched = missing = skipped = 0
    for index, name in enumerate(wanted, 1):
        destination = DEM_DIR / f"{name}.tif"
        if destination.exists() and destination.stat().st_size > 1000:
            skipped += 1
            continue
        url = f"{COPERNICUS_URL}/{name}/{name}.tif"
        try:
            urllib.request.urlretrieve(url, destination)
            fetched += 1
        except (urllib.error.URLError, OSError):
            # tiles that are entirely ocean do not exist; that is normal
            missing += 1
            destination.unlink(missing_ok=True)
        if index % 25 == 0 or index == len(wanted):
            print(f"    {index}/{len(wanted)}  ({fetched} new, "
                  f"{skipped} already present, {missing} all ocean)")
    total = sum(f.stat().st_size for f in DEM_DIR.glob("*.tif"))
    print(f"  done: {human(total)} of tiles")


# Roads and railways come from OpenStreetMap through Geofabrik, and only
# these classes are kept. The full extract holds 139,376 road lines for
# Luxembourg alone, of which 17,575 are these: the rest is footways,
# driveways and forest tracks. An atlas read at steps of 250 m to 1000 km
# has no use for a driveway, and 87 percent of the data would bury the
# 13 percent that orients you.
OSM_ROAD_CLASSES = {
    "motorway", "motorway_link", "trunk", "trunk_link",
    "primary", "primary_link", "secondary", "secondary_link",
    "tertiary",
}

# Trams, funiculars and miniature railways are dropped: they are local
# transport rather than the lines that connect places.
OSM_RAIL_CLASSES = {"rail", "narrow_gauge", "subway", "light_rail"}

OSM_DIR = DATA_DIR / "transport"


def fetch_osm(regions: list[str]) -> None:
    """Roads and railways per region, from Geofabrik.

    Natural Earth cannot do this: its 25,413 railway lines carry no names
    at all and only a fifth of its roads do, as bare numbers. OpenStreetMap
    has real names, so this is the only source that makes "follow the A2"
    or "the Betuweroute runs 3 km north" possible.

    The extracts are large because they hold everything, so each one is
    filtered down to two layers and the download is deleted again.
    Licence: ODbL 1.0. OpenStreetMap must be credited wherever this data
    is shown, and a published derivative database has to keep the licence.
    """
    import geopandas as gpd

    OSM_DIR.mkdir(parents=True, exist_ok=True)
    print("\nOpenStreetMap roads and railways (Geofabrik, ODbL 1.0)")
    for region in regions:
        slug = region.strip("/").split("/")[-1]
        target = OSM_DIR / f"{slug}.gpkg"
        if target.exists():
            print(f"  {slug}: already present "
                  f"({human(target.stat().st_size)})")
            continue

        url = (f"https://download.geofabrik.de/{region.strip('/')}"
               f"-latest-free.shp.zip")
        archive = OSM_DIR / f"_{slug}.shp.zip"
        if not download(url, archive, f"{slug} (whole extract, filtered "
                                     f"down after)"):
            print(f"  {slug}: could not download, skipping")
            archive.unlink(missing_ok=True)
            continue

        try:
            wrote = False
            for layer, classes, name in (
                    ("gis_osm_roads_free_1", OSM_ROAD_CLASSES, "roads"),
                    ("gis_osm_railways_free_1", OSM_RAIL_CLASSES,
                     "railways")):
                print(f"    filtering {name}...", end=" ", flush=True)
                frame = gpd.read_file(archive, layer=layer)
                columns = [c for c in ("name", "ref", "fclass")
                           if c in frame.columns] + ["geometry"]
                kept = frame[frame.fclass.isin(classes)][columns].copy()
                kept.to_file(target, layer=name, driver="GPKG",
                             mode="w" if not wrote else "a")
                wrote = True
                print(f"{len(kept):,} of {len(frame):,} lines")
        except Exception as problem:                      # noqa: BLE001
            print(f"    FAILED: {problem}")
            target.unlink(missing_ok=True)
        finally:
            archive.unlink(missing_ok=True)

        if target.exists():
            print(f"  {slug}: done ({human(target.stat().st_size)})")


def update(minimal: bool, fine: bool, dem: list[str] | None) -> None:
    """Refresh whatever the source has changed, then rebuild caches.

    The rebuild is the part that matters. Downloads are checked against
    the source by date, but the parsed place cache and the converted
    elevation array are built from those downloads and know nothing about
    them. Leaving them in place after a refresh means the new data is on
    disk and the old data is what you read: nothing fails, and every
    answer is quietly a month stale.
    """
    print("Checking sources")
    outdated = sources.check_updates()
    if not outdated:
        print("\nEverything is current. Nothing to do.")
        return

    print(f"\n{len(outdated)} source(s) out of date. Refreshing.")
    for key in outdated:
        path = DATA_DIR / sources.SOURCES[key]["file"]
        path.unlink(missing_ok=True)

    fetch_natural_earth()
    fetch_geonames(minimal)
    fetch_etopo(fine=fine)
    if dem:
        fetch_dem(dem)

    print("\nClearing caches built from these sources")
    if not sources.clear_derived():
        print("  nothing to clear")
    print("\nDone. The caches rebuild on the next start, which takes "
          "about a minute once.")


# ----------------------------------------------------------------- main

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch offline data for Atlas Explorer")
    parser.add_argument("--minimal", action="store_true",
                        help="core Europe only, no worldwide GeoNames")
    parser.add_argument("--dem", nargs="*", metavar="COUNTRY",
                        help="fine elevation tiles, e.g. Netherlands")
    parser.add_argument("--fine-elevation", action="store_true",
                        help="world elevation at 1 km instead of 2 km")
    parser.add_argument("--osm", nargs="*", metavar="REGION",
                        help="roads and railways from Geofabrik, e.g. "
                             "europe/netherlands europe/belgium")
    parser.add_argument("--check", action="store_true",
                        help="check for newer versions, download nothing")
    parser.add_argument("--update", action="store_true",
                        help="download newer versions and rebuild caches")
    parser.add_argument("--rebuild", action="store_true",
                        help="clear the parsed caches, keep the downloads")
    parser.add_argument("--status", action="store_true",
                        help="what is installed locally")
    args = parser.parse_args()

    if args.status:
        for line in sources.status():
            print(line)
        return
    if args.check:
        sources.check_updates()
        return
    if args.rebuild:
        if not sources.clear_derived():
            print("Nothing to clear.")
        return
    if args.update:
        update(args.minimal, args.fine_elevation, args.dem)
        return
    if args.osm is not None:
        # On its own, so roads can be added without refetching gigabytes.
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fetch_osm(args.osm or ["europe/netherlands"])
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fetch_natural_earth()
    fetch_geonames(args.minimal)
    fetch_etopo(fine=args.fine_elevation)
    if args.dem:
        fetch_dem(args.dem)

    print("\n" + "-" * 50)
    for line in sources.status():
        print(line)
    print("\nDone. Everything now works offline.")
    print("Check for updates: atlas-data --check")


if __name__ == "__main__":
    main()
