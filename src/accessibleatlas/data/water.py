"""Rivers, lakes, seas and gulfs.

Natural Earth physical, public domain. Small (5 MB) and fast.

    rivers_lake_centerlines   1473 rivers worldwide
    lakes                     1355 lakes and reservoirs
    geography_marine_polys     306 seas, gulfs, straits, bays

Mind the scale: this is 10m data made for world maps. The Rhine is in
there, small local streams are not. For local detail you would need OSM.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from functools import lru_cache

import geopandas as gpd
from pyproj import Geod
from shapely.geometry import Point
from shapely.ops import nearest_points

from accessibleatlas.paths import DATA_DIR

GEOD = Geod(ellps="WGS84")

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]


@dataclass
class WaterFeature:
    name: str
    kind: str
    distance_m: float
    azimuth_deg: float
    target_lat: float
    target_lon: float
    contains: bool = False       # you are inside it (sea, lake)

    @property
    def compass(self) -> str:
        index = int((self.azimuth_deg % 360) / 22.5 + 0.5) % 16
        return COMPASS_16[index]


KIND_NAMES = {
    "River": "river",
    "River (Intermittent)": "intermittent river",
    "Lake Centerline": "river through lake",
    "Canal": "canal",
    "Lake": "lake",
    "Reservoir": "reservoir",
    "Alkaline Lake": "alkaline lake",
    "Salt Lake": "salt lake",
    "Playa": "playa",
    "sea": "sea",
    "gulf": "gulf",
    "bay": "bay",
    "strait": "strait",
    "sound": "sound",
    "ocean": "ocean",
    "channel": "channel",
    "fjord": "fjord",
    "inlet": "inlet",
    "lagoon": "lagoon",
    "generic": "waters",
}

# Natural Earth carries a few outdated classifications. The IJsselmeer
# is listed as an alkaline lake, which was true before the Afsluitdijk
# closed it off from the sea in 1932.
KIND_OVERRIDES = {
    "IJsselmeer": "lake",
    "Markermeer": "lake",
}


def _kind(featurecla: str | None, name: str | None = None) -> str:
    if name and name in KIND_OVERRIDES:
        return KIND_OVERRIDES[name]
    if not featurecla:
        return "water"
    return KIND_NAMES.get(featurecla, featurecla.lower())


@lru_cache(maxsize=1)
def _rivers() -> gpd.GeoDataFrame | None:
    path = DATA_DIR / "ne_10m_rivers_lake_centerlines.zip"
    if not path.exists():
        return None
    frame = gpd.read_file(path)
    frame = frame[frame.name.notna()]
    return frame[["name", "featurecla", "geometry"]].copy()


@lru_cache(maxsize=1)
def _lakes() -> gpd.GeoDataFrame | None:
    path = DATA_DIR / "ne_10m_lakes.zip"
    if not path.exists():
        return None
    frame = gpd.read_file(path)
    frame = frame[frame.name.notna()]
    return frame[["name", "featurecla", "geometry"]].copy()


@lru_cache(maxsize=1)
def _marine() -> gpd.GeoDataFrame | None:
    path = DATA_DIR / "ne_10m_geography_marine_polys.zip"
    if not path.exists():
        return None
    frame = gpd.read_file(path)
    frame = frame[frame.name.notna()]
    return frame[["name", "featurecla", "geometry"]].copy()


def available() -> bool:
    return _rivers() is not None


def preload() -> None:
    _rivers()
    _lakes()
    _marine()


def _bearing(lat: float, lon: float, geometry
             ) -> tuple[float, float, float, float]:
    point = Point(lon, lat)
    nearest = nearest_points(point, geometry)[1]
    azimuth, _, distance = GEOD.inv(lon, lat, nearest.x, nearest.y)
    return distance, azimuth % 360, nearest.y, nearest.x


def _search_layer(frame, lat: float, lon: float, n: int, max_km: float
                  ) -> list[WaterFeature]:
    if frame is None or not len(frame):
        return []
    degrees = max_km / 111.0
    # .cx takes coordinates, so float bounds are correct here even
    # though mypy reads it as an ordinary slice.
    box = frame.cx[lon - degrees:lon + degrees,  # type: ignore[misc]
                   lat - degrees:lat + degrees]  # type: ignore[misc]
    if not len(box):
        return []

    point = Point(lon, lat)
    found = []
    for _, row in box.iterrows():
        inside = (
            row.geometry.geom_type in ("Polygon", "MultiPolygon")
            and row.geometry.contains(point)
        )
        distance, azimuth, tlat, tlon = _bearing(lat, lon, row.geometry)
        if distance / 1000 > max_km and not inside:
            continue
        found.append(WaterFeature(
            name=str(row["name"]),
            kind=_kind(row.featurecla, str(row["name"])),
            distance_m=distance, azimuth_deg=azimuth,
            target_lat=tlat, target_lon=tlon, contains=inside))
    found.sort(key=lambda w: (not w.contains, w.distance_m))
    return found[:n]


def rivers_near(lat: float, lon: float, n: int = 2,
                max_km: float = 100) -> list[WaterFeature]:
    return _search_layer(_rivers(), lat, lon, n, max_km)


def lakes_near(lat: float, lon: float, n: int = 2,
               max_km: float = 100) -> list[WaterFeature]:
    return _search_layer(_lakes(), lat, lon, n, max_km)


def sea_here(lat: float, lon: float, *,
             on_land: bool = False) -> WaterFeature | None:
    """Which sea, gulf or bay are you in? None when on land.

    Answers questions like: where does the North Sea end and the English
    Channel begin.

    The marine polygons are coarse envelopes with the land not cut out,
    so they contain islands and coastal strips as well as open water.
    This module cannot tell land from sea by itself, so the caller,
    which already knows, passes ``on_land``.
    """
    if on_land:
        return None
    frame = _marine()
    if frame is None:
        return None
    point = Point(lon, lat)
    hits = frame[frame.geometry.contains(point)]
    if not len(hits):
        return None

    # Smallest first: a bay is more specific than the ocean around it.
    # Area in degrees is not a real area, but for *ranking* nested
    # polygons it is exactly precise enough.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        hits = hits.assign(_area=hits.geometry.area).sort_values("_area")

    row = hits.iloc[0]
    return WaterFeature(
        name=str(row["name"]),
        kind=_kind(row.featurecla, str(row["name"])),
        distance_m=0.0, azimuth_deg=0.0,
        target_lat=lat, target_lon=lon, contains=True)


def water_near(lat: float, lon: float, n: int = 3,
               max_km: float = 100, *,
               on_land: bool = False) -> list[WaterFeature]:
    """All water types together, nearest first."""
    found = (rivers_near(lat, lon, n, max_km)
             + lakes_near(lat, lon, n, max_km))
    sea = sea_here(lat, lon, on_land=on_land)
    if sea:
        found.insert(0, sea)
    found.sort(key=lambda w: (not w.contains, w.distance_m))
    return found[:n]


def lines_named(name: str) -> tuple[str, list] | None:
    """A named watercourse as line pieces, for following it.

    Rivers are the layer worth following: 1,473 of them carry real names,
    while Natural Earth's roads are mostly bare numbers and its railways
    have no names at all. And a river is the better subject anyway. A
    border is an agreement whose shape means little; a river goes
    somewhere.
    """
    frame = _rivers()
    if frame is None or not len(frame):
        return None
    query = name.strip().lower()
    if not query:
        return None
    labels = frame["name"].fillna("").str.lower()
    hits = frame[labels == query]
    if not len(hits):
        hits = frame[labels.str.contains(query, na=False, regex=False)]
    if not len(hits):
        return None

    found = str(hits.iloc[0]["name"])
    pieces: list[object] = []
    for geometry in frame[frame["name"] == found].geometry:
        if geometry is None or geometry.is_empty:
            continue
        parts = (list(geometry.geoms) if hasattr(geometry, "geoms")
                 else [geometry])
        pieces.extend(p for p in parts if p.geom_type == "LineString")
    if not pieces:
        return None
    return found, pieces


def crossed_by(route) -> list[tuple[str, str, float]]:
    """Named water a route line crosses, as (name, kind, fraction).

    ``fraction`` is how far along the route the crossing sits, from 0 at
    the start to 1 at the end. Measured on the line in degrees, which is
    not a distance but is monotonic along the route, so it orders the
    crossings correctly and converts to metres by scaling.

    Rivers give a genuine crossing point. For a lake the route may run
    through it, and then the entry point is reported.
    """
    found: list[tuple[str, str, float]] = []
    if route.length <= 0:
        return found

    for frame in (_rivers(), _lakes()):
        if frame is None or not len(frame):
            continue
        try:
            hits = frame.sindex.query(route, predicate="intersects")
        except (AttributeError, ValueError):
            continue
        for position in hits:
            row = frame.iloc[int(position)]
            name = row.get("name")
            if not name or str(name) == "nan":
                continue
            shared = route.intersection(row.geometry)
            if shared.is_empty:
                continue
            point = (shared if shared.geom_type == "Point"
                     else shared.representative_point())
            found.append((
                str(name),
                _kind(row.featurecla, str(name)),
                route.project(point) / route.length,
            ))

    found.sort(key=lambda item: item[2])
    # The same river can be met more than once; keep the first meeting.
    seen: set[str] = set()
    unique = []
    for name, kind, fraction in found:
        if name in seen:
            continue
        seen.add(name)
        unique.append((name, kind, fraction))
    return unique


def search(name: str, limit: int = 10) -> list[dict]:
    """Search a river, lake or sea by name."""
    query = name.strip().lower()
    if not query:
        return []
    results = []
    for frame, category in ((_rivers(), "river"), (_lakes(), "lake"),
                            (_marine(), "sea")):
        if frame is None:
            continue
        hits = frame[frame.name.str.lower() == query]
        if not len(hits):
            hits = frame[frame.name.str.lower().str.startswith(
                query, na=False)]
        for _, row in hits.head(limit).iterrows():
            point = row.geometry.representative_point()
            results.append({
                "name": str(row["name"]),
                "kind": _kind(row.featurecla, str(row["name"])),
                "category": category,
                "lat": point.y,
                "lon": point.x,
            })
    return results[:limit]
