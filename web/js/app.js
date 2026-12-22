import { installPinchZoom } from "./pinch.js";
import { buildStyle, POI_LAYERS, AREA_LAYERS } from "./style.js";
import { loadCore, loadElevation } from "./data.js";
import { registerIcons } from "./icons.js";
import { h, clear, icon, iconButton, toast } from "./ui.js";
import { buildSearchIndex, attachAutocomplete, describeKind } from "./search.js";
import { createPanels } from "./sheet.js";
import { createPlaceCard } from "./placecard.js";
import { createJourneys } from "./journeys.js";
import { createDirections } from "./directions.js";
import { createMeasure } from "./measure.js";
import { createZoomControls, createScaleBar, createLayerSwitcher } from "./controls.js";
import { createEarth, isEarthSource } from "./earth.js";
import { createHashSync, parseHash } from "./hash.js";
import { createAboutDialog } from "./dialogs.js";
import { boundsOf, clamp, fmtCoord, fmtElevation, fmtMiles, nearestPlaces, sampleElevation, scaleFactor } from "./geo.js";

const INITIAL_BOUNDS = [[-8.6, -7.8], [8.6, 8.4]];
const MAX_BOUNDS = [[-60, -45], [60, 45]];
const NARROW = 700;
const LONG_PRESS_MS = 600;
const LONG_PRESS_SLOP = 10;

const base = new URL("./", document.baseURI).href;
const isNarrow = () => window.innerWidth <= NARROW;

function showFatal(error) {
  console.error("Middle-earth Map failed to start", error);
  const loading = document.getElementById("loading");
  loading.classList.add("failed");
  clear(loading);
  loading.append(
    h("p", { class: "loading-text", text: "The map could not be loaded." }),
    h("p", { class: "loading-detail", text: error instanceof Error ? error.message : String(error) }),
    h("button", { type: "button", class: "btn-filled", text: "Reload", onclick: () => location.reload() }));
}

function viewportPadding() {
  if (isNarrow()) return { top: 72, bottom: Math.round(window.innerHeight * 0.5), left: 24, right: 24 };
  return { top: 80, bottom: 64, left: 440, right: 72 };
}

function panelOffset() {
  if (isNarrow()) return [0, -Math.round(window.innerHeight * 0.16)];
  return [212, 0];
}

async function main() {
  const parsed = parseHash(location.hash);
  const core = await loadCore(base);
  const index = buildSearchIndex(core.places);
  const getIndex = () => index;

  const mapOptions = {
    container: "map",
    style: buildStyle(base),
    minZoom: 3,
    maxZoom: 17,
    maxBounds: MAX_BOUNDS,
    attributionControl: false,
    renderWorldCopies: false,
    dragRotate: false,
    maxPitch: 0,
    pitchWithRotate: true,
    doubleClickZoom: true,
    fadeDuration: 150,
  };
  if (parsed.view) {
    mapOptions.center = [parsed.view.lng, parsed.view.lat];
    mapOptions.zoom = parsed.view.zoom;
  } else {
    mapOptions.bounds = INITIAL_BOUNDS;
    mapOptions.fitBoundsOptions = { padding: 8 };
  }
  const map = new maplibregl.Map(mapOptions);
  const mapReady = new Promise((resolve) => map.once("load", resolve));
  map.touchZoomRotate.disableRotation();
  map.keyboard.disableRotation();
  registerIcons(map);
  const earth = createEarth(map, base);
  map.on("error", (event) => {
    if (isEarthSource(event.sourceId)) return;
    console.error("Map error", event.error ?? event);
  });

  const topbar = document.getElementById("topbar");
  const panelsEl = document.getElementById("panels");
  const bottomLeft = document.getElementById("bottom-left");
  const bottomRight = document.getElementById("bottom-right");
  const attribution = document.getElementById("attribution");
  const panels = createPanels(panelsEl);
  const about = createAboutDialog();

  const fitCoords = (coords) => {
    if (!coords.length) return;
    map.fitBounds(boundsOf(coords), { padding: viewportPadding(), maxZoom: 13, duration: 900 });
  };

  let placeCard = null;
  let directions = null;
  let journeys = null;
  let measure = null;
  let hash = null;
  let popup = null;

  function closePopup() {
    if (popup) {
      popup.remove();
      popup = null;
    }
  }

  function openPlace(place, options = {}) {
    const { fly = true } = options;
    closePopup();
    placeCard.open(place);
    hash.setSelection({ place: place.id });
    if (fly) {
      map.flyTo({ center: place.coords, zoom: clamp(place.rank + 6, 7, 15), offset: panelOffset(), essential: true });
    }
  }

  function closeCard() {
    placeCard.close();
    hash.setSelection({ place: null });
  }

  function toggleSheet() {
    panelsEl.classList.toggle("collapsed");
    document.body.classList.toggle("sheet-collapsed", panelsEl.classList.contains("collapsed"));
  }

  function collapseSheet() {
    if (!isNarrow()) return;
    panelsEl.classList.add("collapsed");
    document.body.classList.add("sheet-collapsed");
  }

  function startMeasure(first) {
    closeContextMenu();
    closePopup();
    closeMenu();
    measure.start(first);
    collapseSheet();
  }

  function pickPlace(place) {
    const key = directions.wantsPick();
    if (key && directions.isActive()) {
      directions.setPlace(key, place);
      map.flyTo({ center: place.coords, zoom: Math.max(map.getZoom(), 8), offset: panelOffset(), essential: true });
      return;
    }
    openPlace(place, { fly: true });
  }

  placeCard = createPlaceCard({
    map,
    core,
    base,
    panels,
    openPlace,
    closeCard,
    directionsTo: (place) => {
      directions.setPlace("to", place);
    },
    measureFrom: (place) => startMeasure(place.coords),
    shareUrl: (place) => hash.shareUrl(place.id),
    toggleSheet,
  });

  directions = createDirections({ map, base, core, getIndex, panels, fitCoords });

  hash = createHashSync(map, {
    onExternal: (next) => {
      if (next.view) map.jumpTo({ center: [next.view.lng, next.view.lat], zoom: next.view.zoom });
      const place = next.place ? core.byId.get(next.place) : null;
      if (place) openPlace(place, { fly: false });
      else if (placeCard.current()) closeCard();
      if (next.route && journeys.hasRoutes()) journeys.open(next.route);
      else if (!next.route && journeys.selectedId()) journeys.select(null);
    },
  });

  journeys = createJourneys({ map, core, panels, fitCoords, onSelect: (routeId) => hash.setSelection({ route: routeId }) });
  measure = createMeasure({ map });
  document.body.append(measure.card);

  panels.register("card", placeCard.root);
  panels.register("journeys", journeys.root);
  panels.register("directions", directions.root);
  panels.onChange((current) => {
    if (current) document.body.dataset.panel = current;
    else delete document.body.dataset.panel;
    document.body.classList.toggle("sheet-collapsed", panelsEl.classList.contains("collapsed"));
  });

  const input = h("input", {
    class: "search-input",
    type: "text",
    placeholder: "Search Middle-earth",
    "aria-label": "Search Middle-earth",
    autocomplete: "off",
    spellcheck: "false",
    enterkeyhint: "search",
  });
  const clearBtn = iconButton("close", "Clear search", () => {
    input.value = "";
    syncClear();
    input.focus();
  }, "search-clear");
  const menuBtn = iconButton("menu", "Menu", (event) => {
    event.stopPropagation();
    toggleMenu();
  }, "search-menu");
  const directionsBtn = iconButton("directions", "Directions", () => directions.open(), "search-directions");
  const field = h("div", { class: "search-field" }, input);
  const searchCard = h("div", { class: "search-card" }, menuBtn, field, clearBtn, h("span", { class: "search-divider" }), directionsBtn);
  topbar.append(searchCard);

  function syncClear() {
    clearBtn.hidden = input.value.length === 0;
  }
  input.addEventListener("input", syncClear);
  syncClear();

  attachAutocomplete(input, getIndex, {
    limit: 8,
    onPick: (place) => {
      input.value = place.name;
      syncClear();
      input.blur();
      pickPlace(place);
    },
    onEscape: () => {
      input.value = "";
      syncClear();
      input.blur();
    },
  });

  const menu = h("div", { class: "menu-popover control-card", hidden: true, role: "menu" });
  const menuItems = [
    ["route", "Journeys", () => journeys.open()],
    ["directions", "Directions", () => directions.open()],
    ["straighten", "Measure distance", () => startMeasure()],
    ["info", "About this map", () => about.open()],
  ];
  for (const [name, label, action] of menuItems) {
    menu.append(h("button", { type: "button", class: "menu-item", role: "menuitem", onclick: () => {
      closeMenu();
      action();
    } }, icon(name, 20), h("span", { text: label })));
  }
  topbar.append(menu);

  function closeMenu() {
    menu.hidden = true;
  }
  function toggleMenu() {
    closeContextMenu();
    menu.hidden = !menu.hidden;
  }

  const contextMenu = h("div", { class: "context-menu control-card", hidden: true, role: "menu" });
  document.body.append(contextMenu);

  function closeContextMenu() {
    contextMenu.hidden = true;
  }

  function showHere(lonlat) {
    closePopup();
    const body = h("div", { class: "here" });
    const elevation = h("span", { class: "here-value", text: "Loading" });
    body.append(
      h("div", { class: "here-title", text: "What's here?" }),
      h("div", { class: "here-row" }, h("span", { class: "here-label", text: "Coordinates" }), h("span", { class: "here-value", text: fmtCoord(lonlat) })),
      h("div", { class: "here-row" }, h("span", { class: "here-label", text: "Elevation (approx., modelled)" }), elevation));
    const list = h("ul", { class: "here-near" });
    for (const { place, miles, dir } of nearestPlaces(core.places, lonlat, 4, null, (p) => Boolean(p.name))) {
      list.append(h("li", {}, h("button", { type: "button", class: "nearby-row", onclick: () => pickPlace(place) },
        h("span", { class: "nearby-name", text: place.name }),
        h("span", { class: "nearby-meta", text: describeKind(place) }),
        h("span", { class: "nearby-dist", text: `${fmtMiles(miles)} ${dir}` }))));
    }
    body.append(h("div", { class: "here-label", text: "Nearest places" }), list);
    popup = new maplibregl.Popup({ closeButton: true, maxWidth: "320px", className: "here-popup", offset: 10 })
      .setLngLat(lonlat)
      .setDOMContent(body)
      .addTo(map);
    popup.on("close", () => {
      popup = null;
    });
    loadElevation(base).then((grid) => {
      const metres = sampleElevation(grid, lonlat[0], lonlat[1]);
      elevation.textContent = metres === null ? "Not available" : fmtElevation(metres);
    }).catch((error) => {
      console.error("Elevation failed", error);
      elevation.textContent = "Not available";
    });
  }

  function showContextMenu(point, lngLat) {
    closeMenu();
    closePopup();
    const lonlat = [lngLat.lng, lngLat.lat];
    clear(contextMenu);
    const entries = [
      ["info", "What's here?", () => showHere(lonlat)],
      ["directions", "Directions from here", () => directions.setPoint("from", lonlat)],
      ["pin", "Directions to here", () => directions.setPoint("to", lonlat)],
      ["straighten", "Measure distance", () => startMeasure(lonlat)],
    ];
    contextMenu.append(h("div", { class: "context-coords", text: fmtCoord(lonlat) }));
    for (const [name, label, action] of entries) {
      contextMenu.append(h("button", { type: "button", class: "menu-item", role: "menuitem", onclick: () => {
        closeContextMenu();
        action();
      } }, icon(name, 20), h("span", { text: label })));
    }
    contextMenu.hidden = false;
    const rect = map.getCanvas().getBoundingClientRect();
    const width = contextMenu.offsetWidth;
    const height = contextMenu.offsetHeight;
    const x = clamp(rect.left + point.x, 8, window.innerWidth - width - 8);
    const y = clamp(rect.top + point.y, 8, window.innerHeight - height - 8);
    contextMenu.style.left = `${x}px`;
    contextMenu.style.top = `${y}px`;
  }

  map.getCanvasContainer().addEventListener("contextmenu", (event) => event.preventDefault());
  map.on("contextmenu", (event) => {
    if (measure.isActive()) return;
    earth.guardContextMenu(() => showContextMenu(event.point, event.lngLat));
  });

  let pressTimer = 0;
  let pressOrigin = null;
  let suppressClick = false;
  const cancelPress = () => {
    clearTimeout(pressTimer);
    pressTimer = 0;
    pressOrigin = null;
  };
  const canvasContainer = map.getCanvasContainer();
  canvasContainer.addEventListener("touchstart", (event) => {
    if (event.touches.length !== 1 || measure.isActive()) {
      cancelPress();
      return;
    }
    const touch = event.touches[0];
    const rect = map.getCanvas().getBoundingClientRect();
    pressOrigin = { x: touch.clientX, y: touch.clientY };
    const point = { x: touch.clientX - rect.left, y: touch.clientY - rect.top };
    clearTimeout(pressTimer);
    pressTimer = window.setTimeout(() => {
      pressTimer = 0;
      suppressClick = true;
      setTimeout(() => {
        suppressClick = false;
      }, 700);
      showContextMenu(point, map.unproject([point.x, point.y]));
    }, LONG_PRESS_MS);
  }, { passive: true });
  canvasContainer.addEventListener("touchmove", (event) => {
    if (!pressOrigin) return;
    const touch = event.touches[0];
    if (Math.hypot(touch.clientX - pressOrigin.x, touch.clientY - pressOrigin.y) > LONG_PRESS_SLOP) cancelPress();
  }, { passive: true });
  canvasContainer.addEventListener("touchend", cancelPress, { passive: true });
  canvasContainer.addEventListener("touchcancel", cancelPress, { passive: true });

  const interactiveLayers = () => [...POI_LAYERS, ...AREA_LAYERS].filter((id) => map.getLayer(id));

  function placeAt(point) {
    const features = map.queryRenderedFeatures(point, { layers: interactiveLayers() });
    for (const feature of features) {
      const place = core.byId.get(feature.properties?.id);
      if (place) return place;
    }
    return null;
  }

  map.on("click", (event) => {
    if (suppressClick) return;
    closeMenu();
    if (!contextMenu.hidden) {
      closeContextMenu();
      return;
    }
    const lonlat = [event.lngLat.lng, event.lngLat.lat];
    if (measure.isActive()) {
      measure.add(lonlat);
      return;
    }
    const place = placeAt(event.point);
    const key = directions.isActive() ? directions.wantsPick() : null;
    if (place) {
      if (key) directions.setPlace(key, place);
      else openPlace(place, { fly: false });
      return;
    }
    if (key) {
      directions.setPoint(key, lonlat);
      return;
    }
    if (panels.isVisible("card")) closeCard();
  });

  map.on("mousemove", (event) => {
    if (measure.isActive()) return;
    map.getCanvas().style.cursor = placeAt(event.point) ? "pointer" : "";
  });
  map.on("movestart", () => {
    closeContextMenu();
    closeMenu();
  });

  document.addEventListener("pointerdown", (event) => {
    if (!menu.hidden && !menu.contains(event.target) && !menuBtn.contains(event.target)) closeMenu();
    if (!contextMenu.hidden && !contextMenu.contains(event.target)) closeContextMenu();
  });

  let layers = null;
  document.addEventListener("keydown", (event) => {
    const target = event.target;
    const typing = target instanceof HTMLElement && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);
    if (event.key === "/" && !typing && !event.metaKey && !event.ctrlKey && !event.altKey) {
      event.preventDefault();
      if (panels.current() === "directions") directions.focusFirstEmpty();
      else input.focus();
      return;
    }
    if (event.key !== "Escape" || typing) return;
    if (!contextMenu.hidden) closeContextMenu();
    else if (measure.isActive()) measure.stop();
    else if (popup) closePopup();
    else if (!menu.hidden) closeMenu();
    else if (layers && document.querySelector(".layers-popover:not([hidden])")) layers.close();
    else if (panels.isVisible("card")) closeCard();
  });

  const zoomControls = createZoomControls(map, earth);
  const scaleBar = createScaleBar(map);
  bottomRight.append(zoomControls, scaleBar);

  const attribText = h("span", { class: "attribution-text" },
    "Base geometry: ME-GIS (ME-DEM project) \u00b7 Text detail from J.R.R. Tolkien's works, paraphrased \u00b7 ",
    h("span", { text: `Distances calibrated \u00d7${scaleFactor()} to Tolkien's stated distances` }),
    " \u00b7 ",
    h("a", { href: "https://maplibre.org/", target: "_blank", rel: "noopener noreferrer", text: "MapLibre" }));
  const aboutLink = h("button", { type: "button", class: "attribution-about", text: "About this map", onclick: () => about.open() });
  attribution.append(attribText, aboutLink);

  window.addEventListener("resize", () => {
    closeContextMenu();
  });

  const dismissLoading = () => {
    const loading = document.getElementById("loading");
    if (loading.classList.contains("failed")) return;
    loading.classList.add("done");
    setTimeout(() => loading.remove(), 400);
  };

  await mapReady;

  layers = createLayerSwitcher({ map, base, journeys, earth });
  bottomLeft.append(layers.root);
  journeys.draw();

  if (parsed.route && journeys.hasRoutes()) journeys.open(parsed.route);
  const initialPlace = parsed.place ? core.byId.get(parsed.place) : null;
  if (parsed.place && !initialPlace) toast("That place is not on the map.");
  if (initialPlace) openPlace(initialPlace, { fly: !parsed.view });
  hash.flush();
  dismissLoading();

  installPinchZoom(map);
  window.__me = { map, earth, core, directions, journeys, measure, panels, openPlace };
}

main().catch(showFatal);
