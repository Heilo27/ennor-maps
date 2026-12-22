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
| events | {date, text}[] | optional; dates as in Appendix B, for example `"TA 3018 Sep 23"` or `"SR 1341"` |
| sources | {work, ref, checked?}[] | work in `H, FR, TT, RK, App, UT, Silm, Letters, Maps`; ref as `"I.3 Three is Company"` (book.chapter title) or `"App A"`. `checked: false` marks a source not verified against the book's text (from a secondary source or recall); the place card says so. UT and Letters sources must carry `checked: false` until those books are available to check. |

## Feature (GeoJSON)

Lines and polygons for site-scale detail: lanes, walls, hedges, stairs, buildings, fields, small streams, cliffs. Kind `land` is a polygon of dry ground drawn over water, such as a rock promontory or an islet; other area kinds draw under lakes.

Properties: `id`, `name` (nullable), `kind` (see `FEATURE_KINDS`), `positioning`, `note`, `sources`, `place_id` (optional link to a Place).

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

## Text rules

- Sources are Tolkien's own texts only. Do not use films, games (MERP and ME-GIS names marked MERP) or fan wikis.
- Paraphrase. Quotes are 30 words or fewer, with at most one per place.
- Do not invent names. A feature with no name in the texts has `name: null` and a plain description.
