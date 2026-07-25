"""Provenance, coverage and updates.

This module knows *where* data comes from and *how good* it is. It does
not load data itself; that is what places.py, water.py and elevation.py
are for.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from accessibleatlas.paths import DATA_DIR, MANIFEST_FILE

DEM_DIR = DATA_DIR / "dem"

# ------------------------------------------------------------- coverage

# Measured: places per 10,000 km2 in GeoNames, per continent.
COVERAGE_BY_CONTINENT = {
    "EU": 43.4, "NA": 20.0, "AS": 17.9, "OC": 7.3, "SA": 7.0, "AF": 4.5,
}

# Countries where the data is notably thin. Measured, places per
# 10,000 km2.
SPARSE_COUNTRIES = {
    "SS": 0.36, "CD": 0.50, "TD": 0.58, "NE": 0.58, "SD": 0.60,
    "LY": 0.68, "ML": 0.76, "SA": 0.82, "CF": 0.82, "MR": 0.85,
    "PG": 1.15, "MZ": 1.17, "SO": 1.19, "KZ": 1.29,
}

EUROPE_REFERENCE = 43.4


def coverage_warning(country_iso2: str | None) -> str | None:
    """Warn when this area is thinly mapped.

    This is an accessibility concern, not a technical detail. A sighted
    user sees an empty map and knows data is missing. Someone hearing
    the map hears only silence, and silence sounds exactly like
    emptiness.
    """
    if not country_iso2 or len(country_iso2) != 2:
        return None
    density = SPARSE_COUNTRIES.get(country_iso2.upper())
    if density is None:
        return None
    factor = int(EUROPE_REFERENCE / density)
    return (
        f"Note: this area is roughly {factor} times more thinly mapped "
        f"than Europe. Distances to places are probably overstated here."
    )


# Treaty and union membership. Deliberately a separate axis, not a level
# in the containment ladder: every point sits in exactly one continent,
# country and province, but Cyprus is in the EU and geographically in
# Asia, and French Guiana is in the EU and in South America. Folding
# membership into the ladder puts points in two places at once.
#
# Hand-maintained, because no layer in the data carries it. Keyed on
# ISO_A3. Wrong the moment a country joins or leaves something, so it is
# stated as membership rather than as geography.
MEMBERSHIPS = {
    "AUT": ("EU", "Schengen", "eurozone"),
    "BEL": ("EU", "NATO", "Schengen", "eurozone"),
    "BGR": ("EU", "NATO", "Schengen", "eurozone"),
    "HRV": ("EU", "NATO", "Schengen", "eurozone"),
    "CYP": ("EU", "eurozone"),
    "CZE": ("EU", "NATO", "Schengen"),
    "DNK": ("EU", "NATO", "Schengen"),
    "EST": ("EU", "NATO", "Schengen", "eurozone"),
    "FIN": ("EU", "NATO", "Schengen", "eurozone"),
    "FRA": ("EU", "NATO", "Schengen", "eurozone"),
    "DEU": ("EU", "NATO", "Schengen", "eurozone"),
    "GRC": ("EU", "NATO", "Schengen", "eurozone"),
    "HUN": ("EU", "NATO", "Schengen"),
    "IRL": ("EU", "eurozone"),
    "ITA": ("EU", "NATO", "Schengen", "eurozone"),
    "LVA": ("EU", "NATO", "Schengen", "eurozone"),
    "LTU": ("EU", "NATO", "Schengen", "eurozone"),
    "LUX": ("EU", "NATO", "Schengen", "eurozone"),
    "MLT": ("EU", "Schengen", "eurozone"),
    "NLD": ("EU", "NATO", "Schengen", "eurozone"),
    "POL": ("EU", "NATO", "Schengen"),
    "PRT": ("EU", "NATO", "Schengen", "eurozone"),
    "ROU": ("EU", "NATO", "Schengen"),
    "SVK": ("EU", "NATO", "Schengen", "eurozone"),
    "SVN": ("EU", "NATO", "Schengen", "eurozone"),
    "ESP": ("EU", "NATO", "Schengen", "eurozone"),
    "SWE": ("EU", "NATO", "Schengen", "eurozone"),
    # Outside the EU but inside Schengen, or the other way round.
    "CHE": ("Schengen",),
    "NOR": ("NATO", "Schengen"),
    "ISL": ("NATO", "Schengen"),
    "LIE": ("Schengen",),
    "GBR": ("NATO",),
    "ALB": ("NATO",),
    "CAN": ("NATO",),
    "MNE": ("NATO",),
    "MKD": ("NATO",),
    "TUR": ("NATO",),
    "USA": ("NATO",),
}


def memberships(country_iso3: str | None) -> tuple[str, ...]:
    """Unions and treaties this country belongs to."""
    if not country_iso3:
        return ()
    return MEMBERSHIPS.get(country_iso3, ())


# -------------------------------------------------------------- sources

NE_CULTURAL_URL = "https://naciscdn.org/naturalearth/10m/cultural/"
NE_PHYSICAL_URL = "https://naciscdn.org/naturalearth/10m/physical/"

SOURCES = {
    "ne_10m_admin_0_countries": {
        "url": NE_CULTURAL_URL + "ne_10m_admin_0_countries.zip",
        "label": "Natural Earth countries",
        "file": "ne_10m_admin_0_countries.zip",
    },
    "ne_10m_admin_1_states_provinces": {
        "url": NE_CULTURAL_URL + "ne_10m_admin_1_states_provinces.zip",
        "label": "Natural Earth provinces",
        "file": "ne_10m_admin_1_states_provinces.zip",
    },
    "ne_10m_populated_places": {
        "url": NE_CULTURAL_URL + "ne_10m_populated_places.zip",
        "label": "Natural Earth places",
        "file": "ne_10m_populated_places.zip",
    },
    "ne_10m_admin_0_disputed_areas": {
        "url": NE_CULTURAL_URL + "ne_10m_admin_0_disputed_areas.zip",
        "label": "Natural Earth disputed areas",
        "file": "ne_10m_admin_0_disputed_areas.zip",
    },
    "ne_10m_rivers_lake_centerlines": {
        "url": NE_PHYSICAL_URL + "ne_10m_rivers_lake_centerlines.zip",
        "label": "Natural Earth rivers",
        "file": "ne_10m_rivers_lake_centerlines.zip",
    },
    "ne_10m_lakes": {
        "url": NE_PHYSICAL_URL + "ne_10m_lakes.zip",
        "label": "Natural Earth lakes",
        "file": "ne_10m_lakes.zip",
    },
    "ne_10m_geography_marine_polys": {
        "url": NE_PHYSICAL_URL + "ne_10m_geography_marine_polys.zip",
        "label": "Natural Earth seas",
        "file": "ne_10m_geography_marine_polys.zip",
    },
    "allCountries": {
        # HTTPS gave a TLS error on some networks; HTTP works
        "url": "http://download.geonames.org/export/dump/allCountries.zip",
        "label": "GeoNames place names worldwide",
        "file": "allCountries.txt",
    },
    "etopo60": {
        "url": ("https://www.ngdc.noaa.gov/thredds/fileServer/global/"
                "ETOPO2022/60s/60s_surface_elev_netcdf/"
                "ETOPO_2022_v1_60s_N90W180_surface.nc"),
        "label": "ETOPO 2022 world elevation (2 km)",
        "file": "etopo60_int16.npy",
    },
    "etopo30": {
        "url": ("https://www.ngdc.noaa.gov/thredds/fileServer/global/"
                "ETOPO2022/30s/30s_surface_elev_netcdf/"
                "ETOPO_2022_v1_30s_N90W180_surface.nc"),
        "label": "ETOPO 2022 world elevation (1 km)",
        "file": "etopo30_int16.npy",
    },
}


# ------------------------------------------------------------- manifest

def load_manifest() -> dict:
    if MANIFEST_FILE.exists():
        try:
            return json.loads(MANIFEST_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return {}          # corrupt or unreadable: start over
    return {}


def save_manifest(manifest: dict) -> None:
    MANIFEST_FILE.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2))


def record_download(key: str, path: Path) -> None:
    manifest = load_manifest()
    manifest[key] = {
        "downloaded": time.strftime("%Y-%m-%d %H:%M"),
        "bytes": path.stat().st_size if path.exists() else 0,
    }
    save_manifest(manifest)


# -------------------------------------------------------------- updates

def remote_modified(url: str, timeout: float = 20.0) -> float | None:
    """When was the source last modified? Downloads nothing."""
    try:
        request = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            header = response.headers.get("Last-Modified")
        if not header:
            return None
        return time.mktime(
            time.strptime(header, "%a, %d %b %Y %H:%M:%S %Z"))
    except (urllib.error.URLError, OSError, ValueError):
        # No network, server gone, or a date we cannot parse. None of
        # these should crash the update check.
        return None


def check_updates(verbose: bool = True) -> list[str]:
    """Compare local files against the source. Returns outdated keys.

    Goes online but downloads nothing: HEAD requests only.
    """
    manifest = load_manifest()
    outdated = []
    for key, info in SOURCES.items():
        local = manifest.get(key)
        path = DATA_DIR / info["file"]
        if not local or not path.exists():
            if verbose:
                print(f"  {info['label']}: not present")
            continue
        remote_time = remote_modified(info["url"])
        if remote_time is None:
            if verbose:
                print(f"  {info['label']}: source unreachable")
            continue
        try:
            local_time = time.mktime(
                time.strptime(local["downloaded"], "%Y-%m-%d %H:%M"))
        except (KeyError, ValueError):
            continue           # manifest from an older version
        if remote_time > local_time:
            outdated.append(key)
            if verbose:
                days = int((remote_time - local_time) / 86400)
                print(f"  {info['label']}: NEWER VERSION available "
                      f"({days} days)")
        elif verbose:
            print(f"  {info['label']}: up to date")
    return outdated


def derived_files() -> list[Path]:
    """Files built from downloads rather than downloaded.

    These have to go whenever a source is refreshed. Keeping a parsed
    cache next to a newer source is the quiet kind of wrong: nothing
    fails, you simply keep reading last month's world. The place cache is
    versioned by layout, not by content, so it cannot notice on its own.
    """
    found = list(DATA_DIR.glob("places_cache_v*.npz"))
    found += list(DATA_DIR.glob("etopo*_int16.npy"))
    return [path for path in found if path.exists()]


def clear_derived(verbose: bool = True) -> int:
    """Delete the derived caches so they are rebuilt. Returns how many."""
    removed = 0
    for path in derived_files():
        try:
            size = path.stat().st_size
            path.unlink()
            removed += 1
            if verbose:
                print(f"  cleared {path.name} ({human_size(size)})")
        except OSError:
            if verbose:
                print(f"  could not clear {path.name}")
    return removed


# --------------------------------------------------------------- status

def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def status() -> list[str]:
    """What is present locally."""
    from accessibleatlas.data import elevation, places, water

    lines = []

    cultural = (list(DATA_DIR.glob("ne_10m_admin*.zip"))
                + list(DATA_DIR.glob("ne_10m_populated*.zip")))
    physical = (list(DATA_DIR.glob("ne_10m_rivers*.zip"))
                + list(DATA_DIR.glob("ne_10m_lakes*.zip"))
                + list(DATA_DIR.glob("ne_10m_geography*.zip")))

    if cultural:
        total = sum(f.stat().st_size for f in cultural)
        lines.append(f"Natural Earth borders: {len(cultural)}/4 layers, "
                     f"{human_size(total)}")
    else:
        lines.append("Natural Earth borders: missing")

    if physical:
        total = sum(f.stat().st_size for f in physical)
        lines.append(f"Natural Earth water: {len(physical)}/3 layers, "
                     f"{human_size(total)}")
    else:
        lines.append("Natural Earth water: missing (no rivers or lakes)")

    if places.available():
        lines.append(f"GeoNames: {places.count():,} places "
                     f"(after filtering to real settlements)")
    else:
        lines.append("GeoNames: missing")

    resolution = elevation.world_resolution()
    if resolution:
        path = (elevation.WORLD_FINE if resolution == "1 km"
                else elevation.WORLD_COARSE)
        lines.append(f"World elevation: {resolution}, "
                     f"{human_size(path.stat().st_size)}")
    else:
        lines.append("World elevation: missing")

    tiles = elevation.tile_count()
    if tiles:
        total = sum(f.stat().st_size for f in DEM_DIR.glob("*.tif"))
        lines.append(f"Copernicus DEM 90m: {tiles} tiles, "
                     f"{human_size(total)}")
    else:
        lines.append("Copernicus DEM 90m: no tiles "
                     "(elevation falls back to the world layer)")

    if not water.available():
        lines.append("Note: water layers missing, run the setup script")

    on_disk = sum(f.stat().st_size for f in DATA_DIR.rglob("*")
                  if f.is_file())
    lines.append(f"Total on disk: {human_size(on_disk)}")
    return lines
