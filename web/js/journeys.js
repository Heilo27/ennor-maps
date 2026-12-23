import { h, clear, icon, iconButton, formatSource } from "./ui.js";
import { pathMiles, fmtMiles, fmtLeagues, boundsOf, planar, clamp } from "./geo.js";

const DEFAULT_COLOR = "#9334e6";
const LEG_MS = 2400;
const SPEEDS = [0.5, 1, 2, 4];
const SCRUB_STEPS = 100;

function validPoint(p) {
  return Array.isArray(p) && p.length >= 2 && Number.isFinite(p[0]) && Number.isFinite(p[1]);
}

function prepare(route) {
  let anchor = null;
  const legs = (Array.isArray(route.legs) ? route.legs : []).map((leg, index) => {
    const path = Array.isArray(leg.path) ? leg.path.filter(validPoint) : [];
    if (path.length) anchor = path[path.length - 1];
    return { ...leg, index, path, anchor, miles: path.length > 1 ? pathMiles(path) : 0 };
  });
  const dates = legs.map((l) => l.date).filter((d) => typeof d === "string" && d.trim());
  return {
    ...route,
    color: typeof route.color === "string" && route.color ? route.color : DEFAULT_COLOR,
    travellers: Array.isArray(route.travellers) ? route.travellers : [],
    legs,
    miles: legs.reduce((sum, l) => sum + l.miles, 0),
    span: dates.length ? (dates.length > 1 && dates[0] !== dates[dates.length - 1] ? `${dates[0]} \u2013 ${dates[dates.length - 1]}` : dates[0]) : "",
    playable: legs.some((l) => l.path.length > 1),
  };
}

function pointAlong(path, fraction) {
  if (path.length === 1) return path[0];
  const lengths = [];
  let total = 0;
  for (let i = 1; i < path.length; i++) {
    const d = planar(path[i - 1], path[i]);
    lengths.push(d);
    total += d;
  }
  if (total === 0) return path[0];
  let remaining = clamp(fraction, 0, 1) * total;
  for (let i = 0; i < lengths.length; i++) {
    if (remaining <= lengths[i] || i === lengths.length - 1) {
      const t = lengths[i] === 0 ? 0 : remaining / lengths[i];
      const a = path[i];
      const b = path[i + 1];
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    }
    remaining -= lengths[i];
  }
  return path[path.length - 1];
}

export function createJourneys(ctx) {
  const { map } = ctx;
  const routes = ctx.core.routes.map(prepare);
  const byId = new Map(routes.map((r) => [r.id, r]));
  let selected = null;
  let selectedLeg = null;
  const shown = new Set(routes.map((r) => r.id));
  let progress = 0;
  let playing = false;
  let speed = 1;
  let frame = 0;
  let lastTick = 0;
  const ui = {};

  const root = h("section", { class: "panel journeys-panel", "aria-label": "Journeys" });

  function emptyCollection() {
    return { type: "FeatureCollection", features: [] };
  }

  function drawRoutes() {
    const features = [];
    const stops = [];
    const visible = routes
      .filter((r) => shown.has(r.id) || r.id === selected?.id)
      .sort((a, b) => Number(a.id === selected?.id) - Number(b.id === selected?.id));
    for (const route of visible) {
      const isSelected = selected?.id === route.id;
      for (const leg of route.legs) {
        if (leg.path.length > 1) {
          const dim = (selected && !isSelected) || (isSelected && selectedLeg !== null && selectedLeg !== leg.index);
          features.push({ type: "Feature", properties: { color: route.color, dim, routeId: route.id, leg: leg.index }, geometry: { type: "LineString", coordinates: leg.path } });
        }
        if (isSelected && leg.anchor) {
          stops.push({ type: "Feature", properties: { color: route.color, camp: Boolean(leg.camp), active: selectedLeg === leg.index, label: leg.to ?? "" }, geometry: { type: "Point", coordinates: leg.anchor } });
        }
      }
    }
    map.getSource("route")?.setData({ type: "FeatureCollection", features });
    map.getSource("routeStops")?.setData({ type: "FeatureCollection", features: stops });
  }

  function clearTraveller() {
    map.getSource("traveller")?.setData(emptyCollection());
  }

  function positionAt(route, p) {
    const count = route.legs.length;
    const index = Math.min(Math.floor(p), count - 1);
    const leg = route.legs[index];
    const fraction = p - index;
    if (leg.path.length > 1) return { lonlat: pointAlong(leg.path, fraction), leg };
    return { lonlat: leg.anchor ?? route.legs.find((l) => l.anchor)?.anchor ?? null, leg };
  }

  function renderPlayhead() {
    if (!selected || !selected.playable) return;
    const { lonlat, leg } = positionAt(selected, progress);
    if (!lonlat) return;
    map.getSource("traveller")?.setData({ type: "FeatureCollection", features: [{ type: "Feature", properties: { label: leg.date ?? "" }, geometry: { type: "Point", coordinates: lonlat } }] });
    if (ui.scrub) ui.scrub.value = String(Math.round(progress * SCRUB_STEPS));
    if (ui.readout) {
      ui.readout.textContent = `${leg.date ?? ""}${leg.date && leg.to ? " \u00b7 " : ""}${leg.to ? `to ${leg.to}` : ""}`;
    }
    const view = map.getBounds();
    const [lon, lat] = lonlat;
    const padLon = (view.getEast() - view.getWest()) * 0.15;
    const padLat = (view.getNorth() - view.getSouth()) * 0.15;
    if (lon < view.getWest() + padLon || lon > view.getEast() - padLon || lat < view.getSouth() + padLat || lat > view.getNorth() - padLat) {
      map.easeTo({ center: lonlat, duration: 400 });
    }
  }

  function setPlaying(next) {
    playing = next;
    cancelAnimationFrame(frame);
    if (ui.playButton) {
      clear(ui.playButton);
      ui.playButton.append(icon(playing ? "pause" : "play", 24));
      ui.playButton.setAttribute("aria-label", playing ? "Pause" : "Play journey");
      ui.playButton.title = playing ? "Pause" : "Play journey";
    }
    if (!playing || !selected) return;
    if (progress >= selected.legs.length) progress = 0;
    lastTick = performance.now();
    const step = (now) => {
      if (!playing || !selected) return;
      const dt = now - lastTick;
      lastTick = now;
      progress += (dt / LEG_MS) * speed;
      if (progress >= selected.legs.length) {
        progress = selected.legs.length;
        renderPlayhead();
        setPlaying(false);
        return;
      }
      renderPlayhead();
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  }

  function fitRoute(route) {
    const coords = route.legs.flatMap((l) => l.path);
    if (coords.length) ctx.fitCoords(coords);
  }

  function selectLeg(index) {
    if (!selected) return;
    selectedLeg = selectedLeg === index ? null : index;
    drawRoutes();
    ui.legItems?.forEach((item, i) => item.classList.toggle("active", i === selectedLeg));
    if (selectedLeg === null) return fitRoute(selected);
    const leg = selected.legs[index];
    setPlaying(false);
    progress = index;
    if (leg.path.length) ctx.fitCoords(leg.path);
    else if (leg.anchor) ctx.fitCoords([leg.anchor]);
  }

  function legRow(route, leg) {
    const meta = [];
    if (leg.miles > 0) meta.push(`${fmtMiles(leg.miles)}`);
    const item = h("li", { class: "leg" },
      h("button", { type: "button", class: "leg-btn", onclick: () => selectLeg(leg.index) },
        h("span", { class: "leg-rail" }, h("span", { class: `leg-dot${leg.camp ? " camp" : ""}`, style: { borderColor: route.color } })),
        h("span", { class: "leg-body" },
          h("span", { class: "leg-head" },
            h("span", { class: "leg-date", text: leg.date ?? "" }),
            leg.camp ? h("span", { class: "leg-camp", title: "Camped here" }, icon("tent", 16)) : null,
            meta.length ? h("span", { class: "leg-miles", text: meta.join(" \u00b7 ") }) : null),
          leg.to ? h("span", { class: "leg-to", text: leg.to }) : null,
          leg.summary ? h("span", { class: "leg-summary", text: leg.summary }) : null)));
    return item;
  }

  function renderList() {
    clear(root);
    root.append(h("header", { class: "panel-head" },
      h("h2", { class: "panel-title", text: "Journeys" }),
      iconButton("close", "Close journeys", () => close())));
    const body = h("div", { class: "panel-body" });
    if (!routes.length) {
      body.append(h("p", { class: "empty", text: "No journeys are available yet." }));
    }
    const list = h("ul", { class: "route-list" });
    for (const route of routes) {
      const meta = [route.span, route.miles > 0 ? `${fmtMiles(route.miles)} \u00b7 ${fmtLeagues(route.miles)}` : ""].filter(Boolean).join(" \u00b7 ");
      list.append(h("li", {},
        h("button", { type: "button", class: "route-item", onclick: () => select(route.id, { fit: true }) },
          h("span", { class: "swatch", style: { background: route.color } }),
          h("span", { class: "route-text" },
            h("span", { class: "route-name", text: route.name ?? route.id }),
            route.travellers.length ? h("span", { class: "route-travellers", text: route.travellers.join(", ") }) : null,
            meta ? h("span", { class: "route-meta", text: meta }) : null),
          icon("chevron_right", 20))));
    }
    body.append(list);
    root.append(body);
  }

  function renderDetail(route) {
    clear(root);
    ui.legItems = [];
    ui.scrub = null;
    ui.readout = null;
    ui.playButton = null;
    const meta = [route.span, route.miles > 0 ? `${fmtMiles(route.miles)} \u00b7 ${fmtLeagues(route.miles)}` : ""].filter(Boolean).join(" \u00b7 ");
    root.append(h("header", { class: "panel-head" },
      iconButton("arrow_back", "All journeys", () => select(null)),
      h("h2", { class: "panel-title", text: route.name ?? route.id }),
      iconButton("close", "Close journeys", () => close())));
    const body = h("div", { class: "panel-body" });
    body.append(h("div", { class: "route-head" },
      h("span", { class: "swatch", style: { background: route.color } }),
      h("div", { class: "route-text" },
        route.travellers.length ? h("span", { class: "route-travellers", text: route.travellers.join(", ") }) : null,
        meta ? h("span", { class: "route-meta", text: meta }) : null)));
    if (route.summary) body.append(h("p", { class: "route-summary", text: route.summary }));

    if (route.playable) {
      ui.playButton = h("button", { type: "button", class: "play-btn", onclick: () => setPlaying(!playing) }, icon("play", 24));
      ui.scrub = h("input", { type: "range", class: "scrubber", min: "0", max: String(route.legs.length * SCRUB_STEPS), step: "1", value: "0", "aria-label": "Journey position" });
      ui.scrub.addEventListener("input", () => {
        setPlaying(false);
        progress = Number(ui.scrub.value) / SCRUB_STEPS;
        renderPlayhead();
      });
      const speedSelect = h("select", { class: "speed", "aria-label": "Playback speed" },
        SPEEDS.map((s) => h("option", { value: String(s), selected: s === speed, text: `${s}\u00d7` })));
      speedSelect.addEventListener("change", () => {
        speed = Number(speedSelect.value);
      });
      ui.readout = h("div", { class: "player-readout", text: "Press play to follow the journey" });
      body.append(h("div", { class: "player" },
        h("div", { class: "player-row" }, ui.playButton, ui.scrub, speedSelect),
        ui.readout));
    }

    const legList = h("ol", { class: "legs" });
    route.legs.forEach((leg) => {
      const row = legRow(route, leg);
      ui.legItems.push(row);
      legList.append(row);
    });
    body.append(legList);
    if (Array.isArray(route.sources) && route.sources.length) {
      body.append(h("div", { class: "card-section" },
        h("h3", { class: "card-h", text: "Sources" }),
        h("ul", { class: "sources" }, route.sources.map((s) => h("li", { text: formatSource(s) })))));
    }
    root.append(body);
  }

  function select(id, options = {}) {
    setPlaying(false);
    clearTraveller();
    selectedLeg = null;
    progress = 0;
    selected = id ? byId.get(id) ?? null : null;
    if (selected) renderDetail(selected);
    else renderList();
    drawRoutes();
    if (selected && options.fit !== false) fitRoute(selected);
    ctx.onSelect?.(selected ? selected.id : null);
    return Boolean(selected);
  }

  function open(id) {
    ctx.panels.show("journeys");
    if (id && byId.has(id)) select(id, { fit: true });
    else if (!selected) renderList();
  }

  function close() {
    setPlaying(false);
    clearTraveller();
    selected = null;
    selectedLeg = null;
    drawRoutes();
    ctx.panels.hide("journeys");
    ctx.onSelect?.(null);
  }

  function setShown(ids, on) {
    for (const id of ids) {
      if (on) shown.add(id);
      else shown.delete(id);
    }
    drawRoutes();
  }

  renderList();

  return {
    root,
    open,
    close,
    select,
    setShown,
    isShown: (id) => shown.has(id),
    list: () => routes.map(({ id, name, color }) => ({ id, name: name ?? id, color })),
    draw: drawRoutes,
    selectedId: () => selected?.id ?? null,
    hasRoutes: () => routes.length > 0,
    bounds: () => {
      const coords = routes.flatMap((r) => r.legs.flatMap((l) => l.path));
      return coords.length ? boundsOf(coords) : null;
    },
  };
}
