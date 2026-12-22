import argparse
import glob
import json
import math
import sys
from pathlib import Path

import networkx as nx
from shapely.geometry import LineString, MultiLineString, Point, Polygon, shape
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, substring, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).parent))
from geo import MAP_M_PER_MILE, M_PER_DEG
from lookup import places

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"
JOURNEYS = DATA / "gazetteer" / "journeys.json"

K = M_PER_DEG / MAP_M_PER_MILE

ROAD_KINDS = {"road", "lane", "causeway", "bridge", "ford"}
EXCLUDED_PREFIXES = (
    "mt-street-", "mt-lanes-", "mt-paved-", "mt-fen-hollen", "mt-lampwrights",
    "mt-citadel", "wild-lake-town",
)
INCLUDED_TRACKS = {
    "wild-elf-path", "eriador-old-forest-path", "fr1-weathertop-path-hidden",
    "fr1-troll-made-path", "h-white-stone-path", "h-mountain-path",
    "h-carrock-to-beorn-walk", "h-beorn-gate-track", "rk5-harrowdale-gorge-path",
    "wild-sarn-gebir-portage", "wild-rauros-portage", "wild-redhorn-track",
    "fr2-caradhras-cliff-path-line", "mordor-orodruin-path", "fr1-bree-track-north-wooded",
    "tt4-morgul-side-path", "tt4-morgul-ledge", "tt4-first-stair-flight", "tt4-stair-passage",
    "tt4-second-stair", "tt4-lesser-cleft", "tt4-long-ravine", "tt4-shelob-tunnel",
    "tt4-summit-path", "tt4-cleft-broad-steps",
}
SUPERSEDED_BY_BASE_ROAD = {
    "gondor-anorien-road", "gondor-harad-road", "rk6-ride-home-east-road",
    "rk6-road-to-the-havens", "fr1-road-to-ford-below-hills", "rk6-md-east-road",
}
NOT_ROADS = {
    "tt4-night-march-1", "tt4-march-two-days", "tt4-mumak-path", "tt4-blindfold-path",
    "tt4-orc-carry-way", "tt4-night-climb", "tt4-hobbits-approach-cr", "tt3-orc-swath",
    "h-expedition-boat-route", "h-northern-way-round-mirkwood",
    "h-elf-battle-line-south-spur", "h-men-dwarves-battle-line-east-spur",
    "h-river-to-spur-track", "h-scout-cliff-march", "h-goblin-approach",
    "rk5-helms-deep-ride-out", "rk5-south-road-riding-track", "gondor-dead-marshes-path",
    "mordor-morgai-path", "fr1-bombadil-north-route", "fr1-barrow-downs-route-north-to-road",
    "fr1-weathertop-to-last-bridge-route", "fr1-ravine-hills-route",
}

SNAP_TOLERANCE_MI = 0.3
RIVER_CORRIDOR_MI = 12.0
LAKE_SHORE_MI = 1.5
BRIDGE_MI = 6.0
BRIDGE_COST = 3.0
EDGES_PER_POINT = 3
MAX_CONNECTOR_MI = 20.0
CONNECTOR_SEPARATION_MI = 3.0
CONNECTOR_COST = 3.0
MIN_LEG_MI = 1.5
SIMPLIFY_MI = 0.03
DENSIFY_MI = 0.5

DETOUR_RATIO = 1.3
DETOUR_MIN_MI = 8.0
CONNECTOR_FLAG_MI = 2.0
CONNECTOR_FLAG_SHARE = 0.25


def to_plane(c):
    return (c[0] * K, c[1] * K)


def to_lonlat(c):
    return [round(c[0] / K, 5), round(c[1] / K, 5)]


def line_parts(geom):
    if geom["type"] == "LineString":
        return [geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        return list(geom["coordinates"])
    return []


def collect_river_lines(doc):
    corridor = unary_union([
        LineString([to_plane(p) for p in leg["path"]]).buffer(RIVER_CORRIDOR_MI)
        for r in doc["routes"] for leg in r["legs"]
        if leg.get("terrain") == "river"
    ])
    lines = []
    for f in json.load(open(DATA / "rivers.geojson"))["features"]:
        for part in line_parts(f["geometry"]):
            if len(part) >= 2:
                coords = [to_plane(c) for c in part]
                if corridor.intersects(LineString(coords)):
                    lines.append(("river", coords))
    return lines


def collect_lines():
    lines = []
    for f in json.load(open(DATA / "roads.geojson"))["features"]:
        for part in line_parts(f["geometry"]):
            lines.append(("base", [to_plane(c) for c in part]))
    for path in sorted(glob.glob(str(DATA / "gazetteer" / "*.json"))):
        doc = json.load(open(path))
        for f in doc["features"]["features"]:
            pr = f["properties"]
            fid = pr["id"]
            if fid in SUPERSEDED_BY_BASE_ROAD or fid in NOT_ROADS:
                continue
            wanted = fid in INCLUDED_TRACKS or (
                pr.get("kind") in ROAD_KINDS and not fid.startswith(EXCLUDED_PREFIXES)
            )
            if not wanted:
                continue
            for part in line_parts(f["geometry"]):
                if len(part) >= 2:
                    lines.append((fid, [to_plane(c) for c in part]))
    return lines


def insert_vertex(coords, point):
    line = LineString(coords)
    d = line.project(Point(point))
    out = [coords[0]]
    acc = 0.0
    placed = False
    for a, b in zip(coords, coords[1:]):
        seg = math.dist(a, b)
        if not placed and acc < d < acc + seg:
            out.append(point)
            placed = True
        out.append(b)
        acc += seg
    return out


def snap_lines(lines):
    coords = [list(c) for _, c in lines]
    for i in range(len(coords)):
        for end in (0, -1):
            e = coords[i][end]
            best = None
            for j in range(len(coords)):
                if j == i:
                    continue
                other = LineString(coords[j])
                d = other.distance(Point(e))
                if d <= SNAP_TOLERANCE_MI and (best is None or d < best[0]):
                    best = (d, j, other)
            if best is None or best[0] == 0.0:
                continue
            _, j, other = best
            p = other.interpolate(other.project(Point(e)))
            p = (p.x, p.y)
            coords[j] = insert_vertex(coords[j], p)
            coords[i][end] = p
    return coords


def key(pt):
    return (round(pt[0], 4), round(pt[1], 4))


def build_graph(coords, bridges):
    merged = unary_union([LineString(c) for c in coords] + [LineString(b) for b in bridges])
    parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
    graph = nx.Graph()
    bridge_keys = {frozenset((key(b[0]), key(b[1]))) for b in bridges}
    for seg in parts:
        if seg.length < 1e-6:
            continue
        cs = list(seg.coords)
        u, v = key(cs[0]), key(cs[-1])
        if u == v:
            continue
        weight = seg.length * (BRIDGE_COST if frozenset((u, v)) in bridge_keys else 1.0)
        if graph.has_edge(u, v) and graph[u][v]["weight"] <= weight:
            continue
        graph.add_edge(u, v, weight=weight, length=seg.length, coords=cs, u=u)
    return graph


def plan_bridges(coords, graph):
    comps = [list(c) for c in nx.connected_components(graph)]
    geoms = []
    for comp in comps:
        nodes = set(comp)
        geoms.append(unary_union([
            LineString(graph[u][v]["coords"]) for u, v in graph.edges if u in nodes
        ]))
    pairs = []
    for i in range(len(comps)):
        for j in range(i + 1, len(comps)):
            d = geoms[i].distance(geoms[j])
            if d <= BRIDGE_MI:
                pairs.append((d, i, j))
    parent = list(range(len(comps)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    bridges = []
    for d, i, j in sorted(pairs):
        if find(i) == find(j):
            continue
        parent[find(i)] = find(j)
        p, q = nearest_points(geoms[i], geoms[j])
        bridges.append(((p.x, p.y), (q.x, q.y)))
    out = [list(c) for c in coords]
    final = []
    for p, q in bridges:
        ends = []
        for pt in (p, q):
            k = min(range(len(out)), key=lambda n: LineString(out[n]).distance(Point(pt)))
            line = LineString(out[k])
            snapped = line.interpolate(line.project(Point(pt)))
            snapped = (snapped.x, snapped.y)
            if min(math.dist(snapped, c) for c in out[k]) > 1e-9:
                out[k] = insert_vertex(out[k], snapped)
            ends.append(snapped)
        final.append(tuple(ends))
    return out, final


class Lakes:
    def __init__(self):
        self.shapes = []
        for f in json.load(open(DATA / "lakes.geojson"))["features"]:
            geom = shape(f["geometry"])
            for poly in getattr(geom, "geoms", [geom]):
                flat = Polygon(
                    [to_plane(c) for c in poly.exterior.coords],
                    [[to_plane(c) for c in ring.coords] for ring in poly.interiors],
                )
                if not flat.is_valid:
                    flat = flat.buffer(0)
                water = Polygon(flat.exterior).buffer(LAKE_SHORE_MI, resolution=4)
                islands = unary_union([Polygon(ring) for ring in flat.interiors])
                shore = orient(water.difference(islands).simplify(0.05))
                self.shapes.append((prep(shore.buffer(1e-6)), self.bends(shore)))

    @staticmethod
    def bends(poly):
        rings = [poly.exterior] + list(poly.interiors)
        out = []
        for ring in rings:
            pts = list(ring.coords)[:-1]
            for i, b in enumerate(pts):
                a, c = pts[i - 1], pts[(i + 1) % len(pts)]
                if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) < 0:
                    out.append(b)
        return out

    def hop(self, shore, bends, a, b):
        nodes = [a, b] + bends
        graph = nx.Graph()
        for i, u in enumerate(nodes):
            for j in range(i + 1, len(nodes)):
                v = nodes[j]
                if shore.covers(LineString([u, v])):
                    graph.add_edge(i, j, weight=math.dist(u, v))
        if 0 not in graph or 1 not in graph or not nx.has_path(graph, 0, 1):
            return None
        return [nodes[i] for i in nx.shortest_path(graph, 0, 1, weight="weight")]

    def route(self, pts):
        for shore, bends in self.shapes:
            if not all(shore.covers(Point(p)) for p in pts):
                continue
            path = [pts[0]]
            for a, b in zip(pts, pts[1:]):
                hop = self.hop(shore, bends, a, b)
                if hop is None:
                    return None
                path += hop[1:]
            return path, 0.0
        return None


class Network:
    def __init__(self, lines):
        coords = snap_lines(lines)
        first = build_graph(coords, [])
        coords, self.bridges = plan_bridges(coords, first)
        self.graph = build_graph(coords, self.bridges)
        self.edges = [(u, v) for u, v in self.graph.edges]
        self.component = {}
        for n, comp in enumerate(nx.connected_components(self.graph)):
            for node in comp:
                self.component[node] = n
        self.tree = STRtree([LineString(self.graph[u][v]["coords"]) for u, v in self.edges])

    def nearest_edges(self, pt, count):
        p = Point(pt)
        idx = self.tree.query(p.buffer(MAX_CONNECTOR_MI))
        ranked = sorted(idx, key=lambda i: self.tree.geometries[i].distance(p))
        taken = {}
        chosen = []
        for i in ranked:
            comp = self.component[self.edges[i][0]]
            geom = self.tree.geometries[i]
            proj = geom.interpolate(geom.project(p))
            spots = taken.setdefault(comp, [])
            if len(spots) >= count:
                continue
            if any(proj.distance(q) < CONNECTOR_SEPARATION_MI for q in spots):
                continue
            spots.append(proj)
            chosen.append(i)
        return chosen

    def overlay(self, virtual):
        g = self.graph.copy()
        by_edge = {}
        connectors = {}
        for name, pt in virtual.items():
            connectors[name] = []
            for i in self.nearest_edges(pt, EDGES_PER_POINT):
                u, v = self.edges[i]
                line = LineString(g[u][v]["coords"]) if g.has_edge(u, v) else None
                if line is None:
                    continue
                if g[u][v]["u"] != u:
                    line = LineString(g[u][v]["coords"][::-1])
                off = line.project(Point(pt))
                by_edge.setdefault((u, v), []).append((off, name, line))
        for (u, v), items in by_edge.items():
            if not g.has_edge(u, v):
                continue
            line = items[0][2]
            factor = g[u][v]["weight"] / g[u][v]["length"]
            g.remove_edge(u, v)
            stops = sorted(items, key=lambda t: t[0])
            chain = [(0.0, u)]
            for off, name, _ in stops:
                node = ("v", name, round(off, 6), u, v)
                chain.append((off, node))
                p = line.interpolate(off)
                connectors[name].append((node, (p.x, p.y)))
            chain.append((line.length, v))
            for (o1, n1), (o2, n2) in zip(chain, chain[1:]):
                if o2 - o1 < 1e-9:
                    if n1 != n2:
                        g.add_edge(n1, n2, weight=0.0, length=0.0, coords=[], u=n1)
                    continue
                seg = substring(line, o1, o2)
                g.add_edge(n1, n2, weight=(o2 - o1) * factor, length=o2 - o1, coords=list(seg.coords), u=n1)
        for name, pt in virtual.items():
            vnode = ("pt", name)
            g.add_node(vnode)
            for node, proj in connectors[name]:
                d = math.dist(pt, proj)
                if d <= MAX_CONNECTOR_MI:
                    g.add_edge(vnode, node, weight=d * CONNECTOR_COST + 1e-9, length=d, coords=[pt, proj], u=vnode, connector=d)
        return g

    def route(self, points):
        virtual = {f"p{i}": pt for i, pt in enumerate(points)}
        g = self.overlay(virtual)
        out = [points[0]]
        connector_max = 0.0
        for i in range(len(points) - 1):
            a, b = ("pt", f"p{i}"), ("pt", f"p{i + 1}")
            if a not in g or b not in g:
                return None
            try:
                nodes = nx.dijkstra_path(g, a, b, weight="weight")
            except nx.NetworkXNoPath:
                return None
            for n1, n2 in zip(nodes, nodes[1:]):
                e = g[n1][n2]
                cs = e["coords"]
                if e["u"] != n1:
                    cs = cs[::-1]
                if "connector" in e:
                    connector_max = max(connector_max, e["connector"])
                out.extend(cs)
        out.append(points[-1])
        return out, connector_max


def length_mi(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def dedupe(pts):
    out = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 1e-4:
            out.append(p)
    return out


def finish(pts, start, end):
    line = LineString(pts)
    simple = list(line.simplify(SIMPLIFY_MI, preserve_topology=False).coords)
    out = dedupe([to_lonlat(c) for c in simple])
    out[0] = [round(start[0] / K, 5), round(start[1] / K, 5)]
    out[-1] = [round(end[0] / K, 5), round(end[1] / K, 5)]
    if len(out) < 2:
        out = [out[0], out[0]]
    return out


def resolve_places():
    index = {}
    for name, coords, pid in places():
        index.setdefault(name, []).append(to_plane(coords))
    return index


def pick_place(index, name, reference):
    cands = index.get(name)
    if not cands:
        raise SystemExit(f"via place not found: {name}")
    if len(cands) == 1:
        return cands[0]
    ref = LineString(reference) if len(reference) > 1 else Point(reference[0])
    return min(cands, key=lambda c: ref.distance(Point(c)))


def side_sign(side):
    return {"west": -1, "east": 1, "north": 1, "south": -1}[side]


def densify(pts, step):
    line = LineString(pts)
    n = max(2, int(line.length / step) + 1)
    return [(line.interpolate(i * line.length / (n - 1)).x, line.interpolate(i * line.length / (n - 1)).y) for i in range(n)]


def beside(road_pts, offset_mi, side, anchors):
    dense = densify(road_pts, DENSIFY_MI)
    n = len(dense)
    window = 4
    out = []
    line = LineString(dense)
    anchor_offsets = [line.project(Point(a)) for a in anchors]
    taper = 6.0
    for i, p in enumerate(dense):
        a = dense[max(0, i - window)]
        b = dense[min(n - 1, i + window)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        norm = math.hypot(dx, dy) or 1.0
        nx_, ny_ = -dy / norm, dx / norm
        if side in ("west", "east"):
            sign = 1 if nx_ * side_sign(side) > 0 else -1
        else:
            sign = 1 if ny_ * side_sign(side) > 0 else -1
        here = line.project(Point(p))
        dist_anchor = min([abs(here - o) for o in anchor_offsets] + [taper])
        scale = min(1.0, dist_anchor / taper)
        out.append((p[0] + nx_ * sign * offset_mi * scale, p[1] + ny_ * sign * offset_mi * scale))
    return out


def process(doc, network, only, write, rivers=None, lakes=None):
    index = resolve_places()
    report = []
    for r in doc["routes"]:
        prev_end = None
        for j, leg in enumerate(r["legs"]):
            original = [to_plane(c) for c in leg["path"]]
            start = original[0] if prev_end is None or leg.get("fork") else prev_end
            end = original[-1]
            prev_end = end
            terrain = leg.get("terrain")
            tag = f"{r['id']}[{j}]"
            if only and not any(tag.startswith(o) or o == r["id"] for o in only):
                continue
            straight = math.dist(start, end)
            if terrain == "off-road":
                continue
            if terrain == "river" and rivers is None:
                continue
            if terrain == "lake" and lakes is None:
                continue
            if straight < MIN_LEG_MI and terrain != "beside-road":
                report.append((tag, leg["to"], "skip-short", straight, length_mi(original), None, None))
                continue
            vias = [pick_place(index, n, original) for n in leg.get("via", [])]
            pts = [start] + vias + [end]
            router = {"river": rivers, "lake": lakes}.get(terrain, network)
            result = router.route(pts)
            if result is None:
                report.append((tag, leg["to"], "NO-PATH", straight, length_mi(original), None, None))
                continue
            path, conn = result
            if terrain == "beside-road":
                anchors = list(vias)
                anchors += [pick_place(index, n, original) for n in leg.get("on_road", [])]
                path = beside(dedupe(path), leg["offset_mi"], leg["offset_side"], [start, end] + anchors)
            else:
                if conn > MAX_CONNECTOR_MI:
                    report.append((tag, leg["to"], "FAR", straight, length_mi(original), length_mi(path), conn))
                    continue
            new = finish(path, start, end)
            newlen = length_mi([to_plane(c) for c in new])
            status = terrain or "road"
            if terrain is None:
                old = length_mi(original)
                if newlen > DETOUR_RATIO * old and newlen - old > DETOUR_MIN_MI:
                    status = "DETOUR"
                elif conn > CONNECTOR_FLAG_MI and conn > CONNECTOR_FLAG_SHARE * old:
                    status = "CONN"
            report.append((tag, leg["to"], status, straight, length_mi(original), newlen, conn))
            if status in ("DETOUR", "CONN"):
                continue
            if write:
                leg["path"] = new
                if terrain is None:
                    leg["terrain"] = "road"
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("only", nargs="*")
    args = ap.parse_args()
    doc = json.load(open(JOURNEYS))
    network = Network(collect_lines())
    rivers = Network(collect_river_lines(doc)) if any(
        leg.get("terrain") == "river" for r in doc["routes"] for leg in r["legs"]
    ) else None
    lakes = Lakes() if any(
        leg.get("terrain") == "lake" for r in doc["routes"] for leg in r["legs"]
    ) else None
    report = process(doc, network, args.only, args.write, rivers, lakes)
    for tag, to, status, straight, old, new, conn in report:
        new_s = "-" if new is None else f"{new:6.1f}"
        conn_s = "-" if conn is None else f"{conn:4.1f}"
        print(f"{tag:26s} {to[:30]:30s} {status:10s} straight {straight:6.1f} old {old:6.1f} new {new_s} conn {conn_s}")
    if args.write:
        with open(JOURNEYS, "w") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
