# Middle-earth, Google Maps style

An interactive map of Middle-earth. The base geometry comes from the ME-GIS dataset. Detail from Tolkien's texts sits on top: about 320 extra places, site plans (the seven walls of Minas Tirith, Isengard's ring, Helm's Deep, the Bree hedge, Lake-town on its piles), and 9 dated journeys.

## Run

```sh
scripts/build_all.sh          # first time: clones ME-GIS, builds layers, relief tiles, index (~2 min)
python3 -m http.server -d web 8765
open http://localhost:8765
```

After you edit a gazetteer file, run `python3.14 scripts/validate_gazetteer.py && python3.14 scripts/build_index.py`.

## Mac app

A stand-alone macOS app wraps `web/` in a single WKWebView window. It serves the bundled files through a custom `middleearth://` scheme, so it needs no server and no network.

```sh
app-macos/build.sh            # builds dist/Middle-earth.app and dist/Middle-earth.zip (needs Xcode command line tools)
open dist/Middle-earth.app
```

The build copies the current `web/` folder, including `data/` and `tiles/`, into the app, so run `scripts/build_all.sh` first. `dist/` is gitignored because it bundles the derived base data (see the licensing note below). The app is ad-hoc signed; on another Mac, right-click and choose Open the first time.

## Features

Search, place cards with sources and dated events, journeys with a timeline and playback, directions over Tolkien's roads with travel-time estimates, measure distance, right-click "What's here?", Map and Terrain modes, and a scale bar in miles and leagues.

## Data and honesty rules

- Base: [ME-GIS](https://github.com/andrewheiss/ME-GIS) (ME-DEM project). Its README asks users to request permission for use and approves most personal and educational uses. This repo does not commit the derived base data.
- Names invented for MERP (the role-playing game) are filtered out. Terrain geometry from MERP is kept.
- When Tolkien's text and a map disagree, the text wins. Places, site plans and journey paths follow the text's stated distances and directions, and the base map gives way.
- Every summary, date, quote and source is checked against the text of The Hobbit, The Lord of the Rings (with its Appendices) and The Silmarillion. Quotes are verbatim. Dates follow Appendix B. Unfinished Tales is not on this machine. Its facts come from online summaries and recall, and each such source is marked "not checked against the book". Where it disagrees with The Lord of the Rings, The Lord of the Rings wins.
- Every text-derived place has a positioning level: `canon-map`, `text-derived` or `inferred`, with a note. Schema: `docs/gazetteer-schema.md`.
- Scale: the ME-GIS frame is about 1.65 times smaller than the distances Tolkien states. `scripts/geo.py` holds this factor, and the app reads it from `meta.json`. A survey of 13 clean distance statements gives a median of 1.65. Where one scale cannot fit the text, the place moves to fit the text, or the conflict is written in the place's position note (for example, the map is about a tenth too wide between the Anduin and Fangorn for the Three Hunters' 45 leagues).
- The relief is modelled from the mountain crest contours plus synthesized texture. It is not a survey.
