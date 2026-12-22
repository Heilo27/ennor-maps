import { loadLand, loadLakes } from "./data.js";

const EXTENT = 9.1;
const SIZE = 2400;
const SAMPLE_STEP = 0.01;
const WATER_RUN = 3;

let pending = null;

function toPixel(lon, lat) {
  return [((lon + EXTENT) / (2 * EXTENT)) * SIZE, ((EXTENT - lat) / (2 * EXTENT)) * SIZE];
}

function ringPath(path, ring) {
  ring.forEach(([lon, lat], i) => {
    const [x, y] = toPixel(lon, lat);
    if (i === 0) path.moveTo(x, y);
    else path.lineTo(x, y);
  });
  path.closePath();
}

function featurePath(feature) {
  const path = new Path2D();
  const geometry = feature.geometry;
  if (!geometry) return path;
  const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.type === "MultiPolygon" ? geometry.coordinates : [];
  for (const polygon of polygons) for (const ring of polygon) ringPath(path, ring);
  return path;
}

async function build(base) {
  const [land, lakes] = await Promise.all([loadLand(base), loadLakes(base)]);
  const canvas = document.createElement("canvas");
  canvas.width = SIZE;
  canvas.height = SIZE;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("2D canvas is not available for the land mask");
  ctx.fillStyle = "#000";
  for (const feature of land.features) ctx.fill(featurePath(feature), "evenodd");
  ctx.globalCompositeOperation = "destination-out";
  for (const feature of lakes.features) ctx.fill(featurePath(feature), "evenodd");
  const pixels = ctx.getImageData(0, 0, SIZE, SIZE).data;
  const bits = new Uint8Array(SIZE * SIZE);
  for (let i = 0; i < bits.length; i++) bits[i] = pixels[i * 4 + 3] > 127 ? 1 : 0;
  return { bits };
}

export function ensureLandMask(base) {
  if (!pending) {
    pending = build(base).catch((error) => {
      pending = null;
      throw error;
    });
  }
  return pending;
}

export function isLand(mask, lon, lat) {
  const [x, y] = toPixel(lon, lat);
  const px = Math.floor(x);
  const py = Math.floor(y);
  if (px < 0 || py < 0 || px >= SIZE || py >= SIZE) return false;
  return mask.bits[py * SIZE + px] === 1;
}

export function crossesWater(mask, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const length = Math.hypot(dx, dy);
  const count = Math.max(1, Math.ceil(length / SAMPLE_STEP));
  let run = 0;
  for (let i = 0; i <= count; i++) {
    const t = i / count;
    if (isLand(mask, a[0] + dx * t, a[1] + dy * t)) run = 0;
    else if (++run >= WATER_RUN) return true;
  }
  return false;
}
