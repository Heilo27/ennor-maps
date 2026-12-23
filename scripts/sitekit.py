import json, math, random, re, sys, os, glob
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / 'scripts'))
import geo
from shapely.geometry import Point, Polygon, LineString, MultiLineString, MultiPolygon, box, mapping, shape
from shapely.ops import unary_union, substring, nearest_points, transform
from shapely import affinity

GAZ = ROOT / 'web' / 'data' / 'gazetteer'
GENERATED = {str(GAZ / 'ruins.json'), str(GAZ / 'towns.json'), str(GAZ / 'falls.json')}
K = geo.MAP_M_PER_MILE / geo.M_PER_DEG
rnd = random.Random(2026)

ANCHORS = {}
GEOMS = {}
for fn in sorted(glob.glob(str(GAZ / '*.json'))):
    if fn in GENERATED:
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
    "HFW": ("H", "XIV Fire and Water"),
    "HLS": ("H", "XIX The Last Stage"),
}


def S(*keys):
    return src(*[CH[k] if isinstance(k, str) else k for k in keys])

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


def write(region):
    doc = {"region": region, "places": PLACES, "features": {"type": "FeatureCollection", "features": FEATS}, "routes": []}
    out = GAZ / (region + '.json')
    with open(out, "w") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    print("%s: %d places, %d features -> %s" % (region, len(PLACES), len(FEATS), out.relative_to(ROOT)))
