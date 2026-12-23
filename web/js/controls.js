import { h, icon, iconButton } from "./ui.js";
import { milesBetween, fmtLeagues, clamp } from "./geo.js";
import { loadLand } from "./data.js";
import { POI_LAYERS, AREA_LAYERS } from "./style.js";
const reliefOpacity = (peak) => ["interpolate", ["linear"], ["zoom"], 9.5, peak, 12, peak * 0.35, 13.5, 0];

const ROTATE_STEP = 45;
const DIAL_SLOP = 4;
const DIAL_HUB = 6;

function installDial(map, dial) {
  let grab = null;
  let turned = false;
  const angleOf = (event) => {
    const r = dial.getBoundingClientRect();
    return (Math.atan2(event.clientY - (r.top + r.height / 2), event.clientX - (r.left + r.width / 2)) * 180) / Math.PI;
  };
  dial.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    dial.setPointerCapture(event.pointerId);
    const r = dial.getBoundingClientRect();
    const central = Math.hypot(event.clientX - r.left - r.width / 2, event.clientY - r.top - r.height / 2) < DIAL_HUB;
    grab = { x: event.clientX, y: event.clientY, angle: angleOf(event), bearing: map.getBearing(), central };
    turned = false;
  });
  dial.addEventListener("pointermove", (event) => {
    if (!grab) return;
    if (!turned) {
      if (Math.hypot(event.clientX - grab.x, event.clientY - grab.y) <= DIAL_SLOP) return;
      turned = true;
      if (grab.central) grab.angle = angleOf(event);
      map.stop();
    }
    map.setBearing(grab.bearing - (angleOf(event) - grab.angle));
  });
  for (const type of ["pointerup", "pointercancel"]) dial.addEventListener(type, () => { grab = null; });
  dial.addEventListener("click", () => {
    if (!turned) map.resetNorth({ duration: 300 });
    turned = false;
  });
}

export function createZoomControls(map, earth) {
  const zoomIn = iconButton("add", "Zoom in", () => map.zoomIn(), "zoom-btn");
  const zoomOut = iconButton("remove", "Zoom out", () => map.zoomOut(), "zoom-btn");
  const needle = h("span", { class: "compass-needle" });
  needle.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path class="needle-north" d="M12 2 8 12h8z"/><path class="needle-south" d="M12 22 8 12h8z"/></svg>';
  const compass = h("button", { type: "button", class: "icon-btn compass-btn", title: "Drag to rotate, click for north up", "aria-label": "Reset north" }, needle);
  installDial(map, compass);
  const turn = (step) => {
    const notch = map.getBearing() / ROTATE_STEP;
    const next = step > 0 ? Math.floor(notch + 0.01) + 1 : Math.ceil(notch - 0.01) - 1;
    map.rotateTo(next * ROTATE_STEP, { duration: 300 });
  };
  const turnLeft = iconButton("rotate", "Rotate counterclockwise", () => turn(1), "rotate-btn");
  const turnRight = iconButton("rotate", "Rotate clockwise", () => turn(-1), "rotate-btn rotate-cw");
  const tilt = h("button", { type: "button", class: "icon-btn tilt-btn", title: "Toggle 3D tilt", "aria-label": "Toggle 3D tilt", onclick: () => earth.toggleTilt() });
  const tiltCard = h("div", { class: "control-card", hidden: true }, tilt);
  const root = h("div", { class: "zoom-controls" },
    tiltCard,
    h("div", { class: "control-card compass-card" }, turnLeft, compass, turnRight),
    h("div", { class: "control-card zoom-pair" }, zoomIn, h("span", { class: "zoom-sep" }), zoomOut));

  const sync = () => {
    needle.style.transform = `rotate(${-map.getBearing()}deg)`;
    zoomIn.disabled = map.getZoom() >= map.getMaxZoom() - 0.01;
    zoomOut.disabled = map.getZoom() <= map.getMinZoom() + 0.01;
    tilt.textContent = map.getPitch() > 1 ? "2D" : "3D";
  };
  earth.onChange((active) => {
    tiltCard.hidden = !active;
  });
  map.on("pitch", sync);
  map.on("zoom", sync);
  map.on("rotate", sync);
  sync();
  return root;
}

function niceNumber(value) {
  const exponent = Math.floor(Math.log10(value));
  const base = 10 ** exponent;
  const fraction = value / base;
  const step = fraction >= 5 ? 5 : fraction >= 2 ? 2 : 1;
  return step * base;
}

function fmtScaleMiles(miles) {
  return miles >= 1 ? `${Math.round(miles).toLocaleString("en-US")} mi` : `${miles} mi`;
}

export function createScaleBar(map) {
  const bar = h("span", { class: "scale-bar" });
  const label = h("span", { class: "scale-label" });
  const sub = h("span", { class: "scale-sub" });
  const root = h("div", { class: "scale-control", "aria-label": "Scale in Tolkien miles" }, h("div", { class: "scale-row" }, bar, label), sub);
  const maxPx = 110;

  const update = () => {
    const canvas = map.getCanvas();
    const x = canvas.clientWidth / 2;
    const y = canvas.clientHeight / 2;
    const a = map.unproject([x - maxPx / 2, y]);
    const b = map.unproject([x + maxPx / 2, y]);
    const miles = milesBetween([a.lng, a.lat], [b.lng, b.lat]);
    if (!(miles > 0)) return;
    const nice = niceNumber(miles);
    bar.style.width = `${clamp((nice / miles) * maxPx, 20, maxPx)}px`;
    label.textContent = fmtScaleMiles(nice);
    sub.textContent = fmtLeagues(nice);
  };
  map.on("move", update);
  map.on("resize", update);
  update();
  return root;
}

const mercY = (lat) => (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`Could not load ${src}`));
    img.src = src;
  });
}

async function paintThumb(canvas, base, mode) {
  const size = canvas.width;
  const ctx2d = canvas.getContext("2d");
  const half = 10.5;
  const scale = size / (half * 2);
  const px = (lon) => (lon + half) * scale;
  const py = (lat) => (half - mercY(lat)) * scale;
  ctx2d.fillStyle = "#9fd3f5";
  ctx2d.fillRect(0, 0, size, size);
  const land = await loadLand(base);
  ctx2d.fillStyle = "#f4f2ed";
  ctx2d.beginPath();
  for (const feature of land.features) {
    const geometry = feature.geometry;
    if (!geometry) continue;
    const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.type === "MultiPolygon" ? geometry.coordinates : [];
    for (const polygon of polygons) {
      for (const ring of polygon) {
        ring.forEach(([lon, lat], i) => (i === 0 ? ctx2d.moveTo(px(lon), py(lat)) : ctx2d.lineTo(px(lon), py(lat))));
        ctx2d.closePath();
      }
    }
  }
  ctx2d.fill("evenodd");
  if (mode === "flat") return;
  const folder = mode === "imagery" ? "imagery" : "relief";
  const ext = mode === "imagery" ? "webp" : "png";
  if (mode === "imagery") ctx2d.clip("evenodd");
  const tile = 22.5 * scale;
  const loads = [[7, 7], [8, 7], [7, 8], [8, 8]].map(async ([x, y]) => {
    const img = await loadImage(`${base}tiles/${folder}/4/${x}/${y}.${ext}`);
    ctx2d.drawImage(img, px(-22.5 + (x - 7) * 22.5), py(0) + (y === 7 ? -tile : 0), tile, tile);
  });
  await Promise.allSettled(loads);
}

function journeySection(journeys) {
  const routes = journeys.list();
  if (!routes.length) return null;
  const count = h("span", { class: "toggle-sub" });
  const all = h("input", { type: "checkbox", "aria-label": "All journeys" });
  const rows = routes.map((route) => {
    const [title, ...rest] = route.name.split(": ");
    const input = h("input", { type: "checkbox" });
    input.addEventListener("change", () => {
      journeys.setShown([route.id], input.checked);
      sync();
    });
    const row = h("label", { class: "toggle-row journey-toggle" },
      h("span", { class: "swatch", style: { background: route.color } }),
      h("span", { class: "toggle-text" }, h("span", { text: title }), rest.length ? h("span", { class: "toggle-sub", text: rest.join(": ") }) : null),
      input, h("span", { class: "switch" }));
    return { id: route.id, input, row };
  });
  const sync = () => {
    for (const { id, input } of rows) input.checked = journeys.isShown(id);
    const on = rows.filter(({ input }) => input.checked).length;
    all.checked = on > 0;
    count.textContent = on === rows.length ? "All shown" : on === 0 ? "None shown" : `${on} of ${rows.length} shown`;
  };
  all.addEventListener("change", () => {
    journeys.setShown(routes.map((r) => r.id), all.checked);
    sync();
  });
  sync();
  return h("div", { class: "journey-toggles", role: "group", "aria-label": "Journeys" },
    h("label", { class: "toggle-row journey-toggle" },
      h("span", { class: "toggle-text" }, h("span", { class: "layers-title", text: "Journeys" }), count),
      all, h("span", { class: "switch" })),
    rows.map(({ row }) => row));
}

export function createLayerSwitcher(ctx) {
  const { map, base, earth } = ctx;
  const state = { earth: false, terrain: false, detail: true, labels: true };
  const originalFilters = new Map();
  for (const id of [...POI_LAYERS, ...AREA_LAYERS]) originalFilters.set(id, map.getFilter(id));
  const detailLayers = () => map.getStyle().layers.filter((l) => l.id.startsWith("detail-")).map((l) => l.id);
  const lineLabelLayers = ["line-labels", "river-labels", "road-labels", "detail-labels", "detail-labels-pt", "route-stop-labels"];

  const applyTerrain = () => map.setPaintProperty("relief", "raster-opacity", reliefOpacity(state.terrain ? 0.85 : 0.35));

  const applyDetail = () => {
    for (const id of detailLayers()) map.setLayoutProperty(id, "visibility", state.detail ? "visible" : "none");
    for (const [id, filter] of originalFilters) {
      map.setFilter(id, state.detail ? filter : ["all", filter, ["!=", ["get", "src"], "text"]]);
    }
    if (state.detail && !state.labels) applyLabels();
  };

  const applyLabels = () => {
    for (const id of POI_LAYERS) map.setPaintProperty(id, "text-opacity", state.labels ? 1 : 0);
    for (const id of AREA_LAYERS) map.setLayoutProperty(id, "visibility", state.labels ? "visible" : "none");
    for (const id of lineLabelLayers) {
      const hiddenByDetail = id.startsWith("detail-labels") && !state.detail;
      map.setLayoutProperty(id, "visibility", state.labels && !hiddenByDetail ? "visible" : "none");
    }
  };

  const canvasFor = (mode) => {
    const canvas = h("canvas", { class: "layer-thumb-canvas", width: "112", height: "112" });
    paintThumb(canvas, base, mode).catch((error) => console.error("Layer thumbnail failed", error));
    return canvas;
  };

  const mapOption = h("button", { type: "button", class: "layer-option", "aria-pressed": "true" },
    h("span", { class: "layer-thumb" }, canvasFor("flat")), h("span", { class: "layer-name", text: "Map" }));
  const terrainOption = h("button", { type: "button", class: "layer-option", "aria-pressed": "false" },
    h("span", { class: "layer-thumb" }, canvasFor("relief")), h("span", { class: "layer-name", text: "Terrain" }));
  const earthOption = h("button", { type: "button", class: "layer-option", "aria-pressed": "false", hidden: true },
    h("span", { class: "layer-thumb" }, canvasFor("imagery")), h("span", { class: "layer-name", text: "Earth" }));
  earth.ready.then((available) => {
    earthOption.hidden = !available;
  });

  const syncBase = () => {
    mapOption.setAttribute("aria-pressed", String(!state.terrain && !state.earth));
    terrainOption.setAttribute("aria-pressed", String(state.terrain && !state.earth));
    earthOption.setAttribute("aria-pressed", String(state.earth));
    applyTerrain();
  };
  const chooseBase = async (terrain, wantEarth) => {
    state.terrain = terrain;
    if (wantEarth) state.earth = await earth.enter();
    else {
      state.earth = false;
      earth.exit();
    }
    syncBase();
  };
  mapOption.addEventListener("click", () => chooseBase(false, false));
  terrainOption.addEventListener("click", () => chooseBase(true, false));
  earthOption.addEventListener("click", () => chooseBase(false, true));

  const toggleRow = (key, label, onChange) => {
    const input = h("input", { type: "checkbox", checked: state[key] });
    input.addEventListener("change", () => {
      state[key] = input.checked;
      onChange();
    });
    return h("label", { class: "toggle-row" }, h("span", { text: label }), input, h("span", { class: "switch" }));
  };

  const panel = h("div", { class: "layers-popover control-card", hidden: true },
    h("div", { class: "layers-head" }, h("span", { class: "layers-title", text: "Map type" })),
    h("div", { class: "layer-options" }, mapOption, terrainOption, earthOption),
    h("div", { class: "layers-head" }, h("span", { class: "layers-title", text: "Map details" })),
    toggleRow("detail", "Text-derived detail", applyDetail),
    toggleRow("labels", "Labels", applyLabels),
    journeySection(ctx.journeys));

  const handle = h("button", { type: "button", class: "layers-btn control-card", "aria-expanded": "false", "aria-label": "Layers", title: "Layers" },
    icon("layers", 22), h("span", { class: "layers-btn-text", text: "Layers" }));
  const root = h("div", { class: "layers-control" }, panel, handle);

  const setOpen = (open) => {
    panel.hidden = !open;
    handle.setAttribute("aria-expanded", String(open));
  };
  handle.addEventListener("click", () => setOpen(panel.hidden));
  document.addEventListener("pointerdown", (event) => {
    if (!panel.hidden && !root.contains(event.target)) setOpen(false);
  });

  syncBase();
  return { root, state: () => ({ ...state }), setOpen, close: () => setOpen(false) };
}
