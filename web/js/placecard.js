import { h, clear, icon, iconButton, toast, formatSource, positioningInfo, copyText } from "./ui.js";
import { glyphCanvas } from "./icons.js";
import { fmtCoord, fmtMiles, fmtElevation, sampleElevation, nearestPlaces } from "./geo.js";
import { loadElevation } from "./data.js";

const BADGE_CLASS = { "canon-map": "badge-canon", "text-derived": "badge-text", inferred: "badge-inferred" };
const STATE_TEXT = {
  ruined: "Shown in ruins",
  standing: "Shown standing",
  breached: "Shown breached",
  razed: "Shown razed",
  rebuilt: "Shown rebuilt",
};

function paragraphs(text) {
  return String(text).split(/\n{2,}/).map((part) => part.trim()).filter(Boolean).map((part) => h("p", { text: part }));
}

export function createPlaceCard(ctx) {
  const { map, core } = ctx;
  const root = h("section", { class: "panel place-card", "aria-label": "Place" });
  let current = null;
  let renderId = 0;

  function setSelected(id) {
    if (current) map.setFeatureState({ source: "places", id: current.id }, { selected: false });
    if (id) map.setFeatureState({ source: "places", id }, { selected: true });
  }

  function section(title, ...children) {
    return h("div", { class: "card-section" }, title ? h("h3", { class: "card-h", text: title }) : null, ...children);
  }

  function timeline(events) {
    return h("ol", { class: "timeline" }, events.map((event) =>
      h("li", { class: "timeline-item" },
        h("span", { class: "timeline-date", text: event.date ?? "" }),
        h("span", { class: "timeline-text", text: event.text ?? "" }))));
  }

  function nearby(place) {
    const list = h("ul", { class: "nearby" });
    const near = nearestPlaces(core.places, place.coords, 5, place.id, (p) => Boolean(p.name));
    for (const { place: other, miles, dir } of near) {
      list.append(h("li", {},
        h("button", { type: "button", class: "nearby-row", onclick: () => ctx.openPlace(other, { fly: true }) },
          h("span", { class: "nearby-name", text: other.name }),
          h("span", { class: "nearby-meta", text: `${other.kind}` }),
          h("span", { class: "nearby-dist", text: `${fmtMiles(miles)} ${dir}` }))));
    }
    return list;
  }

  function render(place) {
    const id = ++renderId;
    clear(root);
    const info = positioningInfo(place.positioning);
    const title = place.name ?? `Unnamed ${place.kind}`;
    const elevation = h("span", { class: "fact-value", text: "Looking up\u2026" });

    root.append(
      h("button", { type: "button", class: "sheet-grip", "aria-label": "Expand or collapse", onclick: () => ctx.toggleSheet() }),
      h("div", { class: "card-top" },
        h("div", { class: "card-title-block" },
          h("h1", { class: "card-title", text: title }),
          place.alt_names.length ? h("div", { class: "card-alt", text: `Also: ${place.alt_names.join(", ")}` }) : null),
        iconButton("close", "Close", () => ctx.closeCard())),
      h("div", { class: "chip-row" },
        h("span", { class: "chip chip-kind" }, glyphCanvas(place.kind, 18), h("span", { text: place.kind })),
        place.region ? h("span", { class: "chip", text: place.region }) : null,
        STATE_TEXT[place.state] ? h("span", { class: "chip chip-state", text: STATE_TEXT[place.state] }) : null,
        h("span", { class: `chip ${BADGE_CLASS[place.positioning] ?? "badge-inferred"}`, text: info.short })),
      h("div", { class: "card-actions" },
        h("button", { type: "button", class: "action action-primary", onclick: () => ctx.directionsTo(place) }, icon("directions", 18), h("span", { text: "Directions" })),
        h("button", { type: "button", class: "action", onclick: () => ctx.measureFrom(place) }, icon("straighten", 18), h("span", { text: "Measure from here" })),
        h("button", { type: "button", class: "action", onclick: async () => {
          const ok = await copyText(ctx.shareUrl(place));
          toast(ok ? "Link copied" : "Could not copy the link");
        } }, icon("share", 18), h("span", { text: "Share" }))));

    if (place.summary) root.append(section(null, h("p", { class: "card-summary", text: place.summary })));
    if (place.details) root.append(section(null, h("div", { class: "card-details" }, paragraphs(place.details))));
    if (place.quote) root.append(section(null, h("blockquote", { class: "card-quote", text: place.quote })));
    root.append(h("details", { class: "disclosure" },
      h("summary", {}, h("span", { text: "How was this placed?" }), icon("expand_more", 20)),
      h("p", { class: "disclosure-lead", text: info.long }),
      place.position_note ? h("p", { text: place.position_note }) : null));
    if (Array.isArray(place.events) && place.events.length) root.append(section("Timeline", timeline(place.events)));
    if (Array.isArray(place.sources) && place.sources.length) {
      root.append(section("Sources", h("ul", { class: "sources" }, place.sources.map((s) => h("li", { text: formatSource(s) })))));
    }
    root.append(section("Location",
      h("div", { class: "fact" }, h("span", { class: "fact-label", text: "Coordinates" }), h("span", { class: "fact-value", text: fmtCoord(place.coords) })),
      h("div", { class: "fact" }, h("span", { class: "fact-label", text: "Elevation (approx., modelled)" }), elevation)));
    root.append(section("Nearby", nearby(place)));

    loadElevation(ctx.base).then((grid) => {
      if (id !== renderId) return;
      const metres = sampleElevation(grid, place.coords[0], place.coords[1]);
      elevation.textContent = metres === null ? "Not available" : fmtElevation(metres);
    }).catch((error) => {
      console.error("Elevation failed", error);
      if (id === renderId) elevation.textContent = "Not available";
    });
    root.scrollTop = 0;
  }

  function open(place) {
    setSelected(place.id);
    current = place;
    render(place);
    ctx.panels.show("card");
  }

  function close() {
    setSelected(null);
    current = null;
    renderId++;
    ctx.panels.hide("card");
  }

  return { root, open, close, current: () => current };
}
