"""Check the installation and track down problems.

Usage:
    atlas-doctor                 full check
    atlas-doctor 52.07 4.30      inspect a specific point
    atlas-doctor --bench         how fast is everything

Why this exists: with a tool you cannot inspect visually, "it works but
gives odd answers" is the hardest problem. This shows, per layer, what
is present, what is missing, and which source answered.
"""

from __future__ import annotations

import sys
import time

from accessibleatlas.paths import DATA_DIR

DEM_DIR = DATA_DIR / "dem"


def heading(text: str) -> None:
    print()
    print(text)
    print("-" * len(text))


def ok(text: str) -> None:
    print(f"  [ok]      {text}")


def warn(text: str) -> None:
    print(f"  [note]    {text}")


def fail(text: str) -> None:
    print(f"  [error]   {text}")


# --------------------------------------------------------------- checks

def check_packages() -> bool:
    heading("Python packages")
    good = True
    required = {
        "geopandas": "reading map layers",
        "shapely": "geometry",
        "pyproj": "distances and directions",
        "numpy": "fast computation",
        "pandas": "reading place names",
    }
    optional = {
        "rasterio": "fine elevation tiles (90 m)",
        "netCDF4": "converting ETOPO during setup",
        "pytest": "running the tests",
    }
    for name, purpose in required.items():
        try:
            module = __import__(name)
            version = getattr(module, "__version__", "?")
            ok(f"{name} {version} - {purpose}")
        except ImportError:
            fail(f"{name} MISSING - {purpose}")
            good = False
    for name, purpose in optional.items():
        try:
            __import__(name)
            ok(f"{name} - {purpose}")
        except ImportError:
            warn(f"{name} missing - {purpose}")
    return good


def check_data() -> bool:
    from accessibleatlas.data import elevation, places, water

    heading("Data files")
    good = True
    if not DATA_DIR.exists():
        fail(f"data directory missing: {DATA_DIR}")
        print("          run the setup script first")
        return False

    required = {
        "ne_10m_admin_0_countries.zip": "countries and borders",
        "ne_10m_admin_1_states_provinces.zip": "provinces",
        "ne_10m_populated_places.zip": "places (fallback)",
        "ne_10m_admin_0_disputed_areas.zip": "disputed territories",
    }
    for filename, purpose in required.items():
        path = DATA_DIR / filename
        if path.exists() and path.stat().st_size > 1000:
            size_kb = path.stat().st_size // 1024
            ok(f"{filename} ({size_kb} KB) - {purpose}")
        else:
            fail(f"{filename} MISSING - {purpose}")
            good = False

    if water.available():
        ok("Natural Earth water: rivers, lakes, seas")
    else:
        warn("water layers missing - no rivers or lakes")

    if places.available():
        count = places.count()
        ok(f"GeoNames: {count:,} places after filtering")
        if count < 100_000:
            warn("that is few - only a handful of countries installed? "
                 "allCountries gives you millions")
    else:
        warn("GeoNames missing - place names fall back to Natural Earth "
             "(7342 worldwide, very coarse)")

    resolution = elevation.world_resolution()
    if resolution:
        path = (elevation.WORLD_FINE if resolution == "1 km"
                else elevation.WORLD_COARSE)
        size_mb = path.stat().st_size // 1_000_000
        ok(f"ETOPO world elevation ({size_mb} MB, {resolution})")
        if resolution == "2 km":
            warn("world elevation is 2 km; --fine-elevation gives you "
                 "1 km (mean error 205 m down to 120 m)")
    else:
        fail("ETOPO world elevation MISSING - no elevation outside the "
             "fine tiles")
        good = False

    tiles = elevation.tile_count()
    if tiles:
        ok(f"Copernicus DEM: {tiles} tiles (90 m)")
        broken = elevation.problems()
        for name, reason in broken.items():
            warn(f"unreadable tile: {name} ({reason})")
    else:
        warn("no Copernicus tiles - elevation is coarse everywhere")
    return good


def check_behaviour() -> bool:
    from accessibleatlas.core import geo

    heading("Does it work?")
    good = True
    try:
        start = time.time()
        geo.preload()
        ok(f"layers loaded in {time.time() - start:.1f} s")
    except (OSError, ValueError, ImportError) as exc:
        fail(f"loading layers failed: {type(exc).__name__}: {exc}")
        return False

    probes = [
        ("The Hague", 52.0705, 4.3007, "Netherlands"),
        ("Kharkiv", 49.9935, 36.2304, "Ukraine"),
        ("North Sea", 54.5, 3.5, None),
    ]
    for name, lat, lon, expected in probes:
        try:
            described = geo.describe(lat, lon, n_places=1)
            if described.country == expected:
                if described.elevation_m is not None:
                    detail = (f"{described.elevation_m} m "
                              f"({described.elevation_source})")
                else:
                    detail = "no elevation"
                ok(f"{name}: {described.country or 'water'}, {detail}")
            else:
                warn(f"{name}: expected {expected}, "
                     f"got {described.country}")
        except (OSError, ValueError, KeyError, AttributeError) as exc:
            fail(f"{name}: {type(exc).__name__}: {exc}")
            good = False

    # drift check: this was a real bug
    lat, lon = 52.0, 5.0
    for _ in range(100):
        lat, lon = geo.move(lat, lon, 90, 50_000)
        lat, lon = geo.move(lat, lon, 270, 50_000)
    drift = geo.bearing_to(52.0, 5.0, lat, lon).distance_m
    if drift < 1:
        ok("no drift after 100 round trips")
    else:
        fail(f"DRIFT: {drift:.0f} metres after 100 round trips")
        good = False
    return good


def benchmark() -> None:
    from accessibleatlas.core import geo
    from accessibleatlas.data import elevation, places

    heading("Speed")
    start = time.time()
    geo.preload()
    print(f"  loading layers          {time.time() - start:6.2f} s (once)")

    if places.available():
        start = time.time()
        places.count()
        print(f"  loading GeoNames        "
              f"{time.time() - start:6.2f} s (once)")

    start = time.time()
    for _ in range(10_000):
        elevation.get(52.0, 4.3)
    micros = (time.time() - start) / 10_000 * 1e6
    print(f"  elevation lookup        {micros:6.1f} microseconds")

    if places.available():
        start = time.time()
        for i in range(200):
            places.near(52.0 + i * 0.001, 5.0, n=3)
        millis = (time.time() - start) / 200 * 1000
        print(f"  place lookup            {millis:6.1f} ms")

    start = time.time()
    for i in range(200):
        geo.describe(52.0 + i * 0.001, 5.0, n_places=1, want_border=False)
    millis = (time.time() - start) / 200 * 1000
    print(f"  describe (brief)        {millis:6.1f} ms")

    start = time.time()
    for i in range(50):
        geo.describe(52.0 + i * 0.001, 5.0, n_places=4)
    millis = (time.time() - start) / 50 * 1000
    print(f"  describe (full)         {millis:6.1f} ms")
    print()
    print("  Rule of thumb: under 50 ms a movement feels immediate.")


def inspect_lines(lat: float, lon: float) -> list[str]:
    """Everything we know about a point, layer by layer, as lines.

    Returns lines rather than printing them, so the same answer can be
    read in a terminal or dropped into the observations list. This was
    the tool's best inspection and it could only be reached by quitting
    the thing you wanted to inspect.
    """
    from accessibleatlas.core import geo
    from accessibleatlas.data import elevation, places

    geo.preload()
    described = geo.describe(lat, lon, n_places=5, want_water=True)
    region = f"{described.admin1 or '-'} ({described.admin1_type or '-'})"
    lines = [f"Point {lat}, {lon}",
             f"  country       {described.country or '(water)'}",
             f"  region        {region}"]
    if described.disputed:
        lines.append(f"  DISPUTED      {described.disputed.name}: "
                     f"{described.disputed.note}")

    reading = elevation.get(lat, lon)
    lines.append(f"  elevation     {reading.value} m")
    lines.append(f"    source      {reading.source} ({reading.resolution})")
    if reading.caveat:
        lines.append(f"    caveat      {reading.caveat}")
    tile, present = elevation.tile_here(lat, lon)
    lines.append(f"    tile        {tile} "
                 f"{'present' if present else 'MISSING'}")

    lines.append(f"  places        source: {described.places_source}")
    for place in described.nearest_places:
        population = (f" ({place.population:,} inhabitants)"
                      if place.population else "")
        lines.append(f"    {place.name:<22} "
                     f"{place.bearing.distance_m / 1000:6.1f} km "
                     f"{place.bearing.compass}{population}")

    for feature in described.water_features:
        where = ("you are in it" if feature.contains
                 else f"{feature.distance_m / 1000:.1f} km "
                      f"{feature.compass}")
        lines.append(f"  water         {feature.name} ({feature.kind}), "
                     f"{where}")

    if described.nearest_border:
        border = described.nearest_border
        label = ("coast" if border.is_coast
                 else f"border with {border.neighbour}")
        lines.append(f"  {label:<13} "
                     f"{border.bearing.distance_m / 1000:.1f} km "
                     f"{border.bearing.compass}")

    if described.coverage_warning:
        lines.append(f"  COVERAGE      {described.coverage_warning}")

    if places.available():
        raw = places.near(lat, lon, n=8, dedup=False)
        deduped = places.near(lat, lon, n=8, dedup=True)
        if raw and deduped and len(raw) != len(deduped):
            lines.append(f"  dedupe        {len(raw)} -> {len(deduped)} "
                         f"after removing duplicates")
    return lines


def inspect(lat: float, lon: float) -> None:
    lines = inspect_lines(lat, lon)
    heading(lines[0])
    for line in lines[1:]:
        print(line)


def main() -> None:
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]

    if "--bench" in flags:
        benchmark()
        return

    if len(arguments) == 2:
        try:
            inspect(float(arguments[0]), float(arguments[1]))
            return
        except ValueError:
            print("Usage: atlas-doctor [latitude longitude]")
            return

    print("Atlas Explorer - health check")
    packages_ok = check_packages()
    data_ok = check_data()
    behaviour_ok = check_behaviour() if (packages_ok and data_ok) else False

    heading("Summary")
    if packages_ok and data_ok and behaviour_ok:
        print("  All good.")
    elif packages_ok and behaviour_ok:
        print("  Works, but not all data is installed.")
        print("  Run: atlas-data")
    else:
        print("  There are problems. See above.")
    print()
    print("  Inspect a point:  atlas-doctor 52.07 4.30")
    print("  Measure speed:    atlas-doctor --bench")


if __name__ == "__main__":
    main()
