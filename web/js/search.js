import { normalize } from "./geo.js";
import { h, clear } from "./ui.js";

function keysFor(place) {
  const raw = [place.name, ...(place.alt_names ?? [])];
  const keys = [];
  for (const [index, text] of raw.entries()) {
    const penalty = index === 0 ? 0 : 20;
    const full = normalize(text).trim();
    keys.push({ key: full, penalty });
    const parts = text.split(/[()\/,;]/).map((part) => normalize(part).trim()).filter(Boolean);
    if (parts.length > 1) for (const part of parts) keys.push({ key: part, penalty: penalty + 5 });
  }
  return keys;
}

function levenshtein(a, b, limit) {
  if (Math.abs(a.length - b.length) > limit) return limit + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    let best = i;
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      const value = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + cost);
      row.push(value);
      if (value < best) best = value;
    }
    if (best > limit) return limit + 1;
    prev = row;
  }
  return prev[b.length];
}

function scoreKey(query, tokens, key) {
  if (key === query) return 1000;
  if (key.startsWith(query)) return 900;
  const words = key.split(/[\s'\-]+/).filter(Boolean);
  if (words.some((word) => word.startsWith(query))) return 800;
  if (tokens.length > 1 && tokens.every((token) => words.some((word) => word.startsWith(token)))) return 750;
  if (key.includes(query)) return 600;
  if (query.length < 3) return 0;
  const limit = query.length <= 5 ? 1 : 2;
  let best = limit + 1;
  best = Math.min(best, levenshtein(query, key.slice(0, query.length), limit));
  for (const word of words) best = Math.min(best, levenshtein(query, word, limit));
  return best <= limit ? 400 - best * 50 : 0;
}

export function buildSearchIndex(places) {
  return places.filter((place) => place.name).map((place) => ({ place, keys: keysFor(place) }));
}

export function search(index, text, limit = 8, filter) {
  const query = normalize(text).trim();
  if (!query) return [];
  const tokens = query.split(/\s+/);
  const scored = [];
  for (const entry of index) {
    if (filter && !filter(entry.place)) continue;
    let best = 0;
    for (const { key, penalty } of entry.keys) {
      const score = scoreKey(query, tokens, key);
      if (score > 0) best = Math.max(best, score - penalty);
    }
    if (best > 0) scored.push({ place: entry.place, score: best + (9 - (entry.place.rank ?? 8)) * 5 });
  }
  scored.sort((a, b) => b.score - a.score || a.place.name.localeCompare(b.place.name));
  return scored.slice(0, limit).map((item) => item.place);
}

export function describeKind(place) {
  const region = place.region ? ` \u00b7 ${place.region}` : "";
  return `${place.kind}${region}`;
}

export function attachAutocomplete(input, index, options) {
  const list = h("ul", { class: "ac-list", role: "listbox", hidden: true });
  input.parentElement.append(list);
  let results = [];
  let active = -1;

  const close = () => {
    list.hidden = true;
    active = -1;
  };

  const highlight = (next) => {
    const items = [...list.children];
    items.forEach((item, i) => item.classList.toggle("active", i === next));
    active = next;
    items[next]?.scrollIntoView({ block: "nearest" });
  };

  const pick = (place) => {
    close();
    options.onPick(place);
  };

  const render = () => {
    results = search(index(), input.value, options.limit ?? 8, options.filter);
    clear(list);
    if (!input.value.trim()) return close();
    if (!results.length) {
      list.append(h("li", { class: "ac-empty", text: "No matching places" }));
      list.hidden = false;
      return;
    }
    results.forEach((place) => {
      const item = h("li", { class: "ac-item", role: "option" },
        h("span", { class: "ac-name", text: place.name }),
        h("span", { class: "ac-meta", text: describeKind(place) }));
      item.addEventListener("mousedown", (event) => {
        event.preventDefault();
        pick(place);
      });
      list.append(item);
    });
    list.hidden = false;
    highlight(0);
  };

  input.addEventListener("input", render);
  input.addEventListener("focus", () => { if (input.value.trim()) render(); });
  input.addEventListener("blur", () => setTimeout(close, 120));
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && results.length) {
      event.preventDefault();
      if (list.hidden) render();
      highlight((active + 1) % results.length);
    } else if (event.key === "ArrowUp" && results.length) {
      event.preventDefault();
      highlight((active - 1 + results.length) % results.length);
    } else if (event.key === "Enter") {
      const place = results[Math.max(active, 0)];
      if (place && !list.hidden) {
        event.preventDefault();
        pick(place);
      } else if (options.onEnterEmpty) {
        options.onEnterEmpty();
      }
    } else if (event.key === "Escape") {
      if (!list.hidden) {
        close();
        event.stopPropagation();
      } else if (options.onEscape) {
        options.onEscape();
      }
    }
  });

  return { close, render };
}
