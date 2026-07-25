"""Roads and railways: the connecting layer.

All transport logic lives here. The core layer asks for what is near and
for a line by name, and knows nothing about sources or road classes.

Why OpenStreetMap and not Natural Earth. Natural Earth's 10m set was
measured first and cannot do this: its 25,413 railway lines carry no name
column at all, and of its 56,600 roads only 19 percent have a name, which
in the Netherlands turns out to be bare numbers like "35" and "314". You
cannot ask for a line by name in data that has no names.

OpenStreetMap through Geofabrik has real ones: "Autoroute d'Arlon",
"Ligne Luxembourg - Oetrange", plus a ref column holding A 1, N 7, E25.
Licence is ODbL 1.0, so OpenStreetMap must be credited wherever this data
is shown, and a published derivative database keeps the licence. Data the
user downloads and reads locally is plain use, not redistribution.

Per region, because the world is not on offer: each extract is a country
or a state, filtered to the classes that orient rather than the footpaths
that do not.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from functools import lru_cache

from pyproj import Geod

from accessibleatlas.paths import DATA_DIR

GEOD = Geod(ellps="WGS84")

# Shapely measures in degrees on a geographic CRS and says so, loudly.
# That is expected here: degrees are only used to shortlist candidates,
# and every distance that reaches the user is measured on the ellipsoid.
warnings.filterwarnings(
    "ignore", message=".*Geometry is in a geographic CRS.*")

TRANSPORT_DIR = DATA_DIR / "transport"

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]

# What each class is called out loud. A motorway and a local road are both
# "roads" on a map; the difference matters when you are deciding whether
# the thing 2 km north is worth walking to.
LABELS = {
    "motorway": "motorway", "motorway_link": "motorway slip road",
    "trunk": "trunk road", "trunk_link": "trunk slip road",
    "primary": "main road", "primary_link": "main road slip road",
    "secondary": "secondary road",
    "secondary_link": "secondary slip road",
    "tertiary": "local road",
    "rail": "railway", "narrow_gauge": "narrow gauge railway",
    "subway": "metro line", "light_rail": "light rail",
}

# A quota per group keeps a motorway from being crowded out by the six
# local roads that happen to sit closer, the same problem the port of
# Rotterdam had with metro stations.
GROUPS = {
    "motorway": "major", "motorway_link": "major",
    "trunk": "major", "trunk_link": "major",
    "primary": "main", "primary_link": "main",
    "secondary": "minor", "secondary_link": "minor",
    "tertiary": "minor",
    "rail": "rail", "narrow_gauge": "rail",
    "subway": "rail", "light_rail": "rail",
}


@dataclass
class Way:
    """A road or railway near a point, or crossing a route."""

    name: str
    kind: str
    distance_m: float
    azimuth_deg: float
    target_lat: float
    target_lon: float

    @property
    def compass(self) -> str:
        index = int((self.azimuth_deg % 360) / 22.5 + 0.5) % 16
        return COMPASS_16[index]

    @property
    def label(self) -> str:
        return LABELS.get(self.kind, self.kind)


def regions() -> list[str]:
    """Which regions have been fetched."""
    if not TRANSPORT_DIR.exists():
        return []
    return sorted(path.stem for path in TRANSPORT_DIR.glob("*.gpkg"))


def available() -> bool:
    return bool(regions())


@lru_cache(maxsize=2)
def _layer(which: str):
    """One layer, all fetched regions together. None when absent."""
    paths = (sorted(TRANSPORT_DIR.glob("*.gpkg"))
             if TRANSPORT_DIR.exists() else [])
    if not paths:
        return None
    import geopandas as gpd
    import pandas as pd

    frames = []
    for path in paths:
        try:
            frames.append(gpd.read_file(path, layer=which))
        except (OSError, ValueError):
            continue          # a region fetched before this layer existed
    if not frames:
        return None
    joined = pd.concat(frames, ignore_index=True)
    return gpd.GeoDataFrame(joined, geometry="geometry", crs=frames[0].crs)


def _roads():
    return _layer("roads")


def _railways():
    return _layer("railways")


def _display_name(values: dict) -> str:
    """A name to say out loud, preferring the number people use.

    A Dutch driver says "the A2", not "Rijksweg 2". Where both exist the
    number leads and the name follows. A line with neither is skipped:
    "an unnamed road 2 km north" is not orientation.
    """
    name = values.get("name")
    ref = values.get("ref")
    has_name = name is not None and str(name) not in ("nan", "None", "")
    has_ref = ref is not None and str(ref) not in ("nan", "None", "")
    if has_ref and has_name:
        return f"{ref} ({name})"
    if has_ref:
        return str(ref)
    if has_name:
        return str(name)
    return ""


def _identity(values: dict) -> str:
    """What makes two lines the same road.

    The number, when there is one. A motorway is a thousand separate
    lines in OSM and each carries the street name of its own stretch, so
    keying on the name listed "N 53" three times over as Boulevard Jean
    Ulveling, Boulevard Victor Thorn and Cote d'Eich. For orientation the
    number is the road; the stretch name is detail.
    """
    ref = values.get("ref")
    if ref is not None and str(ref) not in ("nan", "None", ""):
        return str(ref)
    name = values.get("name")
    if name is not None and str(name) not in ("nan", "None", ""):
        return str(name)
    return ""


def _bearing_to(lat: float, lon: float, geometry
                ) -> tuple[float, float, float, float]:
    """Distance and direction to the nearest point of a line.

    Computed here rather than borrowed from the core layer, which must
    not be imported from a data module: core calls data, not the other
    way round.

    The nearest point is found in a locally equidistant space, not in raw
    degrees. A degree is not a distance, and at 56 N a degree of longitude
    is 62 km against 111 km for latitude, so searching in degrees pulls
    the answer sideways.
    """
    from shapely.affinity import scale
    from shapely.geometry import Point
    from shapely.ops import nearest_points

    factor = max(0.05, math.cos(math.radians(lat)))
    local = scale(geometry, xfact=factor, yfact=1.0, origin=(lon, lat))
    nearest = nearest_points(Point(lon, lat), local)[1]
    target_lon = lon + (nearest.x - lon) / factor
    target_lat = nearest.y
    azimuth, _, distance = GEOD.inv(lon, lat, target_lon, target_lat)
    return distance, azimuth % 360, target_lat, target_lon


# How many nearest lines per group get an exact bearing. The precise
# calculation costs a shapely transform per line and a town holds
# hundreds, so a shortlist is needed: doing all of them took 1.1 seconds.
#
# Per group, not overall. A single shortlist of the sixty nearest lines in
# Steenbergen was sixty residential streets, so the A4 one kilometre north
# never entered the running and no quota further down could rescue it. The
# cheap filter has to preserve the variety the expensive one sorts.
SHORTLIST_PER_GROUP = 12


def _search_layer(frame, lat: float, lon: float, max_km: float,
                  per_group: int, wanted: int,
                  classes: frozenset[str] | None = None) -> list[Way]:
    from shapely.geometry import Point

    if frame is None or not len(frame):
        return []
    if classes is not None:
        frame = frame[frame.fclass.isin(classes)]
        if not len(frame):
            return []
    degrees = max_km / 111.0
    cos_lat = max(0.15, abs(math.cos(math.radians(lat))))
    box = frame.cx[lon - degrees / cos_lat:lon + degrees / cos_lat,
                   lat - degrees:lat + degrees]
    if not len(box):
        return []

    point = Point(lon, lat)
    picked: list[Way] = []
    groups = box.fclass.map(lambda code: GROUPS.get(str(code), str(code)))
    for group in groups.unique():
        part = box[groups == group]
        # Shortlist in planar degrees, cheap and vectorised, then measure
        # properly. Over a few kilometres the distortion cannot reorder
        # anything that matters.
        if len(part) > SHORTLIST_PER_GROUP:
            part = part.loc[part.geometry.distance(point).nsmallest(
                SHORTLIST_PER_GROUP).index]

        found: dict[str, Way] = {}
        for row in part.itertuples():
            values = row._asdict()
            key = _identity(values)
            if not key:
                continue
            geometry = row.geometry
            if geometry is None or geometry.is_empty:
                continue
            distance, azimuth, target_lat, target_lon = _bearing_to(
                lat, lon, geometry)
            if distance > max_km * 1000:
                continue
            existing = found.get(key)
            if existing is not None and existing.distance_m <= distance:
                continue
            found[key] = Way(
                name=_display_name(values) or key,
                kind=str(row.fclass), distance_m=distance,
                azimuth_deg=azimuth, target_lat=target_lat,
                target_lon=target_lon)

        nearest = sorted(found.values(), key=lambda way: way.distance_m)
        picked.extend(nearest[:per_group])

    picked.sort(key=lambda way: way.distance_m)
    return picked[:wanted]


# Which road classes belong at which step size. At 50 km steps Steenbergen
# reported Kerkplein, Kruispoort and five more residential streets before
# the A4 appeared; at 250 m those same streets are exactly what you want.
# The same cartographic generalisation question as min_pop_for_step: what
# level of detail fits this scale.
CLASSES_BY_STEP = {
    250: None,          # everything
    1_000: None,
    5_000: frozenset({
        "motorway", "motorway_link", "trunk", "trunk_link",
        "primary", "primary_link", "secondary", "secondary_link",
        "rail", "narrow_gauge", "subway", "light_rail"}),
    25_000: frozenset({
        "motorway", "motorway_link", "trunk", "trunk_link",
        "primary", "primary_link", "secondary",
        "rail", "narrow_gauge"}),
    100_000: frozenset({
        "motorway", "trunk", "primary", "rail"}),
}


def classes_for_step(step_m: float) -> frozenset[str] | None:
    """Road and rail classes worth naming at this step size."""
    allowed: frozenset[str] | None = None
    for step in sorted(CLASSES_BY_STEP):
        if step_m >= step:
            allowed = CLASSES_BY_STEP[step]
    return allowed


def warm() -> None:
    """Load the layers now instead of on the first query.

    The first lookup took 1.6 seconds and every one after it 24 ms: that
    is the GeoPackage being read. Paying it at startup keeps an arrow key
    from freezing at a moment nobody asked for.
    """
    if available():
        _roads()
        _railways()


def near(lat: float, lon: float, n: int = 6, max_km: float = 15, *,
         classes: frozenset[str] | None = None) -> list[Way] | None:
    """Roads and railways around a point. None when nothing is fetched."""
    if not available():
        return None
    ways = _search_layer(_roads(), lat, lon, max_km, per_group=2,
                         wanted=n, classes=classes)
    ways += _search_layer(_railways(), lat, lon, max_km, per_group=2,
                          wanted=max(2, n // 3), classes=classes)
    ways.sort(key=lambda way: way.distance_m)
    return ways[:n]


def lines_named(name: str) -> tuple[str, list] | None:
    """A road or railway as line pieces, for following it.

    Matches the number first, so "A2" finds the motorway rather than
    every street with an A in its name. Spacing in refs is inconsistent
    ("A 2" against "A2"), so both forms are tried.
    """
    query = name.strip().lower()
    if not query or not available():
        return None

    for frame in (_roads(), _railways()):
        if frame is None or not len(frame):
            continue
        for column in ("ref", "name"):
            if column not in frame.columns:
                continue
            labels = frame[column].fillna("").astype(str).str.lower()
            squeezed = labels.str.replace(" ", "", regex=False)
            hits = frame[(labels == query)
                         | (squeezed == query.replace(" ", ""))]
            if not len(hits):
                hits = frame[labels.str.contains(
                    query, na=False, regex=False)]
            if not len(hits):
                continue
            label = _display_name(hits.iloc[0].to_dict()) or query
            pieces: list[object] = []
            for geometry in hits.geometry:
                if geometry is None or geometry.is_empty:
                    continue
                parts = (list(geometry.geoms)
                         if hasattr(geometry, "geoms") else [geometry])
                pieces.extend(piece for piece in parts
                              if piece.geom_type == "LineString")
            if pieces:
                return label, pieces
    return None


# Classes worth reporting as a crossing on a route. A 26 km transect
# through Luxembourg crossed thirty-one roads when every class counted,
# which is accurate and unreadable. A motorway or a railway is an event;
# a residential street you cross without noticing.
CROSSING_CLASSES = frozenset({
    "motorway", "trunk", "primary",
    "rail", "narrow_gauge", "subway", "light_rail",
})


def crossed_by(route, classes: frozenset[str] | None = None
               ) -> list[tuple[str, str, float]]:
    """Roads and railways a route crosses, as (name, label, fraction).

    Ordered along the route, so a transect can say where each crossing
    falls rather than only that it happens. Deduplicated on the road
    number: a road that weaves back across the line is one crossing worth
    mentioning, not four.
    """
    found: list[tuple[str, str, float]] = []
    if route.length <= 0 or not available():
        return found
    wanted = CROSSING_CLASSES if classes is None else classes

    for frame in (_roads(), _railways()):
        if frame is None or not len(frame):
            continue
        try:
            hits = frame.sindex.query(route, predicate="intersects")
        except (AttributeError, ValueError):
            continue
        seen: set[str] = set()
        for position in hits:
            row = frame.iloc[int(position)]
            if str(row.fclass) not in wanted:
                continue
            values = row.to_dict()
            key = _identity(values)
            if not key or key in seen:
                continue
            shared = route.intersection(row.geometry)
            if shared.is_empty:
                continue
            point = (shared if shared.geom_type == "Point"
                     else shared.representative_point())
            seen.add(key)
            found.append((
                _display_name(values) or key,
                LABELS.get(str(row.fclass), str(row.fclass)),
                route.project(point) / route.length))

    found.sort(key=lambda item: item[2])
    return found
