import { setMeta } from "./geo.js";

export async function fetchJson(url) {
  let response;
  try {
    response = await fetch(url);
  } catch (error) {
    throw new Error(`Network error loading ${url}: ${error.message}`);
  }
  if (!response.ok) throw new Error(`Failed to load ${url}: HTTP ${response.status}`);
  try {
    return await response.json();
  } catch (error) {
    throw new Error(`Invalid JSON in ${url}: ${error.message}`);
  }
}

function toPlace(feature) {
  const props = feature.properties ?? {};
  return {
    ...props,
    name: typeof props.name === "string" && props.name.trim() ? props.name : null,
    alt_names: Array.isArray(props.alt_names) ? props.alt_names : [],
    coords: feature.geometry.coordinates,
  };
}

export async function loadCore(base) {
  const [meta, placesGeo, roads, routes] = await Promise.all([
    fetchJson(`${base}data/meta.json`),
    fetchJson(`${base}data/places_all.geojson`),
    fetchJson(`${base}data/roads.geojson`),
    fetchJson(`${base}data/routes.json`),
  ]);
  setMeta(meta);
  const places = placesGeo.features.filter((f) => f.geometry?.type === "Point").map(toPlace);
  const byId = new Map(places.map((p) => [p.id, p]));
  const byLineLabel = new Map(places.filter((p) => p.line_label).map((p) => [p.line_label, p]));
  return { meta, places, byId, byLineLabel, roads, routes: Array.isArray(routes) ? routes : [] };
}

const lazy = new Map();

export function loadLazy(name, loader) {
  if (!lazy.has(name)) {
    lazy.set(name, loader().catch((error) => {
      lazy.delete(name);
      throw error;
    }));
  }
  return lazy.get(name);
}

export const loadEarthMeta = (base) => loadLazy("earth-meta", () => fetchJson(`${base}tiles/earth.json`));

async function loadTerrainTile(url, size) {
  const response = await fetch(url);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Failed to load ${url}: HTTP ${response.status}`);
  const bitmap = await createImageBitmap(await response.blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.drawImage(bitmap, 0, 0);
  bitmap.close();
  return context.getImageData(0, 0, size, size).data;
}

export async function elevationAt(base, [lon, lat]) {
  const { bounds: [west, south, east, north], terrain: { maxzoom, tileSize } } = await loadEarthMeta(base);
  if (lon < west || lon > east || lat < south || lat > north) return null;
  const world = tileSize * 2 ** maxzoom;
  const px = Math.floor((lon + 180) / 360 * world);
  const py = Math.floor((0.5 - Math.asinh(Math.tan(lat * Math.PI / 180)) / (2 * Math.PI)) * world);
  const url = `${base}tiles/terrain/${maxzoom}/${Math.floor(px / tileSize)}/${Math.floor(py / tileSize)}.png`;
  const data = await loadTerrainTile(url, tileSize);
  if (!data) return 0;
  const at = ((py % tileSize) * tileSize + (px % tileSize)) * 4;
  return Math.max(0, data[at] * 256 + data[at + 1] + data[at + 2] / 256 - 32768);
}

export const loadDetail = (base) => loadLazy("detail", () => fetchJson(`${base}data/features_all.geojson`));
export const loadLand = (base) => loadLazy("land", () => fetchJson(`${base}data/land.geojson`));
export const loadLakes = (base) => loadLazy("lakes", () => fetchJson(`${base}data/lakes.geojson`));
