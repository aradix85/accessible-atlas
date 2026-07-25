"""Place names: loading, filtering, searching.

All place logic lives here. The core layer calls ``near()`` and
``search()`` and knows nothing about sources or feature codes.

Why filtering is needed: GeoNames' ``fclass=P`` contains not only
settlements but also city districts and abandoned villages. Unfiltered,
The Hague returns neighbourhoods:

    unfiltered              filtered
    Schildersbuurt  0.4 km  The Hague   0.7 km
    Schilderswijk   0.6 km  Voorburg    4.1 km
    The Hague       0.7 km  Rijswijk    4.2 km

The Netherlands has 6733 PPL against 734 PPLX (districts) and 13 PPLH
(historic, no longer exists).

Never use the ``cities500`` extract. It filters on *known* population
above 500, and in poorly surveyed countries that figure is missing, so
real places drop out. DR Congo has 118 places in cities500 and 37,236 in
the full country dump.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from pyproj import Geod

from accessibleatlas.paths import DATA_DIR

GEOD = Geod(ellps="WGS84")

GEONAMES_COLUMNS = [
    "geonameid", "name", "asciiname", "alternatenames", "lat", "lon",
    "fclass", "fcode", "country", "cc2", "admin1", "admin2", "admin3",
    "admin4", "population", "elevation", "dem", "tz", "mod",
]

USED_COLUMNS = [
    "name", "asciiname", "alternatenames", "lat", "lon", "fclass",
    "fcode", "country", "population", "admin1", "admin2", "dem",
]

# Administrative codes must stay text. "06" is a Dutch province and 06 is
# the number six; "453" is a Texas county and 453.0 is nothing at all.
CODE_COLUMNS = {"admin1": "string", "admin2": "string"}

# How far a landform must rise above the ground you are standing on
# before it is worth naming, per step size.
#
# Absolute height was tried first and does not work. Around Zermatt
# everything is above 2000 m, so a 2000 m floor filtered nothing; on the
# coast nothing is, so it filtered everything. What makes a mountain
# worth mentioning is how far it stands above you, not its height above
# a sea you cannot see. Real prominence is not in this data, but the
# rise over the observer is, and it behaves correctly in both places.
RELIEF_RISE_BY_STEP = {
    250: 0, 500: 0, 1_000: 0, 5_000: 50, 10_000: 100,
    25_000: 200, 50_000: 400, 100_000: 700, 250_000: 1_200,
    500_000: 2_000, 1_000_000: 2_500,
}

# Which feature codes count as "a place".
#   PPL    ordinary place          PPLA..PPLA5  administrative seat
#   PPLC   national capital        PPLG         seat of government
#   PPLL   hamlet                  PPLS         group of places
#   PPLF   farming village
KEEP_FCODES = frozenset({
    "PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLA5",
    "PPLC", "PPLG", "PPLS", "PPLF", "PPLL",
})

# Deliberately excluded:
#   PPLX   section of a place, not a settlement in its own right
#   PPLH   historical, no longer exists
#   PPLW   destroyed        PPLQ  abandoned
#   PPLR   religious settlement, usually duplicates the place itself
#   PPLCH  former capital
DROP_FCODES = frozenset({"PPLX", "PPLH", "PPLW", "PPLQ", "PPLR", "PPLCH"})

# Below this distance two places with similar names count as one.
DEDUP_METRES = 3000

# Alternate names are only indexed for places at least this large.
# See _alternate_index for the measurements behind the number.
ALTERNATE_MIN_POP = 500

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]


@dataclass
class Place:
    name: str
    lat: float
    lon: float
    population: int | None
    country: str
    admin1: str | None
    fcode: str
    admin2: str | None = None
    distance_m: float = 0.0
    azimuth_deg: float = 0.0

    @property
    def compass(self) -> str:
        index = int((self.azimuth_deg % 360) / 22.5 + 0.5) % 16
        return COMPASS_16[index]

    @property
    def is_capital(self) -> bool:
        return self.fcode in ("PPLC", "PPLG")


# ------------------------------------------------------------------ load

CACHE_VERSION = 7

# Islands as named features. ISLET and ISLX (a section of an island) are
# left out: too small to orient by, and a section is not a thing you
# stand on.
ISLAND_FCODES = frozenset({"ISL", "ISLS", "ATOL"})

# Districts and neighbourhoods. PPLX is excluded from the settlement
# table on purpose, because unfiltered it pushes the city itself out of
# the nearest-places answer: The Hague becomes Schildersbuurt. As a
# separate zoom level nothing competes, so the 170,000 of them become
# useful instead of noise.
DISTRICT_FCODES = frozenset({"PPLX"})

# Landmarks worth steering by inside and around a town. Streets are
# deliberately absent: GeoNames holds 58,000 road and rail records for
# the whole world, so there is no street network to walk, and a grid of
# street names would give no sense of connection anyway. These do.
LANDMARK_FCODES = frozenset({
    "AIRP",    # airport
    "AIRF",    # airfield
    "HBR",     # harbour
    "RSTN",    # railway station
    "MTRO",    # metro station
    "BDG",     # bridge
    "LTHSE",   # lighthouse
    "DAM",     # dam
    # Relief. By far the largest group: 690,000 named landforms, and the
    # only one with no population to rank by. RELIEF_RISE_BY_STEP filters
    # them by how far they stand above the observer instead.
    "MT",      # mountain
    "PK",      # peak
    "PASS",    # pass
    "VLC",     # volcano
    "CAPE",    # cape
    "VAL",     # valley
    "CLF",     # cliff
    # Local water. Natural Earth gives 1,473 rivers and 1,355 lakes:
    # the Rhine but not the brook behind your house. GeoNames holds
    # 991,687 streams, 310,031 lakes and 50,679 canals, already on disk.
    # They are points rather than lines, so they name the water you are
    # beside without being something you can follow.
    "STM",     # stream
    "LK",      # lake
    "CNL",     # canal
})

LANDMARK_LABELS = {
    "AIRP": "airport", "AIRF": "airfield", "HBR": "harbour",
    "RSTN": "railway station", "MTRO": "metro station",
    "BDG": "bridge", "LTHSE": "lighthouse", "DAM": "dam",
    "MT": "mountain", "PK": "peak", "PASS": "pass",
    "VLC": "volcano", "CAPE": "cape", "VAL": "valley",
    "CLF": "cliff",
    "STM": "stream", "LK": "lake", "CNL": "canal",
}

# Which landmarks compete with which. Ordering a single list by distance
# put forty metro stations ahead of the port of Rotterdam: correct, and
# useless. A quota per group means the harbour is always reported, and
# the difference between a hundred of a thing and three of a thing stops
# deciding what you hear.
LANDMARK_GROUPS = {
    "AIRP": "air", "AIRF": "air",
    "RSTN": "rail", "MTRO": "rail",
    "HBR": "port", "LTHSE": "port", "DAM": "port",
    "BDG": "crossing",
    "MT": "relief", "PK": "relief", "PASS": "relief", "VLC": "relief",
    "CAPE": "relief", "VAL": "relief", "CLF": "relief",
    "STM": "water", "LK": "water", "CNL": "water",
}

# Relief codes need the elevation filter; everything else does not.
RELIEF_FCODES = frozenset(
    code for code, group in LANDMARK_GROUPS.items() if group == "relief")

# How far from a settlement's point its districts are taken to reach.
# GeoNames stores a place as a point, not an outline, so the extent has
# to be guessed, and population is the only clue available.
DISTRICT_RADIUS_M = {
    0: 1_500, 5_000: 3_000, 50_000: 5_000,
    250_000: 8_000, 1_000_000: 12_000,
}


class Strings:
    """A text column kept as bytes, decoded one row at a time.

    Five million Python strings take three seconds to create and hold a
    few hundred megabytes, and a query returns ten of them. Kept as one
    UTF-8 buffer plus offsets, loading is a single numpy read and the
    strings appear only when asked for.
    """

    __slots__ = ("blob", "offsets")

    def __init__(self, blob: np.ndarray, offsets: np.ndarray) -> None:
        self.blob = blob
        self.offsets = offsets

    def __len__(self) -> int:
        return len(self.offsets) - 1

    def raw(self, row: int) -> bytes:
        start = int(self.offsets[row])
        stop = int(self.offsets[row + 1])
        return self.blob[start:stop].tobytes()

    def __getitem__(self, row: int) -> str:
        return self.raw(int(row)).decode("utf-8", "replace")

    @classmethod
    def build(cls, values) -> Strings:
        encoded = [str(v).encode("utf-8") for v in values]
        offsets = np.zeros(len(encoded) + 1, dtype=np.int64)
        if encoded:
            np.cumsum([len(item) for item in encoded], out=offsets[1:])
        blob = np.frombuffer(b"".join(encoded), dtype=np.uint8).copy()
        return cls(blob, offsets)


class Categories:
    """A column with few distinct values, kept as codes.

    Country, region and feature code repeat endlessly across five
    million rows: a few hundred distinct values at most. Storing the
    code and looking the text up removes fifteen million string objects
    on its own.
    """

    __slots__ = ("codes", "values")

    def __init__(self, codes: np.ndarray, values: np.ndarray) -> None:
        self.codes = codes
        self.values = values

    def __len__(self) -> int:
        return len(self.codes)

    def __getitem__(self, row: int) -> str | None:
        code = int(self.codes[int(row)])
        return None if code < 0 else str(self.values[code])

    @classmethod
    def build(cls, series) -> Categories:
        import pandas as pd

        categorical = pd.Categorical(series)
        codes = np.asarray(categorical.codes, dtype=np.int32)
        values = np.asarray(categorical.categories, dtype=object)
        return cls(codes, values)


def _crc(text: bytes) -> int:
    import zlib

    return zlib.crc32(text)


def _head_key(text: bytes) -> int:
    """First eight bytes of a name as one integer.

    Lets a prefix be matched with a single vectorised comparison over
    five million integers. Building the full list of Python strings to
    test startswith() took three seconds, which is exactly the cost the
    compact storage exists to avoid.
    """
    return int.from_bytes(text[:8].ljust(8, b"\x00"), "big")


def _head_range(prefix: bytes) -> tuple[int, int]:
    """Lowest and highest head key that can start with this prefix."""
    head = prefix[:8]
    low = int.from_bytes(head.ljust(8, b"\x00"), "big")
    high = int.from_bytes(head.ljust(8, b"\xff"), "big")
    return low, high


def _read_source():
    """The raw dump as one pandas frame, or None when absent."""
    import pandas as pd

    frames = []
    combined = DATA_DIR / "allCountries.txt"
    if combined.exists():
        frames.append(pd.read_csv(
            combined, sep="\t", names=GEONAMES_COLUMNS,
            usecols=USED_COLUMNS, low_memory=False,
            dtype=CODE_COLUMNS))
    else:
        # Separate country files. Check the ISO code explicitly,
        # otherwise the glob also picks up readme.txt and
        # countryInfo.txt.
        for path in sorted(DATA_DIR.glob("*.txt")):
            stem = path.stem
            if len(stem) != 2 or not stem.isalpha() or not stem.isupper():
                continue
            frames.append(pd.read_csv(
                path, sep="\t", names=GEONAMES_COLUMNS,
                usecols=USED_COLUMNS, low_memory=False,
            dtype=CODE_COLUMNS))
    if not frames:
        return None
    return pd.concat(frames, ignore_index=True)


def _arrays(frame, full: bool = True) -> dict[str, Any]:
    """Turn a frame into the compact column set kept in memory.

    ``full`` adds what only name search needs: the lowercase names, their
    checksums, and the alternate names. The district and landmark tables
    are reached by position rather than by name, so they skip it and stay
    small.
    """
    latitudes = frame.lat.to_numpy("float64")
    order = np.argsort(latitudes, kind="stable").astype(np.int32)
    populations = frame.population.fillna(0).to_numpy("int64")

    table: dict[str, Any] = {
        "lat": latitudes,
        "lon": frame.lon.to_numpy("float64"),
        "pop": populations,
        "dem": frame.dem.fillna(-32768).to_numpy("int32"),
        "name": Strings.build(frame.name),
        "country": Categories.build(frame.country),
        "admin1": Categories.build(frame.admin1),
        "admin2": Categories.build(frame.admin2),
        "fcode": Categories.build(frame.fcode),
        "lat_order": order,
        "lat_sorted": latitudes[order],
        "n": len(frame),
    }
    if not full:
        return table

    lowered = [str(value).lower() for value in frame.name]
    # Alternate names only for places the index will actually cover.
    # Keeping the column for all five million rows costs more than every
    # other column together, and _alternate_index never reads them.
    wanted = np.flatnonzero(populations >= ALTERNATE_MIN_POP)
    alternates = frame.alternatenames.fillna("").to_numpy(object)
    table["lname"] = Strings.build(lowered)
    table["lname_crc"] = np.array([_crc(item.encode("utf-8"))
                                   for item in lowered], dtype=np.uint32)
    table["lname_head"] = np.array(
        [_head_key(item.encode("utf-8")) for item in lowered],
        dtype=np.uint64)
    table["alt_rows"] = wanted.astype(np.int32)
    table["alt"] = Strings.build(alternates[wanted])
    return table


def _flatten(table: dict[str, Any], prefix: str) -> dict[str, np.ndarray]:
    """Columns as plain arrays, so the cache holds no pickled objects
    beyond the small category vocabularies."""
    out: dict[str, np.ndarray] = {}
    for key, value in table.items():
        if isinstance(value, Strings):
            out[f"{prefix}{key}__blob"] = value.blob
            out[f"{prefix}{key}__off"] = value.offsets
        elif isinstance(value, Categories):
            out[f"{prefix}{key}__codes"] = value.codes
            out[f"{prefix}{key}__values"] = value.values
        else:
            out[f"{prefix}{key}"] = np.asarray(value)
    return out


def _unflatten(stored, prefix: str) -> dict[str, Any]:
    table: dict[str, Any] = {}
    for key in stored.files:
        if not key.startswith(prefix):
            continue
        name = key[len(prefix):]
        if name.endswith("__blob"):
            base = name[:-6]
            table[base] = Strings(stored[key],
                                  stored[f"{prefix}{base}__off"])
        elif name.endswith("__codes"):
            base = name[:-7]
            table[base] = Categories(stored[key],
                                     stored[f"{prefix}{base}__values"])
        elif not name.endswith(("__off", "__values")):
            table[name] = stored[key]
    table["n"] = int(table["n"])
    return table


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[str, Any] | None, ...]:
    """Settlements, islands, districts and landmarks, from one pass.

    Parsing the 1.9 GB dump costs 43 seconds, and it used to be paid on
    the first query rather than at startup: the window appeared, and then
    the first arrow key hung for three quarters of a minute with nothing
    spoken. Indistinguishable, with a screen reader, from a program that
    does not work.

    So the parsed columns are cached, the same trick the elevation layer
    already uses for its netCDF source, and all four tables come out of
    one pass because reading the file again would cost the 43 seconds
    again.
    """
    empty: tuple[dict[str, Any] | None, ...] = (None, None, None, None)
    cache = DATA_DIR / f"places_cache_v{CACHE_VERSION}.npz"
    if cache.exists():
        try:
            stored = np.load(cache, allow_pickle=True)
            return tuple(_unflatten(stored, prefix)
                         for prefix in ("p_", "i_", "d_", "m_"))
        except (OSError, ValueError, KeyError, EOFError):
            pass  # unreadable or from an older layout: rebuild below

    frame = _read_source()
    if frame is None:
        return empty

    settlements = _arrays(frame[(frame.fclass == "P")
                                & frame.fcode.isin(KEEP_FCODES)]
                          .reset_index(drop=True))
    islands = _arrays(frame[(frame.fclass == "T")
                            & frame.fcode.isin(ISLAND_FCODES)]
                      .reset_index(drop=True), full=False)
    districts = _arrays(frame[(frame.fclass == "P")
                              & frame.fcode.isin(DISTRICT_FCODES)]
                        .reset_index(drop=True), full=False)
    landmarks = _arrays(frame[frame.fcode.isin(LANDMARK_FCODES)]
                        .reset_index(drop=True), full=False)

    tables = (settlements, islands, districts, landmarks)
    try:
        payload: dict[str, np.ndarray] = {}
        for table, prefix in zip(tables, ("p_", "i_", "d_", "m_"),
                                 strict=True):
            payload.update(_flatten(table, prefix))
        np.savez(cache, **payload)  # type: ignore[arg-type]
    except OSError:
        pass  # read-only data directory: only costs time next start
    return tables


def _table() -> dict[str, Any] | None:
    """GeoNames settlements as numpy arrays. None when absent."""
    return _tables()[0]


def _island_table() -> dict[str, Any] | None:
    """Named islands as numpy arrays. None when absent."""
    return _tables()[1]


def _district_table() -> dict[str, Any] | None:
    """Districts and neighbourhoods. None when absent."""
    return _tables()[2]


def _landmark_table() -> dict[str, Any] | None:
    """Airports, harbours, stations, bridges. None when absent."""
    return _tables()[3]


@dataclass
class Feature:
    """A named point that is not a settlement.

    Islands, districts, airports, harbours, stations. They differ only
    in which table they came from, so they share one shape and one
    lookup.
    """

    name: str
    lat: float
    lon: float
    country: str
    fcode: str = ""
    distance_m: float = 0.0
    azimuth_deg: float = 0.0
    elevation_m: int | None = None

    @property
    def compass(self) -> str:
        index = int((self.azimuth_deg % 360) / 22.5 + 0.5) % 16
        return COMPASS_16[index]

    @property
    def is_relief(self) -> bool:
        return self.fcode in RELIEF_FCODES

    @property
    def label(self) -> str:
        """What kind of thing this is, in words."""
        return LANDMARK_LABELS.get(self.fcode, "")


# Kept as the old name so existing callers read naturally.
Island = Feature


def _features_near(table: dict[str, Any] | None, lat: float, lon: float,
                   n: int, max_km: float, *,
                   per_group: int | None = None,
                   relief_rise_m: int = 0,
                   here_m: float | None = None) -> list[Feature] | None:
    """Named points around a position, nearest first, names deduplicated.

    ``per_group`` caps how many of one kind may appear, so a plentiful
    feature cannot bury a rare one. ``relief_rise_m`` drops landforms
    that do not stand at least that far above ``here_m``, the ground you
    are on, which is the closest thing to prominence this data allows.

    No latitude index: these tables hold a couple of hundred thousand
    rows at most, so a plain mask over all of them costs a fraction of a
    millisecond. The five-million-row settlement table is the one that
    needs the index.
    """
    if table is None or not table["n"]:
        return None

    degrees = max_km / 111.0
    cos_lat = max(0.15, float(np.cos(np.radians(lat))))
    mask = ((np.abs(table["lat"] - lat) < degrees)
            & (np.abs(table["lon"] - lon) < degrees / cos_lat))
    rows = np.flatnonzero(mask)
    if not rows.size:
        return []

    ground = 0.0 if here_m is None else float(here_m)
    found: list[Feature] = []
    for row in rows:
        position = int(row)
        code = table["fcode"][position] or ""
        height = int(table["dem"][position])
        if (code in RELIEF_FCODES and relief_rise_m
                and (height <= -32768
                     or height - ground < relief_rise_m)):
            continue
        target_lat = float(table["lat"][position])
        target_lon = float(table["lon"][position])
        azimuth, _, distance = GEOD.inv(lon, lat, target_lon, target_lat)
        if distance > max_km * 1000:
            continue
        found.append(Feature(
            name=table["name"][position],
            lat=target_lat, lon=target_lon,
            country=table["country"][position] or "",
            fcode=code,
            distance_m=distance, azimuth_deg=azimuth % 360,
            elevation_m=height if height > -32768 else None))

    found.sort(key=lambda item: item.distance_m)
    # The same feature is often listed once per language variant.
    seen: set[str] = set()
    unique: list[Feature] = []
    for item in found:
        key = item.name.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)

    if per_group is None:
        return unique[:n]

    # Quota first, then top up. Ordering purely by distance let forty
    # metro stations bury the port of Rotterdam; a quota keeps one
    # plentiful kind from deciding the whole answer, and the top-up means
    # a quiet area still fills the list.
    #
    # Relief is ranked by height instead of nearness. At Zermatt the two
    # closest landforms are Furggegga and Sunnegga, local rises of no
    # consequence, while the Matterhorn sits nine kilometres off. What
    # you want to be told about a mountain range is the mountain.
    by_group: dict[str, list[Feature]] = {}
    for item in unique:
        group = LANDMARK_GROUPS.get(item.fcode, item.fcode)
        by_group.setdefault(group, []).append(item)
    if "relief" in by_group:
        by_group["relief"].sort(
            key=lambda item: -(item.elevation_m or -32768))

    picked: list[Feature] = []
    spare: list[Feature] = []
    for members in by_group.values():
        picked.extend(members[:per_group])
        spare.extend(members[per_group:])
    spare.sort(key=lambda item: item.distance_m)
    picked.extend(spare[:max(0, n - len(picked))])
    picked.sort(key=lambda item: item.distance_m)
    return picked[:n]


def islands_near(lat: float, lon: float, n: int = 6,
                 max_km: float = 150) -> list[Feature] | None:
    """Named islands around a point, nearest first.

    GeoNames stores an island as a point, not an outline, so this cannot
    say whether you are standing on one. What it can give is the thing a
    map hands over at a glance and a list never does: the arrangement.
    Which island is nearest, what lies either side of it, how far apart
    they sit. On the Wadden coast that turns "Friesland, Netherlands"
    into a chain you can hold in your head.
    """
    return _features_near(_island_table(), lat, lon, n, max_km)


def landmarks_near(lat: float, lon: float, n: int = 6,
                   max_km: float = 25, *,
                   relief_rise_m: int = 0,
                   here_m: float | None = None) -> list[Feature] | None:
    """Airports, harbours, stations, bridges, dams, mountains, streams.

    What a place is navigable by. Not streets: a grid of street names
    conveys no structure, while "the station is 2 km north and the
    harbour 4 km west" is a shape you can keep.

    Two per group, so a city with forty metro stations still reports its
    harbour, and relief filtered by how far it rises above you, which is
    all the prominence this data allows.
    """
    return _features_near(_landmark_table(), lat, lon, n, max_km,
                          per_group=2, relief_rise_m=relief_rise_m,
                          here_m=here_m)


def min_relief_rise_for_step(step_m: float) -> int:
    """How far a landform must rise above you to be worth naming."""
    rise = 0
    for step in sorted(RELIEF_RISE_BY_STEP):
        if step_m >= step:
            rise = RELIEF_RISE_BY_STEP[step]
    return rise


def district_radius_m(population: int | None) -> float:
    """How far a settlement's districts are taken to reach."""
    radius = DISTRICT_RADIUS_M[0]
    for threshold in sorted(DISTRICT_RADIUS_M):
        if (population or 0) >= threshold:
            radius = DISTRICT_RADIUS_M[threshold]
    return float(radius)


def districts_near(lat: float, lon: float, n: int = 8,
                   max_km: float = 5) -> list[Feature] | None:
    """Neighbourhoods around a point.

    Only worth asking inside a town, which is why nothing calls this at
    every step: at 50 km these are noise, and that noise is exactly why
    PPLX is kept out of the settlement table.
    """
    return _features_near(_district_table(), lat, lon, n, max_km)


@lru_cache(maxsize=1)
def _alternate_index() -> dict[str, list[int]]:
    """Index from alternate names to row numbers.

    GeoNames uses the English name as the primary one: The Hague is
    stored as "The Hague", not "Den Haag". Without this index you cannot
    search in the local language.

    Restricted to places above ALTERNATE_MIN_POP. Over all five million
    rows this takes twelve seconds and yields six million keys; over the
    four percent above the threshold it takes two and yields under a
    million, and every name a person would actually type is still in it.
    You look up places you have heard of, and places you have heard of
    have inhabitants. Below the threshold the prefix and substring search
    on primary names still applies.
    """
    table = _table()
    if table is None:
        return {}
    index: dict[str, list[int]] = {}
    rows = table["alt_rows"]
    alternates = table["alt"]
    for position in range(len(rows)):
        row = int(rows[position])
        for name in alternates[position].split(","):
            key = name.strip().lower()
            if key:
                index.setdefault(key, []).append(row)
    return index


@lru_cache(maxsize=1)
def _lname_list() -> list[str] | None:
    """Every lowercase name as a Python string.

    Kept for callers that genuinely need all of them. Search does not:
    exact matching runs on a checksum, prefix matching on a head key, and
    substring matching straight over the byte buffer.
    """
    table = _table()
    if table is None:
        return None
    lnames = table["lname"]
    return [lnames[row] for row in range(table["n"])]


def _substring_rows(lnames: Strings, needle: bytes) -> list[int]:
    """Rows whose name contains needle, found in the byte buffer.

    bytes.find runs in C over the whole buffer at once. A match may
    straddle two adjacent names, so each hit is checked against the row
    boundaries before it counts.
    """
    if not needle:
        return []
    buffer = lnames.blob.tobytes()
    offsets = lnames.offsets
    rows: list[int] = []
    seen: set[int] = set()
    position = buffer.find(needle)
    while position != -1:
        row = int(np.searchsorted(offsets, position, side="right")) - 1
        if (0 <= row < len(lnames)
                and position + len(needle) <= int(offsets[row + 1])
                and row not in seen):
            seen.add(row)
            rows.append(row)
        position = buffer.find(needle, position + 1)
    return rows


def available() -> bool:
    return _table() is not None


def warm() -> None:
    """Build the indexes up front instead of on first use.

    Each index is otherwise built on first use, and that is a freeze at a
    moment the user did not ask for it. With a screen reader an
    unexplained pause is indistinguishable from a program that has
    stopped working, so the cost belongs at startup.

    A background thread was tried and made things worse: building an
    index is pure Python, so it holds the GIL and starves the first
    movement instead of the first search. Shrinking the work was the
    answer, not moving it.
    """
    if _table() is None:
        return
    _lat_index()
    _alternate_index()


def count() -> int:
    table = _table()
    return table["n"] if table else 0


# --------------------------------------------------------------- dedupe

def _deduplicate(places: list[Place]) -> list[Place]:
    """Drop duplicates: the same place under slightly different names.

    Schildersbuurt and Schilderswijk are the same thing. Two places
    within DEDUP_METRES where one name contains the other, or they share
    a first word, count as duplicates. The first (largest) one wins.
    """
    kept: list[Place] = []
    for place in places:
        duplicate = False
        for other in kept:
            _, _, distance = GEOD.inv(
                place.lon, place.lat, other.lon, other.lat)
            if distance > DEDUP_METRES:
                continue
            a, b = place.name.lower(), other.name.lower()
            if a == b or a in b or b in a or a.split()[0] == b.split()[0]:
                duplicate = True
                break
        if not duplicate:
            kept.append(place)
    return kept


@lru_cache(maxsize=1)
def _admin2_names() -> dict[str, str]:
    """Codes like "US.TX.453" to names like "Travis County".

    The second administrative level is the rung Dutch provinces do not
    have and American states and Indian districts do. The ladder is
    deliberately not the same depth everywhere: it follows what the
    country itself uses, the way a map shows county lines in Texas and
    none in Luxembourg.
    """
    path = DATA_DIR / "admin2Codes.txt"
    if not path.exists():
        return {}
    names: dict[str, str] = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.split("\t")
            if len(parts) >= 2 and parts[0] and parts[1]:
                names[parts[0]] = parts[1].strip()
    return names


def _build(table: dict[str, Any], row: int, distance: float = 0.0,
           azimuth: float = 0.0) -> Place:
    population = int(table["pop"][row])
    admin1 = table["admin1"][row]
    has_admin1 = admin1 is not None and str(admin1) != "nan"
    country = table["country"][row]
    fcode = table["fcode"][row]
    admin2 = None
    code2 = table.get("admin2")
    if code2 is not None and country and has_admin1:
        raw = code2[row]
        if raw and str(raw) != "nan":
            admin2 = _admin2_names().get(f"{country}.{admin1}.{raw}")
    return Place(
        name=table["name"][row],
        lat=float(table["lat"][row]),
        lon=float(table["lon"][row]),
        population=population if population > 0 else None,
        country=str(country) if country is not None else "",
        admin1=str(admin1) if has_admin1 else None,
        admin2=admin2,
        fcode=str(fcode) if fcode is not None else "",
        distance_m=distance,
        azimuth_deg=azimuth,
    )


# --------------------------------------------------------------- search

@lru_cache(maxsize=1)
def _lat_index() -> tuple[np.ndarray, np.ndarray] | None:
    """Row numbers ordered by latitude, plus those sorted latitudes.

    Testing every row against the search window costs about 80 ms on the
    full five-million-row dump, and that is paid on every keypress. A
    latitude band located with searchsorted brings it under a
    millisecond. The order array holds original row numbers, so the
    alternate-name index and every other lookup stay valid.

    Built when the cache is written, so starting up only reads it.
    """
    table = _table()
    if table is None:
        return None
    return table["lat_order"], table["lat_sorted"]


def near(lat: float, lon: float, n: int = 3, min_pop: int = 0,
         dedup: bool = True) -> list[Place] | None:
    """Nearest places. None when GeoNames is not available.

    ``min_pop`` filters on population, but is dropped when nothing
    within reasonable distance qualifies. Otherwise you get nothing back
    in empty regions while something is actually there.
    """
    table = _table()
    if table is None:
        return None
    index = _lat_index()
    if index is None:
        return None
    order, sorted_lats = index

    cos_lat = max(0.15, float(np.cos(np.radians(lat))))
    wanted = n * 3 if dedup else n

    def find(threshold: int) -> np.ndarray | None:
        rows = None
        for degrees in (0.25, 1.0, 3.0, 10.0, 30.0, 90.0):
            # The band is contiguous because the rows are latitude
            # ordered, so only these candidates need testing. Longitude
            # does not wrap here, same as before: a search window
            # straddling the antimeridian is clipped.
            low = int(np.searchsorted(sorted_lats, lat - degrees))
            high = int(np.searchsorted(sorted_lats, lat + degrees))
            candidates = order[low:high]
            if not candidates.size:
                continue
            keep = (np.abs(table["lon"][candidates] - lon)
                    < degrees / cos_lat)
            if threshold:
                keep &= table["pop"][candidates] >= threshold
            rows = candidates[keep]
            if rows.size >= wanted:
                return rows
        if rows is None or not rows.size:
            return None
        return rows

    rows = find(min_pop)
    if rows is None and min_pop:
        rows = find(0)          # drop the threshold
    if rows is None:
        return None

    azimuth, _, distance = GEOD.inv(
        np.full(rows.size, lon), np.full(rows.size, lat),
        table["lon"][rows], table["lat"][rows])
    order = np.argsort(distance)[:wanted]

    result = [
        _build(table, int(rows[i]), float(distance[i]),
               float(azimuth[i]) % 360)
        for i in order
    ]
    if dedup:
        result = _deduplicate(result)
    return result[:n]


def search(name: str, limit: int = 10) -> list[Place]:
    """Search by name, largest first. Also matches local-language names."""
    table = _table()
    if table is None:
        return []
    query = name.strip().lower()
    if not query:
        return []

    # A hit on the primary name and a hit on a local name are both
    # exact, so they compete on population rather than on which tier
    # was tried first. Stopping at the first non-empty tier is how
    # "den haag" used to return a hamlet in South Africa: it is a real
    # primary name, so the alternate-name index was never consulted and
    # The Hague never entered the running.
    #
    # The exact match runs on a checksum per name, which is one
    # vectorised comparison over five million integers rather than five
    # million string comparisons. Collisions are possible, so every
    # candidate is verified against the bytes.
    encoded = query.encode("utf-8")
    lnames = table["lname"]
    candidates = np.flatnonzero(table["lname_crc"] == _crc(encoded))
    rows = np.array([row for row in candidates
                     if lnames.raw(int(row)) == encoded],
                    dtype=np.int64)

    alternates = _alternate_index().get(query)
    if alternates:
        rows = np.union1d(rows, np.asarray(alternates, dtype=np.int64))
    if rows.size == 0:
        # Prefix. The head key holds the first eight bytes of every name
        # as an integer, so a prefix becomes one vectorised range test
        # instead of five million startswith() calls on strings that have
        # to be built first.
        low, high = _head_range(encoded)
        heads = table["lname_head"]
        candidates = np.flatnonzero((heads >= low) & (heads <= high))
        rows = np.array(
            [row for row in candidates
             if lnames.raw(int(row)).startswith(encoded)],
            dtype=np.int64)
    if rows.size == 0:
        # Substring, the last resort. One pass over the byte buffer with
        # bytes.find, which runs at C speed, and the offsets turn a
        # position in the buffer back into a row.
        rows = np.array(_substring_rows(lnames, encoded), dtype=np.int64)
    if rows.size == 0:
        return []

    rows = rows[np.argsort(-table["pop"][rows])][:limit]
    return [_build(table, int(row)) for row in rows]


# ---------------------------------------------------------------- scale

# Which places belong at which step size? At 500 km you do not want
# hamlets, at 1 km you do. This is the cartographic generalisation
# question: what level of detail fits this scale.
MIN_POP_BY_STEP = {
    250: 0,
    500: 0,
    1_000: 0,
    5_000: 0,
    10_000: 500,
    25_000: 2_000,
    50_000: 5_000,
    100_000: 20_000,
    250_000: 50_000,
    500_000: 200_000,
    1_000_000: 500_000,
}


def min_pop_for_step(step_m: float) -> int:
    """Population threshold that belongs to this step size."""
    threshold = 0
    for step in sorted(MIN_POP_BY_STEP):
        if step_m >= step:
            threshold = MIN_POP_BY_STEP[step]
    return threshold
