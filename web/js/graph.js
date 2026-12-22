export const OFFROAD_FACTOR = 1.6;
export const SNAP_DEG = 0.002;

export const KIND_COST = { road: 1, lane: 1.1, causeway: 1, bridge: 1, path: 1.3, track: 1.25, stair: 1.5 };

const SPLIT_CELL = 0.05;
const MAX_CONNECTORS = 6;
const CONNECTOR_SPACING = 0.05;
const SEARCH_RADII = [0.1, 0.25, 0.5, 1, 2, 4, 8];

function cellKey(x, y, size) {
  return `${Math.floor(x / size)},${Math.floor(y / size)}`;
}

function segmentCrossing(a, b, c, d) {
  const rx = b[0] - a[0];
  const ry = b[1] - a[1];
  const sx = d[0] - c[0];
  const sy = d[1] - c[1];
  const denom = rx * sy - ry * sx;
  if (Math.abs(denom) < 1e-14) return null;
  const qx = c[0] - a[0];
  const qy = c[1] - a[1];
  const t = (qx * sy - qy * sx) / denom;
  const u = (qx * ry - qy * rx) / denom;
  if (t <= 1e-9 || t >= 1 - 1e-9 || u <= 1e-9 || u >= 1 - 1e-9) return null;
  return t;
}

function project(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lenSq = dx * dx + dy * dy;
  let t = lenSq === 0 ? 0 : ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lenSq;
  t = Math.max(0, Math.min(1, t));
  const point = [a[0] + dx * t, a[1] + dy * t];
  return { t, point, deg: Math.hypot(p[0] - point[0], p[1] - point[1]) };
}

function forCells(minX, minY, maxX, maxY, size, visit) {
  const x0 = Math.floor(minX / size);
  const x1 = Math.floor(maxX / size);
  const y0 = Math.floor(minY / size);
  const y1 = Math.floor(maxY / size);
  for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) visit(`${x},${y}`);
}

function collectSegments(lines) {
  const segments = [];
  lines.forEach((line, lineIndex) => {
    for (let i = 1; i < line.coords.length; i++) {
      const a = line.coords[i - 1];
      const b = line.coords[i];
      if (a[0] === b[0] && a[1] === b[1]) continue;
      segments.push({ a, b, line: lineIndex, cuts: [], endpoint: [i === 1, i === line.coords.length - 1] });
    }
  });
  return segments;
}

function indexSegments(segments) {
  const grid = new Map();
  segments.forEach((segment, id) => {
    forCells(Math.min(segment.a[0], segment.b[0]) - SNAP_DEG, Math.min(segment.a[1], segment.b[1]) - SNAP_DEG,
      Math.max(segment.a[0], segment.b[0]) + SNAP_DEG, Math.max(segment.a[1], segment.b[1]) + SNAP_DEG, SPLIT_CELL, (key) => {
        if (!grid.has(key)) grid.set(key, []);
        grid.get(key).push(id);
      });
  });
  return grid;
}

function findCuts(segments, grid) {
  for (const [key, ids] of grid) {
    for (let i = 0; i < ids.length; i++) {
      const s1 = segments[ids[i]];
      for (let j = i + 1; j < ids.length; j++) {
        const s2 = segments[ids[j]];
        if (s1.line === s2.line) continue;
        const t = segmentCrossing(s1.a, s1.b, s2.a, s2.b);
        if (t === null) continue;
        const u = segmentCrossing(s2.a, s2.b, s1.a, s1.b);
        if (u === null) continue;
        s1.cuts.push(t);
        s2.cuts.push(u);
      }
    }
  }
  segments.forEach((segment, id) => {
    const probes = [];
    if (segment.endpoint[0]) probes.push(segment.a);
    if (segment.endpoint[1]) probes.push(segment.b);
    for (const probe of probes) {
      const seen = new Set();
      forCells(probe[0] - SNAP_DEG, probe[1] - SNAP_DEG, probe[0] + SNAP_DEG, probe[1] + SNAP_DEG, SPLIT_CELL, (key) => {
        for (const otherId of grid.get(key) ?? []) {
          if (otherId === id || seen.has(otherId)) continue;
          seen.add(otherId);
          const other = segments[otherId];
          if (other.line === segment.line) continue;
          const hit = project(probe, other.a, other.b);
          if (hit.deg <= SNAP_DEG && hit.t > 1e-6 && hit.t < 1 - 1e-6) other.cuts.push(hit.t);
        }
      });
    }
  });
}

class NodeIndex {
  constructor() {
    this.coords = [];
    this.cells = new Map();
  }

  get(point) {
    const cx = Math.floor(point[0] / SNAP_DEG);
    const cy = Math.floor(point[1] / SNAP_DEG);
    let best = -1;
    let bestDist = SNAP_DEG;
    for (let x = cx - 1; x <= cx + 1; x++) {
      for (let y = cy - 1; y <= cy + 1; y++) {
        for (const id of this.cells.get(`${x},${y}`) ?? []) {
          const c = this.coords[id];
          const d = Math.hypot(c[0] - point[0], c[1] - point[1]);
          if (d <= bestDist) {
            best = id;
            bestDist = d;
          }
        }
      }
    }
    if (best >= 0) return best;
    const id = this.coords.length;
    this.coords.push([point[0], point[1]]);
    const key = `${cx},${cy}`;
    if (!this.cells.has(key)) this.cells.set(key, []);
    this.cells.get(key).push(id);
    return id;
  }
}

export function buildGraph(lines) {
  const segments = collectSegments(lines);
  const grid = indexSegments(segments);
  findCuts(segments, grid);

  const nodes = new NodeIndex();
  const edges = [];
  for (const segment of segments) {
    const line = lines[segment.line];
    const cuts = [...new Set(segment.cuts)].sort((x, y) => x - y);
    const stops = [0, ...cuts, 1];
    for (let i = 1; i < stops.length; i++) {
      const p = [segment.a[0] + (segment.b[0] - segment.a[0]) * stops[i - 1], segment.a[1] + (segment.b[1] - segment.a[1]) * stops[i - 1]];
      const q = [segment.a[0] + (segment.b[0] - segment.a[0]) * stops[i], segment.a[1] + (segment.b[1] - segment.a[1]) * stops[i]];
      const na = nodes.get(p);
      const nb = nodes.get(q);
      if (na === nb) continue;
      const deg = Math.hypot(q[0] - p[0], q[1] - p[1]);
      edges.push({ a: na, b: nb, deg, cost: deg * (KIND_COST[line.kind] ?? 1.3), name: line.name ?? null, kind: line.kind, pa: p, pb: q });
    }
  }

  const adj = Array.from({ length: nodes.coords.length }, () => []);
  edges.forEach((edge, id) => {
    adj[edge.a].push(id);
    adj[edge.b].push(id);
  });

  const edgeGrid = new Map();
  edges.forEach((edge, id) => {
    forCells(Math.min(edge.pa[0], edge.pb[0]), Math.min(edge.pa[1], edge.pb[1]), Math.max(edge.pa[0], edge.pb[0]), Math.max(edge.pa[1], edge.pb[1]), SPLIT_CELL, (key) => {
      if (!edgeGrid.has(key)) edgeGrid.set(key, []);
      edgeGrid.get(key).push(id);
    });
  });

  return { coords: nodes.coords, edges, adj, edgeGrid };
}

function nearestProjections(graph, point, crossesWater) {
  for (const radius of SEARCH_RADII) {
    const found = new Map();
    forCells(point[0] - radius, point[1] - radius, point[0] + radius, point[1] + radius, SPLIT_CELL, (key) => {
      for (const id of graph.edgeGrid.get(key) ?? []) {
        if (found.has(id)) continue;
        const edge = graph.edges[id];
        const hit = project(point, edge.pa, edge.pb);
        if (hit.deg <= radius) found.set(id, { id, ...hit });
      }
    });
    if (found.size === 0) continue;
    const sorted = [...found.values()].sort((x, y) => x.deg - y.deg);
    const chosen = [];
    for (const candidate of sorted) {
      if (chosen.length >= MAX_CONNECTORS) break;
      if (chosen.some((c) => Math.hypot(c.point[0] - candidate.point[0], c.point[1] - candidate.point[1]) < CONNECTOR_SPACING)) continue;
      if (crossesWater && crossesWater(point, candidate.point)) continue;
      chosen.push(candidate);
    }
    if (chosen.length > 0) return chosen;
  }
  return [];
}

class MinHeap {
  constructor() {
    this.items = [];
  }

  get size() {
    return this.items.length;
  }

  push(dist, node) {
    const items = this.items;
    items.push([dist, node]);
    let i = items.length - 1;
    while (i > 0) {
      const parent = (i - 1) >> 1;
      if (items[parent][0] <= items[i][0]) break;
      [items[parent], items[i]] = [items[i], items[parent]];
      i = parent;
    }
  }

  pop() {
    const items = this.items;
    const top = items[0];
    const last = items.pop();
    if (items.length > 0) {
      items[0] = last;
      let i = 0;
      for (;;) {
        const l = i * 2 + 1;
        const r = l + 1;
        let m = i;
        if (l < items.length && items[l][0] < items[m][0]) m = l;
        if (r < items.length && items[r][0] < items[m][0]) m = r;
        if (m === i) break;
        [items[m], items[i]] = [items[i], items[m]];
        i = m;
      }
    }
    return top;
  }
}

export function findRoute(graph, from, to, options = {}) {
  const crossesWater = options.crossesWater ?? null;
  const factor = options.offroadFactor ?? OFFROAD_FACTOR;
  const base = graph.coords.length;
  const extraCoords = [from, to];
  const S = base;
  const T = base + 1;
  const extra = new Map();
  const addArc = (u, arc) => {
    if (!extra.has(u)) extra.set(u, []);
    extra.get(u).push(arc);
  };

  const attach = (point, virtual, isStart) => {
    const hits = nearestProjections(graph, point, crossesWater);
    const made = [];
    for (const hit of hits) {
      const edge = graph.edges[hit.id];
      const node = base + extraCoords.length;
      extraCoords.push(hit.point);
      made.push({ node, hit });
      const link = (u, v, deg, geomFrom, geomTo) => {
        const arc = { to: v, w: deg * (edge.cost / edge.deg), deg, name: edge.name, kind: edge.kind, off: false, geom: [geomFrom, geomTo] };
        addArc(u, arc);
        addArc(v, { ...arc, to: u, geom: [geomTo, geomFrom] });
      };
      link(node, edge.a, hit.t * edge.deg, hit.point, edge.pa);
      link(node, edge.b, (1 - hit.t) * edge.deg, hit.point, edge.pb);
      const connectorDeg = hit.deg;
      const connect = (u, v, geomFrom, geomTo) => addArc(u, { to: v, w: connectorDeg * factor, deg: connectorDeg, name: null, kind: "offroad", off: true, geom: [geomFrom, geomTo] });
      if (isStart) connect(virtual, node, point, hit.point);
      else connect(node, virtual, hit.point, point);
    }
    return made;
  };

  const startNodes = attach(from, S, true);
  const endNodes = attach(to, T, false);

  const all = [...startNodes, ...endNodes];
  for (let i = 0; i < all.length; i++) {
    for (let j = i + 1; j < all.length; j++) {
      if (all[i].hit.id !== all[j].hit.id) continue;
      const edge = graph.edges[all[i].hit.id];
      const deg = Math.abs(all[i].hit.t - all[j].hit.t) * edge.deg;
      const pa = all[i].hit.point;
      const pb = all[j].hit.point;
      const arc = { to: all[j].node, w: deg * (edge.cost / edge.deg), deg, name: edge.name, kind: edge.kind, off: false, geom: [pa, pb] };
      addArc(all[i].node, arc);
      addArc(all[j].node, { ...arc, to: all[i].node, geom: [pb, pa] });
    }
  }

  const directDeg = Math.hypot(to[0] - from[0], to[1] - from[1]);
  if (!crossesWater || !crossesWater(from, to)) {
    addArc(S, { to: T, w: directDeg * factor, deg: directDeg, name: null, kind: "offroad", off: true, geom: [from, to] });
  }

  const total = base + extraCoords.length;
  const dist = new Float64Array(total).fill(Infinity);
  const prev = new Int32Array(total).fill(-1);
  const prevArc = new Array(total).fill(null);
  dist[S] = 0;
  const heap = new MinHeap();
  heap.push(0, S);
  const relax = (u, v, w, arc) => {
    const nd = dist[u] + w;
    if (nd < dist[v]) {
      dist[v] = nd;
      prev[v] = u;
      prevArc[v] = arc;
      heap.push(nd, v);
    }
  };
  while (heap.size > 0) {
    const [d, u] = heap.pop();
    if (d > dist[u]) continue;
    if (u === T) break;
    if (u < base) {
      for (const id of graph.adj[u]) {
        const edge = graph.edges[id];
        const v = edge.a === u ? edge.b : edge.a;
        const forward = edge.a === u;
        relax(u, v, edge.cost, { to: v, w: edge.cost, deg: edge.deg, name: edge.name, kind: edge.kind, off: false, geom: forward ? [edge.pa, edge.pb] : [edge.pb, edge.pa] });
      }
    }
    for (const arc of extra.get(u) ?? []) relax(u, arc.to, arc.w, arc);
  }
  if (!Number.isFinite(dist[T])) return null;

  const arcs = [];
  for (let n = T; n !== S; n = prev[n]) arcs.push(prevArc[n]);
  arcs.reverse();
  return summarize(arcs);
}

function summarize(arcs) {
  const steps = [];
  let roadDeg = 0;
  let offDeg = 0;
  const coords = [];
  for (const arc of arcs) {
    if (arc.off) offDeg += arc.deg;
    else roadDeg += arc.deg;
    const last = steps[steps.length - 1];
    if (last && last.off === arc.off && last.name === arc.name && last.kind === arc.kind) {
      last.deg += arc.deg;
      last.coords.push(arc.geom[1]);
    } else {
      steps.push({ name: arc.name, kind: arc.kind, off: arc.off, deg: arc.deg, coords: [...arc.geom] });
    }
    if (coords.length === 0) coords.push(arc.geom[0]);
    coords.push(arc.geom[1]);
  }
  return { steps, coords, roadDeg, offDeg, totalDeg: roadDeg + offDeg };
}
