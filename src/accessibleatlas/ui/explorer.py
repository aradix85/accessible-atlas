"""The console interface: keyboard-driven map navigation.

Everything is printed, so speech reads it and the braille display
follows the review cursor. On Windows the arrow keys are read directly
through msvcrt; elsewhere it falls back to line input.

This file holds a key map and nothing else. It used to hold a second
copy of the whole tool: its own position, its own step ladder, its own
history and bookmarks, its own zoom, its own wording. Session existed
and only the graphical interface used it, while the README claimed both
did. The two had already drifted in ways a user would meet:

  - the console never used line_change, so the whole "say only what
    changed" design existed in one interface and not the other
  - `p Springfield` quietly took the largest match here and asked which
    one there, with a comment in the other file explaining why quietly
    choosing is wrong
  - landmarks were queried without the relief threshold, so the same
    question gave a different answer depending on what you had open
  - `b Rhine` could not follow a river, though the session could

None of that was a decision. It is what two copies do. So the console
now asks Session the same questions the interface asks, and the only
thing it owns is which key means which question.
"""

from __future__ import annotations

import sys

from accessibleatlas.core import geo
from accessibleatlas.ui import phrasing
from accessibleatlas.ui.session import MOVEMENT_KEYS, Session


class Explorer:
    """Key handling and printing. The thinking is in Session."""

    def __init__(self, lat: float = 52.0705, lon: float = 4.3007) -> None:
        self.session = Session(lat, lon)
        self.running = True

    # ---------------------------------------------------------- output
    def say(self, text: str) -> None:
        print(text, flush=True)

    def say_lines(self, lines: list[str]) -> None:
        for line in lines:
            print(line, flush=True)

    def say_observations(self, observations: list) -> None:
        self.say_lines([item.text for item in observations])

    # ------------------------------------------------------- commands
    def _describe(self) -> None:
        self.say(self.session.summary())

    def _full(self) -> None:
        self.say_lines(self.session.details())

    def _move(self, azimuth: float) -> None:
        self.say(self.session.move(azimuth))

    def _back(self) -> None:
        line = self.session.back()
        self.say(line if line is not None
                 else phrasing.MESSAGES["no_earlier"])

    def _forward(self) -> None:
        line = self.session.forward()
        self.say(line if line is not None
                 else phrasing.MESSAGES["no_later"])

    def _zoom(self) -> None:
        self.say(self.session.toggle_zoom())
        self._describe()

    def _goto_country(self, name: str) -> None:
        hit = self.session.find_country(name)
        if not hit:
            self.say(phrasing.country_not_found(name))
            return
        self.say(phrasing.going_to(hit.name))
        self.say(self.session.jump(hit.lat, hit.lon, hit.name))

    def _goto_place(self, name: str) -> None:
        """Ask which one, rather than quietly taking the largest.

        The graphical interface has always asked. Choosing silently is
        how "Springfield" becomes the one in Missouri without anything
        saying so, and in a console the list can simply be numbered.
        """
        hits = self.session.find_places(name, limit=10)
        if not hits:
            self.say(phrasing.place_not_found(name))
            return
        hit = hits[0]
        if len(hits) > 1:
            self.say_lines(phrasing.block_choices(
                [phrasing.place_choice_label(h.name, h.detail, h.population)
                 for h in hits]))
            chosen = self._ask_number(len(hits))
            if chosen is None:
                return
            hit = hits[chosen]
        self.say(phrasing.going_to(hit.name, hit.detail))
        self.say(self.session.jump(hit.lat, hit.lon, hit.name))

    def _ask_number(self, count: int) -> int | None:
        """Read a 1-based choice. Empty or invalid means cancel."""
        try:
            answer = input(phrasing.MESSAGES["choose_number"]).strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if not answer.isdigit() or not 1 <= int(answer) <= count:
            self.say(phrasing.MESSAGES["nothing_selected"])
            return None
        return int(answer) - 1

    def _look(self) -> None:
        self.say(phrasing.working("Looking", self.session.direction))
        self.say_lines(self.session.look_ahead())

    def _profile(self) -> None:
        self.say(phrasing.working("Computing profile",
                                  self.session.direction))
        self.say_lines(self.session.profile())

    def _follow(self, name: str) -> None:
        self.say_observations(self.session.follow(name))

    def _within(self, argument: str) -> None:
        text = argument.strip()
        try:
            radius = float(text) if text else self.session.step / 1000
        except ValueError:
            self.say(phrasing.argument_hint("r"))
            return
        self.say_observations(self.session.within(radius))

    def _bookmark(self, name: str) -> None:
        self.say(self.session.set_bookmark(name))

    def _goto_bookmark(self, name: str) -> None:
        line = self.session.goto_bookmark(name.strip())
        self.say(line if line is not None
                 else phrasing.MESSAGES["no_bookmarks"])

    # ----------------------------------------------------------- input
    # One table: the key, and what it does. Nothing is a command unless
    # it is in here, which is what stops a key from being accepted with
    # no way to serve it. The crash this replaces was exactly that: "t"
    # was a known command with no prompt behind it, so pressing it on
    # Windows ended the session with a traceback.
    def _commands(self) -> dict[str, object]:
        state = self.session
        return {
            "y": lambda: self.say_lines(state.why()),
            "S": lambda: self.say_lines(state.scale_report()),
            "l": self._look,
            "v": self._profile,
            "k": lambda: self.say_observations(state.water()),
            "u": lambda: self.say_observations(state.landmarks()),
            "n": lambda: self.say_lines(state.neighbours()),
            "i": self._zoom,
            "o": lambda: self.say_observations(state.coverage_report()),
            "D": lambda: self.say_lines(state.data_status()),
            "I": lambda: self.say_lines(state.inspect_point()),
            "J": lambda: self.say_lines(state.bookmark_list()),
            "H": lambda: self.say_lines(state.history_list()),
            "r": lambda: self._within(""),
            ",": self._back,
            ".": self._forward,
            "+": lambda: self.say(state.change_step(1)),
            "=": lambda: self.say(state.change_step(1)),
            "-": lambda: self.say(state.change_step(-1)),
            "_": lambda: self.say(state.change_step(-1)),
            "h": lambda: self.say_lines(phrasing.block_help()),
            "?": lambda: self.say_lines(phrasing.block_help()),
        }

    def _with_argument(self) -> dict[str, object]:
        state = self.session
        return {
            "g": self._goto_country,
            "p": self._goto_place,
            "b": self._follow,
            "f": lambda name: self.say(state.distance_to(name)),
            "m": self._bookmark,
            "j": self._goto_bookmark,
            "r": self._within,
            "t": lambda name: self.say_observations(state.transect_to(name)),
        }

    def handle(self, command: str) -> None:
        command = command.strip()
        if not command:
            self._full()
            return

        if len(command) > 1 and command[1] == " ":
            letter, argument = command[0].lower(), command[2:].strip()
            action = self._with_argument().get(letter)
            if action:
                action(argument)          # type: ignore[operator]
                return

        # Case sensitive: capitals are overviews and data views.
        upper = self._commands().get(command)
        if upper and command.isupper():
            upper()                       # type: ignore[operator]
            return

        lowered = command.lower()
        if lowered in MOVEMENT_KEYS:
            self._move(MOVEMENT_KEYS[lowered][0])
            return

        action = self._commands().get(lowered)
        if action:
            action()                      # type: ignore[operator]
            return

        if lowered in ("x", "quit", "stop", "exit"):
            self.running = False
            self.say(phrasing.MESSAGES["goodbye"])
            return

        if lowered in phrasing.ARGUMENT_HINTS:
            self.say(phrasing.argument_hint(lowered))
            return

        self.say(phrasing.MESSAGES["unknown_command"])

    # ------------------------------------------------------- main loops
    def run_lines(self) -> None:
        """Line-based input: works everywhere."""
        self.say(phrasing.MESSAGES["greeting"])
        self.say_lines(self.session.scale_report())
        self._describe()
        while self.running:
            try:
                command = input("> ")
            except (EOFError, KeyboardInterrupt):
                break
            self.handle(command)

    def run_keys(self) -> None:
        """Direct key input on Windows through msvcrt."""
        import msvcrt  # type: ignore[import-not-found]

        arrows = {
            "H": 0.0, "P": 180.0, "K": 270.0, "M": 90.0,
            "G": 315.0, "I": 45.0, "O": 225.0, "Q": 135.0,
        }
        self.say(phrasing.MESSAGES["greeting_keys"])
        self.say_lines(self.session.scale_report())
        self._describe()
        while self.running:
            char = msvcrt.getwch()
            if char in ("\x00", "\xe0"):        # arrow key: second byte
                code = msvcrt.getwch()
                if code in arrows:
                    self._move(arrows[code])
                continue
            if char == "\r":
                self._full()
                continue
            # Every argument command prompts from the same table it is
            # declared in, so one cannot exist without the other.
            if char.lower() in phrasing.ARGUMENT_HINTS:
                letter = char.lower()
                self.say(phrasing.argument_prompt(letter))
                try:
                    argument = input()
                except (EOFError, KeyboardInterrupt):
                    break
                self.handle(f"{letter} {argument}")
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
