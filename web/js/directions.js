import { h, clear, iconButton } from "./ui.js";
import { attachAutocomplete } from "./search.js";
import { fmtMiles, fmtLeagues, fmtCoord, milesFromDeg, boundsOf, compassWord } from "./geo.js";
import { buildGraph, findRoute } from "./graph.js";
import { ensureLandMask, crossesWater } from "./landmask.js";
import { loadDetail } from "./data.js";
import { setToolFeatures, clearToolFeatures, line, point } from "./toolsource.js";

const DETAIL_KINDS = new Set(["road", "lane", "path", "track", "causeway", "bridge", "stair"]);
const ROUTE_COLOR = "#1a73e8";
const OFFROAD_COLOR = "#5f6368";

const SPEEDS = [
  { key: "foot", label: "On foot", perDay: 20 },
  { key: "pony", label: "By pony", perDay: 30 },
  { key: "horse", label: "By horse", perDay: 40 },
];

const KIND_NOUN = {
  road: "the road", lane: "the lane", path: "the path", track: "the track",
  causeway: "the causeway", bridge: "the bridge", stair: "the stair",
};

export function fmtDays(days) {
  if (days < 0.5) return "under a day";
  const rounded = Math.round(days * 2) / 2;
  const whole = Math.floor(rounded);
  const half = rounded - whole > 0 ? "\u00bd" : "";
  const number = whole === 0 ? half : `${whole}${half}`;
  return `${number} ${rounded === 1 ? "day" : "days"}`;
}

function flattenLines(geometry) {
  if (!geometry) return [];
  if (geometry.type === "LineString") return [geometry.coordinates];
  if (geometry.type === "MultiLineString") return geometry.coordinates;
  return [];
}

function collectLines(roads, detail) {
  const lines = [];
  for (const feature of roads.features) {
    for (const coords of flattenLines(feature.geometry)) lines.push({ coords, name: feature.properties?.name ?? null, kind: "road" });
  }
  for (const feature of detail.features) {
    const kind = feature.properties?.kind;
    if (!DETAIL_KINDS.has(kind)) continue;
    for (const coords of flattenLines(feature.geometry)) lines.push({ coords, name: feature.properties?.name ?? null, kind });
  }
  return lines;
}

function stepRow(text, meta, distance, onClick) {
  return h("li", { class: "dir-step", onclick: onClick },
    h("span", { class: "dir-step-dot" }),
    h("div", { class: "dir-step-body" },
      h("div", { class: "dir-step-text", text }),
      meta ? h("div", { class: "dir-step-meta", text: meta }) : null),
    distance ? h("div", { class: "dir-step-dist", text: distance }) : null);
}

export function createDirections(ctx) {
  const { map, base, core } = ctx;
  const endpoints = { from: null, to: null };
  const inputs = {};
  let graphPromise = null;
  let runId = 0;
  let lastFocus = "from";

  const results = h("div", { class: "dir-results" });
  const root = h("section", { class: "panel dir-panel", "aria-label": "Directions" });

  const makeField = (key, placeholder) => {
    const input = h("input", { type: "text", class: "dir-input", placeholder, autocomplete: "off", spellcheck: "false", "aria-label": placeholder });
    inputs[key] = input;
    const wrap = h("div", { class: "dir-field" }, input);
    return { input, wrap };
  };

  const fromField = makeField("from", "Choose starting point");
  const toField = makeField("to", "Choose destination");

  const attach = (field, key) => {
    field.input.addEventListener("focus", () => { lastFocus = key; field.input.select(); });
    attachAutocomplete(field.input, ctx.getIndex, {
      onPick: (place) => setEndpoint(key, { lonlat: place.coords, label: place.name, placeId: place.id }),
      limit: 6,
    });
    field.input.addEventListener("input", () => {
      if (endpoints[key]) {
        endpoints[key] = null;
        invalidate();
      }
    });
  };
  attach(fromField, "from");
  attach(toField, "to");

  const swap = iconButton("swap_vert", "Swap start and destination", () => {
    const { from, to } = endpoints;
    endpoints.from = to;
    endpoints.to = from;
    syncInputs();
    compute();
  }, "dir-swap");

  root.append(
    h("header", { class: "panel-head" },
      h("h2", { class: "panel-title", text: "Directions" }),
      iconButton("close", "Close directions", () => close())),
    h("div", { class: "dir-fields" },
      h("div", { class: "dir-rail" }, h("span", { class: "dir-rail-a" }), h("span", { class: "dir-rail-line" }), h("span", { class: "dir-rail-b" })),
      h("div", { class: "dir-inputs" }, fromField.wrap, toField.wrap),
      swap),
    results);

  function syncInputs() {
    inputs.from.value = endpoints.from?.label ?? "";
    inputs.to.value = endpoints.to?.label ?? "";
  }

  function emptyState() {
    clear(results);
    results.append(h("p", { class: "dir-hint", text: "Choose two places, or right-click the map, to find the way. Roads and paths from Tolkien's text are preferred; crossing open country costs more." }));
  }

  function invalidate() {
    runId++;
    clearToolFeatures(map, "directions");
    emptyState();
  }

  function graph() {
    if (!graphPromise) {
      graphPromise = loadDetail(base).then((detail) => buildGraph(collectLines(core.roads, detail))).catch((error) => {
        graphPromise = null;
        throw error;
      });
    }
    return graphPromise;
  }

  function setEndpoint(key, endpoint) {
    endpoints[key] = endpoint;
    syncInputs();
    open();
    if (endpoints.from && endpoints.to) compute();
    else {
      runId++;
      clearToolFeatures(map, "directions");
      emptyState();
      drawMarkers();
      (key === "from" ? inputs.to : inputs.from).focus();
    }
  }

  function pointLabel(lonlat) {
    return `Dropped pin \u00b7 ${fmtCoord(lonlat)}`;
  }

  function setPoint(key, lonlat) {
    setEndpoint(key, { lonlat, label: pointLabel(lonlat), placeId: null });
  }

  function drawMarkers() {
    const features = [];
    if (endpoints.from) features.push(point(endpoints.from.lonlat, { color: "#1e8e3e" }));
    if (endpoints.to) features.push(point(endpoints.to.lonlat, { color: "#c5221f" }));
    setToolFeatures(map, "directions-points", features);
  }

  function renderError(message) {
    clear(results);
    results.append(h("p", { class: "dir-error", text: message }));
  }

  function renderResult(route) {
    clear(results);
    const miles = milesFromDeg(route.totalDeg);
    const offMiles = milesFromDeg(route.offDeg);
    const summary = h("div", { class: "dir-summary" },
      h("div", { class: "dir-total" },
        h("span", { class: "dir-miles", text: fmtMiles(miles) }),
        h("span", { class: "dir-leagues", text: `${fmtLeagues(miles)}` })),
      h("div", { class: "dir-sub", text: offMiles >= 0.1 ? `Including ${fmtMiles(offMiles)} off the roads` : "Entirely by road and path" }));
    const estimates = h("div", { class: "dir-estimates" },
      SPEEDS.map((speed) => h("div", { class: "dir-est" },
        h("span", { class: "dir-est-label", text: speed.label }),
        h("span", { class: "dir-est-value", text: fmtDays(miles / speed.perDay) }))));
    const note = h("p", { class: "dir-note", text: "Estimates only, at about 20, 30 and 40 miles a day, with no stops for rest, weather or enemies. Shadowfax would do better." });

    const list = h("ol", { class: "dir-steps" });
    list.append(stepRow(`Start at ${endpoints.from.label}`, null, null, () => map.easeTo({ center: endpoints.from.lonlat, zoom: Math.max(map.getZoom(), 9) })));
    route.steps.forEach((step) => {
      const distance = fmtMiles(milesFromDeg(step.deg));
      const heading = step.coords.length > 1 ? `heading ${compassWord(step.coords[0], step.coords[step.coords.length - 1])}` : null;
      const text = step.off
        ? (route.steps.length === 1 ? "Go cross-country" : "Go off the roads")
        : step.name ? `Follow ${step.name}` : `Follow ${KIND_NOUN[step.kind] ?? "the way"}`;
      list.append(stepRow(text, heading, distance, () => ctx.fitCoords(step.coords)));
    });
    list.append(stepRow(`Arrive at ${endpoints.to.label}`, null, null, () => map.easeTo({ center: endpoints.to.lonlat, zoom: Math.max(map.getZoom(), 9) })));
    results.append(summary, estimates, note, list);
  }

  function drawRoute(route) {
    const features = route.steps.map((step) => line(step.coords, {
      color: step.off ? OFFROAD_COLOR : ROUTE_COLOR, width: 5, style: step.off ? "dash" : "solid",
    }));
    setToolFeatures(map, "directions", features);
    drawMarkers();
  }

  async function compute() {
    const id = ++runId;
    clear(results);
    results.append(h("p", { class: "dir-hint", text: "Finding the way\u2026" }));
    drawMarkers();
    let route;
    try {
      const [g, mask] = await Promise.all([graph(), ensureLandMask(base)]);
      if (id !== runId) return;
      route = findRoute(g, endpoints.from.lonlat, endpoints.to.lonlat, { crossesWater: (a, b) => crossesWater(mask, a, b) });
    } catch (error) {
      if (id !== runId) return;
      console.error("Directions failed", error);
      renderError(`Could not compute directions: ${error.message}`);
      return;
    }
    if (id !== runId) return;
    if (!route) {
      clearToolFeatures(map, "directions");
      drawMarkers();
      renderError("No way found. The straight line between these places crosses water and no road or path reaches both.");
      return;
    }
    drawRoute(route);
    renderResult(route);
    ctx.fitCoords(route.coords);
  }

  function open() {
    ctx.panels.show("directions");
    if (!results.firstChild) emptyState();
  }

  function close() {
    runId++;
    endpoints.from = null;
    endpoints.to = null;
    syncInputs();
    clearToolFeatures(map, "directions");
    clearToolFeatures(map, "directions-points");
    emptyState();
    ctx.panels.hide("directions");
  }

  function wantsPick() {
    if (!ctx.panels.isVisible("directions")) return null;
    if (!endpoints.from && !endpoints.to) return lastFocus;
    if (!endpoints.from) return "from";
    if (!endpoints.to) return "to";
    return null;
  }

  function focusFirstEmpty() {
    (endpoints.from ? inputs.to : inputs.from).focus();
  }

  emptyState();

  return {
    root,
    open,
    close,
    setEndpoint,
    setPoint,
    setPlace: (key, place) => setEndpoint(key, { lonlat: place.coords, label: place.name ?? `Unnamed ${place.kind}`, placeId: place.id }),
    wantsPick,
    focusFirstEmpty,
    isActive: () => ctx.panels.isVisible("directions"),
    bounds: () => (endpoints.from && endpoints.to ? boundsOf([endpoints.from.lonlat, endpoints.to.lonlat]) : null),
  };
}
