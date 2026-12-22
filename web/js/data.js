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
  return { meta, places, byId, roads, routes: Array.isArray(routes) ? routes : [] };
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

export const loadElevation = (base) => loadLazy("elevation", () => fetchJson(`${base}data/elevation.json`));
export const loadDetail = (base) => loadLazy("detail", () => fetchJson(`${base}data/features_all.geojson`));
export const loadLand = (base) => loadLazy("land", () => fetchJson(`${base}data/land.geojson`));
export const loadLakes = (base) => loadLazy("lakes", () => fetchJson(`${base}data/lakes.geojson`));
