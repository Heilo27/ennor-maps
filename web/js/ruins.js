const RUIN_SUBS = [
  "ruinwall", "ruinblock", "ruinstump", "ruinmound", "ruinbank", "ruinstone", "ruinglobe",
  "ruinpave", "ruinstep", "ruinpier", "ruintower", "ruintree", "ruinpit",
  "ruindeck", "ruincolumn", "ruindrum", "ruinfloor", "ruinyard", "ruinframe", "ruinburnt",
];

const ruinSub = (...names) => ["in", ["get", "sub"], ["literal", names]];

const RUIN_FILL = [
  "match", ["get", "sub"],
  "ruinwall", "#a39b8b", "ruinblock", "#b0a898", "ruinstump", "#8f877a", "ruinmound", "#8aa06a",
  "ruinbank", "#9bb07a", "ruinstone", "#7d776c", "ruinglobe", "#1d1b1a", "ruinpave", "#bfb6a3",
  "ruinstep", "#b3ab9a", "ruinpier", "#9a9284", "ruintower", "#4a4540", "ruintree", "#4f7a3d",
  "ruinpit", "#4a3f35", "ruindeck", "#aaa18f", "ruincolumn", "#cfc7b3", "ruindrum", "#8c8476",
  "ruinfloor", "#4a4036", "ruinyard", "#6b5a43", "ruinframe", "#5c4b37", "ruinburnt", "#6d645a", "#a39b8b",
];

const RUIN_EDGE = [
  "match", ["get", "sub"],
  "ruinmound", "#5f7a45", "ruinbank", "#6f8a52", "ruintree", "#2f5a2a", "ruinpave", "#8f8573",
  "ruinglobe", "#000000", "ruinpit", "#2a221a", "ruinfloor", "#3a322a", "ruinyard", "#4a3d2c",
  "ruinburnt", "#4a423a", "#5e564a",
];

const RUIN_H = ["coalesce", ["get", "h"], 1];
const RUIN_B = ["coalesce", ["get", "b"], 0];
const RUIN_HEIGHT_STOPS = [[11, 1], [13, 4], [14.5, 8], [16, 5], [17, 2.5]];

export const NOT_RUIN = ["!=", ["slice", ["coalesce", ["get", "sub"], ""], 0, 4], "ruin"];

export function ruinLayers() {
  return [
    { id: "detail-ruin-flat", type: "fill", source: "detail", filter: ruinSub(...RUIN_SUBS), minzoom: 9.5,
      paint: { "fill-color": RUIN_FILL, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 9.5, 0.7, 13, 1] } },
    { id: "detail-ruin-extrusion", type: "fill-extrusion", source: "detail", filter: ruinSub(...RUIN_SUBS), minzoom: 11,
      paint: { "fill-extrusion-color": RUIN_FILL, "fill-extrusion-base": ["interpolate", ["linear"], ["zoom"], ...RUIN_HEIGHT_STOPS.flatMap(([z, k]) => [z, ["*", RUIN_B, k]])],
        "fill-extrusion-height": ["interpolate", ["linear"], ["zoom"], ...RUIN_HEIGHT_STOPS.flatMap(([z, k]) => [z, ["*", RUIN_H, k]])],
        "fill-extrusion-opacity": 0.95,
        "fill-extrusion-vertical-gradient": true } },
    { id: "detail-ruin-edge", type: "line", source: "detail", filter: ruinSub(...RUIN_SUBS), minzoom: 11.5,
      layout: { "line-join": "round" },
      paint: { "line-color": RUIN_EDGE, "line-opacity": 0.85,
        "line-width": ["interpolate", ["linear"], ["zoom"], 11.5, 0.5, 13, 1.1, 15, 1.8, 17, 2] } },
  ];
}
