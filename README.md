# Accessible Atlas

A keyboard-driven world atlas for screen reader users. You move across
the map in compass directions and hear where you are, instead of asking
a single targeted question and getting a single answer back.

Works entirely offline once the data is installed.

**Beta.** It works and it is tested, but almost none of it has been
tried by anyone other than its author, who cannot judge whether it reads
naturally because he already knows the grammar. See BETA.md for the
questions this most needs answers to.

## Why this exists

Navigation tools for blind users are egocentric and local: they tell you
what is around you, right now, while you walk. That is useful, and well
served by existing apps.

What is missing is the other thing an atlas does. A map is an object you
can search: you put a finger somewhere, move outward, and build a mental
model of how places relate. Amsterdam is here, so what is north of it,
and how far to the coast? That kind of exploration produces knowledge
you did not know to ask for.

This tool does that with geodata rather than pictures. There is no
rendering anywhere; a map image would not help.

## The three questions

Everything is arranged around three questions rather than around data
layers, because a layer per shortcut means the shortcut list grows with
every source until the tool becomes the thing it was meant to replace.

**Where am I.** One line while moving, and a full description on demand:
the containment path from continent down to district, where inside the
region you are, elevation with its source, which island you are on, the
districts around you, landmarks, roads and railways, the coast or the
border, water, and the nearest places.

**What is around me.** Places within a radius, what lies ahead in the
direction you were going, an elevation profile, the water nearby.

**How does this connect.** What lies between here and another place, as
a sequence rather than a distance: which countries you cross and where,
which rivers, which motorways, where the land rises. Following a line as
movement: a border, a river, a road. Distance to a place, neighbouring
countries with border lengths.

And underneath all three, a fourth: **why does it say that.** Every
answer is a selection. One of forty places gets named, a hill is
mentioned or is not, a section is missing. A sighted reader tells an
empty map from an unmapped one at a glance. Read aloud they are the same
silence, so the rules have to be askable: Ctrl+Y says which thresholds
produced the line you just heard, and Ctrl+K says what the current scale
shows before you go looking.

## What is in it

| Layer | Coverage | Count |
|---|---|---|
| Settlements | worldwide | 4,988,939 |
| Islands | worldwide | 174,992 |
| Districts and neighbourhoods | worldwide | 170,330 |
| Landmarks: relief, transport, water, built | worldwide | 2,281,464 |
| Borders, provinces, disputed areas | worldwide | Natural Earth 10m |
| Rivers, lakes, seas | worldwide | 1,473 / 1,355 / 306 |
| Elevation | worldwide at 1 km | ETOPO 2022 |
| Elevation | per country at 90 m | Copernicus DEM |
| Roads and railways | per country | OpenStreetMap |

The last two are regional on purpose. Copernicus worldwide would be
25,408 tiles and upwards of 66 GB; the OSM planet file is over 70 GB
compressed. You explore anywhere and fetch detail where you go often.

## Install

Windows with NVDA is what this is built for: wxPython gives real Win32
controls, which is why a screen reader can navigate it at all. macOS
works too. Linux has no wxPython wheels on PyPI, so it would have to be
built from source.

You need Python 3.11 or newer, and 3 to 5 GB of disk depending on how
much of the world you want.

**1. Get it, and build an environment.**

```
git clone https://github.com/aradix85/accessible-atlas
cd accessible-atlas
python -m venv .venv
```

Then activate the environment. On Windows:

```
.venv\Scripts\activate
```

On macOS:

```
source .venv/bin/activate
```

Every command below assumes it is active. If one of them is not found,
that is almost always what is missing.

**2. Install.**

```
pip install -e ".[all]"
```

The base install pulls geopandas, shapely, pyproj, numpy and pandas.
All of those have wheels; nothing needs a compiler on Windows or macOS.

`[all]` adds three things on top: wxPython for the interface, rasterio
for the 90 m elevation tiles, and netCDF4, which is only used while
downloading to convert ETOPO. wxPython is a large download. If you want
less, `".[gui,fetch]"` is the smallest set that both runs and can fetch
its own data; you lose the 90 m tiles and fall back to the world
elevation layer everywhere. `[dev]` adds pytest, ruff and mypy.

**3. Fetch the data. This is where the patience goes.**

Nothing works until this runs.

```
atlas-data --minimal
```

That is roughly 500 MB: borders, rivers and lakes worldwide, place
names for six European countries, and world elevation at 2 km. Or take
the whole world, which is what the counts above describe:

```
atlas-data
```

About 2.6 GB, most of it the 12 million GeoNames place names.

Two layers are regional on purpose, because worldwide they are
impossible: Copernicus at 90 m would be 25,408 tiles and upwards of
66 GB, and the OpenStreetMap planet file is over 70 GB compressed. You
explore anywhere and fetch detail where you go often:

```
atlas-data --dem Netherlands Belgium      # 90 m elevation, ~2 MB per degree tile
atlas-data --osm europe/netherlands       # roads and railways, ~60 MB per country
atlas-data --fine-elevation               # world elevation at 1 km instead of 2 km, +1.5 GB
```

Each of those can be run later, on its own, without refetching anything
else. Everything together comes to around 5 GB.

The first start after a fetch spends roughly a minute building a cache.
After that it opens in two and a half seconds and answers in
milliseconds.

**4. Check it, then run it.**

```
atlas-doctor
atlas-gui
```

`atlas-doctor` is the first thing to run whenever anything is odd. It
reports, per layer, what is present and what is missing, and whether the
basics behave. `atlas-doctor 52.07 4.30` does the same for a single
point, including which source answered for it.

### Where the data lands

In `./data` next to `pyproject.toml` when you installed from a checkout
as above. Otherwise in the platform data directory, which on Windows is
`%LOCALAPPDATA%\AtlasExplorer\data`.

Set `ATLAS_DATA_DIR` to put it anywhere else. Nothing is stored by
absolute path, so moving the folder and pointing that variable at it is
enough — worth knowing before you download five gigabytes onto a drive
you did not mean to fill.

### The rest of atlas-data

`--status` says what is installed. `--check` looks for newer versions of
the sources and downloads nothing. `--update` fetches them and clears
the parsed caches, which matters more than it sounds: those caches are
built from the downloads and know nothing about them, so leaving them in
place after a refresh means the new data is on disk and the old data is
what you read. `--rebuild` clears them on their own.

Ctrl+Shift+P in the interface lists every command with its shortcut.

## One interface

Windows with NVDA is what this is built for. wxPython gives real Win32
controls, which is why a screen reader can navigate it at all: nothing
is custom-drawn, so your reader already knows how to handle everything.
It works on macOS too. There are no wxPython wheels on PyPI for Linux,
so Linux needs a source build and is not claimed.

Every observation becomes a separate item in a list, which gives you
three things a scrolling console cannot: normal screen reader navigation
through your observations, a clean braille line per item instead of a
stream, and the ability to read back through where you have been without
the map moving.

There used to be a console version as well. It began as a first test and
stayed, and by the end it held a second copy of the whole tool: its own
position, step ladder, history, zoom and wording. Two copies do what two
copies do. `p Springfield` asked which one in the interface and quietly
took the largest in the console; landmarks were queried with the relief
threshold on one side and without it on the other; the whole "say only
what changed" design existed in one of them. Merging them was the fix,
and having one is what stops it coming back.

Two smaller things went with it. The console help was a hand-written
list of every key, which had drifted four commands out of date. The
interface builds its command list from the menu bar, so it cannot. And
the README's key table no longer has to describe two of everything.

## GUI layout

Three panes, in tab order:

| Pane | What | Focus key |
|---|---|---|
| Map | where you are; movement keys work here | F6 |
| Observations | one item per thing said; read back through it | F7 |
| Details | full description of the current spot | F8 |

Arrow keys move the map, but only while the map pane has focus. Inside
the observations list they keep doing what your screen reader expects.

Reading through observations never moves you. Enter on an item, or
Ctrl+Shift+T, travels to what that line refers to.

The menu bar is the model. Six menus, and the middle three are the three
questions, in order:

| Menu | What is in it |
|---|---|
| Move | the eight directions, step size, zoom, back and forward |
| Where am I | position, full description, why this answer, what this scale shows |
| What is around me | look ahead, elevation profile, water, landmarks, places within a radius |
| How does this connect | what lies in between, distance to, follow a line, neighbouring countries |
| Go | countries, places, bookmarks, where have I been |
| Data | what is installed, coverage of where I have been, inspect this point |

A new layer joins an existing question rather than getting a menu of its
own. That is the rule that keeps the shortcut list from growing with
every source until the tool becomes the thing it was meant to replace.

Every action is in a menu with a shortcut, so nothing has to be
memorised to be discoverable.

## Keys

Movement uses WASD with the diagonals on the surrounding keys, so the
layout matches the geographic directions. The arrow keys do the same
thing, and both work only while the map pane has focus:

```
q w e        northwest  north  northeast
a   d        west              east
z s c        southwest  south  southeast
```

| Shortcut | Action |
|---|---|
| `Ctrl+Up` `Ctrl+Down` | step size, 250 m to 1000 km |
| `Ctrl+Enter` | zoom into a town, or back out again |
| `Alt+Left` `Alt+Right` | back and forward through history |
| `Ctrl+Space` | say position: the full line, always |
| `Ctrl+D` | full description; press again to go deeper |
| `Ctrl+Y` | why this answer: the thresholds behind it |
| `Ctrl+K` | what this step size shows |
| `L` | what lies ahead, without walking there |
| `V` | elevation profile |
| `K` | water in the area |
| `U` | landmarks: stations, airports, bridges |
| `R` | places within a radius |
| `N` | neighbouring countries with border lengths |
| `Ctrl+T` | what lies between here and a place |
| `Ctrl+F` | how far is it to |
| `Ctrl+B` | follow a border, a river or a road |
| `Ctrl+G` | go to a country |
| `Ctrl+P` | go to a place |
| `Ctrl+M` | set a bookmark |
| `Ctrl+J` | go to a bookmark |
| `Ctrl+H` | where have I been |
| `Ctrl+E` | find in what has been said |
| `F3` | find next |
| `Ctrl+S` | save this session to a file |
| `Ctrl+Shift+T` | travel to the selected observation |
| `Ctrl+Shift+P` | every command, with its shortcut |
| `Ctrl+Q` | quit |

The Data menu has no shortcuts: what is installed, coverage of where you
have been, and inspect this point are things you go looking for rather
than reach for mid-movement.

A test compares this table against the menu bar in both directions. It
was written because the table had gone four commands out of date, one of
them the transect the tool is organised around.

## Layout

```
src/accessibleatlas/
├── paths.py          where data lives
├── data/             elevation, places, water, transport, sources, fetch
├── core/             geo, navigate, scale
└── ui/               phrasing, session, explorer, gui, doctor
```

| Module | Job | Depends on |
|---|---|---|
| `data.elevation` | elevation, two layers with fallback | nothing |
| `data.places` | place names: load, filter, search | nothing |
| `data.water` | rivers, lakes, seas | nothing |
| `data.transport` | roads and railways, where fetched | nothing |
| `data.sources` | provenance, coverage, updates | data layer |
| `data.fetch` | downloading, the only thing that goes online | data.sources |
| `core.geo` | query everything, return pure data | data layer |
| `core.scale` | what a step size decides | data layer |
| `core.navigate` | history, bookmarks, looking, areas | core.geo |
| `ui.phrasing` | what to say and how briefly | core |
| `ui.session` | exploration state, interface-independent | core, ui.phrasing |
| `ui.explorer` | console interface | ui.session |
| `ui.gui` | wxPython interface | ui.session |
| `ui.doctor` | what is installed, and what answered here | core, data |

Network code exists only in `data.fetch` and `data.sources`. The whole
query side is network-free, so offline operation is a property rather
than a promise. A test enforces this.

`core.scale` is the one place that answers what a step size means. The
step size is not only how far an arrow key takes you: it decides which
settlements are worth naming, how far a landform has to rise to count,
and which road classes are not noise. Those three ladders live with the
data they belong to, and this module reads them together, so both
interfaces build their query and their explanation of that query from
the same table.

`ui.session` holds everything both interfaces need, and both use it. It
contains no widgets and no printing, which means it is testable without
wxPython installed. `ui.explorer` and `ui.gui` are key maps and widgets
over it and nothing else; a test asserts that neither keeps a position,
a step ladder or a history of its own, because for a while the console
kept all three and the two interfaces answered the same question
differently.

`ui.phrasing` is meant to be rewritten. That is where the real design
work sits (which three of forty places do you name?), while the layers
below stay stable. Every user-facing string lives there, including
dialog prompts and the console help, so rewording or translating happens
in one place. A test asserts that neither interface phrases anything
itself.

## Data sources

No single source wins everywhere. Measured, places in the same 60 by
60 km box:

| Region | Natural Earth | GeoNames cities500 | GeoNames full | Overture |
|---|---|---|---|---|
| Netherlands | 3 | 296 | 888 | **1960** |
| Ukraine | 1 | 97 | **513** | 494 |
| DR Congo | 0 | 0 | **75** | 4 |

Overture is richest in the West and nearly empty in Africa. The full
GeoNames dump is the only one that works everywhere. Natural Earth is
excellent at overview scale and unusable below it.

**Never use the GeoNames `cities500` extract.** It filters on *known*
population above 500, and in poorly surveyed countries that figure is
missing, so real places drop out. DR Congo has 118 places in cities500
and 37,236 in the full country dump, a factor of 316. At point
(-2, 23) cities500 finds Lodja at 181 km while the full dump has
Bokwankusu at 18 km.

Continental coverage in places per 10,000 km²: Europe 43, Asia 18,
Oceania 7, South America 7, Africa 4.5. Per country it ranges from Italy
(394) to South Sudan (0.36).

| Source | What | Licence |
|---|---|---|
| Natural Earth 10m | countries, provinces, disputed areas, rivers, lakes, seas | public domain |
| GeoNames | 12 million place names | CC BY 4.0 |
| ETOPO 2022 | world elevation | public domain (NOAA) |
| Copernicus DEM | elevation at 90 m | free, attribution required |
| OpenStreetMap via Geofabrik | roads and railways, per country | ODbL 1.0, attribution required |

**Attribution.** Roads and railways come from OpenStreetMap, licensed
under the Open Database License 1.0. Wherever that data is shown, OSM has
to be credited, and a derivative database that is published has to keep
the same licence. Data you download and read locally is plain use, not
redistribution. GeoNames is CC BY 4.0 and Copernicus requires attribution
too; Natural Earth and ETOPO are public domain.

Roads and railways are per region, not worldwide, and that is not a gap
to be filled. The OSM planet file is over 70 GB compressed, and a country
extract is 1 to 2 GB before filtering. Natural Earth was measured first
and cannot substitute: its 25,413 railway lines carry no name column at
all, and of its 56,600 roads only 19 percent have a name, which in the
Netherlands turns out to be bare numbers like "35" and "314".

One limit worth stating plainly: a road cannot be followed end to end
from this data. The A7 in Luxembourg is 57 km but breaks into 31 separate
runs, the longest 9.7 km, because the two carriageways are separate lines
and every junction cuts them. Following one properly needs graph
traversal, which is routing and a different project. What the tool offers
is the longest stretches, and it says so.

## Elevation

| Source | Resolution | Size | Where |
|---|---|---|---|
| ETOPO 2022 60s | 2 km | 467 MB | worldwide, default |
| ETOPO 2022 30s | 1 km | 1.9 GB | worldwide, `--fine-elevation` |
| Copernicus DEM | 90 m | ~2 MB per degree tile | countries of choice |

Automatic fallback: the fine tile when present, otherwise the world
layer. The source is always reported, because the difference is
resolution rather than noise.

All figures below were measured on one machine, with the layers switched
off one at a time so each can be seen on its own. Reference heights are
published survey figures, not measurements from this data. Coordinates
are given so the numbers can be reproduced:

| Location | Point | 2 km | 1 km | Copernicus 90 m | Reference |
|---|---|---|---|---|---|
| The Hague | 52.0705, 4.3007 | 3 | 1 | 2.4 | 3 |
| Vaalserberg | 50.7543, 6.0208 | 273 | 300 | 321.4 | 322 |
| Signal de Botrange | 50.5011, 6.0906 | 666 | 683 | 688.4 | 694 |
| Zugspitze | 47.4211, 10.9853 | 2389 | 2695 | not fetched | 2962 |
| Mont Blanc | 45.8326, 6.8652 | 4009 | 4448 | not fetched | 4806 |
| Ben Nevis | 56.7969, -5.0036 | 982 | 1158 | not fetched | 1345 |
| Kilimanjaro | -3.0674, 37.3556 | 5727 | 5758 | not fetched | 5895 |
| Everest | 27.9881, 86.9250 | 8157 | 8354 | not fetched | 8849 |

Mean absolute error over these eight points: 334 m at 2 km, 185 m at
1 km. Over the three with Copernicus coverage: 2 m.

Everest shows the limit. At 2 km the peak is averaged away, and even at
1 km it is still 495 m short. Summits are the worst case for any grid,
because a peak is by definition the value a cell averages out. For real
accuracy you need Copernicus tiles, and only where you fetched them.

One caveat on the Copernicus column: it is a surface model, so it
includes buildings and tree canopy, and in a city it shifts by metres
over tens of metres. Ten metres from the point above, The Hague reads 5.3
rather than 2.4. A single urban point is not a reproducible figure unless
the coordinate is exact.

**GLO-30 was tested and rejected.** Copernicus also comes at 30 m, but
that costs 43 MB per degree tile against 5 MB. Across a 200-point
transect through the Eifel they differ by 2.3 m on average. The extra
detail sits between sample points, not in the point value, so an
explorer reading point by point gains nothing.

Speed, from `atlas-doctor --bench` with the worldwide dataset loaded:
elevation lookup 29 microseconds, place lookup 0.6 ms, a brief
`describe()` 3.2 ms, a full one 4.3 ms. Layers load in 2.4 s at startup.
An online elevation API would be 50 to 200 ms per point.

## What the tool says out loud

**Disputed territories.** The Natural Earth country layer silently picks
a side; Crimea is filed under Russia. The disputed-areas layer is
queried separately, and the tool reports "Admin. by Russia; Claimed by
Ukraine" along with a note that the base map takes a position here.

**Thin coverage.** In areas mapped a hundred times more sparsely than
Europe, the tool says so. This is an accessibility concern: a sighted
user sees an empty map and knows data is missing, while someone hearing
the map hears only silence, and silence sounds exactly like emptiness.

**Elevation resolution.** See above.

**How much you asked for.** The full description runs to about thirty
lines, which is a lot to hear when you wanted one thing. Ctrl+D gives
where you are: the containment path, the height, the nearest place.
Pressing it again adds what is arranged around you, islands through
water. A third press adds the record: coordinates, which layer answered,
memberships, notes. Every level but the last says that there is more,
because a second key nobody is told about is the same as not having one.
Moving starts over.

**Its own thresholds.** Ctrl+Y explains the line you just heard: which
settlement was named and how many closer ones the scale left out, which
layer answered for height and whether a 90 m tile exists here, why a
section is absent. Ctrl+K states the same rules ahead of time, as what
this scale shows. The rules were always there, in three tables in three
files, applied silently. The only way to learn them was to read this
file, once, before you had anything to attach them to.

**What you did.** The observations list is the record of a session, and
Ctrl+S writes it to a file. That is the one thing this tool produces
worth keeping: not an answer but a reading. It is also the practical way
to report friction, since "here I had to stop and think" is hard to
reconstruct afterwards and trivial to point at in a file. Ctrl+E
searches the list and F3 walks the matches, without rebuilding it: with
a screen reader, losing your place in a long list is the expensive
thing.

**Where the data runs out.** The Data menu says what is installed,
which areas you have crossed that have only the coarse layer along with
the command to fix it, and this point layer by layer. The last of those
is what `atlas-doctor` has always printed; it needed wiring in, because
an inspection tool you have to quit the program to reach is one you use
after giving up rather than while wondering.

## Place filtering

GeoNames' `fclass=P` holds not just settlements but city districts and
abandoned villages. Unfiltered, The Hague returns neighbourhoods:

| Unfiltered | Filtered |
|---|---|
| Schildersbuurt 0.4 km | The Hague 0.7 km |
| Schilderswijk 0.6 km | Voorburg 4.1 km |
| The Hague 0.7 km | Rijswijk 4.2 km |

Kept: `PPL`, `PPLA`–`PPLA5`, `PPLC`, `PPLG`, `PPLL`, `PPLS`, `PPLF`.
Dropped: `PPLX` (district), `PPLH` (historic), `PPLW`, `PPLQ`, `PPLR`,
`PPLCH`.

Duplicates are removed as well: two places within 3 km with closely
matching names count as one. Search works on local names, so "Den Haag"
resolves to "The Hague" through the `alternatenames` field.

## Water

Natural Earth physical, 5 MB: 1473 rivers, 1355 lakes, 306 seas and
gulfs. Answers "which river runs here" and "which sea am I in".

Note the scale: this is 10m data for world maps. The Rhine is there,
small local streams are not. Natural Earth still classifies the
IJsselmeer as an alkaline lake, which was true until the Afsluitdijk
closed it off in 1932; that is corrected.

## Tests

```
pytest                                     full suite
pytest -m "not slow"                       skip slow tests
pytest --cov --cov-report=term-missing     coverage
ruff check .                               style and common errors
mypy .                                     type checking
```

Ruff and mypy also run as tests, so a regression shows up.

They find different things than the tests do. Tests check the paths you
thought of; these two find the paths you did not. What they caught here:
eleven overly broad `except Exception` blocks that treated a corrupt
elevation tile the same as a programming error, a type annotation that
lied, a dead variable left over from a rewrite, and a `zip()` without
`strict=` that could silently shorten an elevation profile.

Two real bugs came out of the test suite itself:

**Cumulative drift.** Moving geodesically looks more correct, but on an
ellipsoid the reverse azimuth is not azimuth+180. East then west shifted
501 metres per round trip; after fifty round trips you were 25 km south
without noticing. `move()` now follows the parallel and meridian grid
for the cardinal directions, which is exactly reversible. The cost is
0.2% distance error on east-west movement.

**A crash on countries with no shared border.** Following the border
between the Netherlands and Australia made shapely trip over an empty
geometry.

Both had the same failure mode, and it is the one this kind of tool is
most vulnerable to: a *plausible wrong answer*. No crash, no error, just
a number that sounds like any other number.

## Known limitations

**Border lengths run 10 to 20 percent low.** Natural Earth 10m
generalises. The Ukraine-Russia border measures 1670 km against an
official figure near 1974 km. Fine for comparison, not for citation.

**Copernicus is a surface model.** It measures tree canopy and
buildings, not bare ground. In forest it reads up to 30 m high.

**GeoNames over HTTPS failed on some networks** with a TLS error, so the
fetch script uses HTTP for GeoNames.

**This is geodata, not maps.** Coordinates, polygons and elevation
numbers. Nothing is drawn, so there is nothing to show a sighted person
or export as an image. That would be a separate layer.

**The explanation costs a query.** Ctrl+Y asks how many places there
would have been without the population threshold, which costs about as
much as the answer did. That is why it is a key you press rather than
something carried on every step: a movement has to stay under the point
where a pause becomes a question.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Bug reports and accessibility
feedback are especially welcome; the author cannot test every screen
reader and platform combination.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).

Data sources carry their own licences, listed above. GeoNames requires
attribution under CC BY 4.0; Copernicus DEM likewise.
