"""What is actually sitting in the GeoNames dump, by feature type.

Scans allCountries.txt once and counts. Nothing is downloaded.
"""
import collections
import time

from accessibleatlas.paths import DATA_DIR

SOURCE = DATA_DIR / "allCountries.txt"

# The codes worth knowing about for an atlas, grouped by the question
# they would let the tool answer.
INTERESTING = {
    "S.AIRP": "airport",
    "S.AIRF": "airfield",
    "S.PRT": "port",
    "H.HBR": "harbour",
    "S.RSTN": "railway station",
    "S.MTRO": "metro station",
    "S.BUSTN": "bus station",
    "R.RR": "railway line",
    "R.RD": "road",
    "R.RJCT": "railway junction",
    "H.CNL": "canal",
    "H.STM": "stream",
    "H.LK": "lake",
    "T.ISL": "island",
    "T.MT": "mountain",
    "T.PK": "peak",
    "T.PASS": "mountain pass",
    "T.CAPE": "cape",
    "T.VAL": "valley",
    "L.PRK": "park",
    "S.DAM": "dam",
    "S.BDG": "bridge",
    "S.LTHSE": "lighthouse",
}

by_class: collections.Counter = collections.Counter()
by_code: collections.Counter = collections.Counter()

start = time.perf_counter()
with SOURCE.open(encoding="utf-8", errors="replace") as handle:
    for line in handle:
        parts = line.split("\t")
        if len(parts) < 8:
            continue
        by_class[parts[6]] += 1
        by_code[f"{parts[6]}.{parts[7]}"] += 1
elapsed = time.perf_counter() - start

total = sum(by_class.values())
print(f"{total:,} records gescand in {elapsed:.0f} s\n")

CLASS_NAMES = {
    "A": "administratief gebied", "H": "water", "L": "gebieden/parken",
    "P": "nederzettingen", "R": "weg en spoor", "S": "gebouwen/voorzieningen",
    "T": "reliëf en eilanden", "U": "onderzees", "V": "vegetatie",
}
print("per klasse")
for code, count in by_class.most_common():
    print(f"  {code}  {count:>10,}  {CLASS_NAMES.get(code, '?')}")

print("\nbruikbaar voor infrastructuur en landschap")
for code, label in INTERESTING.items():
    print(f"  {code:<8} {by_code.get(code, 0):>10,}  {label}")
