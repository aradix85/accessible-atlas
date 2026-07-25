"""What does this step size mean?

The step size is not only how far an arrow key takes you. It is the
scale you are reading at, and a scale decides what belongs in the
answer: which places are worth naming, how far a landform has to rise
before it counts, which road classes are not noise. That is the
cartographic generalisation question, and on a drawn map it is answered
by what fits on the paper.

Here it was answered in three separate files. ``places`` held the
population ladder and the relief ladder, ``transport`` held the road
classes, and each was looked up on its own with the same loop. Nothing
could answer "what does 50 km show me", because no single place knew.
That is the first question a user has and the tool could not state it.

So the ladders stay where the data lives, and this module is the one
place that reads all of them together. Both interfaces ask it what the
current scale shows, and both build their ``describe()`` call from it,
so the answer and the explanation of the answer cannot drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass

# Step sizes in metres, fine to coarse. The two smallest are for moving
# inside a town: districts sit 500 m to 2 km apart, so a 1 km floor
# would step straight over them.
STEPS = [250, 500, 1_000, 5_000, 10_000, 25_000, 50_000, 100_000,
         250_000, 500_000, 1_000_000]
DEFAULT_STEP_INDEX = 6          # 50 km
TOWN_STEP_INDEX = 1             # 500 m, what zooming into a town uses


@dataclass(frozen=True)
class Scale:
    """Everything the current step size decides.

    One object rather than four lookups, so "what does this scale show"
    is a question with an answer instead of a thing you assemble.
    """

    step_m: float
    min_pop: int
    relief_rise_m: int
    way_classes: frozenset[str] | None    # None means every class

    @property
    def shows_every_place(self) -> bool:
        return self.min_pop == 0

    @property
    def shows_every_way(self) -> bool:
        return self.way_classes is None


def scale_for(step_m: float) -> Scale:
    """The four thresholds this step size sets."""
    from accessibleatlas.data import places, transport

    return Scale(
        step_m=step_m,
        min_pop=places.min_pop_for_step(step_m),
        relief_rise_m=places.min_relief_rise_for_step(step_m),
        way_classes=transport.classes_for_step(step_m),
    )


def describe_kwargs(step_m: float, *, brief: bool) -> dict:
    """Arguments for ``geo.describe()`` at this scale.

    Built here rather than at each call site. The console and the GUI
    used to assemble this separately and had already drifted: the
    console left the relief threshold off its landmark query, so the
    same question gave a different answer depending on which interface
    you had open.

    Islands, districts and landmarks belong to the full description
    only. The one-line summary has no room for them, and they are things
    you ask about rather than need at every step.
    """
    scale = scale_for(step_m)
    return {
        "n_places": 1 if brief else 4,
        "want_border": not brief,
        "want_water": True,
        "want_features": not brief,
        "relief_rise_m": scale.relief_rise_m,
        "way_classes": scale.way_classes,
        "min_pop": scale.min_pop,
    }
