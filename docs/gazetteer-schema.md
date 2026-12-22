# Gazetteer schema

Each file in `web/data/gazetteer/<region>.json` adds detail drawn from Tolkien's texts on top of the ME-GIS base map.

```json
{
  "region": "shire",
  "places": [ Place, ... ],
  "features": { "type": "FeatureCollection", "features": [ Feature, ... ] },
  "routes": [ Route, ... ]
}
```

## Coordinates

- Map coordinates are pseudo lon/lat: `lon = (x - 1,000,000 m) / 111,319.49` on the ME-GIS grid. They are not Earth coordinates.
- One Tolkien mile is `1609.344 / 1.65` ME-GIS metres. The factor 1.65 calibrates the ME-GIS frame to the distances Tolkien states (Shire 40 leagues, Pelargir–Harlond 42 leagues by river, Edoras–Minas Tirith). `scripts/geo.py` holds the one copy of this rule; `scripts/lookup.py` applies it.
- A league is 3 miles.
- The map is the ME-GIS frame after a smooth displacement (the text-distance warp, at most 0.32 degrees) that fits the distances the books state between places, so positions are not on the raw ME-GIS grid. `scripts/warp.py` holds the field and `scripts/apply_warp.py` applies it; `build/scale/applied.json` records which field is in the data.
- Rivers never run over a ridge: each line falls from its source to its mouth on the map's terrain. `scripts/fix_lines.py` applies the corrections to the base river and road layers (`scripts/line_fixes.json`); run it after `apply_warp.py`. The Snowbourn rises below the Starkhorn and runs down Harrowdale past the ford to Edoras (RK V.3); the Nimrodel comes down from the mountains on the west to the Silverlode (FR II.6).

## Place

| key | type | rule |
|---|---|---|
| id | string | `<region>-<slug>`, unique across all files |
| name | string | Tolkien's spelling |
| alt_names | string[] | other names in the texts (Sindarin, Rohirric, Westron) |
| kind | enum | see `PLACE_KINDS` in `scripts/validate_gazetteer.py` |
| rank | 1–8 | label priority: 1 realm-scale, 3 major city, 5 village or landmark, 7 a single building, 8 a room or a stone |
| coords | [lon, lat] | |
| positioning | enum | `canon-map` = shown on Tolkien's maps; `text-derived` = computed from a stated distance or direction; `inferred` = placed to agree with the text where the text gives no position |
| position_note | string | required unless `canon-map`: the derivation, with the textual basis |
| summary | string | 1–2 sentences, paraphrased |
| details | string | optional longer paraphrase: what the texts say it looks like, who lives there, what happened there |
| quote | string | optional, 30 words or fewer, one per place |
| state | enum | optional; the condition the map shows for a place the text describes in two conditions: `ruined`, `standing`, `breached`, `razed`, `rebuilt`. The details field must describe the other condition. |
| events | {date, text}[] | optional; dates as in Appendix B, for example `"TA 3018 Sep 23"` or `"SR 1341"` |
| sources | {work, ref, checked?}[] | work in `H, FR, TT, RK, App, UT, Silm, Letters, Maps`; ref as `"I.3 Three is Company"` (book.chapter title) or `"App A"`. `checked: false` marks a source not verified against the book's text (from a secondary source or recall); the place card says so. UT and Letters sources must carry `checked: false` until those books are available to check. |

## Feature (GeoJSON)

Lines and polygons for site-scale detail: lanes, walls, hedges, stairs, buildings, fields, small streams, cliffs. Kind `land` is a polygon of dry ground drawn over water, such as a rock promontory or an islet; other area kinds draw under lakes.

Properties: `id`, `name` (nullable), `kind` (see `FEATURE_KINDS`), `positioning`, `note`, `sources`, `place_id` (optional link to a Place). Optional rendering properties: `sub` (a style sub-layer name; every ruin remain uses a name starting `ruin`, which the ruin layers in `web/js/ruins.js` draw flat in Map mode and extruded in Earth mode), `h` (extrusion height in metres, a number from 0 to 60), and `state` (as for a Place).

## Route

```json
{
  "id": "route-frodo",
  "name": "Frodo and Sam: Bag End to Mount Doom",
  "travellers": ["Frodo", "Sam"],
  "color": "#d93025",
  "summary": "...",
  "sources": [ ... ],
  "legs": [
    { "date": "TA 3018 Sep 23", "to": "Woody End camp", "camp": true,
      "path": [[lon, lat], ...], "summary": "...", "sources": [ ... ] }
  ]
}
```

A leg covers one day or one stage. Its path follows the roads, rivers and valleys of the base map.

### Leg terrain

Travellers took the road unless the text says there was none, so a leg's path follows the road network by default. `scripts/route_journeys.py` rewrites each leg's path from the road graph (`roads.geojson` plus the gazetteer's road, lane, causeway, bridge, ford and listed track features) and may be rerun at any time, including after a map warp.

| Field | Meaning |
|---|---|
| `terrain` | `road` (written by the script: shortest road path from the previous leg's end to this leg's end), `off-road` (path kept as drawn), `river` (path follows the river line), `lake` (path is the shortest line inside the lake polygon, so a boat crosses open water and rounds the shore), `beside-road` (path runs parallel to the road at an offset). Absent means not yet reviewed; the script leaves such a leg alone if no sensible road path exists. |
| `terrain_note` | Required for `off-road`, `river`, `lake` and `beside-road`: the text basis, quoted (30 words or fewer) or paraphrased. Optional for `road`. |
| `via` | Place names the road path must pass through, in order. Resolved to coordinates when the script runs; an ambiguous name resolves to the match nearest the old path. |
| `offset_mi`, `offset_side` | `beside-road` only: distance in map miles and side (`north`, `south`, `east`, `west`) of the road the path keeps to. The offset tapers to zero at the leg's ends and at any `via` or `on_road` place. |
| `on_road` | `beside-road` only: place names where the travellers stand on the road itself. |
| `fork` | `true` when the leg starts from its own first point instead of the previous leg's end (a party that split from the one before). |

A leg's start is the previous leg's last point (the first leg of a route uses its own first point), so legs join without gaps. Off-road and river legs keep their stated endpoints, and the road legs on either side join them.

## Text rules

- Sources are Tolkien's own texts only. Do not use films, games (MERP and ME-GIS names marked MERP) or fan wikis.
- Paraphrase. Quotes are 30 words or fewer, with at most one per place.
- Do not invent names. A feature with no name in the texts has `name: null` and a plain description.
