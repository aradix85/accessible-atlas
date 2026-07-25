"""Presentation layer: turning data into text.

Every choice about WHAT you say and HOW SHORT lives here. The core layer
knows nothing about this. Expect to rewrite this file often; that is the
point of keeping it separate.

Design principle: while moving you hear ONE line. Details are something
you ask for. A screen reader reads serially, so every superfluous
sentence costs time.
"""

from __future__ import annotations

import itertools

from accessibleatlas.core.geo import NearbyPlace, PointDescription

# A braille display is typically 40 or 80 cells. Movement lines should
# fit without scrolling.
BRIEF_LINE_LIMIT = 120


# -------------------------------------------------------------- numbers

def format_distance(metres: float) -> str:
    """Distance in the unit that fits the scale."""
    km = metres / 1000
    if km < 1:
        return f"{round(metres / 10) * 10} metres"
    if km < 10:
        return f"{km:.1f} kilometres"
    return f"{round(km)} kilometres"


def format_elevation(metres: float | None) -> str:
    if metres is None:
        return "elevation unknown"
    whole = round(metres)
    # In the Netherlands you hear this constantly, so the singular is
    # worth getting right.
    unit = "metre" if abs(whole) == 1 else "metres"
    if metres <= 0:
        return f"{whole} {unit}, at or below sea level"
    return f"{whole} {unit}"


def format_population(count: int | None) -> str:
    if not count:
        return ""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f} million"
    if count >= 1000:
        return f"{round(count / 1000)} thousand"
    return str(count)


COMPASS_16 = [
    "north", "north-northeast", "northeast", "east-northeast",
    "east", "east-southeast", "southeast", "south-southeast",
    "south", "south-southwest", "southwest", "west-southwest",
    "west", "west-northwest", "northwest", "north-northwest",
]


def format_direction(azimuth_deg: float) -> str:
    """A bearing in words, for a route rather than a single step."""
    index = int((azimuth_deg % 360) / 22.5 + 0.5) % 16
    return COMPASS_16[index]


def format_coordinate(value: float, is_latitude: bool) -> str:
    if is_latitude:
        hemisphere = "north" if value >= 0 else "south"
    else:
        hemisphere = "east" if value >= 0 else "west"
    return f"{abs(value):.3f} degrees {hemisphere}"


# ---------------------------------------------------------------- lines

def line_brief(description: PointDescription) -> str:
    """One line, for while you are moving. As short as possible.

    Shape: <nearest place> - <where that is> - <elevation> - <water>

    The place name leads because it is the most specific thing and the
    one you are listening for. The region behind it answers "and where
    is that" for a name you do not recognise, which is the question you
    only have when the name did not already tell you.
    """
    parts: list[str] = []

    if description.nearest_places:
        place = description.nearest_places[0]
        if place.bearing.distance_m < 2000:
            # you are practically on top of it; a direction is meaningless
            parts.append(f"in {place.name}")
        else:
            parts.append(
                f"{place.name} "
                f"{format_distance(place.bearing.distance_m)} "
                f"{place.bearing.compass}")

    if description.is_water:
        # "sea" only earns its place when nothing below names the water.
        # Otherwise you hear "sea - in the Waddenzee", which says the
        # same thing twice and the vaguer half comes first.
        named = bool(description.water_features
                     and description.water_features[0].contains)
        if not named:
            parts.append("sea")
        # At sea the useful fact is where the edge is. A settlement 180 km
        # off tells you nothing; the coast bearing tells you which way
        # land lies, which is the only thing that orients you out there.
        border = description.nearest_border
        if border is not None and border.is_coast:
            parts.append(f"coast {format_distance(border.bearing.distance_m)} "
                         f"{border.bearing.compass}")
    else:
        where = description.admin1 or description.country or "unknown area"
        if description.admin1 and description.country:
            where = f"{description.admin1}, {description.country}"
        parts.append(where)

    if description.elevation_m is not None and not description.is_water:
        parts.append(format_elevation(description.elevation_m))

    if description.water_features:
        water = description.water_features[0]
        if water.contains:
            parts.append(f"in the {water.name}")
        elif water.distance_m < 25_000:
            parts.append(f"{water.name} "
                         f"{format_distance(water.distance_m)} "
                         f"{water.compass}")

    if description.disputed:
        parts.append("disputed territory")

    return " - ".join(parts)


def line_place(place: NearbyPlace) -> str:
    population = format_population(place.population)
    suffix = f", {population} inhabitants" if population else ""
    return (f"{place.name}, "
            f"{format_distance(place.bearing.distance_m)} "
            f"{place.bearing.compass}{suffix}")



def line_change(previous: PointDescription,
                current: PointDescription) -> str:
    """What changed since the last position. For while you are moving.

    A sighted reader gets continuity for nothing: the map stays put and
    the dot moves. Read aloud, every step repeats the whole line and you
    have to work out the difference yourself, which is the same effort
    again on top of listening.

    So only the changes are said, and silence about a thing means it did
    not change. That is a convention to learn, so anything that changed
    is always named in full, and Ctrl+Space or the full description give
    the complete picture whenever the thread is lost.
    """
    parts: list[str] = []

    def place_of(description: PointDescription) -> str | None:
        if not description.nearest_places:
            return None
        return description.nearest_places[0].name

    if place_of(current) != place_of(previous) and current.nearest_places:
        place = current.nearest_places[0]
        if place.bearing.distance_m < 2000:
            parts.append(f"in {place.name}")
        else:
            parts.append(f"{place.name} "
                         f"{format_distance(place.bearing.distance_m)} "
                         f"{place.bearing.compass}")

    if current.is_water != previous.is_water:
        parts.append("at sea" if current.is_water else "back on land")

    region_now = (f"{current.admin1}, {current.country}"
                  if current.admin1 and current.country
                  else current.admin1 or current.country)
    region_was = (f"{previous.admin1}, {previous.country}"
                  if previous.admin1 and previous.country
                  else previous.admin1 or previous.country)
    if region_now != region_was and region_now:
        parts.append(region_now)

    if (current.elevation_m is not None
            and previous.elevation_m is not None
            and round(current.elevation_m) != round(previous.elevation_m)
            and not current.is_water):
        parts.append(format_elevation(current.elevation_m))

    water_now = (current.water_features[0].name
                 if current.water_features else None)
    water_was = (previous.water_features[0].name
                 if previous.water_features else None)
    if water_now != water_was and current.water_features:
        water = current.water_features[0]
        if water.contains:
            parts.append(f"in the {water.name}")
        elif water.distance_m < 25_000:
            parts.append(f"{water.name} "
                         f"{format_distance(water.distance_m)} "
                         f"{water.compass}")

    if not parts:
        # Nothing to report is worse than repeating: you would not know
        # whether the key did anything at all.
        return line_brief(current)
    return " - ".join(parts)

def block_coverage(thin_regions: set[str], countries: set[str],
                   have_transport: set[str]) -> list[str]:
    """Which visited areas lacked fine data, and how to get it.

    A report rather than an automatic download. Fetching on arrival would
    make one keypress cost 3 ms and the next twenty minutes, because
    crossing a border starts a gigabyte transfer, and with a screen reader
    a silence of seconds is indistinguishable from a program that has
    stopped. It would also not work on a train, which is when an atlas
    gets opened. So the areas are remembered and you choose the moment.
    """
    if not thin_regions:
        return ["Everywhere you have been had fine elevation."]

    lines = [(f"Coarse elevation only in {len(thin_regions)} "
              f"area(s) you visited:")]
    lines.extend(f"  {region}" for region in sorted(thin_regions))

    ordered = sorted(countries)
    if ordered:
        names = " ".join(f'"{country}"' for country in ordered)
        lines.append("Fine elevation, 90 m:")
        lines.append(f"  python scripts/fetch_data.py --dem {names}")
    missing = [c for c in ordered if c.lower() not in have_transport]
    if missing:
        slugs = " ".join(f"europe/{c.lower()}" for c in missing)
        lines.append("Roads and railways:")
        lines.append(f"  python scripts/fetch_data.py --osm {slugs}")
        lines.append("  Outside Europe the region path differs; see "
                     "download.geofabrik.de.")
    return lines


def block_full(description: PointDescription) -> list[str]:
    """Full description, line by line. For the enter key.

    Returned as separate lines so a braille display can step through
    them one at a time rather than receiving one long paragraph.
    """
    lines: list[str] = []

    if description.is_water:
        lines.append("On open water.")
    else:
        # The containment path, largest first. This is the one thing text
        # does better than a map: on paper you read nesting off shapes,
        # here it is a path, and a path is a shape a linear reader can
        # actually hold.
        trail = [part for part in (
            description.continent, description.country,
            description.admin1, description.admin2,
            description.inside_town or (
                description.nearest_places[0].name
                if description.nearest_places
                and description.nearest_places[0].bearing.distance_m < 2000
                else None),
        ) if part]
        if len(trail) > 1:
            lines.append(" > ".join(trail))
        if description.country:
            lines.append(f"Country: {description.country}")
        if description.admin1:
            kind = (f" ({description.admin1_type})"
                    if description.admin1_type else "")
            where_within = ""
            if description.admin1_bearing:
                where_within = (
                    f", in the {description.admin1_bearing.compass} of it")
            lines.append(
                f"Region: {description.admin1}{kind}{where_within}")
        if description.memberships:
            # A separate line, not part of the path above: these are
            # memberships, not places you are inside.
            lines.append("Member of: "
                         + ", ".join(description.memberships))

    if description.disputed:
        lines.append(f"Disputed territory: {description.disputed.name}")
        if description.disputed.note:
            lines.append(f"  Status: {description.disputed.note}")
        lines.append("  Note: the base map picks a side here. Other "
                     "sources may show this differently.")

    lines.append(f"Elevation: {format_elevation(description.elevation_m)}")
    if description.elevation_source and description.elevation_resolution:
        lines.append(f"  Source: {description.elevation_source}, "
                     f"resolution {description.elevation_resolution}")

    if description.islands:
        here = description.islands[0]
        if here.distance_m < 3000:
            lines.append(f"Island: {here.name}")
            others = description.islands[1:]
        else:
            others = description.islands
        if others:
            lines.append("Islands around you:")
            lines.extend(
                f"  {island.name}, "
                f"{format_distance(island.distance_m)} "
                f"to the {island.compass}"
                for island in others)

    if description.districts:
        where = description.inside_town or "here"
        lines.append(f"Districts of {where}:")
        lines.extend(
            f"  {part.name}, "
            f"{format_distance(part.distance_m)} "
            f"to the {part.compass}"
            for part in description.districts)

    if description.landmarks:
        lines.append("Landmarks:")
        lines.extend(
            f"  {mark.name} ({mark.label}), "
            f"{format_distance(mark.distance_m)} "
            f"to the {mark.compass}"
            for mark in description.landmarks)

    if description.ways:
        lines.append("Roads and railways:")
        lines.extend(
            f"  {way.name} ({way.label}), "
            f"{format_distance(way.distance_m)} "
            f"to the {way.compass}"
            for way in description.ways)

    if description.nearest_border:
        border = description.nearest_border
        distance = format_distance(border.bearing.distance_m)
        if border.is_coast:
            whose = f" of {border.neighbour}" if border.neighbour else ""
            lines.append(f"Coast{whose}: {distance} to the "
                         f"{border.bearing.compass}")
        else:
            lines.append(f"Border with {border.neighbour}: {distance} "
                         f"to the {border.bearing.compass}")

    if description.water_features:
        lines.append("Water:")
        for water in description.water_features:
            if water.contains:
                lines.append(f"  {water.name} ({water.kind}), you are in it")
            else:
                lines.append(f"  {water.name} ({water.kind}), "
                             f"{format_distance(water.distance_m)} to the "
                             f"{water.compass}")

    if description.nearest_places:
        source = (f" (source: {description.places_source})"
                  if description.places_source else "")
        lines.append(f"Nearest places{source}:")
        lines.extend("  " + line_place(p)
                     for p in description.nearest_places)

    # Coordinates last, not first. They answer a question you rarely
    # have: you need them to come back to a spot, to pass it on, or to
    # check another source. Precision is not the same as wanted, and
    # ordering by precision put the least-asked line at the top.
    lines.append(
        "Position: "
        f"{format_coordinate(description.lat, True)}, "
        f"{format_coordinate(description.lon, False)}")

    if description.coverage_warning:
        lines.append(description.coverage_warning)

    lines.extend(f"Note: {note}" for note in description.notes)
    return lines


# -------------------------------------------------------------- profile

FLAT_THRESHOLD_M = 50
ROUGH_THRESHOLD_M = 200
HILLY_THRESHOLD_M = 60


def block_profile(profile: list[tuple[float, float, float | None]],
                  direction: str) -> list[str]:
    """Describe an elevation profile in words."""
    valid = [(i, e) for i, (_, _, e) in enumerate(profile) if e is not None]
    if not valid:
        return ["No elevation data available."]

    elevations = [e for _, e in valid]
    lowest, highest = min(elevations), max(elevations)
    peak_index = max(valid, key=lambda item: item[1])[0]
    fraction = peak_index / (len(profile) - 1)

    lines = [
        (f"Profile to the {direction}: from "
         f"{format_elevation(elevations[0])} to "
         f"{format_elevation(elevations[-1])}."),
        (f"Lowest {format_elevation(lowest)}, "
         f"highest {format_elevation(highest)}."),
    ]

    if highest - lowest < FLAT_THRESHOLD_M:
        lines.append("Essentially flat.")
    else:
        if fraction < 0.25:
            where = "near the start"
        elif fraction > 0.75:
            where = "near the end"
        else:
            where = "halfway along"
        lines.append(f"The high point sits {where}.")

    differences = [abs(b - a) for a, b in itertools.pairwise(elevations)]
    average = sum(differences) / len(differences) if differences else 0
    if average > ROUGH_THRESHOLD_M:
        lines.append("Strongly varied relief.")
    elif average > HILLY_THRESHOLD_M:
        lines.append("Hilly.")

    return lines


def block_transect(result: dict, origin: str, destination: str
                   ) -> list[str]:
    """What lies between two places, as a sequence.

    Ordered by distance from the start rather than grouped by type: the
    point is the journey, and a reader who cannot see the line needs the
    things to arrive in the order they would be met.
    """
    total = result["distance_m"]
    lines = [(f"{origin} to {destination}: {format_distance(total)} "
              f"{format_direction(result['azimuth_deg'])}.")]

    countries = result.get("countries") or []
    names = [entry["name"] for entry in countries]
    # Distinct countries, keeping the order you meet them. Listing every
    # segment gives "Netherlands, open water, Netherlands", which is
    # accurate and unreadable; the water is worth its own sentence.
    land = list(dict.fromkeys(n for n in names if n != "open water"))
    if len(land) > 1:
        lines.append(f"Crosses {len(land)} countries: {', '.join(land)}.")
    elif land:
        lines.append(f"Stays within {land[0]}.")
    at_sea = names.count("open water")
    if at_sea == 1:
        lines.append("Crosses open water.")
    elif at_sea > 1:
        lines.append(f"Crosses open water {at_sea} times.")

    events: list[tuple[float, str]] = []
    for entry in countries[1:]:
        events.append((entry["at_m"], f"into {entry['name']}"))
    for entry in result.get("water") or []:
        events.append((entry["at_m"], f"{entry['name']} ({entry['kind']})"))
    for entry in result.get("ways") or []:
        events.append((entry["at_m"],
                       f"crosses {entry['name']} ({entry['kind']})"))

    relief = result.get("relief") or {}
    if relief and relief.get("high_m") is not None:
        spread = relief["high_m"] - relief["low_m"]
        if spread >= FLAT_THRESHOLD_M:
            events.append((
                relief["high_at_m"],
                f"highest point, {format_elevation(relief['high_m'])}"))

    if events:
        lines.append("Along the way:")
        events.sort(key=lambda item: item[0])
        lines.extend(f"  {format_distance(at)}: {what}"
                     for at, what in events)

    if relief and relief.get("high_m") is not None:
        spread = relief["high_m"] - relief["low_m"]
        if spread < FLAT_THRESHOLD_M:
            lines.append("Essentially flat the whole way.")
        else:
            # Plain numbers: format_elevation appends "at or below sea
            # level", which does not belong inside a range.
            lines.append(f"Relief: {round(relief['low_m'])} to "
                         f"{round(relief['high_m'])} metres.")
    return lines


# --------------------------------------------------------------- blocks

def block_look(observations: list, direction: str,
               up_to_m: float) -> list[str]:
    """What you encounter in a direction, without walking there."""
    if not observations:
        return [(f"To the {direction} up to "
                 f"{format_distance(up_to_m)}: nothing notable.")]
    lines = [f"To the {direction}, up to {format_distance(up_to_m)}:"]
    lines.extend(
        f"  {format_distance(o.distance_m)}: {o.detail}"
        for o in observations)
    return lines


def line_distance_to(result: dict) -> str:
    """Distance to a named place."""
    return (f"{result['name']} ({result['country']}): "
            f"{format_distance(result['distance_m'])} to the "
            f"{result['compass_there']}")


def block_area(places: list, radius_km: float) -> list[str]:
    """Places within a radius, largest first."""
    if not places:
        return [f"No places within {radius_km:.0f} kilometres."]
    lines = [f"Within {radius_km:.0f} kilometres, largest first:"]
    for place in places:
        population = format_population(place.population)
        suffix = f", {population} inhabitants" if population else ""
        lines.append(f"  {place.name}, "
                     f"{format_distance(place.distance_m)} "
                     f"{place.compass}{suffix}")
    return lines


def block_history(positions: list) -> list[str]:
    if not positions:
        return ["Nowhere yet."]
    lines = ["Recently visited, newest first:"]
    lines.extend(f"  {i}. {p}" for i, p in enumerate(positions, 1))
    return lines


def block_bookmarks(positions: list) -> list[str]:
    if not positions:
        return ["No bookmarks. Set one with: m <name>"]
    lines = ["Bookmarks:"]
    lines.extend(f"  {p.label}" for p in positions)
    return lines


def block_neighbours(country: str, neighbours: list) -> list[str]:
    lines = [f"Neighbours of {country}:"]
    for neighbour in neighbours:
        lines.append(f"  {neighbour['neighbour']}: "
                     f"{format_distance(neighbour['length_m'])} of border")
    lines.append("(Natural Earth 10m; actual lengths run 10 to 20 percent "
                 "higher.)")
    return lines


# ---------------------------------------------------------- interface

# Every string a user sees lives here, including dialog prompts, so the
# interface can be reworded or translated in one place.

PROMPTS = {
    "country": ("Country name:", "Go to country"),
    "place": ("Place name:", "Go to place"),
    "distance": ("Distance to which place?", "Distance"),
    "transect": ("What lies between here and which place?",
                 "In between"),
    "radius": ("Radius in kilometres:", "Places within radius"),
    "commands": ("Choose a command:", "All commands"),
    "bookmark_name": ("Name for this spot:", "Set bookmark"),
    "bookmark_go": ("Go to bookmark:", "Bookmarks"),
    "choose_place": ("Several matches:", "Choose a place"),
    "follow_border": ("Follow the border with:", "Follow border"),
}

MESSAGES = {
    "not_a_number": "That is not a number.",
    "nothing_selected": "Nothing selected.",
    "no_location": "That observation has no location.",
    "no_earlier": "No earlier place.",
    "no_later": "No later place.",
    "no_bookmarks": "No bookmarks yet.",
    "no_borders": "No land borders from here.",
    "cleared": "Observations cleared.",
}


def country_not_found(name: str) -> str:
    return f"Country not found: {name}"


def place_not_found(name: str) -> str:
    return f"Place not found: {name}"


def going_to(name: str, detail: str | None = None) -> str:
    return f"To {name}, {detail}." if detail else f"To {name}."


def place_choice_label(name: str, detail: str | None,
                       population: int | None) -> str:
    """One line in the 'which of these places did you mean' dialog."""
    formatted = format_population(population)
    suffix = f", {formatted} inhabitants" if formatted else ""
    return f"{name}, {detail}{suffix}"


def step_status(distance_m: float) -> str:
    return f"Step {format_distance(distance_m)}"


def map_accessible_name(summary: str) -> str:
    """What a screen reader reads when focus lands on the map.

    Carries the position, so tabbing back to the map tells you where you
    are rather than announcing "text field".
    """
    return f"Map. {summary}"
