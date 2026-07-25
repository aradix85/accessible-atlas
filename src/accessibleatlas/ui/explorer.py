"""The explorer: keyboard-driven map navigation.

Console application. Works with screen readers: everything is printed,
so speech reads it out and the braille display follows the review
cursor.

On Windows arrow keys are read directly through msvcrt. Elsewhere it
falls back to line input.
"""

from __future__ import annotations

import sys

from accessibleatlas.core import geo
from accessibleatlas.core import navigate as nav
from accessibleatlas.ui import phrasing, session

# Step sizes, movement keys and the session state all live in
# session.py, so the console and the GUI share one implementation.
STEPS = session.STEPS
DEFAULT_STEP_INDEX = session.DEFAULT_STEP_INDEX
MOVEMENT_KEYS = session.MOVEMENT_KEYS
LOOK_MULTIPLIER = session.LOOK_MULTIPLIER
PROFILE_MULTIPLIER = session.PROFILE_MULTIPLIER

# Commands that take an argument, with the prompt shown when the
# argument is missing.
ARGUMENT_COMMANDS = {
    "g": "Give a country: g Ukraine",
    "p": "Give a place: p Kharkiv",
    "b": "Give a neighbour: b Russia",
    "f": "Give a place: f Kharkiv",
    "m": "Give a name: m home",
    "j": "Give a bookmark: j home",
    "r": "Give a radius in kilometres: r 50",
    "t": "Give a place: t Basel",
}

class Explorer:
    def __init__(self, lat: float = 52.0705, lon: float = 4.3007) -> None:
        self.lat = lat
        self.lon = lon
        self.step_index = DEFAULT_STEP_INDEX
        self.previous_step_index: int | None = None
        self.last_azimuth = 90.0
        self.running = True
        self.history = nav.History()
        self.bookmarks = nav.Bookmarks()
        self.thin_regions: set[str] = set()
        self.thin_pairs: set[tuple[str, str]] = set()
        self.history.visit(lat, lon, "start")

    # -------------------------------------------------------- helpers
    @property
    def step(self) -> float:
        return STEPS[self.step_index]

    @property
    def min_pop(self) -> int:
        """Which places belong at this scale; decided in data.places."""
        from accessibleatlas.data import places
        return places.min_pop_for_step(self.step)

    def say(self, text: str) -> None:
        print(text, flush=True)

    def say_lines(self, lines: list[str]) -> None:
        for line in lines:
            print(line, flush=True)

    def describe_here(self, brief: bool = True) -> None:
        from accessibleatlas.data import places, transport

        described = geo.describe(
            self.lat, self.lon,
            n_places=1 if brief else 4,
            want_border=not brief,
            want_water=True,
            # Same as the GUI: islands, districts and landmarks belong in
            # the full description. Leaving them out here meant the two
            # interfaces answered the same question differently.
            want_features=not brief,
            relief_rise_m=places.min_relief_rise_for_step(self.step),
            way_classes=transport.classes_for_step(self.step),
            min_pop=self.min_pop)
        self._note_coverage(described)
        if brief:
            self.say(phrasing.line_brief(described))
        else:
            self.say_lines(phrasing.block_full(described))

    # -------------------------------------------------------- movement
    def move(self, azimuth: float) -> None:
        self.lat, self.lon = geo.move(self.lat, self.lon, azimuth, self.step)
        self.last_azimuth = azimuth
        self.history.visit(self.lat, self.lon)
        self.describe_here(brief=True)

    def jump(self, lat: float, lon: float, label: str = "") -> None:
        self.lat, self.lon = lat, lon
        self.history.visit(lat, lon, label)

    def change_step(self, delta: int) -> None:
        new_index = max(0, min(len(STEPS) - 1, self.step_index + delta))
        if new_index == self.step_index:
            edge = "smallest" if delta < 0 else "largest"
            self.say(f"Step size already at its {edge}.")
            return
        self.step_index = new_index
        self.say(f"Step: {phrasing.format_distance(self.step)}")

    def back(self) -> None:
        position = self.history.back()
        if position is None:
            self.say("No earlier place.")
            return
        self.lat, self.lon = position.lat, position.lon
        self.say(f"Back to {position}.")
        self.describe_here(brief=True)

    def forward(self) -> None:
        position = self.history.forward()
        if position is None:
            self.say("No later place.")
            return
        self.lat, self.lon = position.lat, position.lon
        self.say(f"Forward to {position}.")
        self.describe_here(brief=True)

    # --------------------------------------------------------- looking
    def look(self) -> None:
        """What lies ahead in the last direction of travel."""
        distance = self.step * LOOK_MULTIPLIER
        name = nav.direction_name(self.last_azimuth)
        self.say(f"Looking {name}...")
        observations = nav.look(
            self.lat, self.lon, self.last_azimuth, distance, steps=40)
        self.say_lines(phrasing.block_look(observations, name, distance))

    def profile(self) -> None:
        name = nav.direction_name(self.last_azimuth)
        self.say(f"Computing profile {name}...")
        profile = geo.elevation_profile(
            self.lat, self.lon, self.last_azimuth,
            total_m=self.step * PROFILE_MULTIPLIER, n=50)
        self.say_lines(phrasing.block_profile(profile, name))

    def water_here(self) -> None:
        from accessibleatlas.data import water

        if not water.available():
            self.say("Water layers not downloaded. "
                     "Run the setup script.")
            return
        radius = max(100.0, self.step / 1000 * 2)
        found = water.water_near(self.lat, self.lon, n=5, max_km=radius)
        if not found:
            self.say("No water nearby.")
            return
        self.say("Water in the area:")
        for feature in found:
            if feature.contains:
                self.say(f"  {feature.name} ({feature.kind}), "
                         f"you are in it")
            else:
                self.say(f"  {feature.name} ({feature.kind}), "
                         f"{phrasing.format_distance(feature.distance_m)} "
                         f"to the {feature.compass}")

    def neighbours(self) -> None:
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        if not described.country:
            self.say("You are not in a country.")
            return
        self.say_lines(phrasing.block_neighbours(
            described.country, geo.border_neighbours(described.country)))

    def within(self, argument: str) -> None:
        """Places within a radius, given in kilometres."""
        try:
            radius = (float(argument.strip()) if argument.strip()
                      else self.step / 1000)
        except ValueError:
            self.say("Give a radius in kilometres, for example: r 50")
            return
        threshold = 0 if radius < 30 else self.min_pop
        found = nav.places_within(
            self.lat, self.lon, radius, min_pop=threshold, limit=15)
        self.say_lines(phrasing.block_area(found, radius))

    # -------------------------------------------------------- jumping
    def goto_country(self, name: str) -> None:
        hit = geo.find_country(name)
        if not hit:
            self.say(f"Country not found: {name}")
            return
        self.jump(hit.lat, hit.lon, hit.name)
        self.say(f"To {hit.name}.")
        self.describe_here(brief=True)

    def goto_place(self, name: str) -> None:
        hits = geo.find_place(name, limit=5)
        if not hits:
            self.say(f"Place not found: {name}")
            return
        hit = hits[0]
        self.jump(hit.lat, hit.lon, hit.name)
        extra = (f" ({len(hits)} matches, largest chosen)"
                 if len(hits) > 1 else "")
        self.say(f"To {hit.name}, {hit.detail}{extra}.")
        self.describe_here(brief=True)

    def transect(self, name: str) -> None:
        """What lies between here and a named place.

        The third question, after "where am I" and "what is around me":
        how does this connect to that. A list of places read one by one
        never assembles into a shape, so the shape is stated.
        """
        hits = geo.find_place(name, limit=1)
        if not hits:
            self.say(f"Place not found: {name}")
            return
        target = hits[0]
        here = geo.describe(self.lat, self.lon, n_places=1,
                           want_elevation=False, want_border=False,
                           want_features=True)
        if here.islands and here.islands[0].distance_m < 3000:
            origin = here.islands[0].name
        elif (here.nearest_places
              and here.nearest_places[0].bearing.distance_m < 5000):
            origin = here.nearest_places[0].name
        else:
            origin = here.admin1 or here.country or "here"
        result = geo.transect(self.lat, self.lon, target.lat, target.lon)
        for line in phrasing.block_transect(result, origin, target.name):
            self.say(line)

    def landmarks_here(self) -> None:
        """What a place is navigable by: stations, airports, bridges."""
        from accessibleatlas.data import places

        radius = max(10.0, self.step / 1000 * 3)
        found = places.landmarks_near(self.lat, self.lon, n=8,
                                      max_km=radius)
        if not found:
            self.say("Nothing to steer by nearby.")
            return
        self.say("Landmarks in the area:")
        for item in found:
            self.say(f"  {item.name} ({item.label}), "
                     f"{phrasing.format_distance(item.distance_m)} "
                     f"to the {item.compass}")

    def zoom(self) -> None:
        """In or out, whichever the current scale calls for.

        One key rather than two: which direction applies is something the
        scale already answers, so there is no reason to make the reader
        hold it in their head as well.
        """
        if self.step_index <= session.TOWN_STEP_INDEX:
            self.zoom_out()
        else:
            self.zoom_in()

    def zoom_in(self) -> None:
        """Into the nearest town, at a town-sized step.

        Zooming on a real map does not only show more, it shows something
        else. This jumps to the centre and drops the step to 500 m, so
        districts are a step apart rather than a step over.
        """
        from accessibleatlas.data import places

        found = places.near(self.lat, self.lon, n=1, min_pop=0)
        if not found:
            self.say("No town nearby.")
            return
        town = found[0]
        self.previous_step_index = self.step_index
        self.step_index = session.TOWN_STEP_INDEX
        self.jump(town.lat, town.lon, town.name)
        self.say(f"Into {town.name}. {phrasing.step_status(self.step)}")
        self.describe_here(brief=False)

    def zoom_out(self) -> None:
        """Back to the scale you came from, or a sensible one.

        Falls back to the default rather than refusing: you can reach a
        town without having zoomed into it, and being unable to get back
        out would be absurd.
        """
        self.step_index = (DEFAULT_STEP_INDEX
                           if self.previous_step_index is None
                           else self.previous_step_index)
        self.previous_step_index = None
        self.say(f"Back out. {phrasing.step_status(self.step)}")
        self.describe_here(brief=True)

    def distance_to(self, name: str) -> None:
        result = nav.distance_to_place(self.lat, self.lon, name.strip())
        if result is None:
            self.say(f"Place not found: {name}")
            return
        self.say(phrasing.line_distance_to(result))

    def walk(self, neighbour: str) -> None:
        described = geo.describe(
            self.lat, self.lon, n_places=0, want_elevation=False,
            want_border=False)
        if not described.country:
            self.say("You are not in a country.")
            return
        try:
            points = geo.walk_border(
                described.country, neighbour, step_m=self.step * 2)
        except ValueError as exc:
            self.say(str(exc))
            return
        if not points:
            self.say(f"{described.country} and {neighbour} share no border.")
            return

        self.say(f"Border {described.country} - {neighbour}, "
                 f"{len(points)} points every "
                 f"{phrasing.format_distance(self.step * 2)}:")
        previous_region = None
        for index, (lat, lon) in enumerate(points, 1):
            point = geo.describe(lat, lon, n_places=1,
                                 want_elevation=False, want_border=False)
            place = point.nearest_places[0] if point.nearest_places else None
            line = f"{index:2d}. {point.admin1 or point.country or 'water'}"
            if place:
                line += (f" - {place.name} "
                         f"{phrasing.format_distance(place.bearing.distance_m)}"
                         f" {place.bearing.compass}")
            if point.admin1 != previous_region:
                line += "   [new region]"
                previous_region = point.admin1
            self.say(line)

    # ------------------------------------------------------ bookmarks
    def set_bookmark(self, name: str) -> None:
        if not name.strip():
            self.say("Give a name: m home")
            return
        self.bookmarks.set(name.strip(), self.lat, self.lon)
        self.say(f"Bookmark '{name.strip()}' set.")

    def goto_bookmark(self, name: str) -> None:
        position = self.bookmarks.get(name.strip())
        if position is None:
            self.say(f"No such bookmark: {name}")
            return
        self.jump(position.lat, position.lon, position.label)
        self.say(f"To bookmark {position.label}.")
        self.describe_here(brief=True)

    def show_bookmarks(self) -> None:
        self.say_lines(phrasing.block_bookmarks(self.bookmarks.all()))

    def show_history(self) -> None:
        self.say_lines(phrasing.block_history(self.history.recent(10)))

    # ------------------------------------------------------------ help
    def coverage_here(self) -> None:
        """Which visited areas had only the world elevation layer."""
        from accessibleatlas.data import transport

        self.say_lines(phrasing.block_coverage(
            self.thin_regions,
            {country for _, country in self.thin_pairs},
            set(transport.regions())))

    def _note_coverage(self, described) -> None:
        source = described.elevation_source
        if source is None or "Copernicus" in source:
            return
        if described.admin1 and described.country:
            self.thin_regions.add(f"{described.admin1}, {described.country}")
            self.thin_pairs.add((described.admin1, described.country))

    def help(self) -> None:
        self.say_lines([
            "Moving:",
            "  w a s d      north west south east",
            "  q e z c      the four diagonals",
            "  + and -      step size, 250 m to 1000 km",
            "  , and .      back and forward through history",
            "",
            "Where am I, what is around me:",
            "  enter        full description of this spot",
            "  l            what lies ahead, without walking there",
            "  v            elevation profile",
            "  k            water in the area",
            "  u            landmarks: stations, airports, bridges",
            "  r <km>       places within that many kilometres",
            "  i            zoom into a town, or back out again",
            "",
            "How does this connect:",
            "  t <place>    what lies between here and there",
            "  f <place>    how far is it to",
            "  b <country>  follow the border with that country",
            "  n            neighbouring countries with border length",
            "  o            which areas lack fine data, and how to get it",
            "",
            "Jumping:",
            "  g <country>  go to a country",
            "  p <place>    go to a place",
            "",
            "Remembering:",
            "  m <name>     set a bookmark",
            "  j <name>     go to a bookmark",
            "  J            list all bookmarks",
            "  H            where have I been",
            "",
            "  h  help        x  quit",
        ])

    # ----------------------------------------------------------- input
    def handle(self, command: str) -> None:
        command = command.strip()
        if not command:
            self.describe_here(brief=False)
            return

        # command with an argument: first letter, space, rest
        if len(command) > 1 and command[1] == " ":
            letter, argument = command[0].lower(), command[2:].strip()
            with_argument = {
                "g": self.goto_country,
                "p": self.goto_place,
                "b": self.walk,
                "f": self.distance_to,
                "m": self.set_bookmark,
                "j": self.goto_bookmark,
                "r": self.within,
                "t": self.transect,
            }
            action = with_argument.get(letter)
            if action:
                action(argument)
                return

        # case sensitive: capitals are overviews
        if command == "H":
            self.show_history()
            return
        if command == "J":
            self.show_bookmarks()
            return

        lowered = command.lower()

        if lowered in MOVEMENT_KEYS:
            azimuth, _ = MOVEMENT_KEYS[lowered]
            self.move(azimuth)
            return

        single = {
            "+": lambda: self.change_step(1),
            "=": lambda: self.change_step(1),
            "-": lambda: self.change_step(-1),
            "_": lambda: self.change_step(-1),
            ",": self.back,
            ".": self.forward,
            "l": self.look,
            "v": self.profile,
            "k": self.water_here,
            "u": self.landmarks_here,
            "i": self.zoom,
            "n": self.neighbours,
            "r": lambda: self.within(""),
            "o": self.coverage_here,
            "h": self.help,
            "?": self.help,
        }
        if lowered in single:
            single[lowered]()
            return

        if lowered in ("x", "quit", "stop", "exit"):
            self.running = False
            self.say("Goodbye.")
            return

        if lowered in ARGUMENT_COMMANDS:
            self.say(ARGUMENT_COMMANDS[lowered])
            return

        self.say("Unknown command. Press h for help.")

    def run_lines(self) -> None:
        """Line-based input: works everywhere."""
        self.say("Atlas Explorer. Press h for help, x to quit.")
        self.say(f"Step: {phrasing.format_distance(self.step)}")
        self.describe_here(brief=True)
        while self.running:
            try:
                command = input("> ")
            except (EOFError, KeyboardInterrupt):
                break
            self.handle(command)

    def run_keys(self) -> None:
        """Direct key input on Windows through msvcrt.

        msvcrt only exists on Windows; main() only calls this when
        sys.platform says so.
        """
        import msvcrt  # type: ignore[import-not-found]

        self.say("Atlas Explorer. Arrow keys to move, h for help, "
                 "x to quit.")
        self.describe_here(brief=True)
        while self.running:
            char = msvcrt.getwch()
            if char in ("\x00", "\xe0"):        # arrow key: second byte
                code = msvcrt.getwch()
                arrows = {
                    "H": 0.0, "P": 180.0, "K": 270.0, "M": 90.0,
                    "G": 315.0, "I": 45.0, "O": 225.0, "Q": 135.0,
                }
                if code in arrows:
                    self.move(arrows[code])
                continue
            if char == "\r":
                self.describe_here(brief=False)
                continue
            if char.lower() in ARGUMENT_COMMANDS:
                prompt = {
                    "g": "country", "p": "place", "b": "neighbour",
                    "f": "place", "m": "bookmark name", "j": "bookmark",
                    "r": "radius in km",
                }[char.lower()]
                self.say(f"{prompt}? type and press enter:")
                argument = input()
                self.handle(f"{char.lower()} {argument}")
                continue
            self.handle(char)


def main() -> None:
    print("Loading layers...", flush=True)
    geo.preload()
    explorer = Explorer()
    if sys.platform == "win32":
        try:
            explorer.run_keys()
            return
        except ImportError:
            pass
    explorer.run_lines()


if __name__ == "__main__":
    main()
