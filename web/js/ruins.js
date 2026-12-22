const RUIN_SUBS = [
  "ruinwall", "ruinblock", "ruinstump", "ruinmound", "ruinbank", "ruinstone", "ruinglobe",
  "ruinpave", "ruinstep", "ruinpier", "ruintower", "ruintree", "ruinpit",
  "ruindeck", "ruincolumn", "ruindrum", "ruinfloor", "ruinyard", "ruinframe", "ruinburnt",
  "ruindome", "ruincourt", "ruinmud",
];

const ruinSub = (...names) => ["in", ["get", "sub"], ["literal", names]];

const RUIN_FILL = [
  "match", ["get", "sub"],
  "ruinwall", "#a39b8b", "ruinblock", "#b0a898", "ruinstump", "#8f877a", "ruinmound", "#8aa06a",
  "ruinbank", "#9bb07a", "ruinstone", "#7d776c", "ruinglobe", "#1d1b1a", "ruinpave", "#bfb6a3",
  "ruinstep", "#b3ab9a", "ruinpier", "#9a9284", "ruintower", "#958d7f", "ruintree", "#4f7a3d",
  "ruinpit", "#4a3f35", "ruindeck", "#aaa18f", "ruincolumn", "#cfc7b3", "ruindrum", "#8c8476",
  "ruinfloor", "#8f8676", "ruinyard", "#a5835a", "ruinframe", "#7d6042", "ruinburnt", "#857b6f",
  "ruindome", "#b4b8ab", "ruincourt", "#a9ab84", "ruinmud", "#b7a486", "#a39b8b",
];

const RUIN_EDGE = [
  "match", ["get", "sub"],
  "ruinmound", "#5f7a45", "ruinbank", "#6f8a52", "ruintree", "#2f5a2a", "ruinpave", "#8f8573",
  "ruinglobe", "#000000", "ruinpit", "#2a221a", "ruinfloor", "#6b6357", "ruinyard", "#6b5233",
  "ruinburnt", "#5a5148", "ruinmud", "#8f7d62", "ruincourt", "#7f8360", "ruindome", "#7d8176", "#6b6357",
];

const RUIN_H = ["coalesce", ["get", "h"], 1];
const RUIN_B = ["coalesce", ["get", "b"], 0];
const RUIN_HEIGHT_STOPS = [[11, 2], [13, 8], [14.5, 13], [16, 9], [17, 6]];
const ruinHeight = (metres) => ["interpolate", ["linear"], ["zoom"],
  ...RUIN_HEIGHT_STOPS.flatMap(([z, k]) => [z, ["*", k, ["case", ["<", metres, 1], metres, ["^", metres, 0.6]]]])];

export const NOT_RUIN = ["!=", ["slice", ["coalesce", ["get", "sub"], ""], 0, 4], "ruin"];

export function ruinLayers() {
  return [
    { id: "detail-ruin-ground", type: "fill", source: "detail", filter: ["==", ["get", "sub"], "ruinground"], minzoom: 9.5,
      paint: { "fill-color": "#e3dccd", "fill-opacity": 0.8, "fill-antialias": false } },
    { id: "detail-ruin-water", type: "fill", source: "detail", filter: ["==", ["get", "sub"], "ruinwater"], minzoom: 9.5,
      paint: { "fill-color": "#8ccaf2", "fill-opacity": 1 } },
    { id: "detail-ruin-flat", type: "fill", source: "detail", filter: ruinSub(...RUIN_SUBS), minzoom: 9.5,
      paint: { "fill-color": RUIN_FILL, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 9.5, 0.7, 13, 1] } },
    { id: "detail-ruin-extrusion", type: "fill-extrusion", source: "detail", filter: ruinSub(...RUIN_SUBS), minzoom: 11,
      paint: { "fill-extrusion-color": RUIN_FILL, "fill-extrusion-base": ruinHeight(RUIN_B),
        "fill-extrusion-height": ruinHeight(RUIN_H),
        "fill-extrusion-opacity": 0.95,
        "fill-extrusion-vertical-gradient": true } },
    { id: "detail-ruin-edge", type: "line", source: "detail", filter: ruinSub(...RUIN_SUBS), minzoom: 11.5,
      layout: { "line-join": "round" },
      paint: { "line-color": RUIN_EDGE, "line-opacity": 0.85,
        "line-width": ["interpolate", ["linear"], ["zoom"], 11.5, 0.3, 14, 0.6, 15, 1, 17, 1.6] } },
  ];
}
