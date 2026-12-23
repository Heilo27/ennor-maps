import { debounce } from "./ui.js";

export function parseHash(raw) {
  const text = String(raw ?? "").replace(/^#/, "");
  if (!text) return { view: null, place: null, route: null };
  const params = new URLSearchParams(text.includes("&") ? text.slice(text.indexOf("&") + 1) : text.includes("=") ? text : "");
  const head = text.split("&")[0];
  let view = null;
  const parts = head.split("/").map(Number);
  if ((parts.length === 3 || parts.length === 4) && parts.every(Number.isFinite)) {
    view = { zoom: parts[0], lat: parts[1], lng: parts[2], bearing: parts[3] ?? 0 };
  }
  return { view, place: params.get("p"), route: params.get("r") };
}

export function formatHash(view, place, route) {
  let out = `#${view.zoom.toFixed(2)}/${view.lat.toFixed(4)}/${view.lng.toFixed(4)}`;
  const bearing = Math.round(view.bearing * 10) / 10;
  if (bearing) out += `/${bearing}`;
  if (place) out += `&p=${encodeURIComponent(place)}`;
  if (route) out += `&r=${encodeURIComponent(route)}`;
  return out;
}

function currentView(map) {
  const center = map.getCenter();
  return { zoom: map.getZoom(), lat: center.lat, lng: center.lng, bearing: map.getBearing() };
}

export function createHashSync(map, handlers) {
  let selection = { place: null, route: null };
  let written = "";

  const write = () => {
    const next = formatHash(currentView(map), selection.place, selection.route);
    if (next === written) return;
    written = next;
    history.replaceState(null, "", next);
  };
  const scheduled = debounce(write, 250);
  map.on("moveend", scheduled);

  window.addEventListener("hashchange", () => {
    if (location.hash === written) return;
    written = location.hash;
    handlers.onExternal(parseHash(location.hash));
  });

  return {
    setSelection(next) {
      selection = { ...selection, ...next };
      write();
    },
    selection: () => ({ ...selection }),
    flush: write,
    shareUrl(place) {
      const url = new URL(location.href);
      url.hash = formatHash(currentView(map), place, null);
      return url.toString();
    },
  };
}
