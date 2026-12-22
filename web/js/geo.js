const MILE_METRES = 1609.344;
export const LEAGUE_MILES = 3;

let scale = 1;
let metresPerDeg = 111319.49;

export function setMeta(meta) {
  scale = meta.tolkien_scale;
  metresPerDeg = meta.m_per_deg;
}

export function milesFromDeg(deg) {
  return (deg * metresPerDeg) / MILE_METRES * scale;
}

export function degFromMiles(miles) {
  return (miles / scale) * MILE_METRES / metresPerDeg;
}

export function scaleFactor() {
  return scale;
}

export function planar(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}

export function milesBetween(a, b) {
  return milesFromDeg(planar(a, b));
}

export function pathMiles(coords) {
  let total = 0;
  for (let i = 1; i < coords.length; i++) total += milesBetween(coords[i - 1], coords[i]);
  return total;
}

export function leaguesFromMiles(miles) {
  return miles / LEAGUE_MILES;
}

function trimNumber(value, digits) {
  return value.toFixed(digits).replace(/\.0+$/, "");
}

export function fmtMiles(miles) {
  if (miles < 0.095) return "< 0.1 mi";
  if (miles < 10) return `${trimNumber(miles, 1)} mi`;
  return `${Math.round(miles).toLocaleString("en-US")} mi`;
}

export function fmtLeagues(miles) {
  const leagues = leaguesFromMiles(miles);
  if (leagues < 0.095) return "< 0.1 leagues";
  const text = leagues < 10 ? trimNumber(leagues, 1) : Math.round(leagues).toLocaleString("en-US");
  return `${text} ${text === "1" ? "league" : "leagues"}`;
}

export function fmtCoord(lonlat) {
  const [lon, lat] = lonlat;
  return `${Math.abs(lat).toFixed(4)}\u00b0 ${lat >= 0 ? "N" : "S"}, ${Math.abs(lon).toFixed(4)}\u00b0 ${lon >= 0 ? "E" : "W"}`;
}

export function normalize(text) {
  return String(text)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/\u00e6/g, "ae")
    .replace(/\u00f0/g, "d")
    .replace(/\u00fe/g, "th")
    .toLowerCase();
}

export function sampleElevation(grid, lon, lat) {
  if (!grid) return null;
  const fx = (lon - grid.west) / grid.step;
  const fy = (grid.north - lat) / grid.step;
  if (fx < 0 || fy < 0 || fx > grid.w - 1 || fy > grid.h - 1) return null;
  const x0 = Math.floor(fx);
  const y0 = Math.floor(fy);
  const x1 = Math.min(x0 + 1, grid.w - 1);
  const y1 = Math.min(y0 + 1, grid.h - 1);
  const tx = fx - x0;
  const ty = fy - y0;
  const at = (x, y) => grid.data[y * grid.w + x];
  const top = at(x0, y0) * (1 - tx) + at(x1, y0) * tx;
  const bottom = at(x0, y1) * (1 - tx) + at(x1, y1) * tx;
  return top * (1 - ty) + bottom * ty;
}

export function fmtElevation(metres) {
  if (metres === null || metres === undefined) return null;
  const rounded = Math.round(metres / 10) * 10;
  return `${rounded.toLocaleString("en-US")} m`;
}

const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

export function compassWord(from, to) {
  const angle = Math.atan2(to[0] - from[0], to[1] - from[1]);
  const index = Math.round(((angle * 180) / Math.PI + 360) % 360 / 45) % 8;
  return COMPASS[index];
}

export function nearestPlaces(places, lonlat, count, excludeId, filter) {
  const scored = [];
  for (const place of places) {
    if (place.id === excludeId) continue;
    if (filter && !filter(place)) continue;
    scored.push({ place, deg: planar(place.coords, lonlat) });
  }
  scored.sort((a, b) => a.deg - b.deg);
  return scored.slice(0, count).map((entry) => ({ place: entry.place, miles: milesFromDeg(entry.deg), dir: compassWord(lonlat, entry.place.coords) }));
}

export function projectToSegment(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lenSq = dx * dx + dy * dy;
  let t = lenSq === 0 ? 0 : ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lenSq;
  t = Math.max(0, Math.min(1, t));
  const point = [a[0] + dx * t, a[1] + dy * t];
  return { t, point, deg: planar(p, point) };
}

export function segmentIntersection(a, b, c, d) {
  const rx = b[0] - a[0];
  const ry = b[1] - a[1];
  const sx = d[0] - c[0];
  const sy = d[1] - c[1];
  const denom = rx * sy - ry * sx;
  if (Math.abs(denom) < 1e-12) return null;
  const qx = c[0] - a[0];
  const qy = c[1] - a[1];
  const t = (qx * sy - qy * sx) / denom;
  const u = (qx * ry - qy * rx) / denom;
  if (t <= 0 || t >= 1 || u <= 0 || u >= 1) return null;
  return { t, u, point: [a[0] + rx * t, a[1] + ry * t] };
}

export function boundsOf(coords) {
  let w = Infinity;
  let s = Infinity;
  let e = -Infinity;
  let n = -Infinity;
  for (const [x, y] of coords) {
    if (x < w) w = x;
    if (x > e) e = x;
    if (y < s) s = y;
    if (y > n) n = y;
  }
  return [[w, s], [e, n]];
}

export function clamp(value, lo, hi) {
  return Math.max(lo, Math.min(hi, value));
}
