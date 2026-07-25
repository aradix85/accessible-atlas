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

import contextlib
from dataclasses import dataclass

from accessibleatlas.core import geo
from accessibleatlas.core import navigate as nav
from accessibleatlas.core import scale as sc
from accessibleatlas.ui import phrasing

# The step ladder lives in core.scale, which is the one place that knows
# what a step size decides. Re-exported because both interfaces and the
# tests already import them from here.
STEPS = sc.STEPS
DEFAULT_STEP_INDEX = sc.DEFAULT_STEP_INDEX
TOWN_STEP_INDEX = sc.TOWN_STEP_INDEX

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
        # How deep the last full description went, and where. Asking
        # again at the same spot goes deeper; moving starts over.
        self._detail_level = 0
        self._detail_at: tuple[float, float] | None = None
        self.history.visit(lat, lon, "start")

    # ------------------------------------------------------------ state
    @property
    def step(self) -> float:
        return STEPS[self.step_index]

    @property
    def min_pop(self) -> int:
        """Which places belong at this scale; decided in core.scale."""
        return self.scale.min_pop

    @property
    def scale(self) -> sc.Scale:
        """Everything the current step size decides."""
        return sc.scale_for(self.step)

    def describe(self, brief: bool = True):
        """Query every layer at the current scale.

        The arguments come from core.scale rather than being assembled
        here, so what the tool shows and what it says it shows are read
        from the same table.
        """
        return geo.describe(self.lat, self.lon,
                            **sc.describe_kwargs(self.step, brief=brief))

    def scale_report(self) -> list[str]:
        """What this step size shows."""
        return phrasing.block_scale(self.scale)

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
        """Full description, deepening each time it is asked for here.

        Thirty lines is a lot to hear when you wanted one thing, and
        putting the rest behind a second key was the wrong trade too:
        you would never learn it was there. So the same key goes deeper,
        and every level short of the last says that it can.

        Moving resets it. A depth you chose for one spot is not a
        setting you meant to keep.
        """
        here = (self.lat, self.lon)
        if here == self._detail_at:
            self._detail_level = min(self._detail_level + 1,
                                     phrasing.DETAIL_LEVELS)
        else:
            self._detail_level = 1
            self._detail_at = here
        return phrasing.block_full(self.describe(brief=False),
                                   self._detail_level)

    @property
    def detail_level(self) -> int:
        """How deep the last description went. Zero before the first."""
        return self._detail_level

    # ------------------------------------------------------ explanation
    def why(self) -> list[str]:
        """Why the last answer said what it said.

        Everything the tool leaves out is a decision, and none of those
        decisions were visible: which of the settlements within reach
        earned the single slot in the line, which layer answered for
        height, whether a missing section means no data or no feature.
        A sighted reader tells an empty map from an unmapped one at a
        glance; read aloud they are the same silence.

        Deliberately computed only when asked. The counterfactual query,
        how many places there would have been without the threshold,
        costs about as much as the answer itself, and a movement key has
        to stay under the point where a pause becomes a question.
        """
        from accessibleatlas.data import elevation, places, transport

        described = self.describe(brief=False)
        scale = self.scale
        why = phrasing.Explanation(scale=scale)

        why.places_source = described.places_source
        named = (described.nearest_places[0]
                 if described.nearest_places else None)
        if named:
            why.named_place = named.name
            why.closer_unnamed = self._closer_unnamed(named, scale)

        why.elevation_m = described.elevation_m
        why.elevation_source = described.elevation_source
        why.elevation_resolution = described.elevation_resolution
        reading = geo.elevation_sourced(self.lat, self.lon)
        why.elevation_caveat = reading.caveat
        with contextlib.suppress(ImportError, OSError):
            why.tile, why.tile_present = elevation.tile_here(
                self.lat, self.lon)
            why.world_layer = elevation.world_resolution()
        with contextlib.suppress(ImportError, OSError):
            why.places_installed = places.available()

        why.landmark_count = len(described.landmarks)
        why.way_count = len(described.ways)
        with contextlib.suppress(ImportError, OSError):
            why.transport_regions = transport.regions()

        why.inside_town = described.inside_town
        why.district_count = len(described.districts)
        if named and not described.districts:
            why.town_name = named.name
            why.town_distance_m = named.bearing.distance_m
            with contextlib.suppress(ImportError, OSError):
                why.district_reach_m = places.district_radius_m(
                    named.population)

        why.island_count = len(described.islands)
        why.islands_suppressed = bool(
            described.inside_town and not described.islands)
        why.coverage_warning = described.coverage_warning
        return phrasing.block_why(why)

    def _closer_unnamed(self, named, scale) -> int:
        """How many settlements sit closer than the one that was named.

        Zero when the scale names everything. Also zero when the
        threshold was dropped: ``places.near`` lets it go when nothing
        above it qualifies within reach, and counting then would blame a
        filter that did not apply.
        """
        from accessibleatlas.data import places

        if not scale.min_pop:
            return 0
        if (named.population or 0) < scale.min_pop:
            return 0                      # threshold was dropped
        everything = places.near(self.lat, self.lon, n=40, min_pop=0)
        if not everything:
            return 0
        return sum(1 for place in everything
                   if place.distance_m < named.bearing.distance_m)

    # -------------------------------------------------------------- data
    def data_status(self) -> list[str]:
        """What is installed, as opposed to what is missing here."""
        from accessibleatlas.data import sources

        return sources.status()

    def inspect_point(self) -> list[str]:
        """This point, layer by layer, from inside the tool.

        The doctor has answered this since the beginning, from a second
        process, after quitting the thing you were asking about. Wiring
        it in was fifteen lines and removes the one moment where the
        tool stops being able to explain itself.
        """
        from accessibleatlas.ui import doctor

        return doctor.inspect_lines(self.lat, self.lon)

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
        """Change scale, and say what changed about it.

        "Step: 10 kilometres" reports the number and hides the effect.
        What actually moved is a threshold: which settlements are worth
        naming, which roads are not noise. Saying that is the difference
        between a setting and a scale.
        """
        new_index = max(0, min(len(STEPS) - 1, self.step_index + delta))
        if new_index == self.step_index:
            edge = "smallest" if delta < 0 else "largest"
            return phrasing.step_at_edge(edge)
        was = self.scale
        self.step_index = new_index
        return phrasing.line_step_change(self.scale, was)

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
    @property
    def direction(self) -> str:
        """The last direction of travel, in words."""
        return nav.direction_name(self.last_azimuth)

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
            return [Observation(phrasing.MESSAGES["no_water_layer"])]
        radius = max(100.0, self.step / 1000 * 2)
        found = water.water_near(self.lat, self.lon, n=5, max_km=radius)
        if not found:
            return [Observation(phrasing.MESSAGES["no_water"])]

        result = [Observation(phrasing.MESSAGES["water_heading"])]
        for feature in found:
            here = feature.contains
            result.append(Observation(
                phrasing.line_water(feature),
                self.lat if here else feature.target_lat,
                self.lon if here else feature.target_lon))
        return result

    def neighbours(self) -> list[str]:
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        if not described.country:
            return [phrasing.MESSAGES["not_in_a_country"]]
        return phrasing.block_neighbours(
            described.country, geo.border_neighbours(described.country))

    def within(self, radius_km: float) -> list[Observation]:
        threshold = 0 if radius_km < 30 else self.min_pop
        found = nav.places_within(
            self.lat, self.lon, radius_km, min_pop=threshold, limit=15)
        if not found:
            return [Observation(phrasing.no_places_within(radius_km))]
        return [Observation(phrasing.heading_within(radius_km))] + [
            Observation(phrasing.line_within(place), place.lat, place.lon)
            for place in found]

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
            return phrasing.MESSAGES["no_town"]
        town = found[0]
        self.previous_step_index = self.step_index
        self.step_index = TOWN_STEP_INDEX
        self.jump(town.lat, town.lon, town.name)
        return phrasing.zoomed_in(town.name, self.step)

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
        return phrasing.zoomed_out(self.step)

    def landmarks(self) -> list[Observation]:
        """Airports, harbours, stations and bridges around here."""
        from accessibleatlas.data import places

        radius = max(10.0, self.step / 1000 * 3)
        found = places.landmarks_near(
            self.lat, self.lon, n=8, max_km=radius,
            relief_rise_m=places.min_relief_rise_for_step(self.step))
        if not found:
            return [Observation(phrasing.MESSAGES["no_landmarks"])]
        return [Observation(phrasing.MESSAGES["landmark_heading"])] + [
            Observation(phrasing.line_landmark(item), item.lat, item.lon)
            for item in found]

    def distance_to(self, name: str) -> str:
        result = nav.distance_to_place(self.lat, self.lon, name)
        if result is None:
            return f"Place not found: {name}"
        return phrasing.line_distance_to(result)

    def follow(self, name: str) -> list[Observation]:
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
                heading = phrasing.follow_label_border(described.country, name)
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
                heading = phrasing.follow_label_water(label)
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
                heading = phrasing.follow_label_way(label)
        if not points:
            return [Observation(phrasing.nothing_to_follow(
                name, described.country))]

        result = [Observation(phrasing.heading_follow(heading, len(points)))]
        previous_region = None
        for index, (lat, lon) in enumerate(points, 1):
            point = geo.describe(lat, lon, n_places=1,
                                 want_elevation=False, want_border=False)
            place = point.nearest_places[0] if point.nearest_places else None
            changed = point.admin1 != previous_region
            result.append(Observation(phrasing.line_follow_point(
                index,
                point.admin1 or point.country or "water",
                place.name if place else None,
                place.bearing.distance_m if place else None,
                place.bearing.compass if place else None,
                changed), lat, lon))
            if changed:
                previous_region = point.admin1
        return result

    # -------------------------------------------------------- searching
    def find_country(self, name: str):
        return geo.find_country(name)

    def find_places(self, name: str, limit: int = 10):
        return geo.find_place(name, limit)

    def follow_options(self) -> list[tuple[str, str]]:
        """What can be followed from here, as (name, kind) pairs.

        Following a river was built, documented and announced, and no
        interface could reach it: the console only ever passed a
        neighbour to walk_border, and the graphical one offered a list
        of neighbours and nothing else. The capability existed and the
        route to it did not.

        So the list is what is actually followable from this spot:
        borders, then named rivers, then roads where an extract has been
        fetched. Nearest first within each kind.
        """
        options: list[tuple[str, str]] = []
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        if described.country:
            options.extend(
                (n["neighbour"], "border")
                for n in geo.border_neighbours(described.country))

        try:
            from accessibleatlas.data import water

            if water.available():
                options.extend(
                    (feature.name, feature.kind)
                    for feature in water.rivers_near(
                        self.lat, self.lon, n=6, max_km=80)
                    if feature.name)
        except (ImportError, OSError):
            pass

        try:
            from accessibleatlas.data import transport

            if transport.available():
                ways = transport.near(
                    self.lat, self.lon, n=6, max_km=25,
                    classes=self.scale.way_classes) or []
                options.extend((way.name, way.label)
                               for way in ways if way.name)
        except (ImportError, OSError):
            pass

        seen: set[str] = set()
        unique = []
        for name, kind in options:
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            unique.append((name, kind))
        return unique

    # -------------------------------------------------------- bookmarks
    def set_bookmark(self, name: str) -> str:
        if not name.strip():
            return phrasing.MESSAGES["bookmark_needs_name"]
        self.bookmarks.set(name.strip(), self.lat, self.lon)
        return phrasing.bookmark_set(name.strip())

    def goto_bookmark(self, name: str) -> str | None:
        position = self.bookmarks.get(name)
        if position is None:
            return None
        return self.jump(position.lat, position.lon, position.label)

    def bookmark_list(self) -> list[str]:
        return phrasing.block_bookmarks(self.bookmarks.all())

    def history_list(self, n: int = 10) -> list[str]:
        return phrasing.block_history(self.history.recent(n))
