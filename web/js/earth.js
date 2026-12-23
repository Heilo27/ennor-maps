import { EARTH_ONLY_LAYERS } from "./buildings.js";

const FLAT_LAYERS = [
  "land", "hills", "volcanic", "stonefields", "forests", "clearings", "wetlands", "wetlands-hatch",
  "detail-area", "detail-wood", "detail-marsh", "relief", "lakes", "detail-water", "detail-land",
  "detail-mt-mountain", "detail-mt-rock", "detail-mt-shoulder", "detail-mt-hachure", "detail-mt-cliff", "detail-mt-castshadow",
];
const EARTH_FILLS = {
  "detail-ruin-water": { "fill-color": "#6f9fae" },
  "detail-ruin-ground": { "fill-color": "#a39a7c", "fill-opacity": 0.55 },
};
const WATER_LINES = { streams: 0, rivers: 0.45, "rivers-major": 0.6 };
const TILT_PITCH = 62;
const MAX_PITCH = 80;
const EXAGGERATION = 1.5;
const DRAG_SLOP = 4;

export const isEarthSource = (id) => typeof id === "string" && id.startsWith("earth-");

async function loadMeta(base) {
  const response = await fetch(`${base}tiles/earth.json`);
  if (!response.ok) throw new Error(`earth.json ${response.status}`);
  return response.json();
}

export function createEarth(map, base) {
  let meta = null;
  let active = false;
  let prepared = false;
  const listeners = new Set();
  const seaColor = () => map.getPaintProperty("sea", "background-color");
  let flatSea = null;
  const flatLines = {};
  const flatFills = {};

  const ready = loadMeta(base).then((m) => {
    meta = m;
    return true;
  }).catch(() => false);

  const emit = () => listeners.forEach((fn) => fn(active));

  const prepare = () => {
    if (prepared) return;
    prepared = true;
    const [west, south, east, north] = meta.bounds;
    map.addSource("earth-imagery", {
      type: "raster", tiles: [`${base}tiles/imagery/{z}/{x}/{y}.${meta.imagery.format}`], tileSize: meta.imagery.tileSize,
      minzoom: meta.imagery.minzoom, maxzoom: meta.imagery.maxzoom, bounds: [west, south, east, north],
    });
    map.addSource("earth-dem", {
      type: "raster-dem", tiles: [`${base}tiles/terrain/{z}/{x}/{y}.png`], tileSize: meta.terrain.tileSize,
      minzoom: meta.terrain.minzoom, maxzoom: meta.terrain.maxzoom, encoding: meta.terrain.encoding, bounds: [west, south, east, north],
    });
    map.addLayer({
      id: "earth-imagery", type: "raster", source: "earth-imagery", layout: { visibility: "none" },
      paint: { "raster-fade-duration": 0, "raster-resampling": "linear" },
    }, "lakes");
    map.addLayer({
      id: "earth-hillshade", type: "hillshade", source: "earth-dem", layout: { visibility: "none" },
      paint: {
        "hillshade-exaggeration": 0.25, "hillshade-shadow-color": "#1b1f2a", "hillshade-highlight-color": "#fff6df",
        "hillshade-accent-color": "#3b3a34", "hillshade-illumination-direction": 315,
      },
    }, "streams");
  };

  const setVisible = (id, visible) => map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");

  const enter = async () => {
    if (active || !(await ready)) return false;
    prepare();
    active = true;
    for (const id of FLAT_LAYERS) setVisible(id, false);
    for (const id of EARTH_ONLY_LAYERS) setVisible(id, true);
    setVisible("earth-imagery", true);
    setVisible("earth-hillshade", true);
    flatSea = seaColor();
    map.setPaintProperty("sea", "background-color", meta.seaColor);
    for (const [id, opacity] of Object.entries(WATER_LINES)) {
      flatLines[id] = map.getPaintProperty(id, "line-opacity") ?? 1;
      map.setPaintProperty(id, "line-opacity", opacity);
    }
    for (const [id, paint] of Object.entries(EARTH_FILLS)) {
      for (const [prop, value] of Object.entries(paint)) {
        flatFills[id + "|" + prop] = map.getPaintProperty(id, prop);
        map.setPaintProperty(id, prop, value);
      }
    }
    map.setMaxPitch(MAX_PITCH);
    map.dragRotate.enable();
    map.touchZoomRotate.enableRotation();
    map.setTerrain({ source: "earth-dem", exaggeration: EXAGGERATION });
    map.setSky({
      "sky-color": "#6f9fd8", "horizon-color": "#dfe8ef", "fog-color": "#c9d5de",
      "sky-horizon-blend": 0.6, "horizon-fog-blend": 0.7, "fog-ground-blend": 0.25,
    });
    map.easeTo({ pitch: TILT_PITCH, duration: 900 });
    emit();
    return true;
  };

  const exit = () => {
    if (!active) return;
    active = false;
    map.setTerrain(null);
    map.setSky(undefined);
    for (const id of FLAT_LAYERS) setVisible(id, true);
    for (const id of EARTH_ONLY_LAYERS) setVisible(id, false);
    setVisible("earth-imagery", false);
    setVisible("earth-hillshade", false);
    map.setPaintProperty("sea", "background-color", flatSea);
    for (const [id, opacity] of Object.entries(flatLines)) map.setPaintProperty(id, "line-opacity", opacity);
    for (const [key, value] of Object.entries(flatFills)) map.setPaintProperty(...key.split("|"), value);
    map.dragRotate.disable();
    map.touchZoomRotate.disableRotation();
    map.setMaxPitch(0);
    map.easeTo({ pitch: 0, bearing: 0, duration: 400 });
    emit();
  };

  const toggleTilt = () => {
    if (!active) return;
    map.easeTo({ pitch: map.getPitch() > 1 ? 0 : TILT_PITCH, duration: 600 });
  };

  const gesture = { down: null, moved: false, pressed: false };
  const container = map.getCanvasContainer();
  container.addEventListener("pointerdown", (event) => {
    gesture.down = { x: event.clientX, y: event.clientY };
    gesture.moved = false;
    gesture.pressed = true;
  }, true);
  window.addEventListener("pointermove", (event) => {
    if (!gesture.pressed || gesture.moved) return;
    gesture.moved = Math.hypot(event.clientX - gesture.down.x, event.clientY - gesture.down.y) > DRAG_SLOP;
  }, true);
  window.addEventListener("pointerup", () => {
    gesture.pressed = false;
  }, true);

  const guardContextMenu = (show) => {
    if (!active) return show();
    if (!gesture.pressed) {
      if (!gesture.moved) show();
      return;
    }
    window.addEventListener("pointerup", () => {
      if (!gesture.moved) show();
    }, { once: true });
  };

  return {
    ready, enter, exit, toggleTilt, guardContextMenu,
    isActive: () => active,
    onChange: (fn) => listeners.add(fn),
  };
}
