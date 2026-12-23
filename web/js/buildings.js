const MATERIALS = {
  gondorstone: "#e9e4d6", gondorroof: "#8f98a3", whitemarble: "#f7f6f0",
  timber: "#8a6440", thatch: "#cdae5e", goldthatch: "#e0b83a", gold: "#e6be48",
  turf: "#7c9a50", brick: "#b0694a", breestone: "#b3a890", breeroof: "#8a5f43",
  dalestone: "#c9bda2", daleroof: "#a65f42", laketimber: "#8d6b47", lakeroof: "#6b5138",
  rotpile: "#4f463b", blackstone: "#34323a", iron: "#4b4a52", orthanc: "#1f1f25",
  morgul: "#cfdccd", ungol: "#5e5a55", rohanstone: "#a59f92", rock: "#948c7f",
  elfwall: "#ddd6c2", elfroof: "#7d8f86", water: "#8ccaf2", sunken: "#3f7fa8", bone: "#e9e4d2",
  pavered: "#c58f77", paveochre: "#d9bd84", pavegrey: "#b9b5aa", paveblue: "#93a5ae",
  hedge: "#4f6d3a", earth: "#8c7a55", greenwall: "#5f8a45",
  citypave: "#cfc6b2", cityhouse: "#f1ebdc",
  bark: "#a9a79d", mallorn: "#d6b63f", leaf: "#587f3c", whitewater: "#eaf4f8", fallblue: "#bfe0f0", foam: "#fbfdfe", eye: "#c8381e",
};

const MATERIAL_COLOR = ["match", ["get", "mat"], ...Object.entries(MATERIALS).flat(), "#cfc7b8"];

const flatOpacity = (solid) => ["match", ["get", "mat"], "sunken", 0.3 * solid, solid];

const HEIGHT_STOPS = [[11, 2], [13, 1.8], [14.5, 1.6], [16, 1.5]];
const trueHeight = (prop) => ["interpolate", ["linear"], ["zoom"],
  ...HEIGHT_STOPS.flatMap(([zoom, scale]) => [zoom, ["*", scale, ["coalesce", ["get", prop], 0]]])];

const SITE = ["==", ["get", "sub"], "site"];

export const NOT_SITE = ["!=", ["coalesce", ["get", "sub"], ""], "site"];

export const EARTH_ONLY_LAYERS = ["detail-site-extrusion"];

export function siteFlatLayers() {
  return [
    { id: "detail-site-flat", type: "fill", source: "detail", filter: ["all", SITE, ["==", ["geometry-type"], "Polygon"]], minzoom: 10.5,
      layout: { "fill-sort-key": ["coalesce", ["get", "eh"], 0] },
      paint: { "fill-color": MATERIAL_COLOR, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 10.5, flatOpacity(0.6), 13, flatOpacity(1)] } },
    { id: "detail-site-edge", type: "line", source: "detail", minzoom: 13,
      filter: ["all", SITE, ["==", ["geometry-type"], "Polygon"], ["!", ["has", "eb"]], [">", ["coalesce", ["get", "eh"], 0], 0]],
      layout: { "line-join": "round" },
      paint: { "line-color": "#4a4238", "line-opacity": 0.6, "line-width": ["interpolate", ["linear"], ["zoom"], 13, 0.3, 17, 1.2] } },
  ];
}

export function siteExtrusionLayers() {
  return [
    { id: "detail-site-extrusion", type: "fill-extrusion", source: "detail", filter: [">", ["coalesce", ["get", "eh"], 0], 0], minzoom: 11,
      layout: { visibility: "none" },
      paint: { "fill-extrusion-color": MATERIAL_COLOR, "fill-extrusion-base": trueHeight("eb"), "fill-extrusion-height": trueHeight("eh"),
        "fill-extrusion-opacity": 1, "fill-extrusion-vertical-gradient": true } },
  ];
}
