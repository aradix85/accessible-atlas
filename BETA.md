# Beta: what this most needs answers to

The whole tool has been built by one person who is blind, which is the
right person to design it and the wrong person to judge it. He knows the
grammar of every line because he invented it, and can no longer hear what
someone hears who does not. That is not modesty, it is structural: the
only ways out are time or a second user.

Every improvement that mattered so far came from friction during use, not
from thinking about design. The step size felt too large. The place name
came too late in the line. "IJmuiden, in the North Sea" sounded wrong.
None of those were predicted; all three were right.

So the most useful thing you can report is not "this could be better"
but **"here I had to stop and think"**. That hesitation is the data.

## The open questions

**1. The movement line only says what changed.**

Stepping north gives `Katwijk aan Zee 8.5 kilometres SE` rather than the
whole line again. Silence about a thing means it did not change: same
province, same water, same elevation. The full line is 74 characters, the
short one 28.

This is the biggest guess in the design. After ten steps, does the
absence of a region still feel like orientation, or do you lose your grip
on where you are? Ctrl+Space always gives the complete line — do you find
yourself pressing it constantly, or hardly ever?

**2. The step ladder runs from 250 m to 1000 km, starting at 50 km.**

Fifty kilometres was chosen because it covers a country quickly. In
practice the first complaint about this tool was that it felt too coarse.
Is 50 km the right place to start, or should it open at 10?

**3. ~~Ctrl+I for "what lies in between".~~ Settled.**

Ctrl+T now does it, matching the console's `t`. Travelling to the
selected observation moved to Ctrl+Shift+T, which it should have had
from the start: Enter on the item is the way anyone actually does it,
and the shortcut was holding the better letter hostage.

**4. Omission as a convention.**

Beyond the movement line, the tool leaves things out rather than saying
"unchanged" or "none": no islands section when there are no islands, no
roads section when nothing has been fetched. Is absence readable, or does
it leave you wondering whether the layer is missing or the data is?

Ctrl+Y is the answer to half of it: ask, and the silence is named, along
with the threshold that produced it. The open question is now whether
that is enough, or whether having to ask is itself the friction. If you
find yourself pressing it after every second line, omission is not
carrying its weight and the default should change.

**5. "at sea" as a transition.**

Crossing from land to water says `at sea`. Two words. Is that enough of
an event, given that everything else about the answer changes at once:
no elevation, no province, a coast bearing instead of a border?

**6. ~~The full description is around thirty lines.~~ Changed, and now
the question is whether the split is in the right place.**

It is three depths on one key now. Ctrl+D gives where you are, again
adds what is arranged around you, again adds the record. The reason it
is the same key rather than a second one is that a second key has to be
learned before it can help, and this one announces itself.

What is not settled is the cut. Level one is the containment path, the
height and the nearest place; the border and the water sit at level two.
On the coast that may be exactly wrong, since the coast is the thing
that orients you there. If you find yourself pressing Ctrl+D twice by
reflex in some kind of place and never in another, that is the answer.

## What is known to be rough

- Following a road gives its longest stretches, not a route. A motorway
  in OpenStreetMap is two carriageways cut at every junction: the A7 in
  Luxembourg is 57 km in 31 pieces, the longest 9.7 km. A single
  traversal needs graph traversal, which is routing.
- Relief is ranked by how far a landform rises above you, because real
  prominence is not in the data. It behaves well in the Alps and on the
  coast, but it is a proxy.
- Districts are found by a radius guessed from the settlement's
  population, because GeoNames stores a place as a point and not an
  outline. A large city's edge is approximate.
- Prefix and substring search over five million names is a few
  milliseconds, but the first alternate-name lookup of a session costs
  about a second while an index is built.
- Windows and NVDA is what this has been used on. It has not been tried
  with JAWS, Narrator, VoiceOver, or a braille display by anyone but the
  author.
- The console version has been removed. If you were using it, that is
  worth an issue: it means the one interface does not reach you, and
  that is a different problem from the ones listed here.
- The explanation behind Ctrl+Y is the newest thing here and the least
  worn in. It names a threshold and a count; whether that is what you
  wanted to know at the moment you asked is exactly the kind of thing
  the author cannot judge.

## What would help most

Run it for an hour and note where you hesitated. Not what you would
change: where you had to work something out. Then say what you were
trying to do at that moment.

Ctrl+S saves the session to a file, which makes that concrete: send the
trace and say which line you were on. Two keys in it are worth reading
as signals rather than commands. Ctrl+Space means you had lost the
thread. Ctrl+Y means an answer surprised you. Where those cluster is
where the design is not carrying its weight.

Issues, or the accessibility template in `.github/ISSUE_TEMPLATE`.
