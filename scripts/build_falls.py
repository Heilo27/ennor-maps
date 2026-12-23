from sitekit import *
import numpy as np
import build_terrain as bt

bt.set_extent()
GRID = np.load(os.path.join(bt.WORK, "elevation_z10.npy"), mmap_mode="r")
RIVERS = json.load(open(ROOT / "web" / "data" / "rivers.geojson"))["features"]
SHEET = ("whitewater", "fallblue", "whitewater", "whitewater", "fallblue")


def ground(lon, lat):
    x, y = bt.px_of(lon, lat)
    x, y = float(x) - bt.X0 - 0.5, float(y) - bt.Y0 - 0.5
    i, j = int(x), int(y)
    fx, fy = x - i, y - j
    return float(GRID[j, i] * (1 - fx) * (1 - fy) + GRID[j, i + 1] * fx * (1 - fy) + GRID[j + 1, i] * (1 - fx) * fy + GRID[j + 1, i + 1] * fx * fy)


def descend(c, up, down, step=0.03):
    def walk(sign, dist):
        p, head, out = c, None, []
        for _ in range(int(dist / step)):
            best = None
            for k in range(36):
                a = math.radians(k * 10)
                if head is not None and math.cos(a - head) < 0.7:
                    continue
                q = (p[0] + step * K * math.cos(a), p[1] + step * K * math.sin(a))
                z = ground(p[0] + 3 * step * K * math.cos(a), p[1] + 3 * step * K * math.sin(a)) * sign
                if best is None or z < best[0]:
                    best = (z, q, a)
            p, head = best[1], best[2]
            out.append(p)
        return out
    return walk(-1, up)[::-1] + [c] + walk(1, down)


def river_path(c, up, down, name=None):
    here = Point(c)
    lines = []
    for r in RIVERS:
        if name and r["properties"].get("name") != name:
            continue
        g = shape(r["geometry"])
        lines += [g] if g.geom_type == "LineString" else list(g.geoms)
    line = min(lines, key=lambda q: q.distance(here))
    d = line.project(here)
    a, b = line.interpolate(max(0, d - K)), line.interpolate(min(line.length, d + K))
    if ground(a.x, a.y) < ground(b.x, b.y):
        line = LineString(list(line.coords)[::-1])
        d = line.project(here)
    return list(substring(line, max(0, d - up * K), min(line.length, d + down * K)).coords)


class Fall:
    def __init__(self, pid, slug, path, width, refs, note, positioning="inferred"):
        self.s = Site(at(pid))
        self.pid, self.slug, self.width = pid, slug, width
        self.refs, self.note, self.positioning = refs, note, positioning
        self.line = LineString([self.s.loc(*p) for p in path])
        self.n = 0

    def z(self, x, y):
        return ground(*self.s.fwd(x, y))

    def base(self, g):
        zs = [self.z(x, y) for x, y in list(g.exterior.coords)[:-1]]
        return sum(zs) / len(zs)

    def frame(self, d):
        p = self.line.interpolate(d)
        a = self.line.interpolate(max(0, d - 0.03))
        b = self.line.interpolate(min(self.line.length, d + 0.03))
        ln = math.hypot(b.x - a.x, b.y - a.y) or 1.0
        return p.x, p.y, (b.x - a.x) / ln, (b.y - a.y) / ln

    def at(self, d, t):
        x, y, ux, uy = self.frame(d)
        return x - uy * t, y + ux * t

    def emit(self, g, mat, top, foot=None):
        g = clean(g)
        if g.is_empty or g.geom_type != "Polygon":
            return
        z = self.base(g)
        eh = round(top - z, 1)
        if eh < 0.3:
            return
        extra = {"mat": mat, "eh": eh}
        if foot is not None and foot - z > 0.3:
            extra["eb"] = round(min(foot - z, eh - 0.3), 1)
        self.n += 1
        F(self.s, "falls-%s-%d" % (self.slug, self.n), "site", g, self.note, self.refs, place_id=self.pid, h=False,
          positioning=self.positioning, kind="area", extra=extra)

    def body(self, d0, d1, w0, w1, n=5):
        ds = [d0 + (d1 - d0) * i / n for i in range(n + 1)]
        left = [self.at(d, (w0 + (w1 - w0) * i / n) / 2 * rnd.uniform(0.94, 1.06)) for i, d in enumerate(ds)]
        right = [self.at(d, -(w0 + (w1 - w0) * i / n) / 2 * rnd.uniform(0.94, 1.06)) for i, d in enumerate(ds)]
        return Polygon(left + right[::-1])

    def top(self, g):
        p = g.exterior
        pts = [p.interpolate(i / 24, normalized=True) for i in range(24)] + [g.centroid]
        return max(self.z(q.x, q.y) for q in pts)

    def curtain(self, d, w, top, foot, strips, bow=0.0, thick=0.01):
        sw = w / strips
        for i in range(strips):
            t0 = -w / 2 + i * sw
            u = (t0 + sw / 2) / (w / 2)
            out = bow * (1 - u * u) + rnd.uniform(0, thick * 0.7)
            back = -thick * 0.6
            g = Polygon([self.at(d + back, t0), self.at(d + out + thick, t0 + sw * 0.05), self.at(d + out + thick, t0 + sw * 0.95), self.at(d + back, t0 + sw)])
            self.emit(g, SHEET[rnd.randrange(len(SHEET))], top - rnd.uniform(0.2, 0.2 + 0.04 * (top - foot)))

    def foam(self, d, w, foot, drop, n, size):
        for _ in range(n):
            x, y = self.at(d + abs(rnd.gauss(0, size * 1.6)) + size * 0.4, rnd.uniform(-w / 2, w / 2))
            self.emit(blob(x, y, size * rnd.uniform(0.5, 1.1), 9, 0.25), "foam", max(foot, self.z(x, y)) + rnd.uniform(0.06, 0.16) * drop + 0.8)

    def rocks(self, d0, d1, w, top0, top1, n, size, out=0.6):
        for side in (-1, 1):
            for i in range(n):
                f = (i + rnd.random()) / n
                top = top0 + (top1 - top0) * f
                for reach, sink, k in ((0.45, 0.0, 0.62), (1.0, 0.22, 0.8), (1.55, 0.5, 0.95)):
                    x, y = self.at(d0 + (d1 - d0) * f + size * rnd.uniform(-0.3, 0.3), side * (w / 2 + size * reach * out / 0.6 * rnd.uniform(0.8, 1.2)))
                    z = self.z(x, y)
                    if z > top + 4:
                        continue
                    crown = top - sink * max(0.0, top - z) + rnd.uniform(-1.5, 2.5)
                    self.emit(blob(x, y, size * k * rnd.uniform(0.7, 1.15), 9, 0.3), "rock", max(crown, z + 0.8))

    def sheer(self, d0, lip, end, strips, rock=0.05, nrock=6, bow=0.0, foam=14):
        w = self.width
        upper = self.body(d0, lip, w, w)
        lower = self.body(lip, end, w * 1.05, w * 1.15)
        top = self.top(upper) + 0.8
        lx, ly = self.at(min(end, lip + w * 0.5 + 0.05), 0)
        foot = self.z(lx, ly) + 0.8
        self.emit(upper, "water", top)
        self.curtain(lip, w, top, foot, strips, bow=bow, thick=max(0.006, w * 0.05))
        self.foam(lip + bow, w, foot, top - foot, foam, max(0.006, w * 0.11))
        self.rocks(d0, lip + rock * 0.4, w, top, top, nrock, rock)
        self.log("sheer", [top, foot])

    def ladder(self, edges, strips=5, rock=0.02, nrock=3, foam=4, least=2.0):
        w = self.width
        tops = []
        slabs = [self.body(a, b + 0.004, w, w) for a, b in zip(edges, edges[1:])]
        for g in slabs:
            tops.append(self.top(g) + 0.8)
        for i in range(len(tops) - 2, -1, -1):
            tops[i] = max(tops[i], tops[i + 1])
        for i, g in enumerate(slabs):
            a, b, top = edges[i], edges[i + 1], tops[i]
            self.emit(g, "water", top)
            nxt = tops[i + 1] if i + 1 < len(tops) else None
            if nxt is None:
                continue
            drop = top - nxt
            self.rocks(a, b, w, top, top, nrock, rock)
            if drop >= least:
                self.curtain(b, w, top, nxt, strips, thick=max(0.005, w * 0.09))
                self.foam(b, w, nxt, drop, foam, max(0.004, w * 0.13))
        self.log("ladder", tops)

    def rapids(self, d0, d1, n, size, rocks):
        w = self.width
        for _ in range(n):
            d = rnd.uniform(d0, d1)
            x, y, ux, uy = self.frame(d)
            x, y = self.at(d, rnd.uniform(-w / 2, w / 2))
            g = rect(x, y, size * rnd.uniform(1.2, 3.0), size * rnd.uniform(0.25, 0.5), math.degrees(math.atan2(uy, ux)) + rnd.uniform(-12, 12))
            self.emit(g, "foam" if rnd.random() < 0.6 else "whitewater", self.z(x, y) + rnd.uniform(0.8, 2.2))
        for _ in range(rocks):
            x, y = self.at(rnd.uniform(d0, d1), rnd.uniform(-0.6, 0.6) * w)
            self.emit(blob(x, y, size * rnd.uniform(0.35, 0.8), 7, 0.3), "blackstone" if rnd.random() < 0.4 else "rock", self.z(x, y) + rnd.uniform(2, 6))
        self.log("rapids", [self.z(*self.at(d0, 0)), self.z(*self.at(d1, 0))])

    def log(self, how, tops):
        print("%-22s %-7s %3d parts  %s" % (self.slug, how, self.n, " ".join("%.0f" % t for t in tops)))


def steps(a, b, n, jit=0.2):
    w = (b - a) / n
    return [a] + [a + w * (i + rnd.uniform(-jit, jit)) for i in range(1, n)] + [b]


SIZE = "The width and the form of the water are invented."


def build_rauros():
    c = at("wild-rauros")
    s = Site(c)
    path = [s.fwd(*p) for p in ((-0.12, 0.42), (-0.03, 0.12), (0.06, -0.06), (0.21, -0.23), (0.45, -0.50), (0.83, -0.95))]
    f = Fall("wild-rauros", "rauros", path, 0.30, S("II9", "II10", "III1"),
             "Rauros, where the river pours over the end of the long lake with a great roar and smoke of spray. " + SIZE, "text-derived")
    f.sheer(0.26, 0.54, 1.0, 26, rock=0.055, nrock=11, bow=0.03, foam=34)


def build_gate():
    c = at("h-gate-falls")
    f = Fall("h-gate-falls", "gate", river_path(c, 0.05, 1.0, "Celduin (River Running)"), 0.05, S("HNH"),
             "The stream from the Front Gate of Erebor, which falls and winds down to the valley. " + SIZE, "text-derived")
    f.ladder(steps(0.0, 0.95, 9), strips=6, rock=0.022, nrock=3, foam=5)


def build_long_lake():
    c = at("wild-long-lake-falls")
    f = Fall("wild-long-lake-falls", "long-lake", river_path(c, 0.35, 0.7, "Celduin (River Running)"), 0.11, S(("H", "X A Warm Welcome")),
             "The falls at the southern end of the Long Lake, over which the waters pour to the lower land. " + SIZE, "text-derived")
    f.sheer(0.12, 0.36, 0.8, 14, rock=0.035, nrock=6, bow=0.012, foam=16)


def build_nimrodel():
    c = at("wild-nimrodel-falls")
    f = Fall("wild-nimrodel-falls", "nimrodel", river_path(c, 0.15, 0.7), 0.035, S("II6"),
             "The Nimrodel, white on its many falls. " + SIZE, "text-derived")
    f.ladder(steps(0.0, 0.8, 9), strips=5, rock=0.018, nrock=3, foam=4)


def build_swanfleet():
    c = at("rk6-swanfleet-falls")
    f = Fall("rk6-swanfleet-falls", "swanfleet", river_path(c, 0.2, 1.6), 0.06, S("VI6"),
             "The river that comes down in falls from the hills to the low marsh. " + SIZE)
    f.ladder(steps(0.0, 1.7, 9), strips=6, rock=0.025, nrock=3, foam=5, least=1.5)


def build_streams():
    for pid, slug, up, down, n, w, refs, note in (
        ("rk5-harrowdale-gorge-falls", "harrowdale", 0.05, 0.6, 9, 0.022, S("V3"), "Waterfalls of the gorge above Harrowdale. "),
        ("rk5-morthond-falls", "morthond", 0.1, 0.7, 10, 0.02, S("V2"), "The stream that goes down in sharp falls towards the vale of Morthond. "),
        ("fr2-dimrill-torrent", "dimrill", 0.1, 0.9, 12, 0.022, S("II6"), "The torrent that comes down the Dimrill Stair by an endless ladder of short falls. "),
        ("fr2-dimrill-green-fall", "green-fall", 0.04, 0.2, 3, 0.014, S("II6"), "The small fall of green water beside the road down Dimrill Dale. "),
        ("wild-stair-falls", "stair-falls", 0.04, 0.16, 2, 0.014, S("II4"), "The Stair Falls, where the Sirannon once fell, now a trickle. "),
        ("tt3-treebeard-stream-valley", "entwash", 0.1, 0.5, 7, 0.018, S(("TT", "III.4 Treebeard")), "The young Entwash, leaping from step to step. "),
        ("fr1-grey-stone-fall", "grey-stone", 0.02, 0.08, 2, 0.008, S(("FR", "I.3 Three is Company")), "A little fall over grey stone. "),
        ("fr1-withywindle-short-fall", "withywindle", 0.02, 0.08, 2, 0.01, S(("FR", "I.6 The Old Forest")), "The short fall of the Withywindle. "),
        ("tt4-marsh-stream-end", "marsh-stream", 0.02, 0.08, 2, 0.008, S(("TT", "IV.2 The Passage of the Marshes")), "The stream drops over the last shelf of stone into the bog. "),
    ):
        f = Fall(pid, slug, descend(at(pid), up, down, step=0.02), w, refs, note + SIZE)
        f.ladder(steps(0.0, up + down - 0.02, n), strips=4, rock=w * 0.55, nrock=2, foam=3, least=0.8)


def build_rapids():
    c = at("wild-sarn-gebir")
    f = Fall("wild-sarn-gebir", "sarn-gebir", river_path(c, 0.8, 0.8), 0.16, S("II9"),
             "The rapids of Sarn Gebir, white water among sharp shelves and stones. The place of each stone is invented.", "text-derived")
    f.rapids(0.0, 1.6, 90, 0.022, 46)
    c = at("fr2-bruinen-rapids")
    f = Fall("fr2-bruinen-rapids", "bruinen", river_path(c, 0.25, 0.25), 0.05, S("II3"),
             "Rapids of the Bruinen below the Ford. The place of each stone is invented.")
    f.rapids(0.0, 0.5, 40, 0.012, 22)


def build_henneth_annun():
    pid = "gondor-henneth-annun"
    path = GEOMS["tt4-fall-channel"]["coordinates"]
    f = Fall(pid, "henneth-annun", path, 0.02, S(("TT", "IV.5 The Window on the West"), ("TT", "IV.6 The Forbidden Pool")),
             "Henneth Annûn, the Window of the Sunset: a thin curtain of water before the west-facing cave. " + SIZE, "text-derived")
    L = f.line.length
    f.sheer(L - 0.16, L - 0.03, L, 10, rock=0.014, nrock=7, bow=0.0, foam=9)


build_rauros()
build_gate()
build_long_lake()
build_nimrodel()
build_swanfleet()
build_streams()
build_rapids()
build_henneth_annun()
write("falls")
