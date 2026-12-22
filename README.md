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

## Windows app

A stand-alone Windows app wraps the same `web/` folder in an Edge WebView2 window. It maps `web/` to `https://middleearth.local/` inside the app, so it needs no server and no network. It is a small C# WinForms program in `app-windows/`.

To run it:

1. Unzip `Middle-earth-Windows-x64.zip` (most PCs) or `Middle-earth-Windows-arm64.zip` (Windows on Arm).
2. Run `Middle-earth.exe` from the unzipped `Middle-earth` folder. Keep `WebView2Loader.dll` and the `web` folder next to it.
3. The exe is unsigned, so SmartScreen shows "Windows protected your PC". Choose More info, then Run anyway.

The app needs the Microsoft Edge WebView2 Runtime. Current Windows 10 and Windows 11 include it; if it is missing the app offers the download page. The app keeps its browser data in `%LocalAppData%\Middle-earth\WebView2`. Setting `MEMAP_DEBUG=1` turns on developer tools and the context menu, and `MEMAP_WEB` points the app at another web folder.

```sh
app-windows/build.sh   # builds dist/Middle-earth-Windows-x64.zip and dist/Middle-earth-Windows-arm64.zip
./build-apps.sh         # the Mac app and both Windows zips from the same web/ folder
```

The Windows build runs on a Mac. It needs the .NET 10 SDK (install it into `~/.dotnet` with `dotnet-install.sh --channel 10.0 --install-dir ~/.dotnet`) and Xcode command line tools, which draw the icon with the same generator as the Mac app. `RIDS="win-x64"` builds one architecture only. The zips are self-contained, so no .NET install is needed on the PC, and they copy `web/` at build time, so run `scripts/build_all.sh` first, as for the Mac app. `build-apps.sh` is the app packager; `scripts/build_all.sh` is the data pipeline.

## Features

Search, place cards with sources and dated events, journeys with a timeline and playback, directions over Tolkien's roads with travel-time estimates, measure distance, right-click "What's here?", Map, Terrain and Earth modes, and a scale bar in miles and leagues.

## Earth mode

Earth is a third base layer in the layer switcher, like Google Maps' satellite view. It shows satellite-style imagery on real 3D terrain, with the vector labels, routes and gazetteer detail on top. The 2D/3D button above the compass tilts the camera; right-drag or ctrl-drag rotates and tilts it. Map and Terrain modes are unchanged, and the Earth option appears only when `web/tiles/earth.json` exists.

The terrain is a facsimile of real mountain ranges built on the original maps. `scripts/build_terrain.py` upsamples the DEM to a Web Mercator z10 grid (153 m per pixel), erodes the mountain and hill masks with a stream-power model (dendritic drainage, sharp crests), raises a summit at every gazetteer place of kind `peak`, `hill` and `beacon` (rank sets the height), carves rivers, keeps lakes flat and leaves the coastline and the range positions where they were. Before the erosion, a `shape` step reshapes the sculpted DEM along crest lines listed in `scripts/terrain_specs.py` (White Mountains, Ered Lithui, Iron Hills, Erebor, Emyn Muil and the others): each crest line is snapped to the local maximum of the smoothed DEM, then raised with a ridge profile, so crests sit on real ridges instead of label lines. The same file holds the Ephel Duath and Morgai profile (cliff, trough, lower ridge, plain), the Orodruin cone and the high summits. The shaped grid is cached as `build/terrain/base_shaped.npy` and changes to the specs or the shaping code invalidate the erosion cache. It then writes Terrain-RGB (terrarium) tiles to `web/tiles/terrain/` and imagery tiles to `web/tiles/imagery/` (land only; sea tiles are absent and the app treats the 404 as sea).

```sh
python3.14 scripts/build_terrain.py                      # all stages (about 15 min: erosion 12, elevation 1, tiles 2); reads the gazetteer places at build time
python3.14 scripts/build_terrain.py elevation dem imagery  # after new peaks land in web/data/gazetteer/peaks.json (the erosion is cached)
python3.14 scripts/build_terrain.py erode --reerode      # redo the erosion after changing its parameters
```

Stages are `shape` (runs on its own for inspection, 10 s), `erode`, `elevation`, `dem` and `imagery`. `--quant` sets the terrarium step in metres and `--quality` the WebP quality; together with the maximum zooms they keep the tiles within the size budget the Mac app bundles. Scratch files live in `build/terrain/`. The Earth tiles under `web/tiles/` are about 225 MB (terrain 60 MB, imagery 97 MB, relief 68 MB), against a 350 MB budget; the Mac app bundles them (about 246 MB app, 209 MB zip). `web/tiles/` is gitignored.

## Data and honesty rules

- Base: [ME-GIS](https://github.com/andrewheiss/ME-GIS) (ME-DEM project). Its README asks users to request permission for use and approves most personal and educational uses. This repo does not commit the derived base data.
- Names invented for MERP (the role-playing game) are filtered out. Terrain geometry from MERP is kept.
- When Tolkien's text and a map disagree, the text wins. Places, site plans and journey paths follow the text's stated distances and directions, and the base map gives way.
- Every summary, date, quote and source is checked against the text of The Hobbit, The Lord of the Rings (with its Appendices) and The Silmarillion. Quotes are verbatim. Dates follow Appendix B. Unfinished Tales is not on this machine. Its facts come from online summaries and recall, and each such source is marked "not checked against the book". Where it disagrees with The Lord of the Rings, The Lord of the Rings wins.
- Every text-derived place has a positioning level: `canon-map`, `text-derived` or `inferred`, with a note. Schema: `docs/gazetteer-schema.md`.
- Scale: the ME-GIS frame is about 1.65 times smaller than the distances Tolkien states. `scripts/geo.py` holds this factor, and the app reads it from `meta.json`. A survey of 13 clean distance statements gives a median of 1.65. Where one scale cannot fit the text, the place moves to fit the text, or the conflict is written in the place's position note (for example, the map is about a tenth too wide between the Anduin and Fangorn for the Three Hunters' 45 leagues).
- The relief is modelled from the mountain crest contours plus synthesized texture. It is not a survey.
