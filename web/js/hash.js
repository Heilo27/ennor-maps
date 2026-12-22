import { debounce } from "./ui.js";

export function parseHash(raw) {
  const text = String(raw ?? "").replace(/^#/, "");
  if (!text) return { view: null, place: null, route: null };
  const params = new URLSearchParams(text.includes("&") ? text.slice(text.indexOf("&") + 1) : text.includes("=") ? text : "");
  const head = text.split("&")[0];
  let view = null;
  const parts = head.split("/").map(Number);
  if (parts.length === 3 && parts.every(Number.isFinite)) view = { zoom: parts[0], lat: parts[1], lng: parts[2] };
  return { view, place: params.get("p"), route: params.get("r") };
}

export function formatHash(view, place, route) {
  let out = `#${view.zoom.toFixed(2)}/${view.lat.toFixed(4)}/${view.lng.toFixed(4)}`;
  if (place) out += `&p=${encodeURIComponent(place)}`;
  if (route) out += `&r=${encodeURIComponent(route)}`;
  return out;
}

export function createHashSync(map, handlers) {
  let selection = { place: null, route: null };
  let written = "";

  const write = () => {
    const center = map.getCenter();
    const next = formatHash({ zoom: map.getZoom(), lat: center.lat, lng: center.lng }, selection.place, selection.route);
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
      const center = map.getCenter();
      const url = new URL(location.href);
      url.hash = formatHash({ zoom: map.getZoom(), lat: center.lat, lng: center.lng }, place, null);
      return url.toString();
    },
  };
}
