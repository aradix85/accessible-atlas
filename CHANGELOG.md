# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0b1] - beta

Renamed to Accessible Atlas.

### Added

- Roads and railways from OpenStreetMap through Geofabrik, per country,
  under ODbL 1.0. Natural Earth was measured first and cannot do this:
  its 25,413 railway lines carry no name column at all, and of its 56,600
  roads only 19 percent have a name, which in the Netherlands are bare
  numbers like "35". Each extract is 1 to 2 GB and 87 percent of it is
  footpaths and driveways, so it is filtered to the classes that orient
  and the download is deleted: 2 GB becomes 64 MB.
- Landmarks, 2,281,464 of them, all from data already on disk: mountains,
  peaks, passes, volcanoes, capes, valleys, cliffs, airports, harbours,
  railway stations, bridges, lighthouses, dams, streams, lakes and
  canals. Natural Earth gives 1,473 rivers; GeoNames gives 991,687
  streams, which is the brook behind your house rather than the Rhine.
- Districts and neighbourhoods, 170,330. They were deliberately excluded
  before because they crowded The Hague out of its own answer; as a
  separate zoom level nothing competes with them.
- Islands, 174,992, and the arrangement around them. On Terschelling that
  turns "Friesland, Netherlands" into a chain: Vlieland to the west,
  Ameland to the east.
- `geo.transect()`: what lies between two points as a sequence rather
  than a distance. Countries crossed and where, rivers, motorways, where
  the land rises. `t <place>` in the console, Ctrl+I in the interface.
- One follow verb for a border, a river or a road, replacing the
  border-only version. A border is an agreement whose shape says little;
  a river goes somewhere.
- Zooming into a town: jumps to the centre, drops the step to 500 m and
  brings out districts. Steps of 250 m and 500 m were added for it.
- The containment path, continent through district, and where inside the
  region you are. Treaty and union membership as a separate axis, because
  Cyprus is in the EU and geographically in Asia.
- A movement line that reports only what changed. 74 characters become
  28, and silence about a thing means it did not change.
- A command list on Ctrl+Shift+P, deliberately a plain choice dialog: a
  filter-as-you-type palette moves the selection in a list that does not
  have focus, and that is not announced.
- A coverage report on `o`: which visited areas had only the world
  elevation layer, and the command to fetch the rest. A report and not an
  automatic download, because fetching on arrival makes one keypress cost
  3 ms and the next twenty minutes.
- `--update` refreshes changed sources and clears the caches built from
  them; `--rebuild` clears the caches alone.
- One window only, and the position in the window title.

### Fixed

- Marine polygons claimed to contain any island they covered, so standing
  on Texel reported being in the North Sea while the same output gave the
  coast 2.9 km away.
- `_bearing_to_geometry` searched for the nearest point in degrees, and a
  degree is not a distance: at 56 N a degree of longitude is 62 km
  against 111 km for latitude. From the North Sea it reported a coast
  326 km away while a town standing on that coast was 285 km off. This
  had been skewing every border, coast and water distance outside the
  tropics.
- `fetch_data.py` knew no two-letter country codes and fell through to a
  loose name match that took the first hit: `NL` fetched Finland, `BE`
  Belarus, `DE` the Democratic Republic of the Congo, `UA` Nicaragua.
  Every `--dem` example in the documentation fetched the wrong country
  without any error.
- Place search stopped at the first non-empty tier, so a query matching a
  real primary name never consulted the alternate-name index: "den haag"
  returned a hamlet in South Africa.
- A geopandas predicate reads as `input.predicate(tree)`, so asking
  whether a point contains a country is always false. Every transect
  reported open water for the whole route, silently.
- Startup went from 46 seconds to 2.5. Text columns are one UTF-8 buffer
  with offsets, decoded per row, and country, region and feature code are
  codes against a small vocabulary: 25 million Python string objects
  removed, which is where the time was going.
- Place lookup tested five million rows per query, 92 ms on every
  keypress. A latitude index brings it to 4 ms. Prefix search went from
  1.5 s to 2.4 ms via a head key, substring from 3.8 s to 8.8 ms by
  scanning the byte buffer.
- Commands that did not move you were silent, because what a screen
  reader announces is the accessible name of the focused control
  changing, and only refresh() did that.
- The data directory was chosen by testing whether `data/` existed, which
  it never does on a fresh checkout, so the first download went to the
  platform directory and stayed there.
- A quota per category, three times over: forty metro stations buried the
  port of Rotterdam, the two nearest landforms at Zermatt were local
  rises while the Matterhorn went unmentioned, and a shortlist of the
  sixty nearest roads in Steenbergen was sixty streets so the A4 never
  entered the running. A cheap filter has to preserve the variety the
  expensive one sorts.
- Relief is ranked by rise above the observer, not absolute height. Around
  Zermatt everything is above 2000 m so an absolute floor filtered
  nothing; on the coast it filtered everything.
- The classifiers claimed OS independence, the CI built wxPython from
  source on Linux, and the data cache key had no month despite the
  comment saying so.

### Changed

- The one-line summary leads with the place name; the region answers the
  question you only have when the name meant nothing.
- Coordinates moved to the end of the full description. They answer a
  question you rarely have, and ordering by precision put the least-asked
  line first.
- The README elevation table was re-measured with each layer isolated,
  and now states its coordinates. The 2 km column reproduced exactly; the
  Copernicus column did not, because a surface model in a city shifts by
  metres over tens of metres.
- Console help is grouped by question rather than by mechanism.

## [0.1.0]

First release.

### Added

- Keyboard navigation across the world map in eight compass directions,
  with nine step sizes from 1 km to 1000 km.
- Per point: country, province or oblast, elevation with source
  attribution, nearest places with distance and direction, distance to
  coast or border and which country lies beyond.
- Explicit reporting of disputed territories. The Natural Earth country
  layer silently files Crimea under Russia; the disputed-areas layer is
  queried separately and the ambiguity is stated out loud.
- Coverage warnings in thinly mapped regions, because silence in audio
  output is indistinguishable from emptiness.
- Rivers, lakes and seas.
- Looking ahead in a direction without walking there.
- History with back and forward, and persistent bookmarks.
- Distance to a named place, and listing places within a radius.
- Following a border as movement rather than as a list.
- Elevation profile described in words.
- Full offline operation. Only the fetch script and the update check
  touch the network.
- `atlas-doctor` for diagnosing installation and data problems.

### Fixed

- Cumulative drift when moving. On an ellipsoid the reverse azimuth is
  not azimuth+180, so east followed by west shifted 501 metres per round
  trip, reaching 25 km after fifty round trips. Cardinal movement now
  follows the parallel and meridian grid, which is exactly reversible.
- Crash when following a border between countries that do not share one.
- Place results polluted by city districts. GeoNames `fclass=P` includes
  neighbourhoods and abandoned settlements; these are now filtered by
  feature code and deduplicated.
