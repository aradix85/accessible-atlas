"""Try out the new transect: what lies between two places."""
from accessibleatlas.core import geo
from accessibleatlas.data import places
from accessibleatlas.ui import phrasing

PAIRS = [
    ("Den Haag", "Terschelling"),
    ("Amsterdam", "Berlin"),
    ("Rotterdam", "Basel"),
    ("Nairobi", "Cape Town"),
]

for origin, destination in PAIRS:
    a = places.search(origin, 1)
    b = places.search(destination, 1)
    if not a or not b:
        print(f"{origin} -> {destination}: niet gevonden")
        continue
    result = geo.transect(a[0].lat, a[0].lon, b[0].lat, b[0].lon)
    print()
    for line in phrasing.block_transect(result, a[0].name, b[0].name):
        print(line)
