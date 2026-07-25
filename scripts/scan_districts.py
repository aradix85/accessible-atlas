"""How much district-level detail is sitting unused in the dump?"""
import collections
import time

from accessibleatlas.paths import DATA_DIR

WANTED = {"PPLX": "section of a place (district, neighbourhood)",
          "PPL": "ordinary place", "PPLA": "regional seat",
          "PPLC": "capital", "PPLL": "hamlet",
          "AIRP": "airport", "HBR": "harbour", "RSTN": "railway station"}

counts: collections.Counter = collections.Counter()
per_country: collections.Counter = collections.Counter()

start = time.perf_counter()
with (DATA_DIR / "allCountries.txt").open(encoding="utf-8",
                                          errors="replace") as handle:
    for line in handle:
        parts = line.split("\t")
        if len(parts) < 9:
            continue
        code = parts[7]
        if code in WANTED:
            counts[code] += 1
            if code == "PPLX":
                per_country[parts[8]] += 1
print(f"gescand in {time.perf_counter() - start:.0f} s\n")

for code, label in WANTED.items():
    print(f"  {code:<6} {counts.get(code, 0):>9,}  {label}")

print("\nPPLX per land, grootste tien:")
for country, count in per_country.most_common(10):
    print(f"  {country}  {count:>8,}")
print(f"  NL      {per_country.get('NL', 0):>8,}")
