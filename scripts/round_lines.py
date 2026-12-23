import json
import math
import sys
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import geo

DATA = ROOT / "web" / "data"
MILE = geo.MAP_M_PER_MILE / geo.M_PER_DEG
LONG, SPACING, TURN, KEEP = 0.25 * MILE, 0.2 * MILE, math.radians(12), 0.3 * MILE
CROSSINGS = {"bridge", "ford", "ferry"}


def turn(a, b, c):
    d = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])
    return abs((d + math.pi) % (2 * math.pi) - math.pi)


def centripetal(p0, p1, p2, p3, n):
    t = [0.0]
    for a, b in ((p0, p1), (p1, p2), (p2, p3)):
        t.append(t[-1] + max(math.dist(a, b), 1e-9) ** 0.5)

    def mix(a, b, ta, tb, u):
        k = (u - ta) / (tb - ta)
        return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k

    for i in range(1, n):
        u = t[1] + (t[2] - t[1]) * i / n
        a1, a2, a3 = mix(p0, p1, t[0], t[1], u), mix(p1, p2, t[1], t[2], u), mix(p2, p3, t[2], t[3], u)
        b1, b2 = mix(a1, a2, t[0], t[2], u), mix(a2, a3, t[1], t[3], u)
        x, y = mix(b1, b2, t[1], t[2], u)
        yield [round(x, 5), round(y, 5)]


def rounded(pts, fixed, closed):
    n = len(pts)
    out = []
    for i in range(n - 1):
        a, b = pts[i], pts[i + 1]
        before = pts[i - 1] if i else (pts[-2] if closed else None)
        after = pts[i + 2] if i + 2 < n else (pts[1] if closed else None)
        out.append(a)
        length = math.dist(a, b)
        bends = (before and turn(before, a, b) > TURN) or (after and turn(a, b, after) > TURN)
        if length <= LONG or not bends or fixed(a, b):
            continue
        p0 = before or [2 * a[0] - b[0], 2 * a[1] - b[1]]
        p3 = after or [2 * b[0] - a[0], 2 * b[1] - a[1]]
        out.extend(centripetal(p0, a, b, p3, min(7, max(3, math.ceil(length / SPACING)))))
    out.append(pts[-1])
    return out


def keeper(points, reach):
    tree = STRtree(points)

    def fixed(a, b):
        line = LineString([a, b])
        for i in tree.query(line, predicate="dwithin", distance=reach):
            p = (points[i].x, points[i].y)
            if reach > 0.05 * MILE or min(math.dist(p, a), math.dist(p, b)) > reach:
                return True
        return False
    return fixed


def main():
    crossings = [Point(p["coords"]) for f in sorted((DATA / "gazetteer").glob("*.json")) for p in json.loads(f.read_text(encoding="utf-8"))["places"]
                 if p["kind"] in CROSSINGS]
    near_crossing = keeper(crossings, KEEP)
    for layer in ("rivers", "lakes"):
        path = DATA / f"{layer}.geojson"
        data = json.loads(path.read_text(encoding="utf-8"))
        lines = [f["geometry"]["coordinates"] for f in data["features"] if f["geometry"]["type"] == "LineString"]
        at_join = keeper([Point(c[i]) for c in lines for i in (0, -1)] or [Point(0, 90)], 0.02 * MILE)
        before = after = 0
        for f in data["features"]:
            g = f["geometry"]
            p = f["properties"]
            if "n0" in p or (p.get("cls") == "stream" and not p.get("name")):
                continue
            fixed = lambda a, b: at_join(a, b) or near_crossing(a, b)
            if g["type"] == "LineString":
                c = g["coordinates"]
                new = rounded(c, fixed, False)
                before, after = before + len(c), after + len(new)
                if len(new) > len(c):
                    f["properties"]["n0"] = len(c)
                    g["coordinates"] = new
                continue
            polygons = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            new = [[rounded(r, fixed, True) for r in rings] for rings in polygons]
            grown = sum(len(r) for p in new for r in p)
            size = sum(len(r) for p in polygons for r in p)
            if grown > size and all(Polygon(p[0], p[1:]).is_valid for p in new):
                f["properties"]["n0"] = size
                g["coordinates"] = new[0] if g["type"] == "Polygon" else new
                before, after = before + size, after + grown
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{layer}: {before} -> {after} points")


if __name__ == "__main__":
    main()
