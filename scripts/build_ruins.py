import json, math, random, sys, os, glob
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / 'scripts'))
import geo
from shapely.geometry import Point, Polygon, LineString, MultiLineString, MultiPolygon, box, mapping, shape
from shapely.ops import unary_union, substring, nearest_points, transform
from shapely import affinity

GAZ = ROOT / 'web' / 'data' / 'gazetteer'
OUT = GAZ / 'ruins.json'
K = geo.MAP_M_PER_MILE / geo.M_PER_DEG
rnd = random.Random(2026)

ANCHORS = {}
GEOMS = {}
for fn in sorted(glob.glob(str(GAZ / '*.json'))):
    if fn == str(OUT):
        continue
    d = json.load(open(fn))
    for p in d['places']:
        ANCHORS[p['id']] = tuple(p['coords'])
    for ft in d['features']['features']:
        GEOMS[ft['properties']['id']] = ft['geometry']


def at(pid):
    return ANCHORS[pid]


SUBKIND = {
    "ruinwall": "wall", "ruinblock": "ruin", "ruinstump": "tower", "ruintower": "tower",
    "ruinmound": "earthwork", "ruinbank": "dike", "ruinstone": "ruin", "ruinglobe": "ruin",
    "ruinpave": "area", "ruinstep": "stair", "ruinpier": "bridge", "ruintree": "area", "ruinpit": "area",
    "ruindeck": "bridge", "ruincolumn": "ruin", "ruindrum": "tower", "ruinfloor": "area", "ruinyard": "area",
    "ruinframe": "tower", "ruinburnt": "wall", "ruinwater": "area",
    "ruinground": "area", "ruinmud": "area", "ruincourt": "area", "ruindome": "ruin",
}
SUBH = {
    "ruinwall": 3.5, "ruinblock": 1.6, "ruinstump": 12, "ruintower": 30, "ruinmound": 4,
    "ruinbank": 1.5, "ruinstone": 4.5, "ruinglobe": 2.5, "ruinpave": 0.3, "ruinstep": 1.0,
    "ruinpier": 3, "ruintree": 14, "ruinpit": 0,
    "ruindeck": 5.2, "ruincolumn": 7, "ruindrum": 30, "ruinfloor": 0.15, "ruinyard": 1.2,
    "ruinframe": 16, "ruinburnt": 5, "ruinwater": 0,
    "ruinground": 0, "ruinmud": 0.2, "ruincourt": 0.3, "ruindome": 30,
}

FEATS = []
PLACES = []
FSEQ = {}


class Site:
    def __init__(self, c, rot=0.0):
        self.c = c
        self.rot = rot

    def fwd(self, x, y):
        if self.rot:
            t = math.radians(self.rot)
            x, y = x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)
        return (round(self.c[0] + x * K, 5), round(self.c[1] + y * K, 5))

    def pt(self, x, y):
        return list(self.fwd(x, y))

    def loc(self, lon, lat):
        x, y = (lon - self.c[0]) / K, (lat - self.c[1]) / K
        if self.rot:
            t = math.radians(-self.rot)
            x, y = x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)
        return (x, y)

    def geom(self, g):
        return transform(lambda x, y, z=None: self.fwd_arr(x, y), g)

    def fwd_arr(self, x, y):
        if isinstance(x, (int, float)):
            return self.fwd(x, y)
        pts = [self.fwd(a, b) for a, b in zip(x, y)]
        return tuple(p[0] for p in pts), tuple(p[1] for p in pts)


def src(*items):
    out = []
    for it in items:
        if isinstance(it, dict):
            out.append(it)
        else:
            work, ref = it
            e = {"work": work, "ref": ref}
            if work in ("UT", "Letters", "Maps"):
                e["checked"] = False
            out.append(e)
    return out


def clean(g):
    if g.is_empty:
        return g
    if not g.is_valid:
        g = g.buffer(0)
    return g


def F(site, fid, sub, geom, note, sources, place_id=None, state=None, h=None, positioning="inferred", name=None, kind=None, b=None, extra=None):
    geom = clean(geom)
    if geom.is_empty:
        return
    gg = clean(shape(mapping(site.geom(geom))))
    if gg.is_empty:
        return
    props = {"id": fid, "kind": kind or SUBKIND[sub], "positioning": positioning, "note": note, "sources": sources, "sub": sub}
    if h is not False:
        props["h"] = SUBH[sub] if h is None else h
    if b:
        props["b"] = b
    if extra:
        props.update(extra)
    if name:
        props["name"] = name
    if place_id:
        props["place_id"] = place_id
    if state:
        props["state"] = state
    FEATS.append({"type": "Feature", "properties": props, "geometry": json.loads(json.dumps(mapping(gg)))})


def P(id_, name, kind, rank, coords, positioning, position_note, summary, sources, details=None, quote=None, state=None, alt_names=None, events=None):
    p = {"id": id_, "name": name, "kind": kind, "rank": rank, "coords": [round(coords[0], 5), round(coords[1], 5)],
         "positioning": positioning, "summary": summary, "sources": sources}
    if positioning != "canon-map":
        p["position_note"] = position_note
    if details:
        p["details"] = details
    if quote:
        p["quote"] = quote
    if state:
        p["state"] = state
    if alt_names:
        p["alt_names"] = alt_names
    if events:
        p["events"] = events
    PLACES.append(p)


def pol(r, a):
    t = math.radians(a)
    return (r * math.cos(t), r * math.sin(t))


def rect(cx, cy, w, h, ang=0.0):
    b = box(-w / 2, -h / 2, w / 2, h / 2)
    return affinity.translate(affinity.rotate(b, ang, origin=(0, 0)), cx, cy)


def blob(cx, cy, r, n=14, jit=0.22, squash=1.0, rot=0.0):
    pts = []
    for i in range(n):
        a = 360.0 * i / n
        rr = r * (1 + rnd.uniform(-jit, jit))
        x, y = pol(rr, a)
        pts.append((x, y * squash))
    g = Polygon(pts)
    if rot:
        g = affinity.rotate(g, rot, origin=(0, 0))
    return affinity.translate(g, cx, cy)


def ring_pieces(cx, cy, r, t, gapfrac=0.3, seg=(14, 40), gap=(5, 16), a0=0, a1=360, squash=1.0, rot=0.0, wob=0.06, forced=(), tj=0.3):
    pieces = []
    a = a0 + rnd.uniform(0, 20)
    ph1, ph2 = rnd.uniform(0, 6.28), rnd.uniform(0, 6.28)

    def rad(ang):
        return r * (1 + wob * math.sin(math.radians(ang) * 2 + ph1) + wob * 0.6 * math.sin(math.radians(ang) * 3 + ph2))

    while a < a1:
        ln = rnd.uniform(*seg)
        b = min(a1, a + ln)
        n = max(2, int((b - a) / 4) + 1)
        pts = []
        for i in range(n):
            ang = a + (b - a) * i / (n - 1)
            x, y = pol(rad(ang), ang)
            pts.append((x, y * squash))
        piece = LineString(pts).buffer(t * rnd.uniform(1 - tj, 1 + tj) / 2, cap_style=2, join_style=2)
        pieces.append(piece)
        a = b
        if rnd.random() < gapfrac + 0.35:
            a += rnd.uniform(*gap)
    g = unary_union(pieces)
    for fa, fw in forced:
        cut = LineString([pol(r * 0.5, fa), pol(r * 1.6, fa)]).buffer(r * math.radians(fw) / 2, cap_style=2)
        g = g.difference(cut if squash == 1.0 else affinity.scale(cut, 1, squash, origin=(0, 0)))
    if rot:
        g = affinity.rotate(g, rot, origin=(0, 0))
    return affinity.translate(g, cx, cy)


def disc_pt(r, squash=1.0):
    while True:
        x, y = rnd.uniform(-r, r), rnd.uniform(-r, r)
        if x * x + y * y <= r * r:
            return (x, y * squash)


def ann_pt(r0, r1):
    a = rnd.uniform(0, 360)
    rr = math.sqrt(rnd.uniform(r0 * r0, r1 * r1))
    return pol(rr, a)


def scatter(n, sampler, size=(0.003, 0.008), ar=(1.0, 2.0), cx=0.0, cy=0.0, avoid=None):
    out = []
    tries = 0
    while len(out) < n and tries < n * 30:
        tries += 1
        x, y = sampler()
        x += cx
        y += cy
        w = rnd.uniform(*size)
        h = w / rnd.uniform(*ar)
        b = rect(x, y, w, h, rnd.uniform(0, 180))
        if avoid is not None and b.intersects(avoid):
            continue
        out.append(b)
    return out


def broken_line(pts, seg=(0.04, 0.12), gap=(0.01, 0.05), gapfrac=0.5):
    ln = LineString(pts)
    out = []
    d = rnd.uniform(0, seg[0])
    while d < ln.length:
        e = min(ln.length, d + rnd.uniform(*seg))
        if e - d > 0.004:
            out.append(substring(ln, d, e))
        d = e
        if rnd.random() < gapfrac + 0.2:
            d += rnd.uniform(*gap)
    return out


def bank(lines, w):
    return unary_union([l.buffer(w / 2, cap_style=2, join_style=2) for l in lines])


def ruined_house(cx, cy, w, h, ang, t=0.0035, keep=0.6):
    outer = rect(cx, cy, w, h, ang)
    inner = rect(cx, cy, w - 2 * t, h - 2 * t, ang)
    wall = outer.difference(inner)
    cuts = []
    for _ in range(rnd.randint(1, 3)):
        px, py = outer.exterior.interpolate(rnd.uniform(0, outer.exterior.length)).coords[0]
        cuts.append(Point(px, py).buffer(rnd.uniform(0.006, 0.014)))
    wall = wall.difference(unary_union(cuts))
    if rnd.random() > keep:
        wall = wall.intersection(rect(cx + rnd.uniform(-w, w) * 0.2, cy + rnd.uniform(-h, h) * 0.2, w * 0.7, h * 0.7, ang))
    return wall


def tile(geoms):
    return unary_union([g for g in geoms if g is not None and not g.is_empty])


def mls(lines):
    return unary_union(lines)


def line_geom(gj):
    return shape(gj)


def frame_geom(site, gj):
    g = shape(gj)
    return transform(lambda x, y, z=None: _inv(site, x, y), g)


def _inv(site, x, y):
    if isinstance(x, (int, float)):
        return site.loc(x, y)
    pts = [site.loc(a, b) for a, b in zip(x, y)]
    return tuple(p[0] for p in pts), tuple(p[1] for p in pts)


CH = {
    "FRP": ("FR", "Prologue"),
    "I8": ("FR", "I.8 Fog on the Barrow-downs"),
    "I11": ("FR", "I.11 A Knife in the Dark"),
    "I12": ("FR", "I.12 Flight to the Ford"),
    "II2": ("FR", "II.2 The Council of Elrond"),
    "II3": ("FR", "II.3 The Ring Goes South"),
    "II4": ("FR", "II.4 A Journey in the Dark"),
    "II6": ("FR", "II.6 Lothlórien"),
    "II9": ("FR", "II.9 The Great River"),
    "II10": ("FR", "II.10 The Breaking of the Fellowship"),
    "III1": ("TT", "III.1 The Departure of Boromir"),
    "III6": ("TT", "III.6 The King of the Golden Hall"),
    "III8": ("TT", "III.8 The Road to Isengard"),
    "III10": ("TT", "III.10 The Voice of Saruman"),
    "III11": ("TT", "III.11 The Palantír"),
    "IV3": ("TT", "IV.3 The Black Gate Is Closed"),
    "IV4": ("TT", "IV.4 Of Herbs and Stewed Rabbit"),
    "IV7": ("TT", "IV.7 Journey to the Cross-roads"),
    "V1": ("RK", "V.1 Minas Tirith"),
    "V2": ("RK", "V.2 The Passing of the Grey Company"),
    "V3": ("RK", "V.3 The Muster of Rohan"),
    "V5": ("RK", "V.5 The Ride of the Rohirrim"),
    "V10": ("RK", "V.10 The Black Gate Opens"),
    "VI3": ("RK", "VI.3 Mount Doom"),
    "VI4": ("RK", "VI.4 The Field of Cormallen"),
    "VI6": ("RK", "VI.6 Many Partings"),
    "AppA": ("RK", "App A"),
    "AppB": ("App", "B The Tale of Years"),
    "HDS": ("H", "XI On the Doorstep"),
    "HNH": ("H", "XIII Not at Home"),
    "HLS": ("H", "XIX The Last Stage"),
}


def S(*keys):
    return src(*[CH[k] if isinstance(k, str) else k for k in keys])


def build_weathertop():
    c = at("fr1-weathertop-cairn")
    s = Site(c)
    fs = S("I11")
    ring = ring_pieces(0, 0, 0.052, 0.007, gapfrac=0.25, seg=(10, 34), gap=(4, 14), wob=0.05, forced=[(100, 14), (-40, 10)])
    F(s, "ruins-weathertop-ring-wall", "ruinwall", ring, "The tumbled ring of ancient stonework on the flat summit of Amon Sûl, drawn as broken pieces with gaps; the text gives no radius and no count of gaps, so the size and the breaks are invented.", fs, place_id="ruins-weathertop-ring", state="ruined", h=3.5, positioning="text-derived", name="Tumbled ring of Amon Sûl")
    inner = [rect(*disc_pt(0.04)[:2], rnd.uniform(0.004, 0.009), rnd.uniform(0.003, 0.006), rnd.uniform(0, 180)) for _ in range(9)]
    F(s, "ruins-weathertop-fallen-blocks", "ruinblock", tile(inner), "Fallen hewn blocks inside the ring, invented in number and place.", fs, place_id="ruins-weathertop-ring", h=1.0)
    cairn = blob(0, 0, 0.011, 12, 0.2)
    F(s, "ruins-weathertop-cairn-mound", "ruinmound", cairn, "The cairn of broken stones in the centre of the ring, piled over the older stonework.", fs, place_id="ruins-weathertop-ring", h=3, positioning="text-derived")
    cs = scatter(7, lambda: ann_pt(0.008, 0.02), (0.002, 0.004), (1.0, 1.6))
    F(s, "ruins-weathertop-cairn-stones", "ruinblock", tile(cs), "Loose stones about the foot of the cairn.", fs, place_id="ruins-weathertop-ring", h=0.8)
    arcs = []
    for r, a0, a1 in ((0.085, -10, 230), (0.115, 40, 200), (0.115, 250, 340)):
        arcs += broken_line([pol(r, a0 + (a1 - a0) * i / 16.0) for i in range(17)], seg=(0.05, 0.14), gap=(0.015, 0.05))
    F(s, "ruins-weathertop-grass-dikes", "ruinbank", bank(arcs, 0.01), "Green-grown dike lines in concentric broken arcs below the ring, from the remains of green-grown walls and dikes; their number and spacing are invented.", fs, place_id="ruins-weathertop-ring", h=1.2)
    for i, (cx, cy, sz) in enumerate(((0.16, -0.05, 1), (-0.17, 0.08, 1), (0.02, -0.17, 1))):
        bl = scatter(6 + i, lambda: disc_pt(0.035), (0.004, 0.009), (1.0, 2.2), cx, cy)
        F(s, "ruins-weathertop-cleft-works-%d" % (i + 1), "ruinblock", tile(bl), "Ruined works of old stone standing in a cleft of the hill; the position of each group is invented.", fs, place_id="ruins-weathertop-ring", h=2.0)
    cr = Site(at("fr1-weathertop-hills-crest-works"))
    lines = []
    for k in range(3):
        y0 = (k - 1) * 0.05
        lines += broken_line([(-0.18, y0 + 0.01 * math.sin(x * 14)) for x in [i / 10.0 * 0.36 - 0.18 for i in range(11)]], seg=(0.04, 0.1), gap=(0.015, 0.04))
    F(cr, "ruins-weathertop-crest-banks", "ruinbank", bank(lines, 0.01), "Green-grown wall and dike lines along the crest of the hills; the lines are broken and invented.", fs, place_id="fr1-weathertop-hills-crest-works", h=1.2)
    cl = Site(at("fr1-weathertop-hills-cleft-ruins"))
    bl = scatter(9, lambda: disc_pt(0.05), (0.004, 0.01), (1.0, 2.2))
    F(cl, "ruins-weathertop-hills-cleft-blocks", "ruinblock", tile(bl), "Ruins of old works of stone in a cleft, as stones tumbled about a wall stub.", fs, place_id="fr1-weathertop-hills-cleft-ruins", h=2.0)
    P("ruins-weathertop-ring", "Ruined ring of Amon Sûl", "ruin", 4, c, "canon-map",
      "Same hilltop as the Weathertop peak and its cairn; the ring is drawn on the cairn.",
      "The tumbled ring on the flat summit of Weathertop, all that is left of the Tower of Amon Sûl.",
      S("I11", "AppA"),
      details="A wide ring of ancient stone-work, crumbling or covered with age-long grass, with a cairn of broken stones in the centre; below it the remains of green-grown walls and dikes, and in the clefts the ruins of old works of stone. The Tower of Amon Sûl was burned and razed in the year 1409.",
      quote="nothing remains of it now but a tumbled ring, like a rough crown on the old hill's head.", state="ruined")


build_weathertop()


def street_zone(strips, w):
    return unary_union([LineString(p).buffer(w / 2, cap_style=2) for p in strips])


def town_houses(n, sampler, avoid, wr=(0.018, 0.04), hr=(0.014, 0.028), keep=0.6, snap=True, t=0.0035, chunk=None):
    out = []
    tries = 0
    while len(out) < n and tries < n * 40:
        tries += 1
        x, y = sampler()
        w, h = rnd.uniform(*wr), rnd.uniform(*hr)
        ang = (rnd.choice([0, 90]) if snap else rnd.uniform(0, 180)) + rnd.uniform(-9, 9)
        b = rect(x, y, w + 0.004, h + 0.004, ang)
        if avoid is not None and b.intersects(avoid):
            continue
        if any(b.intersects(o) for o in out):
            continue
        out.append(b)
    return out


def houses_from_boxes(boxes, t=0.0035, keep=0.6):
    out = []
    for b in boxes:
        minx, miny, maxx, maxy = b.bounds
        (x0, y0), (x1, y1) = b.exterior.coords[0], b.exterior.coords[1]
        ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
        w = math.hypot(x1 - x0, y1 - y0) - 0.004
        x2, y2 = b.exterior.coords[2]
        h = math.hypot(x2 - x1, y2 - y1) - 0.004
        out.append(ruined_house(b.centroid.x, b.centroid.y, max(w, 0.012), max(h, 0.01), ang, t=t, keep=keep))
    return out


RIVERS = json.load(open(ROOT / 'web' / 'data' / 'rivers.geojson'))
ROADS = json.load(open(ROOT / 'web' / 'data' / 'roads.geojson'))


def river_near(pt, name_part, miles):
    best = None
    for f in RIVERS['features']:
        if name_part in (f['properties'].get('name') or ''):
            g = shape(f['geometry'])
            if g.distance(Point(pt)) / K <= miles:
                best = g
    return best


def chaikin(pts, n):
    for _ in range(n):
        out = [pts[0]]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            out.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
            out.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        out.append(pts[-1])
        pts = out
    return pts


class Spine:
    def __init__(self, line):
        self.line = line
        self.length = line.length
        self.extra = lambda v: 0.0

    def pos(self, v):
        p = self.line.interpolate(min(max(v, 0.0), self.length))
        return p.x, p.y

    def tan(self, v):
        x0, y0 = self.pos(v - 0.012)
        x1, y1 = self.pos(v + 0.012)
        n = math.hypot(x1 - x0, y1 - y0) or 1.0
        return (x1 - x0) / n, (y1 - y0) / n

    def cpt(self, v, u):
        x, y = self.pos(v)
        tx, ty = self.tan(v)
        if u:
            u += math.copysign(self.extra(v), u)
        return (x - ty * u, y + tx * u)

    def ok(self, v, u):
        if v < 0 or v > self.length:
            return False
        return self.line.distance(Point(self.cpt(v, u))) >= 0.86 * (abs(u) + (self.extra(v) if u else 0.0))

    def v_at_y(self, y):
        n = int(self.length / 0.01)
        for i in range(n + 1):
            if self.pos(i * 0.01)[1] <= y:
                return i * 0.01
        return self.length

    def uline(self, u, v0, v1, step=0.03):
        runs, cur = [], []
        n = max(2, int(abs(v1 - v0) / step))
        for i in range(n + 1):
            v = v0 + (v1 - v0) * i / n
            if self.ok(v, u):
                cur.append(self.cpt(v, u))
            else:
                if len(cur) > 1:
                    runs.append(cur)
                cur = []
        if len(cur) > 1:
            runs.append(cur)
        return runs

    def vline(self, v, u0, u1, step=0.05):
        runs, cur = [], []
        n = max(2, int(abs(u1 - u0) / step))
        for i in range(n + 1):
            u = u0 + (u1 - u0) * i / n
            if self.ok(v, u):
                cur.append(self.cpt(v, u))
            else:
                if len(cur) > 1:
                    runs.append(cur)
                cur = []
        if len(cur) > 1:
            runs.append(cur)
        return runs

    def quad(self, v0, v1, u0, u1, n=3):
        pts = [self.cpt(v0 + (v1 - v0) * i / n, u0) for i in range(n + 1)]
        pts += [self.cpt(v1, u0 + (u1 - u0) * j / n) for j in range(1, n + 1)]
        pts += [self.cpt(v1 - (v1 - v0) * i / n, u1) for i in range(1, n + 1)]
        pts += [self.cpt(v0, u1 - (u1 - u0) * j / n) for j in range(1, n)]
        pg = Polygon(pts)
        if not pg.is_valid:
            pg = pg.buffer(0)
            if pg.geom_type != 'Polygon':
                pg = max(pg.geoms, key=lambda g: g.area) if len(pg.geoms) else Polygon()
        return pg

    def quad_ok(self, v0, v1, u0, u1):
        return all(self.ok(v, u) for v in (v0, v1) for u in (u0, u1))


def osg_spine(s):
    best = None
    for f in RIVERS['features']:
        if (f['properties'].get('name') or '').startswith('Anduin'):
            g = shape(f['geometry'])
            if g.distance(Point(s.c)) / K <= 0.5:
                best = g
    lg = frame_geom(s, mapping(best))
    clip = lg.intersection(box(-4, -3.4, 4, 1.4))
    if clip.geom_type != 'LineString':
        clip = max(clip.geoms, key=lambda g: g.length)
    pts = list(clip.coords)
    if pts[0][1] < pts[-1][1]:
        pts.reverse()
    sp = Spine(LineString(chaikin(list(LineString(pts).simplify(0.01).coords), 3)))
    sp.raw = LineString(pts)
    return sp


def osg_road(s, sp):
    best = None
    for f in ROADS['features']:
        if f['properties'].get('cls') != 'primary':
            continue
        g = shape(f['geometry'])
        if g.distance(Point(s.c)) / K > 3:
            continue
        lg = frame_geom(s, mapping(g))
        it = lg.intersection(sp.line)
        for p in (it.geoms if hasattr(it, 'geoms') else [it]):
            if p.geom_type != 'Point':
                continue
            dd = p.distance(Point(0, 0))
            if best is None or dd < best[0]:
                best = (dd, p, lg)
    _, p, lg = best
    part = min(lg.geoms, key=lambda g: g.distance(p)) if hasattr(lg, 'geoms') else lg
    t0 = part.project(p)
    a, b = part.interpolate(max(0.0, t0 - 0.1)), part.interpolate(t0 + 0.1)
    n = math.hypot(b.x - a.x, b.y - a.y)
    d = ((b.x - a.x) / n, (b.y - a.y) / n)
    if d[0] < 0:
        d = (-d[0], -d[1])
    return (p.x, p.y), d


def place_frame(cx, cy, ang):
    return lambda g: affinity.translate(affinity.rotate(g, ang, origin=(0, 0)), cx, cy)


def shell(poly, t, ncut=2, rmin=0.006, rmax=0.016):
    poly = poly if poly.is_valid else poly.buffer(0)
    if poly.geom_type != 'Polygon':
        poly = max(poly.geoms, key=lambda g: g.area)
    inner = poly.buffer(-t, join_style=2)
    wall = poly.difference(inner) if not inner.is_empty else poly
    cuts = []
    for _ in range(ncut):
        px, py = poly.exterior.interpolate(rnd.uniform(0, poly.exterior.length)).coords[0]
        cuts.append(Point(px, py).buffer(rnd.uniform(rmin, rmax), quad_segs=1))
    if cuts:
        wall = wall.difference(unary_union(cuts))
    return wall, inner


def cols(pts, size=0.005, keep=0.8):
    return [box(x - size / 2, y - size / 2, x + size / 2, y + size / 2) for x, y in pts if rnd.random() < keep]


def axis_span(P, d, water):
    ln = LineString([(P[0] - 0.5 * d[0], P[1] - 0.5 * d[1]), (P[0] + 0.5 * d[0], P[1] + 0.5 * d[1])])
    it = ln.intersection(water)
    parts = [g for g in (it.geoms if hasattr(it, 'geoms') else [it]) if g.geom_type == 'LineString' and not g.is_empty]
    best = min(parts, key=lambda g: g.distance(Point(P)))
    ts = [(x - P[0]) * d[0] + (y - P[1]) * d[1] for x, y in best.coords]
    return min(ts), max(ts)


def span_bridge(P, d, water, spacing, deckw, pierw, lead, keep_water, pier_hi=4.0, pier_lo=2.4, gone=()):
    t0, t1 = axis_span(P, d, water)
    n = int(math.ceil((t1 - t0 + 2 * lead) / spacing)) + 1
    start = (t0 + t1) / 2 - (n - 1) * spacing / 2
    ts = [start + k * spacing for k in range(n)]
    nd = (-d[1], d[0])
    ang = math.degrees(math.atan2(d[1], d[0]))
    out = {"hi": [], "lo": [], "deck": [], "par": [], "gap": [], "t": (t0, t1), "ts": ts}
    for k, t in enumerate(ts):
        if k in gone:
            continue
        r = rect(P[0] + d[0] * t, P[1] + d[1] * t, 0.008, pierw, ang)
        (out["lo"] if rnd.random() < 0.22 else out["hi"]).append(r)
    water_idx = [k for k in range(n - 1) if t0 <= (ts[k] + ts[k + 1]) / 2 <= t1]
    keep_idx = {water_idx[i] for i in keep_water if -len(water_idx) <= i < len(water_idx)}
    for k in range(n - 1):
        tm = (ts[k] + ts[k + 1]) / 2
        in_water = k in water_idx
        if in_water and k not in keep_idx:
            out["gap"].append(rect(P[0] + d[0] * tm, P[1] + d[1] * tm, spacing, deckw * 1.4, ang))
            continue
        out["deck"].append(rect(P[0] + d[0] * tm, P[1] + d[1] * tm, spacing - 0.004, deckw, ang))
        for sg in (-1, 1):
            if rnd.random() < 0.3:
                continue
            ln = (spacing - 0.004) * rnd.uniform(0.5, 1.0)
            off = rnd.uniform(-0.5, 0.5) * (spacing - 0.004 - ln)
            w = sg * (deckw / 2 - 0.0016)
            out["par"].append(rect(P[0] + d[0] * (tm + off) + nd[0] * w, P[1] + d[1] * (tm + off) + nd[1] * w, ln, 0.003, ang))
    return out


def osg_boat(sp, v, u, ln, wd, along_u):
    if along_u:
        shape_pts = [(-wd / 2, 0), (wd / 2, 0), (wd / 2 * 1.1, ln * 0.7), (0, ln), (-wd / 2 * 1.1, ln * 0.7)]
        return Polygon([sp.cpt(v + a, u + b) for a, b in shape_pts])
    shape_pts = [(0, -wd / 2), (ln * 0.7, -wd / 2 * 1.1), (ln, 0), (ln * 0.7, wd / 2 * 1.1), (0, wd / 2)]
    return Polygon([sp.cpt(v + a, u + b) for a, b in shape_pts])


from shapely.prepared import prep


def wedge(c, r0, r1, a0, a1, n=3):
    am = [a0 + (a1 - a0) * k / (n - 1) for k in range(n)]
    return Polygon([(c[0] + r1 * math.cos(a), c[1] + r1 * math.sin(a)) for a in am] + [(c[0] + r0 * math.cos(a), c[1] + r0 * math.sin(a)) for a in reversed(am)])


def dome_shell(c, r, t, h0, rise, n, keep, nsec=36):
    rings = []
    for k in range(n):
        p0, p1 = math.pi / 2 * k / n, math.pi / 2 * (k + 1) / n
        ro, ri = r * math.cos(p0), max(0.0, r * math.cos(p1) - t)
        ws = [wedge(c, ri, ro, 2 * math.pi * i / nsec, 2 * math.pi * (i + 1) / nsec) for i in range(nsec) if keep(2 * math.pi * (i + 0.5) / nsec, (k + 1) / n)]
        if ws:
            rings.append((valid_union(ws), round(h0 + rise * math.sin(p0), 1), round(h0 + rise * math.sin(p1), 1)))
    return rings


def ang_off(a, b):
    return abs((math.degrees(a - b) + 180) % 360 - 180)


def broken_toward(face, lo, hi):
    phase = rnd.uniform(0, 6.28)
    return lambda a, up: ang_off(a, face) > lo + (hi - lo) * up + 9 * math.sin(5 * a + phase)


def hollow(poly, t):
    poly = poly if poly.is_valid else poly.buffer(0)
    inner = poly.buffer(-t, join_style=2)
    return poly.difference(inner) if not inner.is_empty else poly


def notch(g, n, rmin, rmax):
    if g.is_empty:
        return g
    cuts = []
    for _ in range(n):
        px, py = g.exterior.interpolate(rnd.uniform(0, g.exterior.length)).coords[0] if g.geom_type == 'Polygon' else g.representative_point().coords[0]
        cuts.append(Point(px, py).buffer(rnd.uniform(rmin, rmax), quad_segs=1))
    return g.difference(unary_union(cuts))


def sq(x, y, w, h=None):
    h = w if h is None else h
    return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def valid_union(gs):
    return unary_union([g if g.is_valid else g.buffer(0) for g in gs])


def build_osgiliath():
    unary_union = valid_union
    saved = rnd.getstate()
    rnd.seed(1204)
    c = at("gondor-osgiliath")
    s = Site(c)
    fs = S("II2", "V1", "IV7")
    sp = osg_spine(s)
    B, d = osg_road(s, sp)
    nd = (-d[1], d[0])
    angd = math.degrees(math.atan2(d[1], d[0]))
    vB = sp.line.project(Point(B))
    vN, vS = sp.v_at_y(0.5), sp.v_at_y(-2.55)
    hw_city, hw_end = 0.115, 0.02

    def half_width(v):
        t = min(max(min(v / vN, (sp.length - v) / (sp.length - vS)), 0.0), 1.0)
        return hw_end + (hw_city - hw_end) * t * t * (3 - 2 * t)

    sp.extra = lambda v: half_width(v) - 0.065

    def stream_disc(v):
        x, y = sp.pos(v)
        q = sp.raw.interpolate(sp.raw.project(Point(x, y)))
        w = 1 - min(1.0, 1.6 * max(min(v / vN, (sp.length - v) / (sp.length - vS)), 0.0))
        return Point(x + (q.x - x) * w, y + (q.y - y) * w).buffer(half_width(v), quad_segs=6)

    wn = int(sp.length / 0.04)
    discs = [stream_disc(i * sp.length / wn) for i in range(wn + 1)]
    water = unary_union([unary_union([p, q]).convex_hull for p, q in zip(discs, discs[1:])]).simplify(0.001)
    core = substring(sp.line, vN, vS).buffer(0.8, cap_style=2)
    print("osgiliath B", B, "d", d, "spine", round(sp.length, 2), "vN", round(vN, 2), "vB", round(vB, 2), "vS", round(vS, 2))

    def E(fid, sub, g, note, place="gondor-osgiliath", **kw):
        F(s, fid, sub, g, note, fs, place_id=place, **kw)

    def line_runs(runs, w):
        return unary_union([LineString(r).buffer(w / 2, cap_style=2, join_style=2) for r in runs]) if runs else Polygon()

    def at_b(t, b=0.0):
        return (B[0] + d[0] * t + nd[0] * b, B[1] + d[1] * t + nd[1] * b)

    reserved = [water.buffer(0.02)]
    pave = []
    for u, w in ((0.105, 0.014), (-0.105, 0.014), (0.30, 0.026), (-0.30, 0.026), (0.50, 0.014), (-0.50, 0.014), (0.68, 0.012), (-0.68, 0.012)):
        pave.append(line_runs(sp.uline(u, vN, vS), w))
    ks = [k for k in range(-12, 13) if k != 0 and vN + 0.06 < vB + 0.19 * k < vS - 0.06]
    for k in ks:
        v = vB + 0.19 * k
        w = 0.02 if k % 3 == 0 else 0.011
        for sg in (-1, 1):
            pave.append(line_runs(sp.vline(v, sg * 0.085, sg * 0.686), w))
    avenue = LineString([at_b(-0.95), at_b(0.95)]).buffer(0.03, cap_style=2).intersection(core).difference(water)
    pave.append(avenue)
    reserved.append(avenue.buffer(0.045))
    ph = math.radians(16.3)
    P0 = sp.line.interpolate(sp.line.project(Point(0, 0)))
    P0 = (P0.x, P0.y)
    cw = LineString([(P0[0] - 0.7 * math.cos(ph), P0[1] - 0.7 * math.sin(ph)), (P0[0] + 0.45 * math.cos(ph), P0[1] + 0.45 * math.sin(ph))])
    pave.append(cw.buffer(0.01, cap_style=2).difference(water))
    reserved.append(cw.buffer(0.013))

    yards = []
    for ya, yb in ((-0.30, -1.20), (-1.75, -2.25)):
        va, vb = sp.v_at_y(ya), sp.v_at_y(yb)
        yards.append((va, vb))
    yard_zone = unary_union([sp.quad(va, vb, 0.0, 0.29) for va, vb in yards])
    reserved.append(yard_zone)

    pal_c = at_b(-0.45, 0.25)
    tf = place_frame(pal_c[0], pal_c[1], angd)
    palace_zone = tf(box(-0.15, -0.11, 0.15, 0.11)).buffer(0.01)
    reserved.append(palace_zone)
    forum_c = [at_b(-0.26), at_b(0.26)]
    forum_zones = []
    for fc in forum_c:
        ft = place_frame(fc[0], fc[1], angd)
        forum_zones.append(ft(box(-0.12, -0.13, 0.12, 0.13)))
    reserved += forum_zones
    v_dome = sp.v_at_y(-0.62)
    Dc = sp.cpt(v_dome, -0.28)
    reserved.append(Point(Dc).buffer(0.175))

    civic, plazas = [], []
    for sg in (-1, 1):
        for dv0, dv1 in ((-1.2, -0.95), (-0.78, -0.52), (0.22, 0.46), (0.66, 0.9), (1.05, 1.3)):
            for ua, ub in ((0.32, 0.49),):
                q = sp.quad(vB + dv0, vB + dv1, sg * ua, sg * ub)
                if sp.quad_ok(vB + dv0, vB + dv1, sg * ua, sg * ub) and not any(q.intersects(r) for r in reserved) and vN < vB + dv0 and vB + dv1 < vS:
                    civic.append((sg, dv0, dv1, ua, ub))
                    reserved.append(q.buffer(0.004))
        for dv in (-0.36, 0.6, -0.62, 1.0, -1.0):
            q = sp.quad(vB + dv - 0.065, vB + dv + 0.065, sg * 0.13, sg * 0.26)
            if sp.quad_ok(vB + dv - 0.065, vB + dv + 0.065, sg * 0.13, sg * 0.26) and not any(q.intersects(r) for r in reserved) and len([p for p in plazas if p[0] == sg]) < 3:
                plazas.append((sg, dv))
                reserved.append(q.buffer(0.004))
    print("civic", len(civic), "plazas", len(plazas))

    def free(poly):
        return core.contains(poly) and not any(poly.intersects(r) for r in reserved)

    grand = {"rot": [], "bas": []}
    for sg, tgt in ((-1, -0.35), (1, 0.35)):
        for dv in sorted([x / 20 for x in range(-26, 27)], key=lambda x: abs(x - tgt)):
            if not vN + 0.1 < vB + dv < vS - 0.1:
                continue
            c = sp.cpt(vB + dv, sg * 0.42)
            fp = Point(c).buffer(0.078)
            if sp.quad_ok(vB + dv - 0.09, vB + dv + 0.09, sg * 0.33, sg * 0.51) and free(fp):
                grand["rot"].append((sg, c))
                reserved.append(fp)
                break
    for sg, tgt in ((-1, 0.7),):
        for dv in sorted([x / 20 for x in range(-26, 27)], key=lambda x: abs(x - tgt)):
            v = vB + dv
            if not vN + 0.15 < v < vS - 0.15:
                continue
            c = sp.cpt(v, sg * 0.5)
            tx, ty = sp.tan(v)
            ang = math.degrees(math.atan2(ty, tx))
            tfb = place_frame(c[0], c[1], ang)
            fp = tfb(box(-0.15, -0.07, 0.22, 0.07))
            if sp.quad_ok(v - 0.14, v + 0.14, sg * 0.4, sg * 0.6) and free(fp):
                grand["bas"].append((sg, c, tfb))
                reserved.append(fp)
                break
    print("grand", len(grand["rot"]), len(grand["bas"]))

    ruined = unary_union(reserved)
    pp = prep(ruined)
    nph = [rnd.uniform(0, 6.28) for _ in range(3)]

    def nz(v, u):
        return 0.5 + 0.5 * (0.5 * math.sin(v * 5.3 + nph[0] + u * 2.1) + 0.3 * math.sin(v * 2.3 - u * 6.7 + nph[1]) + 0.2 * math.sin(v * 11.0 + u * 9.0 + nph[2]))

    edges = sorted([vN + 0.03] + [vB + 0.19 * k for k in ks] + [vS - 0.03])
    hs_tiers = [4, 6, 8, 10, 12]
    walls = {sg: {t: [] for t in range(5)} for sg in (-1, 1)}
    floors = {-1: [], 1: []}
    courts = {-1: [], 1: []}
    trees = {-1: [], 1: []}
    towers = {-1: [], 1: []}
    tcount = {-1: 0, 1: 0}
    tcap = {-1: 9, 1: 5}
    chapels = {-1: [], 1: []}
    ccap = {-1: 9, 1: 4}
    for sg in (-1, 1):
        for ua0, ua1 in ((0.118, 0.287), (0.313, 0.493), (0.507, 0.674)):
            for i in range(len(edges) - 1):
                va, vb = edges[i] + 0.012, edges[i + 1] - 0.012
                v = va
                while v < vb - 0.03:
                    nrow = nz(v, (ua0 + ua1) / 2)
                    lw = rnd.uniform(0.055, 0.085) if nrow > 0.64 else rnd.uniform(0.027, 0.04) if nrow < 0.34 else rnd.uniform(0.036, 0.058)
                    if v + lw > vb:
                        lw = vb - v
                    u = ua0
                    while u < ua1 - 0.03:
                        nc = nz(v, u)
                        ud = rnd.uniform(0.05, 0.075) if lw > 0.05 and nc > 0.55 else rnd.uniform(0.026, 0.04) if nc < 0.34 else rnd.uniform(0.034, 0.055)
                        if u + ud > ua1:
                            ud = ua1 - u
                        v0, v1 = v, v + lw - 0.004
                        a, b = sg * u, sg * (u + ud - 0.004)
                        u += ud
                        if not sp.quad_ok(v0, v1, a, b):
                            continue
                        poly = sp.quad(v0, v1, a, b, n=2)
                        if not poly.is_valid or poly.is_empty or pp.intersects(poly):
                            continue
                        dc = min(1.0, math.hypot((v0 - vB) / 1.6, a / 0.7))
                        keep = min(0.95, (0.92 - 0.3 * dc - (0.04 if sg < 0 else 0)) * (0.72 + 0.42 * nc))
                        if rnd.random() > keep:
                            if nc < 0.3 and rnd.random() < 0.4:
                                cx, cy = poly.centroid.x, poly.centroid.y
                                for _ in range(rnd.randint(2, 4)):
                                    trees[sg].append(Point(cx + rnd.uniform(-0.012, 0.012), cy + rnd.uniform(-0.012, 0.012)).buffer(rnd.uniform(0.005, 0.009), quad_segs=3))
                            continue
                        if tcount[sg] < tcap[sg] and poly.area < 0.0032 and rnd.random() < 0.05:
                            cx, cy = poly.centroid.x, poly.centroid.y
                            sz = rnd.uniform(0.034, 0.044)
                            fp = Point(cx, cy).buffer(sz / 2, quad_segs=6) if rnd.random() < 0.45 else affinity.rotate(sq(cx, cy, sz), rnd.uniform(-12, 12))
                            ring = hollow(fp, 0.007)
                            cut = affinity.rotate(box(cx - 0.1, cy, cx + 0.1, cy + 0.1), rnd.uniform(0, 180), origin=(cx, cy))
                            towers[sg].append((rnd.choice([22, 28, 34]), ring.intersection(cut), ring.difference(cut)))
                            floors[sg].append(fp.buffer(-0.0075))
                            tcount[sg] += 1
                            continue
                        if len(chapels[sg]) < ccap[sg] and 0.0017 < poly.area < 0.0045 and rnd.random() < 0.09:
                            chapels[sg].append((poly.centroid.x, poly.centroid.y, 0.42 * math.sqrt(poly.area)))
                            continue
                        if rnd.random() < 0.18 and poly.area > 0.0018:
                            corner = Point(poly.exterior.coords[rnd.randrange(4)])
                            cutp = poly.difference(corner.buffer(rnd.uniform(0.35, 0.5) * math.sqrt(poly.area), quad_segs=1))
                            if cutp.geom_type == 'Polygon' and not cutp.is_empty:
                                poly = cutp
                        t = max(0.005, min(0.008, 0.11 * math.sqrt(poly.area)))
                        inner = poly.buffer(-t, join_style=2)
                        if inner.is_empty or inner.geom_type != 'Polygon':
                            continue
                        wall = poly.difference(inner)
                        fl = inner
                        if poly.area > 0.0034 and rnd.random() < 0.75:
                            court = poly.buffer(-rnd.uniform(0.014, 0.02), join_style=2)
                            if court.geom_type == 'Polygon' and court.area > 0.0003:
                                cring = court.buffer(t, join_style=2)
                                wall = wall.union(cring.difference(court))
                                fl = inner.difference(cring)
                                courts[sg].append(court)
                        wall = notch(wall, rnd.randint(1, 2), 0.006, 0.012) if wall.geom_type == 'Polygon' else wall
                        if rnd.random() < 0.35:
                            cx, cy = sp.cpt(v0 + (v1 - v0) * rnd.random(), a if rnd.random() < 0.5 else b)
                            wall = wall.difference(Point(cx, cy).buffer(rnd.uniform(0.008, 0.013), quad_segs=1))
                        tier = int((0.6 * rnd.random() + 0.4 * (1 - dc)) * 5)
                        walls[sg][min(tier, 4)].append(wall)
                        floors[sg].append(fl.buffer(-0.001, join_style=2))
                    v += lw
    nh = {sg: sum(len(x) for x in walls[sg].values()) for sg in (-1, 1)}
    print("houses", nh, "towers", tcount)

    slips = []
    for va, vb in yards:
        v = va + 0.02
        while v < vb - 0.05:
            if sp.quad_ok(v, v + 0.024, 0.045, 0.17):
                slips.append(sp.quad(v, v + 0.024, 0.045, 0.17, n=2))
            v += 0.075
    E("ruins-osgiliath-streets", "ruinpave", unary_union(pave).difference(unary_union([water, yard_zone.buffer(0.0), palace_zone.buffer(-0.01)])), "Paved avenues, cross streets and the ring street of the dead city on both banks; the layout is invented around the road that crosses the Great Bridge.", h=0.3)
    E("ruins-osgiliath-anduin-water", "ruinwater", water, "The Anduin through the city, drawn as a water body about 400 yards across between the quays; the text says the river flowed through the midst of Osgiliath and gives no width, so the breadth is invented.", place="gondor-osgiliath", h=False)
    E("ruins-osgiliath-ground", "ruinground", core.difference(water), "The ground of the dead city within the line of its wall, bare and stony between the ruins; the outline is invented.", h=False)
    E("ruins-osgiliath-quay-street-yards", "ruinmud", yard_zone.difference(unary_union([water] + slips)), "Trampled yard ground behind the East Osgiliath barge-yards.", place="ruins-osgiliath-barge-yards", h=0.15)

    for sg, side in ((-1, "west"), (1, "east")):
        pl = "ruins-osgiliath-" + side
        for t in range(5):
            if not walls[sg][t]:
                continue
            sub = "ruinwall" if sg < 0 else "ruinburnt"
            E("ruins-osgiliath-houses-%s-%d" % (side, hs_tiers[t]), sub, unary_union(walls[sg][t]), "Broken house walls on the %s bank, %d m high; the text says only that the city is in ruins on either side of the river, so every footprint is invented." % (side, hs_tiers[t]), place=pl, h=hs_tiers[t])
        E("ruins-osgiliath-floors-" + side, "ruinfloor", unary_union(floors[sg]), "Roofless interiors of the %s bank houses." % side, place=pl, h=0.15)
        for h in (22, 28, 34):
            tw = [g for hh, g, lw_ in towers[sg] if hh == h]
            tl = [lw_ for hh, g, lw_ in towers[sg] if hh == h]
            if tw:
                E("ruins-osgiliath-towers-%s-%d" % (side, h), "ruintower", unary_union(tw), "Broken towers of the %s bank, snapped off at %d m; the text mentions the ruined towers of the city but gives no count or height." % (side, h), place=pl, h=h)
                E("ruins-osgiliath-towers-low-%s-%d" % (side, h), "ruinwall", unary_union(tl), "Stumps of the %s bank towers where the walls broke away; the text mentions the ruined towers of the city but gives no count or height." % side, place=pl, h=7)
        if courts[sg]:
            E("ruins-osgiliath-courtyards-" + side, "ruincourt", unary_union(courts[sg]), "Open courtyards inside the larger houses of the %s bank; every footprint is invented." % side, place=pl, h=0.4)
        if trees[sg]:
            E("ruins-osgiliath-overgrowth-" + side, "ruintree", unary_union(trees[sg]), "Trees and brambles grown up in the roofless ground of the %s bank; invented from the city's long ruin." % side, place=pl, h=7)

    chn = "Small domed hall of the %s bank with its dome holed and its walls standing; the text names no such building, so it is invented from the Dome of Stars and the rank of the city."
    for sg, side in ((-1, "west"), (1, "east")):
        pl = "ruins-osgiliath-" + side
        cw_, cd_ = [], {}
        for cx, cy, r_ in chapels[sg]:
            cw_.append(shell(affinity.rotate(sq(cx, cy, 2.1 * r_), math.degrees(math.atan2(d[1], d[0]))), 0.006, 1, 0.006, 0.01)[0])
            for g, b0, h0 in dome_shell((cx, cy), r_, 0.004, 9, 8, 4, broken_toward(rnd.uniform(0, 6.28), 5, rnd.uniform(40, 100)), 20):
                cd_.setdefault((b0, h0), []).append(g)
        if cw_:
            E("ruins-osgiliath-domed-halls-" + side, "ruinwall", unary_union(cw_), chn % side, place=pl, h=9)
        for (b0, h0), gs in cd_.items():
            E("ruins-osgiliath-domed-halls-%s-dome-%d" % (side, h0), "ruindome", unary_union(gs), chn % side, place=pl, h=h0, b=b0)

    wall_lines = broken_line(list(core.exterior.coords), seg=(0.08, 0.25), gap=(0.02, 0.06), gapfrac=0.2)
    wall_g = bank(wall_lines, 0.012).difference(water.buffer(0.06)).difference(avenue.buffer(0.03))
    E("ruins-osgiliath-outer-wall", "ruinwall", wall_g, "Broken remnants of the city's outer wall; the text does not describe walls, so the circuit is invented.", place="gondor-osgiliath", h=6)
    gts = []
    ring = core.exterior
    for sgn in (-1, 1):
        ln = LineString([at_b(0.0), at_b(sgn * 0.95)])
        it = ln.intersection(ring)
        pts = [g for g in (it.geoms if hasattr(it, 'geoms') else [it]) if g.geom_type == 'Point']
        if pts:
            p = max(pts, key=lambda g: g.distance(Point(B)))
            for off in (-0.045, 0.045):
                gx, gy = p.x + nd[0] * off, p.y + nd[1] * off
                gts.append(hollow(sq(gx, gy, 0.036), 0.008))
    E("ruins-osgiliath-gate-towers", "ruintower", unary_union(gts), "Broken towers flanking the two ends of the Great Avenue where it met the city wall.", h=24)

    quays = []
    for sg in (-1, 1):
        for r in sp.uline(sg * 0.074, vN, vS):
            quays += broken_line(r, seg=(0.05, 0.14), gap=(0.01, 0.04), gapfrac=0.3)
    E("ruins-osgiliath-quays", "ruinwall", bank(quays, 0.008).difference(yard_zone.buffer(0.0)), "Broken quay walls along both banks of the Anduin.", h=2.2)
    lands = []
    v = vN + 0.07
    while v < vS - 0.07:
        for sg in (-1, 1):
            if sp.quad_ok(v, v + 0.012, sg * 0.045, sg * 0.075) and not (sg > 0 and yard_zone.intersects(sp.quad(v, v + 0.012, 0.045, 0.075))):
                lands.append(sp.quad(v, v + 0.012, sg * 0.045, sg * 0.075, n=1))
        v += rnd.uniform(0.11, 0.17)
    E("ruins-osgiliath-landings", "ruinpier", unary_union(lands), "Stone landing stages reaching into the Anduin from the quays; the text speaks of the landings held by the Enemy.", h=1.4)

    bridge_note = "The great stone bridge of Osgiliath on the line of the road that crosses the Anduin, with its piers standing in the stream and several spans fallen; the number and length of the spans are invented."
    br = span_bridge(B, d, water, 0.0185, 0.022, 0.034, 0.037, (0, 1, 2, 5, 6, 9, -1), pier_hi=4)
    print("great bridge piers", len(br["hi"]) + len(br["lo"]), "decks", len(br["deck"]), "gaps", len(br["gap"]))
    E("ruins-osgiliath-bridge-piers", "ruinpier", unary_union(br["hi"]), bridge_note, place="gondor-osgiliath-bridge", h=4)
    E("ruins-osgiliath-bridge-piers-broken", "ruinpier", unary_union(br["lo"]), bridge_note, place="gondor-osgiliath-bridge", h=2.4)
    E("ruins-osgiliath-bridge-deck", "ruindeck", unary_union(br["deck"]), bridge_note, place="gondor-osgiliath-bridge", h=5.2, b=4)
    E("ruins-osgiliath-bridge-parapets", "ruinwall", unary_union(br["par"]), bridge_note, place="gondor-osgiliath-bridge", h=6.2, b=5.2)
    bn = unary_union(br["gap"]).buffer(0.0) if br["gap"] else Polygon()
    fall = scatter(24, lambda: (B[0] + d[0] * rnd.uniform(*br["t"]) + nd[0] * rnd.uniform(-0.03, 0.03), B[1] + d[1] * rnd.uniform(*br["t"]) + nd[1] * rnd.uniform(-0.03, 0.03)), (0.004, 0.009), (1.0, 1.8))
    E("ruins-osgiliath-bridge-fallen", "ruinblock", tile(fall), "Stones of the Great Bridge fallen into the river.", place="gondor-osgiliath-bridge", h=0.8)

    lesser = []
    v1 = sp.v_at_y(0.35)
    p1 = sp.pos(v1)
    t1 = sp.tan(v1)
    v3 = sp.v_at_y(-2.42)
    p3 = sp.pos(v3)
    t3 = sp.tan(v3)
    for P_, dd in ((P0, (math.cos(ph), math.sin(ph))), (p1, (-t1[1], t1[0])), (p3, (-t3[1], t3[0]))):
        lb = span_bridge(P_, dd, water, 0.02, 0.016, 0.024, 0.02, (0, 1, -2, -1), pier_hi=4)
        lesser.append(lb)
        reserved_strip = LineString([(P_[0] - 0.4 * dd[0], P_[1] - 0.4 * dd[1]), (P_[0] + 0.4 * dd[0], P_[1] + 0.4 * dd[1])]).buffer(0.008, cap_style=2).difference(water)
        pave.append(reserved_strip)
    lnote = "A lesser bridge of Osgiliath, broken in the middle with only its piers and the stubs from each bank left; the text says the bridges of Osgiliath are broken down, and the positions are invented."
    E("ruins-osgiliath-lesser-piers", "ruinpier", unary_union([g for lb in lesser for g in lb["hi"] + lb["lo"]]), lnote, place="ruins-osgiliath-lesser-bridges", h=3.2)
    E("ruins-osgiliath-lesser-decks", "ruindeck", unary_union([g for lb in lesser for g in lb["deck"]]), lnote, place="ruins-osgiliath-lesser-bridges", h=4.5, b=3.5)
    E("ruins-osgiliath-lesser-stones", "ruinblock", tile(scatter(12, lambda: (P0[0] + rnd.uniform(-0.05, 0.05), P0[1] + rnd.uniform(-0.03, 0.03)), (0.004, 0.008), (1.0, 1.6))), "Stones fallen from the broken lesser bridges.", place="ruins-osgiliath-lesser-bridges", h=0.7)

    pal = {"pave": [], "wall": [], "tw": [], "tw2": [], "cols": [], "hall": [], "wing": [], "rear": [], "floor": [], "basin": []}
    pal["pave"].append(box(-0.14, -0.10, 0.14, 0.10))
    pw = hollow(box(-0.14, -0.10, 0.14, 0.10), 0.006).difference(box(-0.016, -0.11, 0.016, -0.088))
    pw = pw.difference(unary_union([Point(rnd.uniform(-0.14, 0.14), rnd.choice([-0.1, 0.1])).buffer(rnd.uniform(0.01, 0.02), quad_segs=1) for _ in range(4)]))
    pal["wall"].append(pw)
    for sx in (-1, 1):
        pal["tw"].append(hollow(sq(sx * 0.03, -0.097, 0.026), 0.006))
        for sy in (-1, 1):
            pal["tw2"].append(hollow(sq(sx * 0.14, sy * 0.10, 0.034), 0.007))
    for bb in (-0.08, -0.062):
        pal["cols"] += cols([(-0.12 + 0.02 * i, bb) for i in range(13)], 0.005, 0.75)
    gh = box(-0.07, -0.03, 0.07, 0.035)
    ghw, ghi = shell(gh, 0.006, 3, 0.008, 0.018)
    pal["hall"].append(ghw)
    pal["floor"].append(ghi)
    for bb in (-0.008, 0.016):
        pal["cols"] += cols([(-0.06 + 0.02 * i, bb) for i in range(7)], 0.005, 0.8)
    for sx in (-1, 1):
        wg = box(sx * 0.085 if sx > 0 else -0.13, -0.03, 0.13 if sx > 0 else -0.085, 0.07)
        ww, wi = shell(wg, 0.005, 2, 0.006, 0.014)
        pal["wing"].append(ww)
        pal["floor"].append(wi)
    rr = box(-0.05, 0.062, 0.05, 0.092)
    rw, ri = shell(rr, 0.005, 2, 0.006, 0.014)
    pal["rear"].append(rw)
    pal["floor"].append(ri)
    pal["cols"] += cols([(-0.12 + 0.02 * i, 0.047) for i in range(13)], 0.005, 0.7)
    pal["basin"].append(box(-0.02, 0.050, 0.02, 0.058))
    pn = "Royal palace of Osgiliath, drawn as a walled precinct with a gate court, a great hall, wings and a rear court; the text says Osgiliath was the seat of the kings and its building is invented."
    pp_ = "ruins-osgiliath-palace"
    E("ruins-osgiliath-palace-court", "ruinpave", tf(unary_union(pal["pave"])), pn, place=pp_, h=0.3)
    E("ruins-osgiliath-palace-floors", "ruinfloor", tf(unary_union(pal["floor"])), pn, place=pp_, h=0.15)
    E("ruins-osgiliath-palace-basin", "ruinpit", tf(unary_union(pal["basin"])), pn, place=pp_, h=0)
    E("ruins-osgiliath-palace-wall", "ruinwall", tf(unary_union(pal["wall"])), pn, place=pp_, h=5)
    E("ruins-osgiliath-palace-gate-towers", "ruintower", tf(unary_union(pal["tw"])), pn, place=pp_, h=22)
    E("ruins-osgiliath-palace-corner-towers", "ruintower", tf(unary_union(pal["tw2"])), pn, place=pp_, h=27)
    E("ruins-osgiliath-palace-hall", "ruinwall", tf(unary_union(pal["hall"])), pn, place=pp_, h=22)
    E("ruins-osgiliath-palace-wings", "ruinwall", tf(unary_union(pal["wing"] + pal["rear"])), pn, place=pp_, h=16)
    E("ruins-osgiliath-palace-columns", "ruincolumn", tf(unary_union(pal["cols"])), pn, place=pp_, h=6)

    for fc, ft, nm, ffid in ((forum_c[0], forum_zones[0], "west", "west"), (forum_c[1], forum_zones[1], "east", "east")):
        tfm = place_frame(fc[0], fc[1], angd)
        pv = box(-0.11, -0.085, 0.11, 0.085)
        fl = {"cols": [], "stoa": [], "floor": []}
        for bb in (-0.075, 0.075):
            fl["cols"] += cols([(-0.10 + 0.02 * i, bb) for i in range(11)], 0.005, 0.8)
        for aa in (-0.10, 0.10):
            fl["cols"] += cols([(aa, -0.06 + 0.02 * i) for i in range(7)], 0.005, 0.7)
        for bb in (-0.1, 0.1):
            sw, si = shell(box(-0.085, bb - 0.013, 0.085, bb + 0.013), 0.004, 2, 0.006, 0.012)
            fl["stoa"].append(sw)
            fl["floor"].append(si)
        fn = "Colonnaded forum at the %s end of the Great Bridge; the text names no squares in Osgiliath, so this is invented from the city's rank." % nm
        pid = "ruins-osgiliath-%s-forum" % nm
        E("ruins-osgiliath-%s-forum-pave" % nm, "ruinpave", tfm(pv), fn, place=pid, h=0.3)
        E("ruins-osgiliath-%s-forum-floors" % nm, "ruinfloor", tfm(unary_union(fl["floor"])), fn, place=pid, h=0.15)
        E("ruins-osgiliath-%s-forum-basins" % nm, "ruinpit", tfm(unary_union([box(-0.055, -0.01, -0.025, 0.01), box(0.025, -0.01, 0.055, 0.01)])), fn, place=pid, h=0)
        E("ruins-osgiliath-%s-forum-plinth" % nm, "ruinstone", tfm(sq(0, 0, 0.02)), fn, place=pid, h=4.5)
        E("ruins-osgiliath-%s-forum-colonnade" % nm, "ruincolumn", tfm(unary_union(fl["cols"])), fn, place=pid, h=6)
        E("ruins-osgiliath-%s-forum-stoas" % nm, "ruinwall", tfm(unary_union(fl["stoa"])), fn, place=pid, h=9)

    cv = {"pave": [], "floor": [], "hall": [], "wall": [], "cols": []}
    for sg, dv0, dv1, ua, ub in civic:
        a0, a1 = vB + dv0, vB + dv1
        q = sp.quad(a0, a1, sg * ua, sg * ub)
        cv["pave"].append(q)
        wl, wi = shell(q, 0.005, 3, 0.006, 0.014)
        cv["wall"].append(wl)
        um = sg * (ua + 0.5 * (ub - ua))
        hq = sp.quad(a0 + 0.01, a1 - 0.01, sg * (ua + 0.01), sg * (ua + 0.075), n=2)
        hw, hi = shell(hq, 0.006, 2, 0.006, 0.014)
        cv["hall"].append(hw)
        cv["floor"].append(hi)
        cp = [sp.cpt(a0 + 0.02 + 0.02 * i, sg * (ua + 0.1)) for i in range(int((a1 - a0 - 0.04) / 0.02) + 1)]
        cv["cols"] += cols(cp, 0.005, 0.75)
    cn = "Large civic hall with a colonnaded court on the %s; the text says Osgiliath was a great city of the kings, so the halls are invented."
    E("ruins-osgiliath-civic-courts", "ruinpave", tile(cv["pave"]), cn % "city grid", place="ruins-osgiliath-west", h=0.3)
    E("ruins-osgiliath-civic-floors", "ruinfloor", tile(cv["floor"]), cn % "city grid", place="ruins-osgiliath-west", h=0.15)
    E("ruins-osgiliath-civic-walls", "ruinwall", tile(cv["wall"]), cn % "city grid", place="ruins-osgiliath-west", h=5)
    E("ruins-osgiliath-civic-halls", "ruinwall", tile(cv["hall"]), cn % "city grid", place="ruins-osgiliath-west", h=17)
    E("ruins-osgiliath-civic-colonnades", "ruincolumn", tile(cv["cols"]), cn % "city grid", place="ruins-osgiliath-west", h=6)
    pz = {"pave": [], "stone": [], "basin": []}
    for sg, dv in plazas:
        q = sp.quad(vB + dv - 0.065, vB + dv + 0.065, sg * 0.13, sg * 0.26)
        pz["pave"].append(q)
        cx, cy = sp.cpt(vB + dv, sg * 0.195)
        pz["stone"].append(sq(cx, cy, 0.012))
        bx, by = sp.cpt(vB + dv + 0.03, sg * 0.195)
        pz["basin"].append(sq(bx, by, 0.015))
    pzn = "A market plaza with a central plinth and a basin; the text names no squares in Osgiliath, so these are invented."
    E("ruins-osgiliath-plazas", "ruinpave", tile(pz["pave"]), pzn, h=0.3)
    E("ruins-osgiliath-plaza-basins", "ruinpit", tile(pz["basin"]), pzn, h=0)
    E("ruins-osgiliath-plaza-plinths", "ruinstone", tile(pz["stone"]), pzn, h=3)

    gn = "A great round hall of the %s bank, a colonnaded rotunda with half its dome fallen in; the text says Osgiliath was the great city of the kings, so the building is invented."
    for sg, c in grand["rot"]:
        side = "west" if sg < 0 else "east"
        pl = "ruins-osgiliath-" + side
        gw, gi = shell(Point(c).buffer(0.06, quad_segs=10), 0.008, 2, 0.008, 0.016)
        E("ruins-osgiliath-rotunda-%s-floor" % side, "ruinfloor", gi, gn % side, place=pl, h=0.15)
        E("ruins-osgiliath-rotunda-%s-wall" % side, "ruinwall", gw, gn % side, place=pl, h=15)
        for g, b0, h0 in dome_shell(c, 0.06, 0.005, 15, 16, 6, broken_toward(rnd.uniform(0, 6.28), 40, 125)):
            E("ruins-osgiliath-rotunda-%s-dome-%d" % (side, h0), "ruindome", g, gn % side, place=pl, h=h0, b=b0)
        rc = cols([(c[0] + 0.072 * math.cos(2 * math.pi * i / 24), c[1] + 0.072 * math.sin(2 * math.pi * i / 24)) for i in range(24)], 0.006, 0.8)
        E("ruins-osgiliath-rotunda-%s-columns" % side, "ruincolumn", unary_union(rc), gn % side, place=pl, h=9)
    bn_ = "A great basilica-like hall of the west bank with a long nave and two rows of columns; the text names no such building, so it is invented from the city's rank."
    for sg, c, tfb in grand["bas"]:
        hall_ = box(-0.15, -0.07, 0.22, 0.07)
        bw, bi = shell(hall_, 0.007, 4, 0.008, 0.02)
        E("ruins-osgiliath-basilica-floor", "ruinfloor", tfb(bi), bn_, place="ruins-osgiliath-west", h=0.15)
        E("ruins-osgiliath-basilica-walls", "ruinwall", tfb(bw), bn_, place="ruins-osgiliath-west", h=15)
        bc = cols([(-0.12 + 0.025 * i, y) for i in range(14) for y in (-0.03, 0.03)], 0.006, 0.8)
        E("ruins-osgiliath-basilica-columns", "ruincolumn", tfb(unary_union(bc)), bn_, place="ruins-osgiliath-west", h=8)

    dn = "Ruined Tower of the Dome of Stars on the west bank, its great drum broken down and fallen toward the river; the text says it was destroyed and the palantir lost in the waters, and the place by the river is invented."
    dpl = "ruins-osgiliath-dome-of-stars"
    nearest = sp.line.interpolate(sp.line.project(Point(Dc)))
    thr = math.atan2(nearest.y - Dc[1], nearest.x - Dc[0])
    sect = {"hi": [], "mid": [], "lo": []}
    nsec = 72
    for i in range(nsec):
        a0 = thr + 2 * math.pi * i / nsec
        a1 = a0 + 2 * math.pi / nsec
        dl = ang_off((a0 + a1) / 2, thr)
        if dl > 85:
            sect["hi"].append(wedge(Dc, 0.09, 0.108, a0, a1))
        elif dl > 55:
            if rnd.random() > 0.1:
                sect["mid"].append(wedge(Dc, 0.09, 0.108, a0, a1))
        elif rnd.random() > 0.35:
            sect["lo"].append(wedge(Dc, 0.09, 0.108, a0, a1))
    E("ruins-osgiliath-dome-terrace", "ruinpave", Point(Dc).buffer(0.165), dn, place=dpl, h=0.6)
    E("ruins-osgiliath-dome-floor", "ruinfloor", Point(Dc).buffer(0.09), dn, place=dpl, h=0.7)
    E("ruins-osgiliath-dome-drum-high", "ruindrum", unary_union(sect["hi"]), dn, place=dpl, h=30)
    E("ruins-osgiliath-dome-drum-mid", "ruindrum", unary_union(sect["mid"]), dn, place=dpl, h=18)
    E("ruins-osgiliath-dome-drum-low", "ruindrum", unary_union(sect["lo"]), dn, place=dpl, h=5)
    for g, b0, h0 in dome_shell(Dc, 0.104, 0.007, 30, 28, 8, broken_toward(thr, 95, 150), 60):
        E("ruins-osgiliath-dome-shell-%d" % h0, "ruindome", g, dn, place=dpl, h=h0, b=b0)
    dcols = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        if ang_off(a, thr) < 50:
            continue
        dcols.append(sq(Dc[0] + 0.135 * math.cos(a), Dc[1] + 0.135 * math.sin(a), 0.009))
    E("ruins-osgiliath-dome-colonnade", "ruincolumn", unary_union(dcols), dn, place=dpl, h=12)
    ribs = []
    for _ in range(9):
        a = thr + math.radians(rnd.uniform(-45, 45))
        curve = rnd.uniform(-2.5, 2.5)
        r0 = rnd.uniform(0.09, 0.12)
        ln = rnd.uniform(0.04, 0.11)
        pts = [(Dc[0] + (r0 + ln * k / 6) * math.cos(a + curve * ln * k / 6), Dc[1] + (r0 + ln * k / 6) * math.sin(a + curve * ln * k / 6)) for k in range(7)]
        ribs.append(LineString(pts).buffer(0.005, cap_style=2))
    fb = scatter(10, lambda: (Dc[0] + (0.1 + 0.09 * rnd.random()) * math.cos(thr + math.radians(rnd.uniform(-50, 50))), Dc[1] + (0.1 + 0.09 * rnd.random()) * math.sin(thr + math.radians(rnd.uniform(-50, 50)))), (0.005, 0.01), (1.0, 1.5))
    E("ruins-osgiliath-dome-fallen-ribs", "ruinblock", unary_union(ribs), dn, place=dpl, h=1.6)
    E("ruins-osgiliath-dome-fallen-stones", "ruinstone", tile(fb), dn, place=dpl, h=2.2)

    yn = "Barge-yards on the east shore of East Osgiliath, with slips, timber piers, hulls, long sheds and siege-tower frames; the text says the Enemy built floats, barges and siege-towers in East Osgiliath, and the layout is invented."
    yp = "ruins-osgiliath-barge-yards"
    ytm, yhl, ysh, yfr = [], [], [], []
    for sl in slips:
        if rnd.random() < 0.6:
            cv_ = sp.line.project(sl.centroid)
            yhl.append(osg_boat(sp, cv_, 0.05 + rnd.uniform(0, 0.04), 0.07, 0.015, True))
    for va, vb in yards:
        v = va + 0.049
        while v < vb - 0.05:
            if sp.quad_ok(v, v + 0.04, 0.05, 0.2):
                for k in range(rnd.randint(1, 3)):
                    u0 = 0.055 + 0.05 * k + rnd.uniform(0, 0.015)
                    if rnd.random() < 0.55:
                        yhl.append(osg_boat(sp, v + 0.018, u0, 0.042, 0.016, True))
                    else:
                        ytm += [sp.quad(v + 0.004 + 0.008 * j, v + 0.009 + 0.008 * j, u0, u0 + 0.03, n=1) for j in range(3)]
            v += 0.075
        v = va + 0.03
        while v < vb - 0.1:
            if rnd.random() < 0.7:
                ln_ = rnd.uniform(0.05, 0.09)
                ysh.append(sp.quad(v, v + ln_, 0.225, 0.252, n=2))
            v += 0.12
    nfr = 0
    for va, vb in yards:
        for _ in range(3):
            v = rnd.uniform(va + 0.05, vb - 0.05)
            fq = sp.quad(v, v + 0.022, 0.19, 0.212, n=1)
            yfr.append(hollow(fq, 0.005))
            nfr += 1
    E("ruins-osgiliath-yard-slips", "ruinwater", unary_union(slips), yn, place=yp, h=False)
    E("ruins-osgiliath-yard-timbers", "ruinframe", unary_union(ytm), yn, place=yp, h=1.2)
    E("ruins-osgiliath-yard-hulls", "ruinyard", unary_union(yhl), yn, place=yp, h=1.4)
    E("ruins-osgiliath-yard-sheds", "ruinyard", unary_union(ysh), yn, place=yp, h=6)
    E("ruins-osgiliath-yard-siege-frames", "ruinframe", unary_union(yfr), yn, place=yp, h=17)
    print("yards slips", len(slips), "hulls", len(yhl), "sheds", len(ysh), "frames", nfr)

    nW = sp.cpt(sp.v_at_y(-0.95), -0.42)
    nE = sp.cpt(sp.v_at_y(-0.95), 0.42)
    bridgeP = s.fwd(*B)
    OS = {"B": bridgeP, "W": s.fwd(*nW), "E": s.fwd(*nE), "palace": s.fwd(*pal_c), "dome": s.fwd(*Dc),
          "fw": s.fwd(*forum_c[0]), "fe": s.fwd(*forum_c[1]), "lesser": s.fwd(*p1),
          "yard": s.fwd(*sp.cpt((yards[0][0] + yards[0][1]) / 2, 0.15))}
    print("osgiliath places", OS)
    rnd.setstate(saved)
    return OS, fs


OSG, OSG_FS = build_osgiliath()


def emit_osgiliath_places():
    RK4 = ("RK", "V.4 The Siege of Gondor")
    RK6 = ("RK", "V.6 The Battle of the Pelennor Fields")
    FR8 = ("FR", "II.8 Farewell to Lórien")
    OS, _ = OSG, OSG_FS
    P("ruins-osgiliath-west", "West Osgiliath", "ruin", 7, OS["W"], "inferred",
      "The text puts the ruin of Osgiliath on both sides of the Anduin; the west bank, facing Minas Tirith, is drawn as the half still held by Gondor's patrols, set at the middle of its streets.",
      "The ruined western half of Osgiliath, the bank toward Minas Tirith.",
      S("V1", "II2", "AppA"), quote="For that is the ruin of Osgiliath on either side of Anduin, which our enemies took and burned long ago.", state="ruined",
      details="Both halves of the old capital lie in ruin along the Anduin. The map draws the west bank as a dense grid of roofless houses, broken towers, courts and a royal palace; every footprint is invented.")
    P("ruins-osgiliath-east", "East Osgiliath", "ruin", 7, OS["E"], "inferred",
      "The text names East Osgiliath as the place where the Enemy built his floats and barges; the east bank is drawn as the half he holds, set at the middle of its streets.",
      "East Osgiliath, held by the Enemy, with barge-yards on its shore.",
      S(RK4, "V1", "AppA"), quote="building floats and barges in great number in East Osgiliath.", state="ruined",
      details="Before the siege of Gondor the Enemy gathered boats and siege-towers here. The map draws the east bank as burnt walls and darkened courts, with barge-yards along the water.")
    P("ruins-osgiliath-palace", "Royal Palace of Osgiliath", "ruin", 9, OS["palace"], "inferred",
      "The text says only that the kings dwelt in Osgiliath until the House was moved to Minas Anor; the palace is drawn on the west bank beside the bridge road and its plan is invented.",
      "The ruined royal palace of the kings of Gondor at Osgiliath, a walled precinct of courts and great halls.",
      S("AppA", "II2"), quote="He it was who removed the King's house permanently to Minas Anor, for Osgiliath was now partly deserted, and began to fall into ruin.", state="ruined",
      details="The kings of Gondor kept their house at Osgiliath until Tarondor moved it to Minas Anor. The map draws a walled precinct with gate towers, a great hall, wings and colonnaded courts.")
    P("ruins-osgiliath-dome-of-stars", "Dome of Stars of Osgiliath", "ruin", 7, OS["dome"], "inferred",
      "The text names the Dome of Stars and says it was destroyed and the palantír lost in the waters; the tower is set on the west bank by the river, where its fall could reach the water.",
      "The ruined Tower of the Dome of Stars, whose great drum was broken down by the river; its palantír was lost in the waters.",
      S("III11", "AppA"), quote="The chief and master of these was under the Dome of Stars at Osgiliath before its ruin.", state="ruined",
      details="The Appendices say that in the siege and burning the Tower of the Dome of Osgiliath was destroyed and the palantír was lost in the waters. The map draws a broken drum, highest on the landward side, with its fallen dome ribs lying toward the river.")
    P("ruins-osgiliath-barge-yards", "Barge-yards of East Osgiliath", "harbour", 8, OS["yard"], "inferred",
      "The text says barges, floats and siege-towers were built in East Osgiliath without placing the yards; they are set on the east shore where the Enemy could launch them.",
      "The Enemy's barge-yards and siege-tower works on the east shore of Osgiliath.",
      S(RK4, RK6), quote="the great siege-towers built in Osgiliath", state="standing",
      details="Here the Enemy built floats, barges and siege-towers for the assault on Gondor. The map draws slips, hulls, long sheds and tower frames.")
    P("ruins-osgiliath-west-forum", "West Forum of Osgiliath", "ruin", 9, OS["fw"], "inferred",
      "The text names no squares in Osgiliath; a colonnaded forum is drawn at the west end of the Great Bridge as befits a capital.",
      "The ruined colonnaded forum at the west bridgehead of Osgiliath.",
      S("II2"), quote="Their chief city was Osgiliath, Citadel of the Stars, through the midst of which the River flowed.", state="ruined")
    P("ruins-osgiliath-east-forum", "East Forum of Osgiliath", "ruin", 9, OS["fe"], "inferred",
      "The text names no squares in Osgiliath; a colonnaded forum is drawn at the east end of the Great Bridge as befits a capital.",
      "The ruined colonnaded forum at the east bridgehead of Osgiliath.",
      S("II2"), quote="Their chief city was Osgiliath, Citadel of the Stars, through the midst of which the River flowed.", state="ruined")
    P("ruins-osgiliath-lesser-bridges", "Lesser Bridges of Osgiliath", "bridge", 9, OS["lesser"], "inferred",
      "The text says the bridges of Osgiliath are broken down without placing them; three lesser bridges are drawn up and down the river from the Great Bridge.",
      "The lesser bridges of Osgiliath, all broken.",
      S(FR8), quote="And are not the bridges of Osgiliath broken down and all the landings held now by the Enemy?", state="ruined")


emit_osgiliath_places()


def build_crossroads():
    c = at("gondor-cross-roads")
    s = Site(c)
    fs = S("IV7")
    ring_r = 0.125
    gaps = (0, 90, 180, 270)
    trees = []
    for i in range(36):
        a = i * 10 + rnd.uniform(-2.5, 2.5)
        if any(abs(((a - g + 180) % 360) - 180) < 10 for g in gaps):
            continue
        x, y = pol(ring_r + rnd.uniform(-0.012, 0.012), a)
        trees.append(Point(x, y).buffer(rnd.uniform(0.0065, 0.0095), 8))
    F(s, "ruins-crossroads-ring-trees", "ruintree", tile(trees), "The great roofless ring of trees about the Cross-roads, drawn as huge boles in a ring with a break where each of the four roads passes; the text gives no count and no radius.", fs, place_id="gondor-cross-roads", h=14, positioning="text-derived", name="Ring of trees at the Cross-roads")
    pav = []
    for a in gaps:
        pav.append(LineString([pol(0.012, a), pol(ring_r + 0.1, a)]))
    F(s, "ruins-crossroads-road-stones", "ruinpave", bank(broken_line_list(pav), 0.012), "Old paving of the four roads where they meet in the centre, broken and mossy; the lines are drawn straight along the four points of the compass.", fs, place_id="gondor-cross-roads", h=0.3)
    seat_c = (1.5728, -3.24664)
    seat = Site(seat_c)
    F(seat, "ruins-crossroads-statue-pedestal", "ruinblock", rect(0, 0, 0.011, 0.011, 8), "The pedestal of the seated stone king; the text says only that scrawls were about it.", fs, place_id="ruins-crossroads-headless-king", h=2.2, positioning="text-derived")
    F(seat, "ruins-crossroads-statue-body", "ruinstone", rect(0, 0.001, 0.0075, 0.0075, 8), "The seated body of the old king, still and solemn as the kings of Argonath, with the head gone.", fs, place_id="ruins-crossroads-headless-king", h=6.5, positioning="text-derived")
    F(seat, "ruins-crossroads-statue-mockery-stone", "ruinglobe", blob(0, 0.001, 0.0042, 10, 0.12), "The round rough-hewn stone set in mockery where the head was.", fs, place_id="ruins-crossroads-headless-king", h=1.4, positioning="text-derived")
    head = Site(at("tt4-statue-head"))
    F(head, "ruins-crossroads-fallen-head", "ruinblock", blob(0, 0, 0.0045, 10, 0.12), "The fallen carved head of the king, with its coronal of silver and gold, lying by the roadside.", S("IV7"), place_id="tt4-statue-head", h=0.9, positioning="text-derived")
    P("ruins-crossroads-headless-king", "Headless king of the Cross-roads", "ruin", 6, seat_c, "text-derived",
      "Set at the seat of the statue, which the text puts in the centre of the ring of trees where the four roads meet.",
      "The maimed stone statue of an old king, seated at the heart of the ring of trees at the Cross-roads.",
      S("IV7"),
      details="The years had gnawed the figure and violent hands had maimed it; a round rough-hewn stone, rudely painted by savage hands in the likeness of a grinning face with one large red eye in the midst of its forehead, was set in mockery where the head had been. Idle scrawls mixed with the foul symbols that the maggot-folk of Mordor used covered its knees, its mighty chair and the pedestal. The old king's head lay rolled away by the roadside, with a coronal of silver and gold about its brow, a trailing plant with flowers like small white stars bound across it, and yellow stone-crop in its stony hair.",
      quote="Its head was gone, and in its place was set in mockery a round rough-hewn stone")
    pil = Site(at("tt4-road-broken-pillar"))
    F(pil, "ruins-ithilien-broken-pillar", "ruinstone", rect(0, 0, 0.004, 0.004, 15), "A broken pillar peering out of bushes beside the old road in Ithilien.", S("IV4"), place_id="tt4-road-broken-pillar", h=2.4, positioning="text-derived")
    pst = scatter(8, lambda: (rnd.uniform(-0.25, 0.25), rnd.uniform(-0.03, 0.03)), (0.004, 0.008), (1.0, 1.6))
    F(pil, "ruins-ithilien-paving-stones", "ruinpave", tile(pst), "Old paving-stones lurking amid weeds and moss along the road; the number and spread are invented.", S("IV4"), place_id="tt4-road-broken-pillar", h=0.2)
    bs = Site((pil.c[0] + 0.3 * K, pil.c[1] - 0.2 * K))
    rim = ring_pieces(0, 0, 0.012, 0.004, gapfrac=0.15, seg=(40, 120), gap=(10, 30), wob=0.02)
    F(bs, "ruins-ithilien-basin-rim", "ruinwall", rim, "The carven rim of the ancient stone basin, broken and covered with moss and rose-brambles.", S("IV4"), place_id="ruins-ithilien-basin", h=0.8)
    F(bs, "ruins-ithilien-basin-water", "ruinpit", blob(0, 0, 0.008, 10, 0.1), "The small clear lake lying in the broken basin.", S("IV4"), place_id="ruins-ithilien-basin", h=0)
    P("ruins-ithilien-basin", "Ruined stone basin in Ithilien", "ruin", 8, bs.c, "inferred",
      "The text puts the basin downhill from the road in a shallow dell, by a stream, and gives no distance; it is set a little east and south of the broken pillar.",
      "A small clear lake lying in the broken ruins of an ancient carved stone basin, in a dell off the Ithilien road.",
      S("IV4"),
      details="Moss and rose-brambles cover the carven rim; iris stand about it and water-lily leaves float on the water, which spills out over a stony lip at the far end.",
      quote="it lay in the broken ruins of an ancient stone basin")


def broken_line_list(lines):
    out = []
    for ln in lines:
        out += broken_line(list(ln.coords), seg=(0.05, 0.12), gap=(0.006, 0.02), gapfrac=0.2)
    return out


build_crossroads()


def build_fornost():
    c = at("eriador-fornost")
    s = Site(c)
    fs = S("FRP", "II2")
    sq = 0.72
    outer = ring_pieces(0, 0, 0.32, 0.018, gapfrac=-0.1, seg=(30, 80), gap=(5, 12), squash=sq, wob=0.07, forced=[(95, 10), (-80, 9), (200, 8)], tj=0.25)
    F(s, "ruins-fornost-outer-bank", "ruinbank", outer, "The grass-grown outer bank of the dike about the old city on its down, in long broken stretches; the text gives the name Deadmen's Dike and nothing of its size or outline, so the oval is invented.", fs, place_id="eriador-fornost", state="ruined", h=2.6, name="Deadmen's Dike")
    inner = ring_pieces(0, 0.01, 0.2, 0.012, gapfrac=0.1, seg=(20, 60), gap=(6, 16), squash=sq, wob=0.08, tj=0.3)
    F(s, "ruins-fornost-inner-bank", "ruinbank", inner, "A second, lower bank within the first, covered with grass; invented as the line of the old wall.", fs, place_id="eriador-fornost", h=1.6)
    mounds = []
    for _ in range(18):
        x, y = disc_pt(0.27, sq)
        mounds.append(blob(x, y, rnd.uniform(0.008, 0.017), 10, 0.25, squash=rnd.uniform(0.6, 1.0), rot=rnd.uniform(0, 180)))
    F(s, "ruins-fornost-green-mounds", "ruinmound", tile(mounds), "The green mounds that are all that is left of the lordship of Arnor, in the grassy hills; their number and places are invented.", fs, place_id="eriador-fornost", h=3.0, positioning="text-derived")
    boxes = town_houses(16, lambda: disc_pt(0.17, sq), None, wr=(0.02, 0.04), hr=(0.014, 0.026), snap=False)
    F(s, "ruins-fornost-grassed-footings", "ruinwall", tile(houses_from_boxes(boxes, t=0.004, keep=0.45)), "Low footings of the old city's houses, mostly under grass; the text says the ruins were covered with grass, so only stubs show.", fs, place_id="eriador-fornost", h=0.9)
    rb = scatter(14, lambda: disc_pt(0.2, sq), (0.003, 0.007), (1.0, 2.0))
    F(s, "ruins-fornost-stones", "ruinblock", tile(rb), "Stones showing through the turf.", fs, place_id="eriador-fornost", h=0.7)
    cross = broken_line([(-0.3 + i * 0.06, -0.19 + 0.012 * math.sin(i)) for i in range(11)], seg=(0.05, 0.12), gap=(0.012, 0.03), gapfrac=0.2)
    F(s, "ruins-fornost-neck-dike", "ruinbank", bank(cross, 0.014), "A straight stretch of dike across the foot of the down; the name Dike is the only cue, so its place on the south side is invented.", fs, place_id="eriador-fornost", h=2.0)


build_fornost()


def build_dale():
    c = at("wild-dale-ruins")
    s = Site(c)
    fs = S("HDS", "HNH")
    river = river_near(c, "Celduin", 3.0)
    avoid = None
    if river is not None:
        avoid = frame_geom(s, mapping(river)).buffer(0.05)
    def samp():
        x, y = disc_pt(0.42, 0.78)
        return (x, y)
    boxes = town_houses(44, samp, avoid, wr=(0.02, 0.045), hr=(0.016, 0.032), snap=False)
    F(s, "ruins-dale-houses", "ruinwall", tile(houses_from_boxes(boxes, keep=0.5)), "Broken grey houses of the ruined town; the text gives only the grey ruins of ancient houses, towers and walls in the valley, so the footprints are invented.", fs, place_id="wild-dale-ruins", state="ruined", h=3.0)
    rb = scatter(34, lambda: disc_pt(0.46, 0.8), (0.003, 0.008), (1.0, 2.0), avoid=avoid)
    F(s, "ruins-dale-rubble", "ruinblock", tile(rb), "Fallen stones between the houses.", fs, place_id="wild-dale-ruins", h=0.9)
    tw = []
    for _ in range(6):
        for _t in range(40):
            x, y = disc_pt(0.36, 0.78)
            p = Point(x, y)
            if avoid is None or not p.buffer(0.02).intersects(avoid):
                tw.append(blob(x, y, 0.0105, 8, 0.2))
                break
    F(s, "ruins-dale-tower-stumps", "ruinstump", tile(tw), "Stumps of the towers of Dale, broken off; the text gives no count or height.", fs, place_id="wild-dale-ruins", h=10)
    wall = ring_pieces(0, 0, 0.5, 0.012, gapfrac=0.1, seg=(15, 45), gap=(8, 20), squash=0.8, wob=0.05, a0=100, a1=330)
    if avoid is not None:
        wall = wall.difference(avoid)
    F(s, "ruins-dale-town-walls", "ruinwall", wall, "Broken town walls on the side away from the river; the text speaks of walls among the ruins and gives no line, so this arc is invented.", fs, place_id="wild-dale-ruins", h=3.5)
    bridge_at = None
    if river is not None:
        bpt = nearest_points(river, Point(c))[0]
        bridge_at = (bpt.x, bpt.y)
    if bridge_at:
        bs = Site(bridge_at)
        boulders = scatter(11, lambda: (rnd.uniform(-0.05, 0.05), rnd.uniform(-0.03, 0.03)), (0.006, 0.014), (1.0, 1.5))
        F(bs, "ruins-dale-bridge-boulders", "ruinblock", tile(boulders), "The stones of the fallen bridge lying as boulders in the shallow stream.", S("HNH"), place_id="ruins-dale-fallen-bridge", h=1.4, positioning="text-derived")
        steps = [rect(0.045 + i * 0.006, 0.0 + i * 0.004, 0.012, 0.004 + 0.001 * (i % 3), 70) for i in range(8)]
        F(bs, "ruins-dale-bridge-steps", "ruinstep", tile(steps), "The ancient steps that climb the high bank on the far side of the river; the count is invented.", S("HNH"), place_id="ruins-dale-fallen-bridge", h=0.8, positioning="text-derived")
        P("ruins-dale-fallen-bridge", "Fallen bridge of Dale", "bridge", 7, bridge_at, "text-derived",
          "The text puts the bridge where the river loops east across Dale in front of the ruined town; it is set at the nearest point of the river to the ruins.",
          "The old bridge of Dale, long fallen, its stones lying as boulders in the stream below the steep stairs of the far bank.",
          S("HDS", "HNH"), details="Balin remembers a bridge at the loop of the river, leading to steep stairs that climbed up the bank and so to a road running towards Ravenhill; the company found it long fallen and forded the stream.",
          quote="The bridge that Balin had spoken of they found long fallen")
    rv = Site(at("wild-ravenhill"))
    F(rv, "ruins-ravenhill-post", "ruinwall", ring_pieces(0, 0, 0.02, 0.005, gapfrac=0.2, seg=(40, 100), gap=(20, 50), wob=0.05), "Walls of the old watch-post on Ravenhill; the text gives no plan, so a small broken ring is drawn.", S("HDS"), place_id="wild-ravenhill", h=1.8)


build_dale()


def tangent_at(line, d):
    a = line.interpolate(max(0.0, d - 0.002))
    b = line.interpolate(min(line.length, d + 0.002))
    return math.degrees(math.atan2(b.y - a.y, b.x - a.x))


def tread_rects(line, d0, d1, n, w, depth, jit=0.0):
    out = []
    for i in range(n):
        d = d0 + (d1 - d0) * (i + 0.5) / n
        p = line.interpolate(d)
        ang = tangent_at(line, d)
        ww = w * (1 + rnd.uniform(-jit, jit))
        out.append(rect(p.x, p.y, depth, ww, ang))
    return out


def build_amon_hen():
    c = at("wild-seat-of-seeing")
    s = Site(c)
    fs = S("II9", "II10")
    F(s, "ruins-amonhen-paving", "ruinpave", Point(0, 0).buffer(0.095), "The wide flat circle paved with mighty flags; the radius is invented, the text gives only the paved circle.", fs, place_id="wild-seat-of-seeing", h=0.3, positioning="text-derived")
    bat = ring_pieces(0, 0, 0.1, 0.008, gapfrac=0.2, seg=(14, 42), gap=(5, 13), wob=0.03)
    F(s, "ruins-amonhen-battlement", "ruinwall", bat, "The crumbling battlement round the paved circle, drawn as broken lengths with gaps whose number and places are invented.", fs, place_id="wild-seat-of-seeing", h=3.0, positioning="text-derived")
    pillars = [rect(x, y, 0.007, 0.007, 0) for x in (-0.014, 0.014) for y in (-0.014, 0.014)]
    F(s, "ruins-amonhen-pillars", "ruinstone", tile(pillars), "The four carven pillars that bear the high seat; the text says four, the spacing and height are invented.", fs, place_id="wild-seat-of-seeing", h=6.0, positioning="text-derived")
    F(s, "ruins-amonhen-seat", "ruinblock", rect(0, 0.002, 0.018, 0.012, 0), "The high seat itself between the pillars, the seat of Seeing.", fs, place_id="wild-seat-of-seeing", h=1.4, positioning="text-derived")
    stairs = [rect(0.0, -0.03 - 0.0075 * i, 0.034 + 0.0006 * i, 0.0055, 0) for i in range(13)]
    F(s, "ruins-amonhen-seat-stair", "ruinstep", tile(stairs), "The stair of many steps that reaches the high seat; its direction and the count of steps are invented.", fs, place_id="wild-seat-of-seeing", h=1.8)
    line = frame_geom(s, GEOMS["wild-amon-hen-stair"])
    n0 = max(0.0, line.length - 0.45)
    tr = tread_rects(line, n0, line.length - 0.02, 22, 0.012, 0.0045, jit=0.25)
    keep = [t for t in tr if rnd.random() > 0.3]
    F(s, "ruins-amonhen-north-stair-treads", "ruinstep", tile(keep), "Worn stone treads on the last stretch of the North Stair, cracked and split by tree roots; spacing and the broken ones are invented.", S("II10"), place_id="wild-seat-of-seeing", h=0.8)
    lh = Site(at("wild-amon-lhaw"))
    lf = S("II9")
    F(lh, "ruins-amonlhaw-paving", "ruinpave", Point(0, 0).buffer(0.05), "A paved ring for the high seat of Amon Lhaw; the text says only that there were high seats upon both hills, so the shape is a guess after Amon Hen.", lf, place_id="ruins-amonlhaw-high-seat", h=0.3)
    pil = [rect(x, y, 0.005, 0.005, 0) for x in (-0.01, 0.01) for y in (-0.01, 0.01)]
    F(lh, "ruins-amonlhaw-pillars", "ruinstone", tile(pil), "Pillars of the high seat of Amon Lhaw, invented after the seat on Amon Hen.", lf, place_id="ruins-amonlhaw-high-seat", h=5.0)
    F(lh, "ruins-amonlhaw-seat", "ruinblock", rect(0, 0, 0.014, 0.01, 0), "The seat between the pillars.", lf, place_id="ruins-amonlhaw-high-seat", h=1.2)
    P("ruins-amonlhaw-high-seat", "High seat of Amon Lhaw", "ruin", 6, lh.fwd(0, 0), "inferred",
      "The text says only that there were high seats on both hills; this one is set on the summit of Amon Lhaw and its form is copied from the described seat on Amon Hen.",
      "The high seat on the Hill of Hearing, where in the days of the great kings watch was kept.",
      lf, details="Aragorn says that in the days of the great kings there were high seats upon both hills and that watch was kept there. Only the seat on Amon Hen is described.",
      quote="In the days of the great kings there were high seats upon them, and watch was kept there.", state="ruined")


build_amon_hen()


def build_barrow_downs():
    c = at("fr1-barrow-downs-stone-crowned-hills")
    s = Site(c)
    fs = S("I8")
    saucer = s.loc(*at("fr1-barrow-downs-saucer-hill"))
    great = s.loc(*at("eriador-trap-barrow"))
    gate = s.loc(*at("fr1-barrow-downs-north-gate-stones"))
    lone = s.loc(*at("eriador-standing-stones"))
    keepout = unary_union([Point(*saucer).buffer(0.35), Point(*great).buffer(0.12), Point(*gate).buffer(0.1), Point(*lone).buffer(0.1)])
    mounds = []
    centres = []
    tries = 0
    while len(centres) < 26 and tries < 4000:
        tries += 1
        x, y = disc_pt(1.0)
        x, y = x * 2.6, y * 1.2
        p = Point(x, y)
        if p.buffer(0.05).intersects(keepout):
            continue
        if any(math.hypot(x - a, y - b) < 0.18 for a, b in centres):
            continue
        centres.append((x, y))
        mounds.append(blob(x, y, rnd.uniform(0.022, 0.045), 12, 0.2, rnd.uniform(0.7, 1.0), rnd.uniform(0, 180)))
    F(s, "ruins-barrows-green-mounds", "ruinmound", tile(mounds), "Green mounds crowning the hills of the Downs; the text says all the hills were crowned with green mounds, so the number and the places are invented.", fs, place_id="fr1-barrow-downs-stone-crowned-hills", h=5.0, positioning="text-derived")
    stones = [rect(x + rnd.uniform(-0.01, 0.01), y + rnd.uniform(-0.01, 0.01), 0.004, 0.003, rnd.uniform(0, 180)) for x, y in centres if rnd.random() < 0.4]
    F(s, "ruins-barrows-crown-stones", "ruinstone", tile(stones), "Standing stones on some of the mounds, which the text says were on some of them; which mounds is invented.", fs, place_id="fr1-barrow-downs-stone-crowned-hills", h=9.0)
    F(s, "ruins-barrows-great-barrow", "ruinmound", blob(great[0], great[1], 0.05, 16, 0.12), "The great barrow on the round hill-top where Frodo was taken; its size is invented.", fs, place_id="eriador-trap-barrow", h=8.0, positioning="text-derived")
    gs = [rect(gate[0] - 0.012, gate[1], 0.0045, 0.0035, 8), rect(gate[0] + 0.012, gate[1], 0.0045, 0.0035, -8)]
    F(s, "ruins-barrows-gate-stones", "ruinstone", tile(gs), "The two huge standing stones leaning together like the pillars of a headless door, at the north gate of the Downs.", fs, place_id="fr1-barrow-downs-north-gate-stones", h=10.0, positioning="text-derived")
    F(s, "ruins-barrows-lone-stone", "ruinstone", rect(lone[0], lone[1], 0.005, 0.004, 0), "The single tall shapeless stone standing in the hollow circle.", fs, place_id="eriador-standing-stones", h=8.0, positioning="text-derived")


build_barrow_downs()


def build_isengard():
    c = at("rohan-isengard")
    s = Site(c)
    fs = S("III8", "III10")
    ring = frame_geom(s, GEOMS["rohan-isengard-ring"])
    poly = ring.buffer(0.011, cap_style=2, join_style=2)
    cuts = [Point(*p).buffer(r) for p, r in (((-0.091, -0.515), 0.05), ((0.193, -0.482), 0.045), ((-0.051, 0.499), 0.04), ((0.05, -0.499), 0.07))]
    for _ in range(5):
        a = rnd.uniform(0, 360)
        cuts.append(Point(*pol(0.49, a)).buffer(rnd.uniform(0.012, 0.03)))
    F(s, "ruins-isengard-ring-wall", "ruinwall", poly.difference(unary_union(cuts)), "The great ring-wall of stone, breached by the Ents at the west and east and in the north; the breaches follow the existing Isengard features and the small extra gaps are invented.", fs, place_id="rohan-isengard", state="ruined", h=14.0, positioning="text-derived")
    piers = [rect(0.05 - 0.04, -0.499, 0.02, 0.05, 0), rect(0.05 + 0.04, -0.499, 0.02, 0.05, 0)]
    F(s, "ruins-isengard-arch-piers", "ruinblock", tile(piers), "The piers of the great arch of the gate, which the text says still stood though it opened on a roofless chasm; the width is invented.", fs, place_id="rohan-isengard", h=16.0, positioning="text-derived")
    doors = [rect(0.054, -0.55, 0.022, 0.006, 20), rect(0.032, -0.575, 0.022, 0.006, -35)]
    F(s, "ruins-isengard-hurled-doors", "ruinblock", tile(doors), "The doors of the gate, lying hurled and twisted on the ground.", fs, place_id="rohan-isengard", h=0.6)
    heaps = [blob(0.1, -0.514, 0.02, 10, 0.25), blob(0.057, -0.558, 0.016, 10, 0.25), blob(0.042, -0.419, 0.02, 10, 0.25)]
    F(s, "ruins-isengard-rubble-heaps", "ruinmound", tile(heaps), "Heaps of broken stone at the gate and over the ruined tunnel, where the Ents threw down the wall.", fs, place_id="rohan-isengard", h=3.0, positioning="text-derived")
    domes = []
    pts = []
    tries = 0
    while len(pts) < 16 and tries < 2000:
        tries += 1
        x, y = ann_pt(0.14, 0.4)
        if any(math.hypot(x - a, y - b) < 0.08 for a, b in pts):
            continue
        pts.append((x, y))
        domes.append(blob(x, y, rnd.uniform(0.014, 0.028), 10, 0.2))
    F(s, "ruins-isengard-domes", "ruinglobe", tile(domes), "Low mounds and domes of stone in the ring, over the shafts of the underground works; the text gives the look, so the count and the places are invented.", fs, place_id="rohan-isengard", h=3.0)
    p0, p1 = (0.066, 0.008), (0.027, 0.003)
    sl = LineString([p0, p1])
    allt = tread_rects(sl, 0.0, sl.length, 27, 0.012, sl.length / 27 * 0.8)
    for k in range(3):
        F(s, "ruins-isengard-orthanc-stair-%d" % (k + 1), "ruinstep", tile(allt[k * 9:(k + 1) * 9]), "Twenty-seven broad stairs up to the door of Orthanc; the text gives the count, the run is taken from the existing stair line.", fs, place_id="rohan-isengard", h=1.0 + 1.2 * k, positioning="text-derived")


build_isengard()


def build_black_gate():
    c = at("mordor-black-gate")
    s = Site(c)
    fs = S("IV3", "V10", "VI4")
    for pid, nm in (("mordor-narchost", "north"), ("mordor-carchost", "south")):
        x, y = s.loc(*at(pid))
        F(s, "ruins-morannon-tower-%s" % nm, "ruintower", rect(x, y, 0.045, 0.045, 0), "One of the Towers of the Teeth, the great watch-towers of the Morannon on either side of the Gate; its footprint and height are invented. The text says the Towers fell when the Ring was unmade.", fs, place_id=pid, h=40.0)
    posts = [rect(0.0, -0.04, 0.03, 0.03, 0), rect(0.0, 0.04, 0.03, 0.03, 0)]
    F(s, "ruins-morannon-gate-posts", "ruinblock", tile(posts), "The great posts that hold the doors of the Black Gate in the rampart; the width and height are invented.", fs, place_id="mordor-black-gate", h=14.0)
    x, y = s.loc(*at("tt4-western-watch-foundations"))
    sq = rect(x, y, 0.045, 0.045, 0)
    F(s, "ruins-morannon-watch-foundations", "ruinwall", sq.difference(sq.buffer(-0.006)), "The black foundations of the western watch-tower in the valley before the Gate; the text gives only that they stood there, so the square plan is invented.", S("IV3"), place_id="tt4-western-watch-foundations", h=1.5, positioning="text-derived")


build_black_gate()


def build_dol_guldur():
    c = at("peaks-dol-guldur-hill")
    s = Site(c)
    fs = S("AppA", "AppB")
    ring = ring_pieces(0, 0, 0.12, 0.012, gapfrac=0.2, seg=(20, 60), gap=(5, 12), wob=0.04)
    F(s, "ruins-dolguldur-walls", "ruinwall", ring, "An inferred ring of walls on the hill, broken in places; the text says its walls were thrown down in 3019, but gives no plan.", fs, place_id="peaks-dol-guldur-hill", state="standing", h=9.0)
    F(s, "ruins-dolguldur-keep", "ruinblock", rect(0.0, 0.0, 0.05, 0.035, 12), "An inferred keep at the centre of the hill.", fs, place_id="peaks-dol-guldur-hill", state="standing", h=14.0)
    pits = [blob(0.06, -0.05, 0.012, 9, 0.2), blob(-0.07, 0.04, 0.011, 9, 0.2), blob(0.02, 0.075, 0.01, 9, 0.2)]
    F(s, "ruins-dolguldur-pits", "ruinpit", tile(pits), "The pits of Dol Guldur where Thrain was kept; the text says there were pits, so the count and the places are invented.", fs, place_id="peaks-dol-guldur-hill", state="standing", h=0.0)


build_dol_guldur()


def build_dunharrow():
    c = at("rohan-dunharrow")
    s = Site(c)
    fs = S("V3")
    road = frame_geom(s, GEOMS["rohan-dunharrow-switchbacks"])
    pk = []
    for (x, y) in list(road.coords)[:4]:
        pk.append(rect(x + 0.012, y + 0.008, 0.006, 0.0045, rnd.uniform(0, 180)))
    px, py = s.loc(*at("rk5-dunharrow-puekel-men"))
    pk.append(rect(px, py, 0.006, 0.0045, 20))
    F(s, "ruins-dunharrow-pukel-men", "ruinstone", tile(pk), "Squat figures carved in stone at the turns of the climbing road, as the text says, one at each turn; their size, number and exact side of the road are invented.", fs, place_id="rk5-dunharrow-puekel-men", h=5.0, positioning="text-derived")
    st = []
    for row in (-1.0 - 0.035, -1.0 + 0.035):
        x = -0.3
        while x < 4.6:
            st.append(rect(x + rnd.uniform(-0.02, 0.02), row + rnd.uniform(-0.01, 0.01), rnd.uniform(0.003, 0.005), rnd.uniform(0.003, 0.005), rnd.uniform(0, 180)))
            x += rnd.uniform(0.07, 0.13)
    F(s, "ruins-dunharrow-stone-rows", "ruinstone", tile(st), "The double line of unshaped standing stones across the Firienfeld toward the Dimholt trees; the text gives the two lines and their length, the spacing and the number are invented.", fs, place_id="rohan-stone-avenue", h=3.0, positioning="text-derived")
    dx, dy = s.loc(*at("rk5-dimholt-single-stone"))
    F(s, "ruins-dunharrow-dimholt-stone", "ruinstone", rect(dx, dy, 0.008, 0.007, 0), "The single mighty stone that stood in the path in the Dimholt like a finger of doom; its size is invented.", S("V3"), place_id="rk5-dimholt-single-stone", h=8.0, positioning="text-derived")


build_dunharrow()


def build_erech():
    c = at("gondor-stone-of-erech")
    s = Site(c)
    F(s, "ruins-erech-stone", "ruinglobe", Point(0, 0).buffer(0.002, 12), "The black globe of the Stone of Erech, the height of a man and half buried; drawn larger than its true size so that it can be seen.", S("V2"), place_id="gondor-stone-of-erech", h=2.5, positioning="text-derived")


build_erech()


def build_rammas():
    fs = S("V5")
    for pid, tag, gap in (("rk5-rammas-ruined-north-gate", "north-gate", 0.03), ("rk5-rammas-grimbold-breach", "breach", 0.03)):
        s = Site(at(pid))
        ring = frame_geom(s, GEOMS["gondor-rammas-echor-ring"])
        d = ring.project(Point(0, 0))
        a = substring(ring, max(0.0, d - gap - 0.09), max(0.0, d - gap))
        b = substring(ring, min(ring.length, d + gap), min(ring.length, d + gap + 0.09))
        stubs = unary_union([a.buffer(0.007, cap_style=2, join_style=2), b.buffer(0.007, cap_style=2, join_style=2)])
        F(s, "ruins-rammas-%s-walls" % tag, "ruinwall", stubs, "The wall of the Rammas Echor broken on either side of the gap; the text says there was a ruined gate and a great gap, and the length of the wall left standing is invented.", fs, place_id=pid, h=6.0)
        p = ring.interpolate(d)
        heaps = [blob(p.x, p.y, 0.012, 9, 0.25), blob(p.x + 0.015, p.y - 0.01, 0.008, 8, 0.25)]
        F(s, "ruins-rammas-%s-rubble" % tag, "ruinmound", tile(heaps), "Fallen stone in the gap of the wall.", fs, place_id=pid, h=1.5)


build_rammas()


def build_edoras_barrows():
    c = at("rohan-edoras-mounds")
    s = Site(c)
    east = [blob(0.095, y, 0.016, 12, 0.15) for y in (-0.08, -0.035, 0.07, 0.115, 0.16, 0.205, 0.25)]
    west = [blob(-0.095, -0.08 + 0.05 * i, 0.016, 12, 0.15) for i in range(9)]
    F(s, "ruins-edoras-barrows-east", "ruinmound", tile(east), "Seven grass-grown mounds on the east side of the road under Edoras, as the text counts them; the spacing is invented.", S("III6"), place_id="rohan-edoras-mounds", h=4.0, positioning="text-derived")
    F(s, "ruins-edoras-barrows-west", "ruinmound", tile(west), "Nine grass-grown mounds on the west side of the road, as the text counts them; the spacing is invented.", S("III6"), place_id="rohan-edoras-mounds", h=4.0, positioning="text-derived")
    tx, ty = s.loc(*at("rk6-theoden-mound"))
    F(s, "ruins-edoras-theoden-mound", "ruinmound", blob(tx, ty, 0.02, 12, 0.1), "Theoden's new mound, the eighth on the east side after his burial.", S("VI6"), place_id="rk6-theoden-mound", h=5.0, positioning="text-derived")


build_edoras_barrows()


def build_isen_eyot():
    c = at("rk5-isen-fords-mounds")
    s = Site(c)
    fs = S("III8")
    F(s, "ruins-isen-mound", "ruinmound", blob(0, 0, 0.03, 12, 0.12), "The mound piled on the eyot after the battle of the Fords.", fs, place_id="rk5-isen-fords-mounds", h=4.0, positioning="text-derived")
    ring = []
    for i in range(14):
        x, y = pol(0.045, 360.0 * i / 14 + rnd.uniform(-6, 6))
        ring.append(rect(x, y, 0.004, 0.003, rnd.uniform(0, 180)))
    F(s, "ruins-isen-stones", "ruinstone", tile(ring), "The stones that ring the mound; the text says it was ringed with stones, so the count is invented.", fs, place_id="rk5-isen-fords-mounds", h=2.5, positioning="text-derived")
    sp = []
    for i in range(20):
        x, y = pol(0.012 + 0.025 * rnd.random(), 360.0 * i / 20 + rnd.uniform(-8, 8))
        sp.append(rect(x, y, 0.0015, 0.0015, 0))
    F(s, "ruins-isen-spears", "ruinstone", tile(sp), "The many spears set about the mound; drawn as thin posts, the count is invented.", fs, place_id="rk5-isen-fords-mounds", h=3.5, positioning="text-derived")


build_isen_eyot()


def build_hollin():
    c = at("fr2-hollin-road-ruins")
    s = Site(c)
    fs = S("II3")
    road = frame_geom(s, GEOMS["fr2-hollin-road"])
    pieces = broken_line(list(road.coords), seg=(0.05, 0.14), gap=(0.02, 0.06), gapfrac=0.3)
    F(s, "ruins-hollin-road-paving", "ruinpave", bank(pieces, 0.014), "What is left of the ancient broad road from Hollin up to the pass; the text says only that the remains of the road were there, the broken stretches are invented.", fs, place_id="fr2-hollin-road-ruins", h=0.3, positioning="text-derived")
    blocks = []
    for _ in range(18):
        p = road.interpolate(rnd.uniform(0, road.length))
        blocks.append(rect(p.x + rnd.uniform(-0.05, 0.05), p.y + rnd.uniform(-0.05, 0.05), rnd.uniform(0.006, 0.014), rnd.uniform(0.004, 0.01), rnd.uniform(0, 180)))
    F(s, "ruins-hollin-tumbled-stones", "ruinblock", tile(blocks), "Tumbled worked stones lying beside the road in the barren land; the number and places are invented.", fs, place_id="fr2-hollin-road-ruins", h=1.2, positioning="text-derived")
    ws = Site(at("fr2-wolf-hill"))
    ring = ring_pieces(0, 0, 0.03, 0.007, gapfrac=0.35, seg=(14, 30), gap=(6, 14), wob=0.04)
    F(ws, "ruins-wolfhill-boulder-circle", "ruinstone", ring, "The broken circle of boulder-stones about the knot of old trees on the hill; the radius and gaps are invented.", fs, place_id="fr2-wolf-hill", h=2.5, positioning="text-derived")
    trees = [blob(x, y, 0.006, 8, 0.2) for x, y in ((0.0, 0.0), (0.009, 0.005), (-0.008, 0.007), (0.002, -0.009))]
    F(ws, "ruins-wolfhill-trees", "ruintree", tile(trees), "The knot of old and twisted trees crowning the hill.", fs, place_id="fr2-wolf-hill", h=9.0, positioning="text-derived")


build_hollin()


def build_sirannon():
    c = at("fr2-sirannon-ruined-walls")
    s = Site(c)
    fs = S("II4")
    road = frame_geom(s, GEOMS["fr2-sirannon-old-road"])
    pav = broken_line(list(road.coords), seg=(0.04, 0.1), gap=(0.015, 0.04), gapfrac=0.3)
    F(s, "ruins-sirannon-paving", "ruinpave", bank(pav, 0.012), "The paving-stones of the ancient highroad, much broken and decayed; the breaks are invented.", fs, place_id="fr2-sirannon-ruined-walls", h=0.3, positioning="text-derived")
    walls = []
    for off in (0.018, -0.018):
        walls += broken_line([(x + off, y) for x, y in road.coords], seg=(0.02, 0.06), gap=(0.02, 0.06), gapfrac=0.6)
    F(s, "ruins-sirannon-walls", "ruinwall", bank(walls, 0.006), "The ruined walls beside the old road; the text says there were ruined walls, so the places are invented.", fs, place_id="fr2-sirannon-ruined-walls", h=2.0, positioning="text-derived")
    ln = frame_geom(s, GEOMS["fr2-sirannon-stair-cliff-line"])
    tr = tread_rects(ln, 0.0, ln.length, 14, 0.012, 0.004, jit=0.2)
    F(s, "ruins-sirannon-stair-treads", "ruinstep", tile(tr), "The flight of steps cut in the rock beside the Stair Falls; the count is invented.", fs, place_id="fr2-sirannon-stair-cliff", h=1.5, positioning="text-derived")


build_sirannon()


def build_dimrill():
    c = at("fr2-dimrill-ruined-works")
    s = Site(c)
    fs = S("II6")
    road = frame_geom(s, GEOMS["fr2-dimrill-road"])
    pav = broken_line(list(road.coords), seg=(0.05, 0.12), gap=(0.02, 0.05), gapfrac=0.3)
    F(s, "ruins-dimrill-paving", "ruinpave", bank(pav, 0.012), "The great paved way that once wound up to the Dwarf-kingdom, rough and broken; the breaks are invented.", fs, place_id="fr2-dimrill-ruined-works", h=0.3, positioning="text-derived")
    walls = [ruined_house(0.0, 0.0, 0.05, 0.03, 15, t=0.006), ruined_house(0.06, 0.03, 0.03, 0.022, -20, t=0.005), ruined_house(-0.05, -0.04, 0.035, 0.025, 40, t=0.005)]
    F(s, "ruins-dimrill-works", "ruinwall", tile(walls), "Ruined works of stone beside the path; the text gives only that there were some, the plans are invented.", fs, place_id="fr2-dimrill-ruined-works", h=2.5, positioning="text-derived")
    mounds = [blob(x, y, rnd.uniform(0.015, 0.025), 10, 0.2) for x, y in ((0.1, -0.05), (-0.1, 0.05), (0.04, -0.09))]
    F(s, "ruins-dimrill-mounds", "ruinmound", tile(mounds), "Mounds of green topped with slender birches or firs; the places are invented.", fs, place_id="fr2-dimrill-ruined-works", h=3.0, positioning="text-derived")
    cs = Site(at("wild-durins-stone"))
    F(cs, "ruins-dimrill-column", "ruinstump", rect(0, 0, 0.004, 0.004, 0), "The single column broken at the top that stands not far from the roadside, near Mirrormere.", fs, place_id="wild-durins-stone", h=6.0, positioning="text-derived")


build_dimrill()


def write():
    doc = {"region": "ruins", "places": PLACES, "features": {"type": "FeatureCollection", "features": FEATS}, "routes": []}
    with open(OUT, "w") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    print("ruins: %d places, %d features -> %s" % (len(PLACES), len(FEATS), OUT.relative_to(ROOT)))


write()
