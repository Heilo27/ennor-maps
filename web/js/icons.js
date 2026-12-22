import { KIND_GROUP, GROUP_COLOR } from "./style.js";

const SIZE = 72;
const DOT_KINDS = { city: 12, town: 10, village: 8, hamlet: 6.5 };
const DOT_RING = "#3c4043";

function path(ctx, fn) {
  ctx.beginPath();
  fn(ctx);
}

const GLYPHS = {
  fortress(ctx, bg) {
    ctx.fillRect(5, 10, 14, 10);
    ctx.fillRect(5, 6, 3, 5);
    ctx.fillRect(10.5, 6, 3, 5);
    ctx.fillRect(16, 6, 3, 5);
    ctx.fillStyle = bg;
    path(ctx, (c) => { c.moveTo(10, 20); c.lineTo(10, 15); c.arc(12, 15, 2, Math.PI, 0); c.lineTo(14, 20); c.closePath(); });
    ctx.fill();
  },
  house(ctx, bg) {
    path(ctx, (c) => { c.moveTo(3.5, 12); c.lineTo(12, 4.5); c.lineTo(20.5, 12); c.lineTo(18.5, 12); c.lineTo(18.5, 19.5); c.lineTo(5.5, 19.5); c.lineTo(5.5, 12); c.closePath(); });
    ctx.fill();
    ctx.fillStyle = bg;
    ctx.fillRect(10.5, 13.5, 3, 6);
  },
  inn(ctx, bg) {
    ctx.fillRect(5.5, 7, 9.5, 12.5);
    ctx.lineWidth = 2;
    path(ctx, (c) => c.arc(16, 12.5, 3.2, -Math.PI / 2, Math.PI / 2));
    ctx.stroke();
    ctx.fillStyle = bg;
    ctx.fillRect(7.5, 9, 5.5, 2);
  },
  hall(ctx, bg) {
    path(ctx, (c) => { c.moveTo(3.5, 10); c.lineTo(12, 4.5); c.lineTo(20.5, 10); c.closePath(); });
    ctx.fill();
    ctx.fillRect(5, 11, 2.6, 7);
    ctx.fillRect(10.7, 11, 2.6, 7);
    ctx.fillRect(16.4, 11, 2.6, 7);
    ctx.fillRect(3.5, 18.5, 17, 2);
  },
  farm(ctx, bg) {
    path(ctx, (c) => { c.moveTo(4, 10.5); c.lineTo(8, 5); c.lineTo(16, 5); c.lineTo(20, 10.5); c.lineTo(20, 19.5); c.lineTo(4, 19.5); c.closePath(); });
    ctx.fill();
    ctx.strokeStyle = bg;
    ctx.lineWidth = 1.8;
    path(ctx, (c) => { c.moveTo(8, 19.5); c.lineTo(8, 12); c.lineTo(16, 12); c.lineTo(16, 19.5); c.moveTo(8, 12); c.lineTo(16, 19.5); c.moveTo(16, 12); c.lineTo(8, 19.5); });
    ctx.stroke();
  },
  mill(ctx, bg) {
    path(ctx, (c) => { c.moveTo(9.5, 21); c.lineTo(10.5, 11); c.lineTo(13.5, 11); c.lineTo(14.5, 21); c.closePath(); });
    ctx.fill();
    ctx.lineWidth = 2;
    path(ctx, (c) => { c.moveTo(12, 11); c.lineTo(5, 4.5); c.moveTo(12, 11); c.lineTo(19, 4.5); c.moveTo(12, 11); c.lineTo(5, 17.5); c.moveTo(12, 11); c.lineTo(19, 17.5); });
    ctx.stroke();
  },
  harbour(ctx, bg) {
    ctx.lineWidth = 2;
    path(ctx, (c) => { c.arc(12, 6.2, 1.9, 0, Math.PI * 2); c.moveTo(12, 8); c.lineTo(12, 20); c.moveTo(7.5, 11.5); c.lineTo(16.5, 11.5); c.moveTo(5, 14.5); c.quadraticCurveTo(6, 20, 12, 20); c.quadraticCurveTo(18, 20, 19, 14.5); });
    ctx.stroke();
  },
  tower(ctx, bg) {
    ctx.fillRect(8, 8, 8, 12);
    ctx.fillRect(7, 5, 2.4, 4);
    ctx.fillRect(10.8, 5, 2.4, 4);
    ctx.fillRect(14.6, 5, 2.4, 4);
    ctx.fillStyle = bg;
    ctx.fillRect(11, 11, 2, 3.5);
  },
  gate(ctx, bg) {
    ctx.fillRect(4.5, 5.5, 15, 14.5);
    ctx.fillStyle = bg;
    path(ctx, (c) => { c.moveTo(8.5, 20); c.lineTo(8.5, 12.5); c.arc(12, 12.5, 3.5, Math.PI, 0); c.lineTo(15.5, 20); c.closePath(); });
    ctx.fill();
  },
  battlefield(ctx, bg) {
    ctx.lineWidth = 2.2;
    path(ctx, (c) => { c.moveTo(5, 5); c.lineTo(19, 19); c.moveTo(19, 5); c.lineTo(5, 19); });
    ctx.stroke();
    ctx.lineWidth = 2;
    path(ctx, (c) => { c.moveTo(4, 8); c.lineTo(8, 4); c.moveTo(20, 8); c.lineTo(16, 4); });
    ctx.stroke();
  },
  camp(ctx, bg) {
    path(ctx, (c) => { c.moveTo(12, 4.5); c.lineTo(21, 19.5); c.lineTo(3, 19.5); c.closePath(); });
    ctx.fill();
    ctx.fillStyle = bg;
    path(ctx, (c) => { c.moveTo(12, 19.5); c.lineTo(9.6, 19.5); c.lineTo(12, 13); c.lineTo(14.4, 19.5); c.closePath(); });
    ctx.fill();
  },
  ruin(ctx, bg) {
    path(ctx, (c) => {
      c.moveTo(3.5, 20); c.lineTo(3.5, 9); c.lineTo(6, 6.5); c.lineTo(7.5, 10); c.lineTo(9, 8.5); c.lineTo(9, 20); c.closePath();
    });
    ctx.fill();
    path(ctx, (c) => {
      c.moveTo(15, 20); c.lineTo(15, 12); c.lineTo(16.5, 10); c.lineTo(17.5, 12.5); c.lineTo(19, 5.5); c.lineTo(20.5, 8); c.lineTo(20.5, 20); c.closePath();
    });
    ctx.fill();
    ctx.fillRect(10.5, 17, 2, 3);
    ctx.fillRect(12.5, 18.5, 1.5, 1.5);
    path(ctx, (c) => { c.moveTo(9, 11); c.quadraticCurveTo(10.5, 8.5, 12, 8.5); c.lineTo(11, 11.5); c.closePath(); });
    ctx.fill();
  },
  tomb(ctx, bg) {
    ctx.fillRect(10.5, 4, 3, 16);
    ctx.fillRect(6, 8.5, 12, 3);
  },
  stone(ctx, bg) {
    path(ctx, (c) => { c.moveTo(8, 20); c.lineTo(7.5, 8); c.quadraticCurveTo(12, 2.5, 16.5, 8); c.lineTo(16, 20); c.closePath(); });
    ctx.fill();
  },
  landmark(ctx, bg) {
    path(ctx, (c) => {
      for (let i = 0; i < 5; i++) {
        const a = -Math.PI / 2 + i * (Math.PI * 2 / 5);
        const b = a + Math.PI / 5;
        c.lineTo(12 + Math.cos(a) * 8.5, 12.4 + Math.sin(a) * 8.5);
        c.lineTo(12 + Math.cos(b) * 3.6, 12.4 + Math.sin(b) * 3.6);
      }
      c.closePath();
    });
    ctx.fill();
  },
  well(ctx, bg) {
    ctx.lineWidth = 2.4;
    path(ctx, (c) => c.arc(12, 12, 6, 0, Math.PI * 2));
    ctx.stroke();
    path(ctx, (c) => c.arc(12, 12, 2, 0, Math.PI * 2));
    ctx.fill();
  },
  mine(ctx, bg) {
    ctx.lineWidth = 2.2;
    path(ctx, (c) => { c.moveTo(6, 20); c.lineTo(15.5, 8); });
    ctx.stroke();
    path(ctx, (c) => { c.moveTo(4.5, 11); c.quadraticCurveTo(10, 3, 20, 7.5); c.lineTo(18.5, 10); c.quadraticCurveTo(12, 7, 7, 12.5); c.closePath(); });
    ctx.fill();
  },
  peak(ctx, bg) {
    path(ctx, (c) => { c.moveTo(2.5, 19.5); c.lineTo(9.5, 6.5); c.lineTo(13.5, 13); c.lineTo(15.5, 10.5); c.lineTo(21.5, 19.5); c.closePath(); });
    ctx.fill();
    ctx.fillStyle = bg;
    path(ctx, (c) => { c.moveTo(9.5, 6.5); c.lineTo(7.4, 10.4); c.lineTo(8.8, 9.9); c.lineTo(9.6, 11); c.lineTo(11, 9.9); c.lineTo(11.9, 10.4); c.closePath(); });
    ctx.fill();
  },
  hill(ctx, bg) {
    path(ctx, (c) => { c.moveTo(2.5, 19); c.quadraticCurveTo(12, 1.5, 21.5, 19); c.closePath(); });
    ctx.fill();
  },
  rock(ctx, bg) {
    path(ctx, (c) => { c.moveTo(4, 19); c.lineTo(6.5, 10); c.lineTo(11, 6); c.lineTo(16.5, 8); c.lineTo(20, 14); c.lineTo(19, 19); c.closePath(); });
    ctx.fill();
  },
  tree(ctx, bg) {
    path(ctx, (c) => {
      c.moveTo(12, 3.5); c.lineTo(17, 10); c.lineTo(14.8, 10); c.lineTo(19, 15.5); c.lineTo(13.2, 15.5); c.lineTo(13.2, 20.5);
      c.lineTo(10.8, 20.5); c.lineTo(10.8, 15.5); c.lineTo(5, 15.5); c.lineTo(9.2, 10); c.lineTo(7, 10); c.closePath();
    });
    ctx.fill();
  },
  glade(ctx, bg) {
    path(ctx, (c) => c.arc(12, 12, 4, 0, Math.PI * 2));
    ctx.fill();
    ctx.lineWidth = 1.8;
    path(ctx, (c) => {
      for (let i = 0; i < 8; i++) {
        const a = i * Math.PI / 4;
        c.moveTo(12 + Math.cos(a) * 6.4, 12 + Math.sin(a) * 6.4);
        c.lineTo(12 + Math.cos(a) * 9, 12 + Math.sin(a) * 9);
      }
    });
    ctx.stroke();
  },
  valley(ctx, bg) {
    path(ctx, (c) => { c.moveTo(2.5, 6); c.lineTo(9, 6); c.lineTo(12, 14); c.lineTo(15, 6); c.lineTo(21.5, 6); c.lineTo(14, 19.5); c.lineTo(10, 19.5); c.closePath(); });
    ctx.fill();
  },
  field(ctx, bg) {
    ctx.lineWidth = 2.2;
    path(ctx, (c) => { for (let y = 7; y <= 18; y += 5.5) { c.moveTo(4.5, y); c.lineTo(19.5, y); } });
    ctx.stroke();
  },
  cave(ctx, bg) {
    path(ctx, (c) => { c.moveTo(3, 20); c.lineTo(3, 14); c.quadraticCurveTo(12, -2, 21, 14); c.lineTo(21, 20); c.closePath(); });
    ctx.fill();
    ctx.fillStyle = bg;
    path(ctx, (c) => { c.moveTo(8, 20); c.lineTo(8, 15.5); c.quadraticCurveTo(12, 8, 16, 15.5); c.lineTo(16, 20); c.closePath(); });
    ctx.fill();
  },
  island(ctx, bg) {
    path(ctx, (c) => { c.moveTo(5, 14); c.quadraticCurveTo(12, 3, 19, 14); c.closePath(); });
    ctx.fill();
    ctx.lineWidth = 1.8;
    path(ctx, (c) => { c.moveTo(3, 17.5); c.quadraticCurveTo(6, 15.5, 9, 17.5); c.quadraticCurveTo(12, 19.5, 15, 17.5); c.quadraticCurveTo(18, 15.5, 21, 17.5); });
    ctx.stroke();
  },
  region(ctx, bg) {
    path(ctx, (c) => c.arc(12, 12, 5, 0, Math.PI * 2));
    ctx.fill();
  },
  marsh(ctx, bg) {
    ctx.lineWidth = 1.8;
    path(ctx, (c) => { c.moveTo(8, 20); c.lineTo(8, 8); c.moveTo(12, 20); c.lineTo(12, 5); c.moveTo(16, 20); c.lineTo(16, 9); c.moveTo(4, 20); c.lineTo(20, 20); });
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(8, 7.5, 1.4, 3, 0, 0, Math.PI * 2);
    ctx.ellipse(12, 4.8, 1.4, 3, 0, 0, Math.PI * 2);
    ctx.ellipse(16, 8.5, 1.4, 3, 0, 0, Math.PI * 2);
    ctx.fill();
  },
  falls(ctx, bg) {
    ctx.fillRect(5, 4.5, 14, 2.6);
    ctx.lineWidth = 2;
    path(ctx, (c) => { c.moveTo(8, 9); c.lineTo(8, 17); c.moveTo(12, 9); c.lineTo(12, 19.5); c.moveTo(16, 9); c.lineTo(16, 16); });
    ctx.stroke();
  },
  spring(ctx, bg) {
    path(ctx, (c) => { c.moveTo(12, 3.5); c.quadraticCurveTo(19, 11, 19, 14.5); c.arc(12, 14.5, 7, 0, Math.PI); c.quadraticCurveTo(5, 11, 12, 3.5); });
    ctx.fill();
  },
  pool(ctx, bg) {
    ctx.beginPath();
    ctx.ellipse(12, 12, 8, 5.5, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = bg;
    ctx.lineWidth = 1.4;
    path(ctx, (c) => { c.moveTo(8, 12); c.quadraticCurveTo(10, 10.5, 12, 12); c.quadraticCurveTo(14, 13.5, 16, 12); });
    ctx.stroke();
  },
  lake(ctx, bg) {
    ctx.lineWidth = 2;
    path(ctx, (c) => {
      for (const y of [8, 12.5, 17]) {
        c.moveTo(4, y); c.quadraticCurveTo(7, y - 3, 10, y); c.quadraticCurveTo(13, y + 3, 16, y); c.quadraticCurveTo(18, y - 2, 20, y);
      }
    });
    ctx.stroke();
  },
  ford(ctx, bg) {
    ctx.lineWidth = 2;
    path(ctx, (c) => { c.moveTo(4, 8); c.quadraticCurveTo(7, 5, 10, 8); c.quadraticCurveTo(13, 11, 16, 8); c.quadraticCurveTo(18, 6, 20, 8); });
    ctx.stroke();
    path(ctx, (c) => { c.moveTo(4, 16); c.quadraticCurveTo(7, 13, 10, 16); c.quadraticCurveTo(13, 19, 16, 16); c.quadraticCurveTo(18, 14, 20, 16); });
    ctx.stroke();
    ctx.fillRect(11, 9.5, 2, 5);
  },
  ferry(ctx, bg) {
    path(ctx, (c) => { c.moveTo(3.5, 14); c.lineTo(20.5, 14); c.lineTo(17.5, 19.5); c.lineTo(6.5, 19.5); c.closePath(); });
    ctx.fill();
    ctx.fillRect(11.4, 4, 1.4, 9);
    path(ctx, (c) => { c.moveTo(13.2, 4.5); c.lineTo(18.5, 12); c.lineTo(13.2, 12); c.closePath(); });
    ctx.fill();
  },
  bridge(ctx, bg) {
    ctx.fillRect(3, 9, 18, 2.6);
    ctx.fillRect(4.5, 11.6, 2.6, 8);
    ctx.fillRect(16.9, 11.6, 2.6, 8);
    ctx.lineWidth = 2;
    path(ctx, (c) => { c.arc(12, 20, 6.5, Math.PI * 1.15, Math.PI * 1.85); });
    ctx.stroke();
  },
  pass(ctx, bg) {
    path(ctx, (c) => { c.moveTo(1.5, 19.5); c.lineTo(7, 7.5); c.lineTo(10.5, 14); c.lineTo(12, 11.5); c.lineTo(13.5, 14); c.lineTo(17, 7.5); c.lineTo(22.5, 19.5); c.closePath(); });
    ctx.fill();
  },
  stair(ctx, bg) {
    path(ctx, (c) => { c.moveTo(4, 20); c.lineTo(4, 16); c.lineTo(8.5, 16); c.lineTo(8.5, 12); c.lineTo(13, 12); c.lineTo(13, 8); c.lineTo(17.5, 8); c.lineTo(17.5, 4); c.lineTo(20.5, 4); c.lineTo(20.5, 20); c.closePath(); });
    ctx.fill();
  },
  beacon(ctx, bg) {
    path(ctx, (c) => { c.moveTo(12, 3); c.quadraticCurveTo(19, 10.5, 17.5, 15.5); c.quadraticCurveTo(16.5, 19.5, 12, 20.5); c.quadraticCurveTo(7.5, 19.5, 6.5, 15.5); c.quadraticCurveTo(6, 12, 9, 9); c.quadraticCurveTo(9.6, 11.2, 11, 11.5); c.quadraticCurveTo(10.5, 7, 12, 3); });
    ctx.fill();
    ctx.fillStyle = bg;
    path(ctx, (c) => { c.moveTo(12, 20.5); c.quadraticCurveTo(9.5, 19, 9.8, 16.2); c.quadraticCurveTo(10.5, 14.5, 12, 13.5); c.quadraticCurveTo(14.6, 15.5, 14.2, 18); c.quadraticCurveTo(13.8, 19.7, 12, 20.5); });
    ctx.fill();
  },
};

const ALIAS = { wood: "tree", mountains: "peak", sea: "lake" };

function makeCanvas(size) {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  return canvas;
}

function dotIcon(radius) {
  const canvas = makeCanvas(SIZE);
  const ctx = canvas.getContext("2d");
  const c = SIZE / 2;
  const r = radius * 1.5;
  ctx.fillStyle = "#ffffff";
  ctx.strokeStyle = DOT_RING;
  ctx.lineWidth = Math.max(3.5, r * 0.38);
  ctx.beginPath();
  ctx.arc(c, c, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  return ctx.getImageData(0, 0, SIZE, SIZE);
}

function badgeIcon(kind, color) {
  const canvas = makeCanvas(SIZE);
  const ctx = canvas.getContext("2d");
  const c = SIZE / 2;
  ctx.shadowColor = "rgba(0,0,0,0.28)";
  ctx.shadowBlur = 3;
  ctx.shadowOffsetY = 1;
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(c, c, 31, 0, Math.PI * 2);
  ctx.fill();
  ctx.shadowColor = "transparent";
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.arc(c, c, 29.5, 0, Math.PI * 2);
  ctx.stroke();
  const glyph = GLYPHS[kind] ?? GLYPHS[ALIAS[kind]] ?? GLYPHS.region;
  ctx.save();
  const scale = 1.7;
  ctx.translate(c - 12 * scale, c - 12 * scale);
  ctx.scale(scale, scale);
  ctx.fillStyle = "#ffffff";
  ctx.strokeStyle = "#ffffff";
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  glyph(ctx, color);
  ctx.restore();
  return ctx.getImageData(0, 0, SIZE, SIZE);
}

function travellerIcon() {
  const size = 64;
  const canvas = makeCanvas(size);
  const ctx = canvas.getContext("2d");
  const c = size / 2;
  ctx.shadowColor = "rgba(0,0,0,0.35)";
  ctx.shadowBlur = 4;
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.arc(c, c, 22, 0, Math.PI * 2);
  ctx.fill();
  ctx.shadowColor = "transparent";
  ctx.fillStyle = "#1a73e8";
  ctx.beginPath();
  ctx.arc(c, c, 16, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.moveTo(c, c - 9);
  ctx.lineTo(c + 7, c + 7);
  ctx.lineTo(c, c + 3);
  ctx.lineTo(c - 7, c + 7);
  ctx.closePath();
  ctx.fill();
  return ctx.getImageData(0, 0, size, size);
}

function imageFor(kind) {
  if (DOT_KINDS[kind]) return dotIcon(DOT_KINDS[kind]);
  const group = KIND_GROUP[kind] ?? "nature";
  return badgeIcon(kind, GROUP_COLOR[group]);
}

export function registerIcons(map) {
  const options = { pixelRatio: 2 };
  const add = (name, data) => {
    if (!map.hasImage(name)) map.addImage(name, data, options);
  };
  for (const kind of Object.keys(KIND_GROUP)) add(`poi-${kind}`, imageFor(kind));
  for (const kind of ["mountains", "sea", "wood"]) add(`poi-${kind}`, imageFor(kind));
  add("traveller", travellerIcon());
  map.on("styleimagemissing", (event) => {
    if (map.hasImage(event.id)) return;
    if (event.id.startsWith("poi-")) map.addImage(event.id, imageFor(event.id.slice(4)), options);
  });
}

export function glyphCanvas(kind, size) {
  const data = imageFor(kind);
  const canvas = makeCanvas(SIZE);
  canvas.getContext("2d").putImageData(data, 0, 0);
  canvas.style.width = `${size}px`;
  canvas.style.height = `${size}px`;
  return canvas;
}
