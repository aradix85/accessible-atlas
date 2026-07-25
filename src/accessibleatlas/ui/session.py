"""Exploration state, independent of any interface.

The console explorer and the GUI both need the same things: where am I,
how big is a step, where have I been, what does this spot look like.
Keeping that here means it can be tested without wxPython installed, and
means a third interface later starts from working logic rather than
copied code.

This module holds no widgets and no printing. It produces text and
leaves delivery to the caller.
"""

from __future__ import annotations

from dataclasses import dataclass

from accessibleatlas.core import geo
from accessibleatlas.core import navigate as nav
from accessibleatlas.ui import phrasing

# Step sizes in metres, fine to coarse. The two smallest are for moving
# inside a town: districts sit 500 m to 2 km apart, so a 1 km floor
# would step straight over them.
STEPS = [250, 500, 1_000, 5_000, 10_000, 25_000, 50_000, 100_000,
         250_000, 500_000, 1_000_000]
DEFAULT_STEP_INDEX = 6          # 50 km
TOWN_STEP_INDEX = 1             # 500 m, what zooming into a town uses

LOOK_MULTIPLIER = 8             # how far "look ahead" reaches, in steps
PROFILE_MULTIPLIER = 10

# Eight compass directions. The diagonals sit on the keys around WASD,
# so the layout matches the geographic direction:
#
#     q w e        northwest  north  northeast
#     a   d        west              east
#     z s c        southwest  south  southeast
MOVEMENT_KEYS = {
    "w": (0.0, "north"),
    "e": (45.0, "northeast"),
    "d": (90.0, "east"),
    "c": (135.0, "southeast"),
    "s": (180.0, "south"),
    "z": (225.0, "southwest"),
    "a": (270.0, "west"),
    "q": (315.0, "northwest"),
}


@dataclass
class Observation:
    """One thing worth saying, plus where it refers to.

    The position lets an interface offer "travel to what this line is
    about" without re-parsing the text.
    """

    text: str
    lat: float | None = None
    lon: float | None = None


class Session:
    """Everything an interface needs to track."""

    def __init__(self, lat: float = 52.0705, lon: float = 4.3007,
                 bookmarks: nav.Bookmarks | None = None) -> None:
        self.lat = lat
        self.lon = lon
        self.step_index = DEFAULT_STEP_INDEX
        self.previous_step_index: int | None = None
        self.last_azimuth = 90.0
        self.history = nav.History()
        self.bookmarks = bookmarks or nav.Bookmarks()
        # Where the world layer had to be used. Collected as you go so a
        # report can tell you what is worth fetching, instead of the tool
        # deciding to download a gigabyte the moment you cross a border.
        self.thin_regions: set[str] = set()
        self.thin_pairs: set[tuple[str, str]] = set()
        self._previous = None       # last described point, for diffs
        self._previous_at: tuple[float, float] | None = None
        self._previous_line: str | None = None
        self.history.visit(lat, lon, "start")

    # ------------------------------------------------------------ state
    @property
    def step(self) -> float:
        return STEPS[self.step_index]

    @property
    def min_pop(self) -> int:
        """Which places belong at this scale; decided in data.places."""
        from accessibleatlas.data import places
        return places.min_pop_for_step(self.step)

    def describe(self, brief: bool = True):
        from accessibleatlas.data import places, transport

        return geo.describe(
            self.lat, self.lon,
            n_places=1 if brief else 4,
            want_border=not brief,
            want_water=True,
            # Islands, districts and landmarks only in the full
            # description: the one-line summary has no room, and these
            # are things you ask about rather than need at every step.
            want_features=not brief,
            # Relief has no population to rank by, so height stands in,
            # and how high is worth naming depends on the step size.
            relief_rise_m=places.min_relief_rise_for_step(self.step),
            # Which road classes belong at this scale. At 50 km steps
            # a residential street is noise; at 250 m it is the point.
            way_classes=transport.classes_for_step(self.step),
            min_pop=self.min_pop)

    def coverage_report(self) -> list[Observation]:
        """Where you have been that has no fine data, and how to get it."""
        from accessibleatlas.data import transport

        return [Observation(line) for line in phrasing.block_coverage(
            self.thin_regions,
            {country for _, country in self.thin_pairs},
            set(transport.regions()))]

    def _note_coverage(self, described) -> None:
        """Remember a spot that had only the world elevation layer."""
        source = described.elevation_source
        if source is None or "Copernicus" in source:
            return
        if described.admin1 and described.country:
            self.thin_regions.add(f"{described.admin1}, {described.country}")
            self.thin_pairs.add((described.admin1, described.country))

    def summary(self, full: bool = False) -> str:
        """One line: where you are. Short enough for a braille display.

        While moving this reports only what changed, because repeating the
        whole line every step leaves you to work out the difference
        yourself. After a jump there is nothing to compare against, so the
        line is complete; ``full`` forces that too, for "say position".

        Asking twice about one spot gives the same answer both times. It
        has to: move() returns a summary and the interface then refreshes,
        which asks again, and a second diff against the same position
        finds no change and would fall back to the full line. The effect
        was that the shorter line never appeared at all.
        """
        here = (self.lat, self.lon)
        if not full and self._previous_line and self._previous_at == here:
            return self._previous_line

        described = self.describe(brief=True)
        self._note_coverage(described)
        if described.is_water and described.nearest_border is None:
            # On water the coast bearing is the only thing that orients
            # you, and the brief query skips borders because on land they
            # are not worth the cost at every step. Out here they are, so
            # pay for it, which happens rarely enough not to matter.
            described = geo.describe(
                self.lat, self.lon, n_places=1, want_border=True,
                want_water=True, min_pop=self.min_pop)
        if full or self._previous is None:
            line = phrasing.line_brief(described)
        else:
            line = phrasing.line_change(self._previous, described)
        self._previous = described
        self._previous_at = here
        self._previous_line = line
        return line

    def forget_previous(self) -> None:
        """Drop the comparison point, so the next line is complete.

        Called after a jump: you have not moved, you have arrived, and a
        difference against a place a thousand kilometres away means
        nothing.
        """
        self._previous = None
        self._previous_at = None
        self._previous_line = None

    def details(self) -> list[str]:
        """Full description, one entry per line."""
        return phrasing.block_full(self.describe(brief=False))

    # --------------------------------------------------------- movement
    def move(self, azimuth: float) -> str:
        self.lat, self.lon = geo.move(self.lat, self.lon, azimuth, self.step)
        self.last_azimuth = azimuth
        self.history.visit(self.lat, self.lon)
        return self.summary()

    def jump(self, lat: float, lon: float, label: str = "") -> str:
        self.lat, self.lon = lat, lon
        self.history.visit(lat, lon, label)
        self.forget_previous()
        return self.summary()

    def change_step(self, delta: int) -> str:
        new_index = max(0, min(len(STEPS) - 1, self.step_index + delta))
        if new_index == self.step_index:
            edge = "smallest" if delta < 0 else "largest"
            return f"Step size already at its {edge}."
        self.step_index = new_index
        return f"Step: {phrasing.format_distance(self.step)}"

    def back(self) -> str | None:
        """Returns the new summary, or None when there is no history."""
        position = self.history.back()
        self.forget_previous()
        if position is None:
            return None
        self.lat, self.lon = position.lat, position.lon
        return self.summary()

    def forward(self) -> str | None:
        position = self.history.forward()
        self.forget_previous()
        if position is None:
            return None
        self.lat, self.lon = position.lat, position.lon
        return self.summary()

    # ---------------------------------------------------------- looking
    def look_ahead(self) -> list[str]:
        distance = self.step * LOOK_MULTIPLIER
        name = nav.direction_name(self.last_azimuth)
        observations = nav.look(
            self.lat, self.lon, self.last_azimuth, distance, steps=40)
        return phrasing.block_look(observations, name, distance)

    def profile(self) -> list[str]:
        name = nav.direction_name(self.last_azimuth)
        data = geo.elevation_profile(
            self.lat, self.lon, self.last_azimuth,
            total_m=self.step * PROFILE_MULTIPLIER, n=50)
        return phrasing.block_profile(data, name)

    def water(self) -> list[Observation]:
        from accessibleatlas.data import water

        if not water.available():
            return [Observation("Water layers not installed.")]
        radius = max(100.0, self.step / 1000 * 2)
        found = water.water_near(self.lat, self.lon, n=5, max_km=radius)
        if not found:
            return [Observation("No water nearby.")]

        result = [Observation("Water in the area:")]
        for feature in found:
            if feature.contains:
                result.append(Observation(
                    f"{feature.name} ({feature.kind}), you are in it",
                    self.lat, self.lon))
            else:
                result.append(Observation(
                    f"{feature.name} ({feature.kind}), "
                    f"{phrasing.format_distance(feature.distance_m)} "
                    f"to the {feature.compass}",
                    feature.target_lat, feature.target_lon))
        return result

    def neighbours(self) -> list[str]:
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        if not described.country:
            return ["You are not in a country."]
        return phrasing.block_neighbours(
            described.country, geo.border_neighbours(described.country))

    def within(self, radius_km: float) -> list[Observation]:
        threshold = 0 if radius_km < 30 else self.min_pop
        found = nav.places_within(
            self.lat, self.lon, radius_km, min_pop=threshold, limit=15)
        if not found:
            return [Observation(
                f"No places within {radius_km:.0f} kilometres.")]
        result = [Observation(
            f"Within {radius_km:.0f} kilometres, largest first:")]
        for place in found:
            population = phrasing.format_population(place.population)
            suffix = f", {population} inhabitants" if population else ""
            result.append(Observation(
                f"{place.name}, "
                f"{phrasing.format_distance(place.distance_m)} "
                f"{place.compass}{suffix}",
                place.lat, place.lon))
        return result

    def transect_to(self, name: str) -> list[Observation]:
        """What lies between here and a named place.

        The third question, after "where am I" and "what is around me":
        how does this connect to that. Reading a list of places never
        assembles into a shape, so the shape is stated.
        """
        hits = self.find_places(name, limit=1)
        if not hits:
            return [Observation(phrasing.place_not_found(name))]
        target = hits[0]
        result = geo.transect(self.lat, self.lon, target.lat, target.lon)
        return [Observation(line) for line
                in phrasing.block_transect(result, self.where_am_i(),
                                           target.name)]

    def where_am_i(self) -> str:
        """A short name for the current spot, for use in a sentence.

        Not the nearest settlement: at a 50 km step that can be tens of
        kilometres away, and "Harlingen to Groningen" is wrong when you
        are standing on Terschelling. An island you are on names the spot
        better than a town across the water.
        """
        here = self.describe(brief=False)
        if here.islands and here.islands[0].distance_m < 3000:
            return here.islands[0].name
        if here.nearest_places:
            nearest = here.nearest_places[0]
            if nearest.bearing.distance_m < 5000:
                return nearest.name
        return here.admin1 or here.country or "here"

    def toggle_zoom(self) -> str:
        """One key for both directions, decided by where you are.

        Two commands meant remembering which of them applied, and a flag
        set by the previous one meant arriving in a city any other way
        left you unable to zoom out of it. The current step size is the
        honest answer to "am I looking at a town or at a country", so
        that is what decides.
        """
        if self.step_index <= TOWN_STEP_INDEX:
            return self.zoom_out()
        return self.zoom_into_town()

    def zoom_into_town(self) -> str:
        """Move to the nearest town and switch to a town-sized scale.

        Zooming on a real map does not only show more, it shows something
        else: streets appear, provinces stop mattering. This is that,
        as one action. It jumps to the centre, drops the step to 500 m so
        districts are a step apart rather than a step over, and from here
        the full description carries neighbourhoods.
        """
        from accessibleatlas.data import places

        found = places.near(self.lat, self.lon, n=1, min_pop=0)
        if not found:
            return "No town nearby."
        town = found[0]
        self.previous_step_index = self.step_index
        self.step_index = TOWN_STEP_INDEX
        self.jump(town.lat, town.lon, town.name)
        return (f"Into {town.name}. "
                f"{phrasing.step_status(self.step)}")

    def zoom_out(self) -> str:
        """Back to the scale you came from, or a sensible one.

        Falls back to the default rather than refusing: you can reach a
        town without having zoomed into it, and being unable to get back
        out of one would be absurd.
        """
        self.step_index = (DEFAULT_STEP_INDEX
                           if self.previous_step_index is None
                           else self.previous_step_index)
        self.previous_step_index = None
        return f"Back out. {phrasing.step_status(self.step)}"

    def landmarks(self) -> list[Observation]:
        """Airports, harbours, stations and bridges around here."""
        from accessibleatlas.data import places

        radius = max(10.0, self.step / 1000 * 3)
        found = places.landmarks_near(
            self.lat, self.lon, n=8, max_km=radius,
            relief_rise_m=places.min_relief_rise_for_step(self.step))
        if not found:
            return [Observation("Nothing to steer by nearby.")]
        return [Observation("Landmarks in the area:")] + [
            Observation(
                f"{item.name} ({item.label}), "
                f"{phrasing.format_distance(item.distance_m)} "
                f"to the {item.compass}",
                item.lat, item.lon)
            for item in found]

    def distance_to(self, name: str) -> str:
        result = nav.distance_to_place(self.lat, self.lon, name)
        if result is None:
            return f"Place not found: {name}"
        return phrasing.line_distance_to(result)

    def follow_border(self, name: str) -> list[Observation]:
        """Walk a line: a border with a neighbour, or a named river.

        One verb, not two. A border is an agreement and its shape says
        little; a river goes somewhere, so it is the better thing to
        follow. Roads and railways would belong here too, but Natural
        Earth names only a fifth of its roads and none of its railways,
        so there is nothing to ask for by name.
        """
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        points: list[tuple[float, float]] = []
        heading = ""
        if described.country:
            try:
                points = geo.walk_border(
                    described.country, name, step_m=self.step * 2)
                heading = f"Border {described.country} - {name}"
            except ValueError:
                points = []
        if not points:
            from accessibleatlas.data import water

            found = water.lines_named(name) if water.available() else None
            if found:
                label, pieces = found
                points = geo.follow_line(
                    pieces, step_m=self.step * 2,
                    min_segment_m=self.step)
                heading = f"Along the {label}"
        if not points:
            from accessibleatlas.data import transport

            road = (transport.lines_named(name)
                    if transport.available() else None)
            if road:
                label, pieces = road
                # Roads cannot be followed end to end from this data. The
                # A7 is 57 km but breaks into 31 runs, the longest 9.7 km:
                # two carriageways are separate lines and every junction
                # cuts them. A single traversal needs graph traversal,
                # which is routing and a different project. The longest
                # stretches still tell you where the road goes, so that is
                # what is offered, and the heading says so.
                points = geo.follow_line(
                    pieces, step_m=self.step * 2, min_segment_m=2_000,
                    runs=6)
                heading = f"Along {label}, longest stretches"
        if not points:
            return [Observation(
                f"Nothing to follow called {name}: not a neighbour of "
                f"{described.country or 'here'}, and no river, road or "
                f"railway by that name.")]

        result = [Observation(f"{heading}, {len(points)} points:")]
        previous_region = None
        for index, (lat, lon) in enumerate(points, 1):
            point = geo.describe(lat, lon, n_places=1,
                                 want_elevation=False, want_border=False)
            place = point.nearest_places[0] if point.nearest_places else None
            line = f"{index}. {point.admin1 or point.country or 'water'}"
            if place:
                line += (
                    f" - {place.name} "
                    f"{phrasing.format_distance(place.bearing.distance_m)}"
                    f" {place.bearing.compass}")
            if point.admin1 != previous_region:
                line += "   [new region]"
                previous_region = point.admin1
            result.append(Observation(line, lat, lon))
        return result

    # -------------------------------------------------------- searching
    def find_country(self, name: str):
        return geo.find_country(name)

    def find_places(self, name: str, limit: int = 10):
        return geo.find_place(name, limit)

    def border_options(self) -> list[str]:
        """Which countries can we follow a border with from here?"""
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        if not described.country:
            return []
        return [n["neighbour"]
                for n in geo.border_neighbours(described.country)]

    # -------------------------------------------------------- bookmarks
    def set_bookmark(self, name: str) -> str:
        if not name.strip():
            return "Give the bookmark a name."
        self.bookmarks.set(name.strip(), self.lat, self.lon)
        return f"Bookmark '{name.strip()}' set."

    def goto_bookmark(self, name: str) -> str | None:
        position = self.bookmarks.get(name)
        if position is None:
            return None
        return self.jump(position.lat, position.lon, position.label)

    def bookmark_list(self) -> list[str]:
        return phrasing.block_bookmarks(self.bookmarks.all())

    def history_list(self, n: int = 10) -> list[str]:
        return phrasing.block_history(self.history.recent(n))
