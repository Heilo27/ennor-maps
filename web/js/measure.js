import { h, clear, icon } from "./ui.js";
import { fmtMiles, fmtLeagues, pathMiles, milesBetween } from "./geo.js";
import { setToolFeatures, clearToolFeatures, line, point } from "./toolsource.js";

const MEASURE_COLOR = "#e8710a";

export function createMeasure(ctx) {
  const { map } = ctx;
  let points = [];
  let active = false;

  const body = h("div", { class: "measure-body" });
  const card = h("div", { class: "measure-card", hidden: true, role: "region", "aria-label": "Measure distance" },
    h("div", { class: "measure-head" },
      icon("straighten", 20),
      h("span", { class: "measure-title", text: "Measure distance" })),
    body,
    h("div", { class: "measure-actions" },
      h("button", { type: "button", class: "btn-text", text: "Undo", onclick: () => undo() }),
      h("button", { type: "button", class: "btn-text", text: "Clear", onclick: () => reset() }),
      h("button", { type: "button", class: "btn-filled", text: "Done", onclick: () => stop() })));

  function draw() {
    const features = [];
    if (points.length > 1) features.push(line(points, { color: MEASURE_COLOR, width: 3.5, style: "dash" }));
    points.forEach((p) => features.push(point(p, { color: MEASURE_COLOR })));
    setToolFeatures(map, "measure", features);
  }

  function render() {
    clear(body);
    if (!points.length) {
      body.append(h("p", { class: "measure-hint", text: "Click the map to start measuring. Each click adds a point." }));
      return;
    }
    const total = pathMiles(points);
    body.append(
      h("div", { class: "measure-total" },
        h("span", { class: "measure-miles", text: fmtMiles(total) }),
        h("span", { class: "measure-leagues", text: fmtLeagues(total) })),
      h("div", { class: "measure-points", text: points.length === 1 ? "1 point. Click again to measure a distance." : `${points.length} points, straight lines between them` }));
    if (points.length > 1) {
      const last = milesBetween(points[points.length - 2], points[points.length - 1]);
      body.append(h("div", { class: "measure-last", text: `Last segment ${fmtMiles(last)}` }));
    }
  }

  function start(first) {
    active = true;
    card.hidden = false;
    document.body.classList.add("measuring");
    map.getCanvas().style.cursor = "crosshair";
    if (first) points = [first];
    draw();
    render();
  }

  function add(lonlat) {
    if (!active) return;
    points.push(lonlat);
    draw();
    render();
  }

  function undo() {
    points.pop();
    draw();
    render();
  }

  function reset() {
    points = [];
    draw();
    render();
  }

  function stop() {
    active = false;
    points = [];
    card.hidden = true;
    document.body.classList.remove("measuring");
    map.getCanvas().style.cursor = "";
    clearToolFeatures(map, "measure");
  }

  return { card, start, add, stop, isActive: () => active };
}
