"""Which landmark types are worth adding? Count what is on disk."""
import collections
import time

from accessibleatlas.paths import DATA_DIR

CANDIDATES = {
    "relief": {
        "T.MT": "mountain", "T.PK": "peak", "T.VLC": "volcano",
        "T.PASS": "pass", "T.CAPE": "cape", "T.VAL": "valley",
        "T.GLCR": "glacier", "T.DSRT": "desert", "T.CLF": "cliff",
    },
    "energy and industry": {
        "S.PSN": "nuclear power station", "S.PS": "power station",
        "S.PSH": "hydroelectric station", "S.DAM": "dam",
        "S.MN": "mine", "S.MNQ": "quarry", "L.OILF": "oil field",
        "S.OILW": "oil well", "S.PMPO": "oil pumping station",
        "S.PIPE": "pipeline (if it exists)", "S.WTRW": "waterworks",
    },
    "transport": {
        "S.AIRP": "airport", "S.RSTN": "railway station",
        "S.MTRO": "metro station", "H.HBR": "harbour",
        "S.BDG": "bridge", "S.TNL": "tunnel", "S.LTHSE": "lighthouse",
    },
    "human landmarks": {
        "S.CSTL": "castle", "S.RUIN": "ruin", "S.MNMT": "monument",
        "S.TOWR": "tower", "S.MUS": "museum", "S.UNIV": "university",
        "S.STDM": "stadium", "S.MSTY": "monastery", "S.OBS": "observatory",
    },
    "land cover": {
        "L.PRK": "park", "L.RESN": "nature reserve",
        "V.FRST": "forest", "L.MLTY": "military area",
        "H.SWMP": "swamp", "T.ISL": "island",
    },
}

wanted = {code for group in CANDIDATES.values() for code in group}
counts: collections.Counter = collections.Counter()

start = time.perf_counter()
with (DATA_DIR / "allCountries.txt").open(encoding="utf-8",
                                          errors="replace") as handle:
    for line in handle:
        parts = line.split("\t")
        if len(parts) < 8:
            continue
        key = f"{parts[6]}.{parts[7]}"
        if key in wanted:
            counts[key] += 1
print(f"gescand in {time.perf_counter() - start:.0f} s")

for group, codes in CANDIDATES.items():
    print(f"\n{group}")
    for code, label in sorted(codes.items(),
                              key=lambda kv: -counts.get(kv[0], 0)):
        print(f"  {code:<8} {counts.get(code, 0):>9,}  {label}")
