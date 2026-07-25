"""Core layer: describe any point on Earth from open data sources.

This module returns PURE DATA. No user-facing text, no formatting, no
judgements about what is "important". That belongs in the ui layer.

Sources:
  - Natural Earth 10m (public domain): countries, provinces, disputed
    areas, and a coarse place fallback
  - GeoNames (CC BY 4.0) via the places module
  - ETOPO 2022 and Copernicus DEM via the elevation module

All distances in metres, all directions in degrees azimuth (0 = north,
90 = east), computed on the WGS84 ellipsoid through pyproj.
"""

from __future__ import annotations

import itertools
import math
import warnings
from dataclasses import dataclass, field
from functools import lru_cache

import geopandas as gpd
from pyproj import Geod
from shapely.geometry import Point
from shapely.ops import nearest_points

from accessibleatlas.paths import DATA_DIR

GEOD = Geod(ellps="WGS84")

# We use dwithin() with a tolerance in degrees purely to assign points
# that fall exactly on a border to a country. GeoPandas then warns that
# distances in a geographic CRS are inaccurate: true in general,
# irrelevant here. Real distances always go through pyproj.Geod.
warnings.filterwarnings(
    "ignore", message=".*Geometry is in a geographic CRS.*")

# Natural Earth 10m cuts corners; measured border lengths come out lower
# than official figures. Roughly 10 to 20 percent for land borders.
GENERALISATION_NOTE = (
    "Natural Earth 10m; measured lengths run about 10-20% below "
    "official figures"
)

BORDER_TOLERANCE_DEG = 0.001      # roughly 100 metres

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]


# ----------------------------------------------------------- data types

@dataclass
class Bearing:
    """A direction plus distance towards something."""

    distance_m: float
    azimuth_deg: float           # 0 = north, 90 = east
    target_lat: float
    target_lon: float

    @property
    def compass(self) -> str:
        index = int((self.azimuth_deg % 360) / 22.5 + 0.5) % 16
        return COMPASS_16[index]


@dataclass
class NearbyPlace:
    name: str
    population: int | None
    country: str
    admin1: str | None
    bearing: Bearing
    admin2: str | None = None


@dataclass
class BorderInfo:
    """Distance to the current country's border, and what lies beyond."""

    neighbour: str | None        # None means coast or open sea
    bearing: Bearing
    is_coast: bool


@dataclass
class DisputedArea:
    """A disputed territory: the common name, who administers it, and
    who claims it."""

    name: str
    administered_by: str | None
    note: str | None


@dataclass
class SearchHit:
    """A search result: where it is and what it is."""

    name: str
    lat: float
    lon: float
    kind: str                    # "place" or "country"
    detail: str | None = None
    population: int | None = None


@dataclass
class PointDescription:
    lat: float
    lon: float
    continent: str | None = None
    country: str | None = None
    country_iso3: str | None = None
    admin1: str | None = None            # province, state, oblast
    admin1_type: str | None = None
    admin1_bearing: Bearing | None = None   # where inside that region
    admin2: str | None = None            # county, district
    elevation_m: float | None = None
    is_water: bool = False
    nearest_places: list[NearbyPlace] = field(default_factory=list)
    nearest_border: BorderInfo | None = None
    disputed: DisputedArea | None = None
    water_features: list = field(default_factory=list)
    islands: list = field(default_factory=list)
    districts: list = field(default_factory=list)
    landmarks: list = field(default_factory=list)
    ways: list = field(default_factory=list)
    inside_town: str | None = None
    memberships: tuple[str, ...] = ()
    places_source: str | None = None
    elevation_source: str | None = None
    elevation_resolution: str | None = None
    coverage_warning: str | None = None
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------ load data

@lru_cache(maxsize=1)
def _countries() -> gpd.GeoDataFrame:
    frame = gpd.read_file(DATA_DIR / "ne_10m_admin_0_countries.zip")
    # ISO_A2 is the two-letter code people actually type. Natural Earth
    # leaves it at "-99" for a handful of territories, so it is a
    # lookup aid, not a key.
    return frame[["ADMIN", "ADM0_A3", "ISO_A2", "POP_EST", "CONTINENT",
                  "geometry"]].copy()


@lru_cache(maxsize=1)
def _admin1() -> gpd.GeoDataFrame:
    frame = gpd.read_file(DATA_DIR / "ne_10m_admin_1_states_provinces.zip")
    return frame[["name", "type_en", "admin", "adm0_a3", "geometry"]].copy()


@lru_cache(maxsize=1)
def _places() -> gpd.GeoDataFrame:
    frame = gpd.read_file(DATA_DIR / "ne_10m_populated_places.zip")
    return frame[["NAME", "POP_MAX", "ADM0NAME", "ADM1NAME",
                  "geometry"]].copy()


@lru_cache(maxsize=1)
def _disputed() -> gpd.GeoDataFrame:
    """Disputed territories.

    Indispensable: the country layer silently picks a side. Crimea is
    filed under Russia. Without this layer a user would never notice
    that political choice, because on a visual map you at least see the
    hatching and a legend.
    """
    frame = gpd.read_file(DATA_DIR / "ne_10m_admin_0_disputed_areas.zip")
    return frame[["BRK_NAME", "ADMIN", "SOVEREIGNT", "NOTE_BRK",
                  "geometry"]].copy()


def preload() -> None:
    """Load all layers into memory. Takes a couple of seconds.

    Place names are included deliberately. They are the slowest layer by
    far, and leaving them out meant the window opened promptly and then
    the first arrow key hung for seconds with nothing spoken. Better to
    pay it here, before anything claims to be ready.
    """
    _countries()
    _admin1()
    _places()
    _disputed()
    try:
        from accessibleatlas.data import places
        places.warm()
    except (ImportError, OSError):
        pass
    try:
        from accessibleatlas.data import transport
        transport.warm()
    except (ImportError, OSError):
        pass


# ------------------------------------------------------------- geometry

def bearing_to(lat: float, lon: float, target_lat: float,
               target_lon: float) -> Bearing:
    azimuth, _, distance = GEOD.inv(lon, lat, target_lon, target_lat)
    return Bearing(distance_m=distance, azimuth_deg=azimuth % 360,
                   target_lat=target_lat, target_lon=target_lon)


def move(lat: float, lon: float, azimuth_deg: float, distance_m: float
         ) -> tuple[float, float]:
    """Move from a point. Returns (lat, lon).

    For east and west this deliberately follows the parallel rather than
    the geodesic. Reason: on an ellipsoid the reverse azimuth is not
    azimuth+180, so geodesic east followed by geodesic west does not
    return you to your starting point. Measured drift: 501 metres per
    round trip at a 50 km step, accumulating to 25 km after fifty round
    trips.

    For an explorer where you constantly move back and forth that is
    fatal, and invisible: you keep hearing plausible numbers while your
    position slides away. Following the parallel makes east-then-west
    exactly reversible, which is what you expect when feeling your way
    across a map. The cost is 0.2% distance error at this latitude.

    North and south follow the meridian and are reversible anyway.
    Diagonals follow the geodesic, where the shortest path is what
    matters.
    """
    azimuth = azimuth_deg % 360

    if azimuth in (90.0, 270.0):
        circumference = GEOD.a * 2 * math.pi * math.cos(math.radians(lat))
        if circumference < 1.0:                # effectively at a pole
            return lat, lon
        degrees = distance_m / circumference * 360.0
        new_lon = lon + (degrees if azimuth == 90.0 else -degrees)
        return lat, ((new_lon + 180) % 360) - 180

    new_lon, new_lat, _ = GEOD.fwd(lon, lat, azimuth, distance_m)
    return new_lat, ((new_lon + 180) % 360) - 180


def _bearing_to_geometry(lat: float, lon: float, geometry) -> Bearing:
    """Shortest distance from a point to a geometry's edge.

    The nearest point is located in a locally equidistant space rather
    than in raw degrees. Shapely measures in degrees, and a degree is not
    a distance: at 56 N a degree of longitude is 62 km against 111 km for
    latitude. Searching in degrees therefore pulls the answer sideways,
    and from a point in the North Sea it reported a coast 326 km away
    while a town standing on that coast was 285 km off.

    Scaling longitude by cos(lat) about the observer removes almost all
    of it. The distance itself is then measured on the ellipsoid, as
    before.
    """
    from shapely.affinity import scale

    factor = max(0.05, math.cos(math.radians(lat)))
    local = scale(geometry, xfact=factor, yfact=1.0, origin=(lon, lat))
    nearest = nearest_points(Point(lon, lat), local)[1]
    # Undo the squeeze to get a real coordinate back.
    return bearing_to(lat, lon, nearest.y,
                      lon + (nearest.x - lon) / factor)


def geodesic_length(geometry) -> float:
    """Length of a (multi)line in metres on the ellipsoid."""
    total = 0.0
    parts = (list(geometry.geoms) if hasattr(geometry, "geoms")
             else [geometry])
    for part in parts:
        if part.geom_type == "LineString":
            total += GEOD.geometry_length(part)
    return total


# ------------------------------------------------------------ elevation

def elevation(lat: float, lon: float) -> float | None:
    """Elevation in metres, offline. None when there is no data."""
    from accessibleatlas.data import elevation as elev
    return elev.get(lat, lon).value


def elevation_sourced(lat: float, lon: float):
    """Elevation with provenance. See data.elevation.Reading."""
    from accessibleatlas.data import elevation as elev
    return elev.get(lat, lon)


def elevation_batch(coords: list[tuple[float, float]]) -> list[float | None]:
    """Multiple elevations. Offline, so no batching advantage needed:
    50,000 lookups take about a second."""
    from accessibleatlas.data import elevation as elev
    return [reading.value for reading in elev.batch(coords)]


# --------------------------------------------------------------- places

def _places_near_natural_earth(lat: float, lon: float, n: int
                               ) -> list[NearbyPlace]:
    """Fallback when GeoNames is not installed. Coarse (7342 places
    worldwide) but always present."""
    frame = _places()
    box = frame
    for degrees in (2, 5, 12, 30, 90):
        # .cx takes coordinates, so float bounds are correct here even
        # though mypy reads it as an ordinary slice.
        box = frame.cx[lon - degrees:lon + degrees,  # type: ignore[misc]
                       lat - degrees:lat + degrees]  # type: ignore[misc]
        if len(box) >= n:
            break
    candidates = []
    for _, row in box.iterrows():
        bearing = bearing_to(lat, lon, row.geometry.y, row.geometry.x)
        population = (int(row.POP_MAX)
                      if row.POP_MAX and row.POP_MAX > 0 else None)
        candidates.append(NearbyPlace(
            name=row.NAME, population=population,
            country=row.ADM0NAME, admin1=row.ADM1NAME, bearing=bearing))
    candidates.sort(key=lambda c: c.bearing.distance_m)
    return candidates[:n]


# --------------------------------------------------------------- search

def find_country(name: str) -> SearchHit | None:
    """Find a country by name. Returns a representative interior point."""
    frame = _countries()
    query = name.strip().lower()
    hits = frame[frame.ADMIN.str.lower() == query]
    if not len(hits):
        hits = frame[frame.ADMIN.str.lower().str.contains(
            query, na=False, regex=False)]
    if not len(hits):
        return None
    row = hits.iloc[0]
    point = row.geometry.representative_point()
    return SearchHit(name=row.ADMIN, lat=point.y, lon=point.x,
                     kind="country")


def find_place(name: str, limit: int = 5) -> list[SearchHit]:
    """Find a place. Also matches local-language names: "Den Haag"
    finds "The Hague", because GeoNames stores English primary names."""
    from accessibleatlas.data import places as pl

    hits = pl.search(name, limit)
    if hits:
        return [SearchHit(name=h.name, lat=h.lat, lon=h.lon, kind="place",
                          detail=h.country, population=h.population)
                for h in hits]

    frame = _places()
    query = name.strip().lower()
    matches = frame[frame.NAME.str.lower() == query]
    if not len(matches):
        matches = frame[frame.NAME.str.lower().str.startswith(
            query, na=False)]
    if not len(matches):
        return []
    matches = matches.sort_values("POP_MAX", ascending=False).head(limit)
    return [
        SearchHit(name=row.NAME, lat=row.geometry.y, lon=row.geometry.x,
                  kind="place", detail=row.ADM0NAME,
                  population=int(row.POP_MAX) if row.POP_MAX > 0 else None)
        for _, row in matches.iterrows()
    ]


# ------------------------------------------------------------ main query

def describe(lat: float, lon: float, *, n_places: int = 3,
             want_elevation: bool = True, want_border: bool = True,
             want_water: bool = False, want_features: bool = False,
             relief_rise_m: int = 0,
             way_classes: frozenset[str] | None = None,
             min_pop: int = 0
             ) -> PointDescription:
    """Query every layer for a point. This is the core function."""
    from accessibleatlas.data import places as pl
    from accessibleatlas.data import sources

    result = PointDescription(lat=lat, lon=lon)
    point = Point(lon, lat)

    # --- country
    countries = _countries()
    hits = countries[countries.geometry.contains(point)]
    if not len(hits):
        # A point exactly on a border falls inside neither country due
        # to floating point. Fall back to a small tolerance.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            hits = countries[
                countries.geometry.dwithin(point, BORDER_TOLERANCE_DEG)]
        if len(hits):
            result.notes.append("on or very close to a national border")
    if len(hits):
        row = hits.iloc[0]
        result.country = row.ADMIN
        result.country_iso3 = row.ADM0_A3
        result.continent = row.CONTINENT
        if len(hits) > 1:
            others = sorted(set(hits.ADMIN) - {row.ADMIN})
            result.notes.append("border with " + ", ".join(others))
    else:
        result.is_water = True

    # --- disputed territory
    disputed = _disputed()
    disputed_hits = disputed[disputed.geometry.contains(point)]
    if len(disputed_hits):
        row = disputed_hits.iloc[0]
        result.disputed = DisputedArea(
            name=row.BRK_NAME,
            administered_by=row.ADMIN or None,
            note=row.NOTE_BRK or None)

    # --- province, state, oblast
    if result.country:
        regions = _admin1()
        subset = regions[regions.adm0_a3 == result.country_iso3]
        region_hits = subset[subset.geometry.contains(point)]
        if not len(region_hits):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                region_hits = subset[
                    subset.geometry.dwithin(point, BORDER_TOLERANCE_DEG)]
        if len(region_hits):
            result.admin1 = region_hits.iloc[0]["name"]
            result.admin1_type = region_hits.iloc[0]["type_en"]
            # Where inside the region, not only which one. A sighted
            # reader sees at a glance whether they are in the middle of
            # the province or pressed against its edge; read point by
            # point that never arrives. Bearing from the centre is the
            # cheapest honest version of it.
            shape = region_hits.iloc[0].geometry
            middle = shape.representative_point()
            azimuth, _, offset = GEOD.inv(
                middle.x, middle.y, lon, lat)
            _, _, span = GEOD.inv(*shape.bounds[:2], *shape.bounds[2:])
            if span > 0 and offset / span > 0.18:
                result.admin1_bearing = Bearing(
                    distance_m=offset, azimuth_deg=azimuth % 360,
                    target_lat=middle.y, target_lon=middle.x)

    # --- nearest places
    if n_places:
        found = pl.near(lat, lon, n_places, min_pop)
        if found:
            result.places_source = "GeoNames"
            result.nearest_places = [
                NearbyPlace(
                    name=p.name, population=p.population, country=p.country,
                    admin1=p.admin1, admin2=p.admin2,
                    bearing=Bearing(p.distance_m, p.azimuth_deg,
                                    p.lat, p.lon))
                for p in found
            ]
        else:
            result.places_source = "Natural Earth"
            result.nearest_places = _places_near_natural_earth(
                lat, lon, n_places)

    # --- nearest border of the current country
    if want_border and result.country:
        geometry = countries[
            result.country_iso3 == countries.ADM0_A3].geometry.iloc[0]
        bearing = _bearing_to_geometry(lat, lon, geometry.boundary)
        # What lies beyond? Probe just past the border.
        probe_lat, probe_lon = move(
            bearing.target_lat, bearing.target_lon, bearing.azimuth_deg,
            3000)
        probe = Point(probe_lon, probe_lat)
        beyond = countries[countries.geometry.contains(probe)]
        beyond = beyond[result.country_iso3 != beyond.ADM0_A3]
        neighbour = beyond.iloc[0].ADMIN if len(beyond) else None
        result.nearest_border = BorderInfo(
            neighbour=neighbour, bearing=bearing,
            is_coast=neighbour is None)

    elif want_border and result.is_water:
        # At sea there is no country whose boundary to measure, so the
        # nearest land is the border that matters. Without this the one
        # line you hear on open water names a town 180 km off and says
        # nothing about which way land lies, which is the only thing out
        # there that orients you at all.
        #
        # Shortlist by planar degrees, then decide in metres. Degrees are
        # not distance: at 56 N a degree of longitude is 62 km against
        # 111 km for latitude, so from a point in the North Sea the
        # Netherlands looks nearer than Britain while Britain is nearer.
        # Picking the first candidate reported a coast further away than
        # a town standing on it.
        try:
            shortlist = countries.geometry.distance(point).nsmallest(5)
            best_shape = None
            best_bearing = None
            for label in shortlist.index:
                shape = countries.loc[label]
                bearing = _bearing_to_geometry(
                    lat, lon, shape.geometry.boundary)
                if (best_bearing is None
                        or bearing.distance_m < best_bearing.distance_m):
                    best_shape, best_bearing = shape, bearing
            if best_bearing is not None and best_shape is not None:
                result.nearest_border = BorderInfo(
                    neighbour=best_shape.ADMIN, bearing=best_bearing,
                    is_coast=True)
        except (IndexError, ValueError, AttributeError):
            pass

    # --- water: rivers, lakes, or which sea you are in
    if want_water:
        try:
            from accessibleatlas.data import water as wtr
            if wtr.available():
                result.water_features = wtr.water_near(
                    lat, lon, n=2, max_km=60,
                    on_land=not result.is_water)
        except (ImportError, OSError):
            pass

    # --- elevation, with provenance. Before the named features, which
    # need it to judge how far a landform rises above you.
    if want_elevation:
        reading = elevation_sourced(lat, lon)
        result.elevation_m = reading.value
        result.elevation_source = reading.source
        result.elevation_resolution = reading.resolution

    # --- named features: islands, districts, landmarks
    # After elevation on purpose: the relief filter compares a landform
    # against the ground you are standing on, so it needs that number.
    if want_features:
        # None of these gets a shortcut of its own. A new layer joins an
        # existing question instead of adding a key, otherwise the
        # shortcut list grows with every source and the tool becomes the
        # thing it was meant to replace.
        try:
            # Islands only where water is part of the picture. Inland,
            # the nearest named islands can sit a hundred kilometres off
            # in some Alpine lake, which is true and absurd: at Chamonix
            # it offered six of them while Mont Blanc went unmentioned.
            near_coast = (result.nearest_border is not None
                          and result.nearest_border.is_coast
                          and result.nearest_border.bearing.distance_m
                          < 40_000)
            near_water = any(
                feature.contains or feature.distance_m < 15_000
                for feature in result.water_features)
            if result.is_water or near_coast or near_water:
                around = pl.islands_near(lat, lon, n=7, max_km=40)
                if around:
                    result.islands = around
        except (ImportError, OSError):
            pass
        try:
            marks = pl.landmarks_near(
                lat, lon, n=9, max_km=25,
                relief_rise_m=relief_rise_m,
                here_m=result.elevation_m)
            if marks:
                result.landmarks = marks
        except (ImportError, OSError):
            pass
        try:
            from accessibleatlas.data import transport
            if transport.available():
                # A fixed 12 km. Roads are dense enough that a wider
                # search adds nothing you would walk to, and the quota
                # inside transport.near already keeps a motorway from
                # being buried by the local roads that sit closer.
                ways_here = transport.near(
                    lat, lon, n=6, max_km=12.0,
                    classes=way_classes)
                if ways_here:
                    result.ways = ways_here
        except (ImportError, OSError):
            pass
        # Districts only make sense inside a town, and how far a town
        # reaches has to be guessed from population: GeoNames holds a
        # point, not an outline.
        try:
            if result.nearest_places:
                town = result.nearest_places[0]
                reach = pl.district_radius_m(town.population)
                if town.bearing.distance_m <= reach:
                    parts = pl.districts_near(
                        lat, lon, n=8, max_km=reach / 1000)
                    if parts:
                        result.districts = parts
                        result.inside_town = town.name
                        # Inside a town, islands tens of kilometres away
                        # are the wrong scale: you asked about a city and
                        # got an archipelago. Unless the town is on one.
                        if (result.islands
                                and result.islands[0].distance_m > 5000):
                            result.islands = []
        except (ImportError, OSError):
            pass

    # --- coverage: is this area thinly mapped?
    if result.nearest_places:
        country_code = result.nearest_places[0].country
        if country_code and len(country_code) == 2:
            result.coverage_warning = sources.coverage_warning(country_code)
    result.memberships = sources.memberships(result.country_iso3)
    # The second administrative rung, taken from the nearest settlement:
    # there are no admin2 outlines in the data, only codes on places. It
    # exists in the United States and India and not in the Netherlands,
    # so the ladder is not the same depth everywhere, which is correct.
    if result.nearest_places and result.nearest_places[0].admin2:
        result.admin2 = result.nearest_places[0].admin2

    return result


# -------------------------------------------------------------- borders

def shared_border(country_a: str, country_b: str) -> dict:
    """Length and location of the border between two countries."""
    frame = _countries()
    first = frame[country_a == frame.ADMIN]
    second = frame[country_b == frame.ADMIN]
    if not len(first) or not len(second):
        raise ValueError(
            f"country not found: {country_a!r} or {country_b!r}")
    geom_a = first.geometry.iloc[0]
    geom_b = second.geometry.iloc[0]
    shared = geom_a.boundary.intersection(geom_b.boundary)
    return {
        "country_a": country_a,
        "country_b": country_b,
        "length_m": geodesic_length(shared),
        "total_boundary_a_m": geodesic_length(geom_a.boundary),
        "geometry": shared,
        "note": GENERALISATION_NOTE,
    }


def border_neighbours(country: str) -> list[dict]:
    """All neighbours with shared border length, longest first."""
    frame = _countries()
    row = frame[country == frame.ADMIN]
    if not len(row):
        raise ValueError(f"country not found: {country!r}")
    geometry = row.geometry.iloc[0]
    result = []
    touching = frame[frame.geometry.intersects(geometry)
                     & (country != frame.ADMIN)]
    for _, other in touching.iterrows():
        shared = geometry.boundary.intersection(other.geometry.boundary)
        length = geodesic_length(shared)
        if length > 1000:                   # ignore point contacts
            result.append({"neighbour": other.ADMIN, "length_m": length})
    result.sort(key=lambda item: -item["length_m"])
    return result


def merged_border_lines(country_a: str, country_b: str) -> list:
    """Shared border as continuous lines, longest first.

    Natural Earth delivers a border as hundreds of loose fragments (the
    Ukraine-Russia border is 615 pieces of at most 16 km). linemerge
    stitches them into continuous lines, without which you cannot walk
    along it.

    Returns an empty list when the countries share no border.
    """
    from shapely.errors import GEOSException
    from shapely.ops import linemerge

    shared = shared_border(country_a, country_b)["geometry"]
    if shared.is_empty:
        return []
    parts = list(shared.geoms) if hasattr(shared, "geoms") else [shared]
    lines = [p for p in parts
             if p.geom_type == "LineString" and not p.is_empty
             and len(p.coords) >= 2]
    if not lines:
        return []
    try:
        merged = linemerge(lines)
    except (ValueError, GEOSException):
        merged = None
    if merged is None or merged.is_empty:
        result = lines
    else:
        result = (list(merged.geoms) if hasattr(merged, "geoms")
                  else [merged])
    result.sort(key=geodesic_length, reverse=True)
    return result


def follow_line(lines: list, step_m: float = 50_000,
                min_segment_m: float = 20_000,
                runs: int | None = None
                ) -> list[tuple[float, float]]:
    """Points along one or more lines, every step_m metres.

    The "follow it" mode: you walk a line instead of feeling around for
    it. Short loose pieces, islands and stray fragments, are skipped
    through min_segment_m.

    Not specific to borders. A border is an agreement and its shape says
    little; a river goes somewhere, and following the Rhine from Basel to
    the sea is a story a list of coordinates cannot tell. Same machinery,
    different geometry.

    The pieces are merged and ordered longest-first before walking. A
    motorway in OpenStreetMap is hundreds of separate lines, one per
    stretch, and walking them as they come made the A7 jump between Roost
    and Reckange and back: correct points, no route.

    ``runs`` caps how many separate runs are walked. A dual carriageway is
    two parallel lines plus its slip roads, so without a cap you travel up
    one side and back down the other. One run is right for a road; a
    border or a river can genuinely come in separate sections, so those
    pass nothing and get all of them.
    """
    ordered = _merge_lines(lines)
    if runs is not None:
        ordered = ordered[:runs]
    points: list[tuple[float, float]] = []
    for line in ordered:
        if geodesic_length(line) < min_segment_m:
            continue
        coords = list(line.coords)
        if len(coords) < 2:
            continue
        points.append((coords[0][1], coords[0][0]))
        travelled = 0.0
        for (x1, y1), (x2, y2) in itertools.pairwise(coords):
            _, _, segment = GEOD.inv(x1, y1, x2, y2)
            travelled += segment
            if travelled >= step_m:
                points.append((y2, x2))
                travelled = 0.0
    return points


def _merge_lines(lines: list) -> list:
    """Join touching pieces into runs, longest first."""
    from shapely.ops import linemerge

    usable = [line for line in lines
              if line is not None and not line.is_empty
              and line.geom_type == "LineString"
              and len(line.coords) >= 2]
    if not usable:
        return []
    try:
        merged = linemerge(usable)
    except (ValueError, TypeError):
        merged = None
    if merged is None or merged.is_empty:
        result = usable
    else:
        result = (list(merged.geoms) if hasattr(merged, "geoms")
                  else [merged])
    result.sort(key=geodesic_length, reverse=True)
    return result


def walk_border(country_a: str, country_b: str, step_m: float = 50_000,
                min_segment_m: float = 20_000) -> list[tuple[float, float]]:
    """Points along the shared border, every step_m metres."""
    return follow_line(merged_border_lines(country_a, country_b),
                       step_m, min_segment_m)


def transect(lat1: float, lon1: float, lat2: float, lon2: float,
             n: int = 60) -> dict:
    """What lies between two points, in order.

    Not how far apart they are, which distance_to already answers, but
    the sequence: which countries you cross, which water, where the land
    rises, which places you pass.

    A sighted reader gets this from glancing at the line between two
    dots on a map. Read point by point it never assembles, because the
    reader has no way to accumulate a shape from a list. So it is
    computed and stated instead of left to be inferred.
    """
    from shapely.geometry import LineString

    azimuth, _, total_m = GEOD.inv(lon1, lat1, lon2, lat2)
    inner = GEOD.npts(lon1, lat1, lon2, lat2, max(n - 2, 1))
    coords = [(lat1, lon1)] + [(b, a) for a, b in inner] + [(lat2, lon2)]
    step_m = total_m / (len(coords) - 1)

    # --- countries, in the order you enter them
    countries = _countries()
    index = countries.sindex
    crossings: list[dict] = []
    previous: str | None = None
    for position, (lat, lon) in enumerate(coords):
        # "intersects", not "contains": the spatial index applies the
        # predicate as point.predicate(country), so "contains" asks
        # whether the point contains the country and is silently always
        # false. That reads as open water everywhere.
        hits = index.query(Point(lon, lat), predicate="intersects")
        name = (str(countries.iloc[int(hits[0])].ADMIN)
                if len(hits) else "open water")
        if name != previous:
            crossings.append({"name": name, "at_m": position * step_m})
            previous = name

    # --- water crossed, ordered along the route
    water: list[dict] = []
    try:
        from accessibleatlas.data import water as wtr
        if wtr.available():
            route = LineString([(lon, lat) for lat, lon in coords])
            water = [{"name": name, "kind": kind, "at_m": fraction * total_m}
                     for name, kind, fraction in wtr.crossed_by(route)]
    except (ImportError, OSError):
        pass

    # --- roads and railways crossed, where they have been fetched
    ways: list[dict] = []
    try:
        from accessibleatlas.data import transport
        if transport.available():
            route = LineString([(lon, lat) for lat, lon in coords])
            ways = [{"name": name, "kind": label,
                     "at_m": fraction * total_m}
                    for name, label, fraction in transport.crossed_by(route)]
    except (ImportError, OSError):
        pass

    # --- relief along the way
    elevations = elevation_batch(coords)
    valid = [(i, e) for i, e in enumerate(elevations) if e is not None]
    relief: dict = {}
    if valid:
        low = min(valid, key=lambda item: item[1])
        high = max(valid, key=lambda item: item[1])
        relief = {
            "start_m": elevations[0], "end_m": elevations[-1],
            "low_m": low[1], "low_at_m": low[0] * step_m,
            "high_m": high[1], "high_at_m": high[0] * step_m,
        }

    return {
        "distance_m": total_m,
        "azimuth_deg": azimuth % 360,
        "countries": crossings,
        "water": water,
        "ways": ways,
        "relief": relief,
        "points": coords,
    }


def elevation_profile(lat: float, lon: float, azimuth_deg: float,
                      total_m: float, n: int = 50
                      ) -> list[tuple[float, float, float | None]]:
    """Elevation profile along a line. Returns [(lat, lon, elevation)].

    The basis for describing terrain shape in a direction.
    """
    coords = [move(lat, lon, azimuth_deg, total_m * i / (n - 1))
              for i in range(n)]
    elevations = elevation_batch(coords)
    # strict=True: if elevation_batch ever returns fewer values than
    # there are points, we want an error rather than a silently short
    # list
    return [(a, b, e)
            for (a, b), e in zip(coords, elevations, strict=True)]
