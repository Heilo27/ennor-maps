import { h, icon, iconButton, POSITIONING } from "./ui.js";
import { scaleFactor } from "./geo.js";

const BADGES = [
  ["canon-map", "badge-canon"],
  ["text-derived", "badge-text"],
  ["inferred", "badge-inferred"],
];

export function createAboutDialog() {
  const dialog = h("dialog", { class: "about-dialog", "aria-labelledby": "about-title" });
  const factor = scaleFactor();

  const section = (title, ...children) => h("section", { class: "about-section" }, h("h3", { text: title }), ...children);

  dialog.append(
    h("header", { class: "about-head" },
      h("h2", { id: "about-title", text: "About this map" }),
      iconButton("close", "Close", () => dialog.close())),
    h("div", { class: "about-body" },
      h("p", { class: "about-lead", text: "An interactive atlas of Middle-earth in the style of a modern web map. Search for any place, follow the Fellowship's journeys, and measure or route across the land in Tolkien's own miles." }),
      section("Sources",
        h("ul", {}, [
          "Base geometry (coastlines, lakes, rivers, forests, hills, roads) comes from ME-GIS, the ME-DEM project.",
          "Text detail (smaller places, buildings, paths, journeys and their dates) is read from J.R.R. Tolkien's works and paraphrased; quotations are short and cited.",
          "Every place card lists the passages it draws on.",
        ].map((t) => h("li", { text: t })))),
      section("How places are positioned",
        h("p", { text: "Each place shows how confidently it is located." }),
        h("ul", { class: "about-badges" }, BADGES.map(([key, cls]) =>
          h("li", {}, h("span", { class: `chip ${cls}`, text: POSITIONING[key].short }), h("span", { text: ` ${POSITIONING[key].long}` }))))),
      section("Relief",
        h("p", { text: "The Terrain layer is modelled, not surveyed. Tolkien drew mountains but gave no heights, so the relief is built from the crest lines of the mountain ranges plus synthesized texture. Elevations shown on cards are approximate and modelled." })),
      section("Names",
        h("p", { text: "Only names from Tolkien's own writings and maps appear. Names invented by later gaming and role-playing supplements (for example MERP) were filtered out." })),
      section("Scale",
        h("p", { text: `Distances are calibrated by a factor of ${factor} so that the map agrees with the distances Tolkien states in the text. They are measured in a straight line over the map plane; one league is three miles. Travel-time estimates assume about 20 miles a day on foot, 30 on a pony and 40 on a horse, and are only estimates.` })),
      h("p", { class: "about-foot" }, icon("info", 16), h("span", { text: " Map data may contain errors; where the books are silent, the map says so." }))));

  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  document.body.append(dialog);

  return {
    open: () => {
      if (!dialog.open) dialog.showModal();
    },
    close: () => dialog.close(),
  };
}
