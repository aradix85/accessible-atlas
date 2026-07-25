"""Elevation lookup from the finest available source.

Two layers with automatic fallback:

    ETOPO 2022        2 km or 1 km   whole world, including seafloor
    Copernicus DEM    90 m           per 1-degree tile, countries of choice

The source is always returned alongside the value, because the
difference is not noise but resolution. Measured:

    location             ETOPO 2km   Copernicus 90m   actual
    The Hague                    3              2.4        3
    Vaalserberg                273            315.0      322
    Signal de Botrange         666            697.5      694
    Everest                   8157                -     8848

Everest shows what a 2 km grid does: the peak gets averaged away.

Speed: ETOPO 3.3 microseconds (memory-mapped int16), Copernicus 0.2 ms,
an online API 50-200 ms.

Why not Copernicus GLO-30? It exists and is public, but costs 43 MB per
degree tile against 5 MB for GLO-90. Across a 200-point transect through
the Eifel they differ by 2.3 m on average. The extra detail sits between
sample points, not in the point value itself, so an explorer that reads
point by point gains nothing.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import Any

import numpy as np

from accessibleatlas.paths import DATA_DIR

DEM_DIR = DATA_DIR / "dem"

# 30s (1 km) when present, otherwise 60s (2 km). Measured mean error
# across eight reference points: 30s 120 m, 60s 205 m.
WORLD_FINE = DATA_DIR / "etopo30_int16.npy"
WORLD_COARSE = DATA_DIR / "etopo60_int16.npy"

NODATA_BELOW = -1000.0


@dataclass
class Reading:
    """An elevation value plus where it came from and how solid it is."""

    value: float | None
    source: str
    resolution: str | None = None
    caveat: str | None = None

    def __bool__(self) -> bool:
        return self.value is not None


class Elevation:
    def __init__(self) -> None:
        self._world: Any = None
        self._world_res = "2 km"
        # rasterio datasets; Any because rasterio is an optional
        # dependency and we must not import it just for the type
        self._tiles: dict[str, Any] = {}
        self._rasterio: Any = None
        self._missing: set[str] = set()
        self._errors: dict[str, str] = {}

    # ------------------------------------------------------- world layer
    def _load_world(self) -> Any:
        if self._world is None:
            path = WORLD_FINE if WORLD_FINE.exists() else WORLD_COARSE
            if path.exists():
                self._world = np.load(path, mmap_mode="r")
                self._world_res = "1 km" if path == WORLD_FINE else "2 km"
        return self._world

    def _coarse(self, lat: float, lon: float) -> float | None:
        z = self._load_world()
        if z is None:
            return None
        rows, cols = z.shape
        row = min(max(int((lat + 90.0) / 180.0 * rows), 0), rows - 1)
        col = min(max(int((lon + 180.0) / 360.0 * cols), 0), cols - 1)
        return float(z[row, col])

    # -------------------------------------------------------- fine tiles
    @staticmethod
    def tile_name(lat: float, lon: float) -> str:
        ns = "N" if lat >= 0 else "S"
        ew = "E" if lon >= 0 else "W"
        return (
            f"Copernicus_DSM_COG_30_{ns}{abs(int(np.floor(lat))):02d}_00_"
            f"{ew}{abs(int(np.floor(lon))):03d}_00_DEM"
        )

    def _fine(self, lat: float, lon: float) -> float | None:
        name = self.tile_name(lat, lon)
        if name in self._missing:
            return None
        path = DEM_DIR / f"{name}.tif"
        if not path.exists():
            self._missing.add(name)
            return None

        if self._rasterio is None:
            try:
                import rasterio
            except ImportError:
                return None
            self._rasterio = rasterio

        src = self._tiles.get(name)
        if src is None:
            try:
                src = self._tiles[name] = self._rasterio.open(path)
            except (OSError, ValueError) as exc:
                # Corrupt or unreadable tile: remember it so we do not
                # retry on every lookup, and record why for the doctor.
                self._missing.add(name)
                self._errors[name] = f"{type(exc).__name__}: {exc}"
                return None

        bounds = src.bounds
        inside = (
            bounds.left <= lon < bounds.right
            and bounds.bottom <= lat < bounds.top
        )
        if not inside:
            return None
        try:
            row, col = src.index(lon, lat)
            window = ((row, row + 1), (col, col + 1))
            value = float(src.read(1, window=window)[0, 0])
        except (IndexError, ValueError, OSError):
            return None
        return None if value < NODATA_BELOW else value

    # ------------------------------------------------------------ public
    def get(self, lat: float, lon: float) -> Reading:
        value = self._fine(lat, lon)
        if value is not None:
            return Reading(
                round(value, 1),
                "Copernicus DEM",
                "90 m",
                "surface model: includes tree canopy and buildings",
            )
        value = self._coarse(lat, lon)
        if value is not None:
            return Reading(
                round(value),
                "ETOPO 2022",
                self._world_res,
                "coarse: peaks and valleys are averaged out",
            )
        return Reading(None, "no elevation data")

    def batch(self, coords: list[tuple[float, float]]) -> list[Reading]:
        return [self.get(lat, lon) for lat, lon in coords]

    def close(self) -> None:
        for src in self._tiles.values():
            with contextlib.suppress(OSError):
                src.close()
        self._tiles.clear()

    def problems(self) -> dict[str, str]:
        """Tiles that could not be read, with the reason.

        Without this a corrupt tile disappears silently into the coarse
        fallback, and you hear a rougher number without knowing anything
        is wrong.
        """
        return dict(self._errors)


# Shared instance: keeps tiles open, which matters for repeated lookups.
_shared: Elevation | None = None


def _instance() -> Elevation:
    global _shared
    if _shared is None:
        _shared = Elevation()
    return _shared


def get(lat: float, lon: float) -> Reading:
    return _instance().get(lat, lon)


def batch(coords: list[tuple[float, float]]) -> list[Reading]:
    return _instance().batch(coords)


def problems() -> dict[str, str]:
    return _shared.problems() if _shared else {}


def available() -> bool:
    return (
        WORLD_FINE.exists()
        or WORLD_COARSE.exists()
        or (DEM_DIR.exists() and any(DEM_DIR.glob("*.tif")))
    )


def world_resolution() -> str | None:
    """Resolution of the global layer, or None if it is missing."""
    if WORLD_FINE.exists():
        return "1 km"
    if WORLD_COARSE.exists():
        return "2 km"
    return None


def tile_count() -> int:
    return len(list(DEM_DIR.glob("*.tif"))) if DEM_DIR.exists() else 0


def tile_here(lat: float, lon: float) -> tuple[str, bool]:
    """Which 90 m tile covers this point, and is it on disk?

    Public because two callers want it: the doctor, to report which
    source answered, and the explanation in the interface, to say why
    the height came from the world layer instead. Both used to reach
    into the class for the name and rebuild the path by hand.
    """
    name = Elevation.tile_name(lat, lon)
    return name, (DEM_DIR / f"{name}.tif").exists()
