"""Navigation helpers on top of the core layer.

Four things that make exploring practical:

    history      where you have been, and getting back
    bookmarks    remembering places under your own name
    look         what lies in direction X, without walking there
    area         what is within this radius

"Getting back" matters more than it sounds: without it you lose a place
the moment you walk away from it, and you explore less boldly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from accessibleatlas.core import geo
from accessibleatlas.paths import BOOKMARKS_FILE


@dataclass
class Position:
    lat: float
    lon: float
    label: str = ""

    def __str__(self) -> str:
        return self.label or f"{self.lat:.4f}, {self.lon:.4f}"


# -------------------------------------------------------------- history

class History:
    """Where you have been. Supports back and forward.

    Moving clears the forward branch, the way a browser does.
    """

    def __init__(self, maximum: int = 500) -> None:
        self._points: list[Position] = []
        self._index = -1
        self._maximum = maximum

    def visit(self, lat: float, lon: float, label: str = "") -> None:
        if self._index < len(self._points) - 1:
            del self._points[self._index + 1:]
        self._points.append(Position(lat, lon, label))
        if len(self._points) > self._maximum:
            self._points.pop(0)
        self._index = len(self._points) - 1

    def back(self) -> Position | None:
        if self._index <= 0:
            return None
        self._index -= 1
        return self._points[self._index]

    def forward(self) -> Position | None:
        if self._index >= len(self._points) - 1:
            return None
        self._index += 1
        return self._points[self._index]

    def current(self) -> Position | None:
        if 0 <= self._index < len(self._points):
            return self._points[self._index]
        return None

    def recent(self, n: int = 10) -> list[Position]:
        """Last n visited places, newest first."""
        start = max(0, self._index - n + 1)
        return list(reversed(self._points[start:self._index + 1]))

    def __len__(self) -> int:
        return len(self._points)


# ------------------------------------------------------------ bookmarks

class Bookmarks:
    """Remember places under your own name. Persists across sessions."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or BOOKMARKS_FILE
        self._data: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text())
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False))

    def set(self, name: str, lat: float, lon: float,
            note: str = "") -> None:
        self._data[name.lower()] = {
            "name": name, "lat": lat, "lon": lon, "note": note}
        self.save()

    def get(self, name: str) -> Position | None:
        entry = self._data.get(name.lower())
        if not entry:
            for key, value in self._data.items():
                if key.startswith(name.lower()):
                    entry = value
                    break
        if not entry:
            return None
        return Position(entry["lat"], entry["lon"], entry["name"])

    def remove(self, name: str) -> bool:
        if name.lower() in self._data:
            del self._data[name.lower()]
            self.save()
            return True
        return False

    def all(self) -> list[Position]:
        return [Position(e["lat"], e["lon"], e["name"])
                for e in self._data.values()]

    def __len__(self) -> int:
        return len(self._data)


# ----------------------------------------------------------------- look

@dataclass
class Observation:
    """Something you encounter when looking in a direction."""

    distance_m: float
    kind: str
    detail: str = ""


SIGNIFICANT_CLIMB_M = 250


def look(lat: float, lon: float, azimuth: float, up_to_m: float,
         steps: int = 40) -> list[Observation]:
    """What you encounter going this way, without walking there.

    Walks a line and reports transitions: new country, new region,
    coast, and notable elevation changes. This is the difference between
    feeling your way step by step and hearing in one go what lies ahead.
    """
    from accessibleatlas.data import elevation as elev

    observations: list[Observation] = []
    previous_country: str | None = None
    previous_region: str | None = None
    previous_elevation: float | None = None
    first = True

    for i in range(steps + 1):
        distance = up_to_m * i / steps
        point_lat, point_lon = geo.move(lat, lon, azimuth, distance)
        described = geo.describe(
            point_lat, point_lon, n_places=0, want_elevation=False,
            want_border=False)
        height = elev.get(point_lat, point_lon).value
        country = described.country

        if first:
            previous_country = country
            previous_region = described.admin1
            previous_elevation = height
            first = False
            continue

        if country != previous_country:
            if country is None:
                observations.append(Observation(
                    distance, "coast", f"{previous_country} ends"))
            elif previous_country is None:
                observations.append(Observation(
                    distance, "coast", f"reaching {country}"))
            else:
                observations.append(Observation(
                    distance, "border",
                    f"{previous_country} into {country}"))
            previous_country = country
            previous_region = described.admin1

        elif described.admin1 != previous_region and described.admin1:
            observations.append(Observation(
                distance, "region", str(described.admin1)))
            previous_region = described.admin1

        if height is not None and previous_elevation is not None:
            change = height - previous_elevation
            if abs(change) >= SIGNIFICANT_CLIMB_M:
                verb = "climbing" if change > 0 else "dropping"
                observations.append(Observation(
                    distance, "relief", f"{verb} to {int(height)} metres"))
                previous_elevation = height
        elif height is not None:
            previous_elevation = height

    return observations


# ----------------------------------------------------------------- area

def places_within(lat: float, lon: float, radius_km: float,
                  min_pop: int = 0, limit: int = 20) -> list:
    """All places within a radius, largest first.

    Answers questions like: which towns are in this region.
    """
    from accessibleatlas.data import places as pl

    found = pl.near(lat, lon, n=limit * 5, min_pop=min_pop, dedup=True)
    if not found:
        return []
    inside = [p for p in found if p.distance_m <= radius_km * 1000]
    inside.sort(key=lambda p: -(p.population or 0))
    return inside[:limit]


def distance_between(lat1: float, lon1: float, lat2: float, lon2: float
                     ) -> dict:
    """Distance and direction between two points, both ways."""
    there = geo.bearing_to(lat1, lon1, lat2, lon2)
    back = geo.bearing_to(lat2, lon2, lat1, lon1)
    return {
        "distance_m": there.distance_m,
        "compass_there": there.compass,
        "azimuth_there": there.azimuth_deg,
        "compass_back": back.compass,
        "azimuth_back": back.azimuth_deg,
    }


def distance_to_place(lat: float, lon: float, name: str) -> dict | None:
    """How far is it from here to a named place?"""
    hits = geo.find_place(name, limit=1)
    if not hits:
        return None
    hit = hits[0]
    result = distance_between(lat, lon, hit.lat, hit.lon)
    result["name"] = hit.name
    result["country"] = hit.detail
    return result


# ----------------------------------------------------------- directions

# Eight compass points rather than four: to feel out a shape you want
# the diagonals too.
DIRECTIONS = {
    "n": (0.0, "north"),
    "ne": (45.0, "northeast"),
    "e": (90.0, "east"),
    "se": (135.0, "southeast"),
    "s": (180.0, "south"),
    "sw": (225.0, "southwest"),
    "w": (270.0, "west"),
    "nw": (315.0, "northwest"),
}


def direction_name(azimuth: float) -> str:
    """Azimuth to a speakable name."""
    for degrees, name in DIRECTIONS.values():
        if abs((azimuth - degrees + 180) % 360 - 180) < 1:
            return name
    return f"{int(azimuth)} degrees"
