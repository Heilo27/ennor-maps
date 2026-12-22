export const COLORS = {
  water: "#9fd3f5",
  waterLabel: "#3b7db6",
  land: "#f4f2ed",
  forest: "#c6e5c3",
  forestDark: "#b4dbb0",
  clearing: "#e4efd9",
  marsh: "#d3ece4",
  hills: "#ebe6dc",
  volcanic: "#d9d2cd",
  stone: "#e2ddd6",
  river: "#8ccaf2",
  road: "#ffe39a",
  roadCase: "#f1c04f",
  lane: "#ffffff",
  laneCase: "#d6d3cc",
  label: "#3c4043",
  regionLabel: "#8a7f73",
  mountainLabel: "#7b5e47",
  halo: "rgba(255,255,255,0.92)",
};

export const KIND_GROUP = {
  city: "settlement", town: "settlement", village: "settlement", hamlet: "settlement",
  house: "lodging", inn: "lodging", farm: "lodging", mill: "lodging", hall: "lodging", harbour: "water",
  fortress: "military", tower: "military", gate: "military", battlefield: "military", camp: "military",
  ruin: "heritage", tomb: "heritage", stone: "heritage", landmark: "heritage", well: "heritage",
  peak: "nature", hill: "nature", rock: "nature", tree: "nature", glade: "nature", wood: "nature", valley: "nature",
  field: "nature", cave: "nature", island: "nature", region: "nature", marsh: "nature", mine: "heritage",
  falls: "water", spring: "water", pool: "water", lake: "water", ford: "water", ferry: "water", bridge: "water",
  pass: "route", stair: "route", beacon: "beacon",
};

export const GROUP_COLOR = {
  settlement: "#5f6368", lodging: "#e8710a", military: "#c5221f", heritage: "#8d6e63", nature: "#1e8e3e",
  water: "#1a73e8", route: "#9334e6", beacon: "#f29900",
};

export const RANK_MINZOOM = [0, 3.2, 4.6, 5.8, 7.0, 8.4, 9.8, 11.6, 13.4];


const FONT = ["Noto Sans Regular"];
const AREA_MAXZOOM = [0, 8.5, 10.5, 13, 24, 24, 24, 24, 24];
const FONT_MED = ["Noto Sans Medium"];
const FONT_IT = ["Noto Sans Italic"];

export function buildStyle(base) {
  const src = (f) => ({ type: "geojson", data: `${base}data/${f}`, tolerance: 0.25 });
  return {
    version: 8,
    glyphs: `${base}fonts/{fontstack}/{range}.pbf`,
    sources: {
      land: src("land.geojson"),
      lakes: src("lakes.geojson"),
      wetlands: src("wetlands.geojson"),
      forests: src("forests.geojson"),
      hills: src("hills.geojson"),
      volcanic: src("volcanic.geojson"),
      stonefields: src("stonefields.geojson"),
      rivers: src("rivers.geojson"),
      roads: src("roads.geojson"),
      labels: src("line_labels.geojson"),
      places: { type: "geojson", data: `${base}data/places_all.geojson`, promoteId: "id" },
      detail: { type: "geojson", data: `${base}data/features_all.geojson`, tolerance: 0.1 },
      relief: { type: "raster", tiles: [`${base}tiles/relief/{z}/{x}/{y}.png`], tileSize: 256, minzoom: 4, maxzoom: 10,
        bounds: [-9, -9, 9, 9] },
      route: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      routeStops: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      tool: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      traveller: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
    },
    layers: [
      { id: "sea", type: "background", paint: { "background-color": COLORS.water } },
      { id: "land", type: "fill", source: "land", paint: { "fill-color": COLORS.land, "fill-antialias": true } },
      { id: "hills", type: "fill", source: "hills", paint: { "fill-color": COLORS.hills, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.5, 9, 0.8] } },
      { id: "volcanic", type: "fill", source: "volcanic", paint: { "fill-color": COLORS.volcanic, "fill-opacity": 0.8 } },
      { id: "stonefields", type: "fill", source: "stonefields", paint: { "fill-color": COLORS.stone } },
      { id: "forests", type: "fill", source: "forests", filter: ["!=", ["get", "cls"], "clearing"],
        paint: { "fill-color": ["case", ["has", "name"], COLORS.forest, COLORS.forest], "fill-opacity": 0.95 } },
      { id: "clearings", type: "fill", source: "forests", filter: ["==", ["get", "cls"], "clearing"], paint: { "fill-color": COLORS.clearing } },
      { id: "wetlands", type: "fill", source: "wetlands", paint: { "fill-color": COLORS.marsh } },
      { id: "wetlands-hatch", type: "line", source: "wetlands", minzoom: 8, paint: { "line-color": "#a9d6c5", "line-width": 0.8, "line-dasharray": [2, 2] } },
      { id: "detail-area", type: "fill", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["field", "garden", "area", "valley", "quarry"]]],
        minzoom: 9, paint: { "fill-color": ["match", ["get", "kind"], "field", "#e3f0d2", "garden", "#d7ecc8", "quarry", "#e0d8cc", "#efe9df"], "fill-opacity": 0.85 } },
      { id: "detail-wood", type: "fill", source: "detail", filter: ["==", ["get", "kind"], "wood"], minzoom: 8, paint: { "fill-color": COLORS.forestDark, "fill-opacity": 0.9 } },
      { id: "detail-marsh", type: "fill", source: "detail", filter: ["==", ["get", "kind"], "marsh"], minzoom: 8, paint: { "fill-color": COLORS.marsh } },
      { id: "relief", type: "raster", source: "relief", paint: { "raster-opacity": 0.0, "raster-resampling": "linear", "raster-fade-duration": 150 } },
      { id: "lakes", type: "fill", source: "lakes", paint: { "fill-color": COLORS.water } },
      { id: "detail-water", type: "fill", source: "detail", filter: ["all", ["in", ["get", "kind"], ["literal", ["lake", "pool"]]], ["==", ["geometry-type"], "Polygon"]],
        minzoom: 9, paint: { "fill-color": COLORS.water } },
      { id: "detail-land", type: "fill", source: "detail", filter: ["all", ["==", ["get", "kind"], "land"], ["==", ["geometry-type"], "Polygon"]], minzoom: 9, paint: { "fill-color": COLORS.land, "fill-outline-color": "#cfc6b8" } },
      { id: "streams", type: "line", source: "rivers", filter: ["==", ["get", "cls"], "stream"], minzoom: 5.5,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLORS.river, "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 5.5, 0.4, 9, 1.2, 13, 3] } },
      { id: "rivers", type: "line", source: "rivers", filter: ["==", ["get", "cls"], "river"],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLORS.river, "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 4, 0.6, 8, 1.6, 12, 5, 15, 12] } },
      { id: "rivers-major", type: "line", source: "rivers", filter: ["==", ["get", "cls"], "major"],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLORS.river, "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 3, 0.8, 7, 2.4, 11, 8, 15, 40] } },
      { id: "detail-stream", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["stream", "river"]]], minzoom: 8,
        layout: { "line-cap": "round" }, paint: { "line-color": COLORS.river, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.8, 14, 4] } },
      { id: "detail-cliff", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["cliff", "ridge"]]], minzoom: 9,
        paint: { "line-color": "#a08c76", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 1, 15, 3], "line-dasharray": [1, 1] } },
      { id: "roads-case", type: "line", source: "roads", minzoom: 6, layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLORS.roadCase, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 6, 2.6, 10, 6, 14, 16] } },
      { id: "roads", type: "line", source: "roads", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["interpolate", ["linear"], ["zoom"], 5.9, "#f2b84b", 6, COLORS.road],
          "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 3, 0.6, 6, 1.4, 10, 4, 14, 12] } },
      { id: "detail-lane-case", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["road", "lane", "causeway", "bridge"]]], minzoom: 9,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLORS.laneCase, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 9, 2, 13, 7, 16, 18] } },
      { id: "detail-lane", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["road", "lane", "causeway", "bridge"]]], minzoom: 9,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["match", ["get", "kind"], "road", COLORS.road, COLORS.lane], "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 9, 1, 13, 5, 16, 14] } },
      { id: "detail-path", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["path", "track", "stair", "tunnel"]]], minzoom: 9,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["match", ["get", "kind"], "tunnel", "#7a6a5a", "stair", "#8d6e63", "#9a8f80"],
          "line-width": ["interpolate", ["linear"], ["zoom"], 9, 1, 15, 3], "line-dasharray": [2, 1.5] } },
      { id: "detail-hedge", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["hedge", "dike", "earthwork", "embankment", "dam"]]], minzoom: 10,
        paint: { "line-color": ["match", ["get", "kind"], "hedge", "#6fae6a", "#b39b7c"], "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.5, 16, 6] } },
      { id: "detail-building", type: "fill", source: "detail", filter: ["all", ["in", ["get", "kind"], ["literal", ["building", "tower", "ruin", "cave"]]], ["==", ["geometry-type"], "Polygon"]],
        minzoom: 11, paint: { "fill-color": ["match", ["get", "kind"], "ruin", "#e3dcd3", "cave", "#d9d0c4", "#e6e1da"], "fill-outline-color": "#c9c1b6" } },
      { id: "detail-wall", type: "line", source: "detail", filter: ["in", ["get", "kind"], ["literal", ["wall", "tower"]]], minzoom: 9.5,
        layout: { "line-join": "round" },
        paint: { "line-color": "#7d7468", "line-width": ["interpolate", ["exponential", 1.4], ["zoom"], 9.5, 0.8, 13, 2.5, 17, 7] } },
      { id: "route-case", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 4, 5, 12, 11] } },
      { id: "route-line", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["get", "color"], "line-width": ["interpolate", ["linear"], ["zoom"], 4, 3, 12, 7],
          "line-opacity": ["case", ["boolean", ["get", "dim"], false], 0.35, 1] } },
      { id: "tool-case", type: "line", source: "tool", filter: ["==", ["geometry-type"], "LineString"],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#ffffff", "line-width": ["+", ["coalesce", ["get", "width"], 3], 3] } },
      { id: "tool-line", type: "line", source: "tool", filter: ["==", ["geometry-type"], "LineString"],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["coalesce", ["get", "color"], "#1a73e8"], "line-width": ["coalesce", ["get", "width"], 3],
          "line-dasharray": ["case", ["==", ["get", "style"], "dash"], ["literal", [1, 1.4]], ["literal", [1, 0]]] } },
      { id: "tool-points", type: "circle", source: "tool", filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-radius": 6, "circle-color": "#ffffff", "circle-stroke-color": ["coalesce", ["get", "color"], "#1a73e8"], "circle-stroke-width": 2.5 } },
      { id: "route-stops", type: "circle", source: "routeStops",
        paint: { "circle-radius": ["case", ["boolean", ["get", "active"], false], 7, ["boolean", ["get", "camp"], false], 4.5, 3.5],
          "circle-color": ["case", ["boolean", ["get", "active"], false], ["get", "color"], "#ffffff"],
          "circle-stroke-color": ["get", "color"], "circle-stroke-width": 2 } },
      { id: "line-labels", type: "symbol", source: "labels", minzoom: 3.6, maxzoom: 7.5,
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": FONT_MED,
          "text-size": ["interpolate", ["linear"], ["zoom"], 4, ["match", ["get", "kind"], "realm", 13, 11], 7, ["match", ["get", "kind"], "realm", 22, 15]],
          "text-letter-spacing": 0.35, "text-transform": "uppercase", "text-max-angle": 30, "text-keep-upright": true, "symbol-spacing": 600 },
        paint: { "text-color": ["match", ["get", "kind"], "mountains", COLORS.mountainLabel, COLORS.regionLabel], "text-halo-color": COLORS.halo, "text-halo-width": 1.4,
          "text-opacity": 0.85 } },
      { id: "river-labels", type: "symbol", source: "rivers", minzoom: 6.5, filter: ["has", "name"],
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": FONT_IT, "text-size": 11.5,
          "symbol-spacing": 420, "text-max-angle": 35, "text-letter-spacing": 0.05 },
        paint: { "text-color": COLORS.waterLabel, "text-halo-color": "rgba(255,255,255,0.75)", "text-halo-width": 1.2 } },
      { id: "road-labels", type: "symbol", source: "roads", minzoom: 7, filter: ["has", "name"],
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": FONT, "text-size": 11, "symbol-spacing": 500 },
        paint: { "text-color": "#6b5a2a", "text-halo-color": COLORS.halo, "text-halo-width": 1.5 } },
      { id: "detail-labels", type: "symbol", source: "detail", minzoom: 11.5, filter: ["all", ["has", "name"], ["==", ["geometry-type"], "LineString"]],
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": FONT, "text-size": 11, "symbol-spacing": 300 },
        paint: { "text-color": ["match", ["get", "kind"], ["stream", "river", "lake", "pool"], COLORS.waterLabel, "#5f5a52"], "text-halo-color": COLORS.halo, "text-halo-width": 1.4 } },
      { id: "detail-labels-pt", type: "symbol", source: "detail", minzoom: 11.5, filter: ["all", ["has", "name"], ["!=", ["geometry-type"], "LineString"]],
        layout: { "text-field": ["get", "name"], "text-font": FONT, "text-size": 11, "text-anchor": "top", "text-offset": [0, 0.6] },
        paint: { "text-color": ["match", ["get", "kind"], ["stream", "river", "lake", "pool"], COLORS.waterLabel, "#5f5a52"], "text-halo-color": COLORS.halo, "text-halo-width": 1.4 } },
      { id: "route-stop-labels", type: "symbol", source: "routeStops", minzoom: 6,
        layout: { "text-field": ["get", "label"], "text-font": FONT_MED, "text-size": 11.5, "text-anchor": "left", "text-offset": [0.9, 0], "text-optional": true },
        paint: { "text-color": "#202124", "text-halo-color": "#fff", "text-halo-width": 1.6 } },
      ...labelLayers(),
      { id: "traveller", type: "symbol", source: "traveller",
        layout: { "icon-image": "traveller", "icon-size": 0.6, "icon-allow-overlap": true, "text-field": ["get", "label"], "text-font": FONT_MED,
          "text-size": 12, "text-offset": [0, 1.6], "text-anchor": "top", "text-allow-overlap": true },
        paint: { "text-color": "#202124", "text-halo-color": "#fff", "text-halo-width": 2 } },
    ],
  };
}

function areaLayer(rank) {
  return {
    id: `area-labels-${rank}`, type: "symbol", source: "places", minzoom: RANK_MINZOOM[rank] - 0.6, maxzoom: AREA_MAXZOOM[rank],
    filter: ["all", ["==", ["get", "area"], true], ["==", ["get", "rank"], rank]],
    layout: {
      "text-field": ["get", "name"],
      "text-size": ["interpolate", ["linear"], ["zoom"], 3, Math.max(10, 15 - rank), 9, Math.max(12, 24 - rank * 2.5)],
      "text-font": ["match", ["get", "kind"], ["sea", "lake", "marsh"], ["literal", FONT_IT], ["literal", FONT_MED]],
      "text-transform": ["match", ["get", "kind"], ["region", "mountains"], "uppercase", "none"],
      "text-letter-spacing": ["match", ["get", "kind"], ["region", "mountains"], 0.25, 0.04],
      "text-max-width": 8, "text-padding": 6,
    },
    paint: {
      "text-color": ["match", ["get", "kind"], ["sea", "lake"], COLORS.waterLabel, ["mountains", "hills"], COLORS.mountainLabel,
        ["wood", "marsh", "island"], "#3e7b45", COLORS.regionLabel],
      "text-halo-color": ["match", ["get", "kind"], ["sea", "lake"], "rgba(159,211,245,0.6)", COLORS.halo],
      "text-halo-width": 1.4,
    },
  };
}

function poiLayer(rank) {
  return {
    id: `poi-${rank}`, type: "symbol", source: "places", minzoom: RANK_MINZOOM[rank],
    filter: ["all", ["!=", ["get", "area"], true], ["==", ["get", "rank"], rank]],
    layout: {
      "icon-image": ["concat", "poi-", ["get", "kind"]],
      "icon-size": rank <= 3 ? 0.55 : 0.5,
      "text-field": ["get", "name"],
      "text-font": rank <= 3 ? FONT_MED : FONT,
      "text-size": [0, 15, 14, 13, 12.5, 12, 12, 11.5, 11][rank],
      "text-variable-anchor": ["left", "right", "top", "bottom"],
      "text-radial-offset": 0.9,
      "text-justify": "auto",
      "text-max-width": 9,
      "text-optional": true,
    },
    paint: {
      "text-color": ["case", ["boolean", ["feature-state", "selected"], false], "#c5221f", COLORS.label],
      "text-halo-color": COLORS.halo, "text-halo-width": 1.5,
    },
  };
}

export const POI_LAYERS = [8, 7, 6, 5, 4, 3, 2, 1].map((r) => `poi-${r}`);
export const AREA_LAYERS = [8, 7, 6, 5, 4, 3, 2, 1].map((r) => `area-labels-${r}`);

function labelLayers() {
  const ranks = [8, 7, 6, 5, 4, 3, 2, 1];
  return [...ranks.map(areaLayer), ...ranks.map(poiLayer)];
}
