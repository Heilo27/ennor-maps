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
}
SUBH = {
    "ruinwall": 3.5, "ruinblock": 1.6, "ruinstump": 12, "ruintower": 30, "ruinmound": 4,
    "ruinbank": 1.5, "ruinstone": 4.5, "ruinglobe": 2.5, "ruinpave": 0.3, "ruinstep": 1.0,
    "ruinpier": 3, "ruintree": 14, "ruinpit": 0,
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


def F(site, fid, sub, geom, note, sources, place_id=None, state=None, h=None, positioning="inferred", name=None, kind=None):
    geom = clean(geom)
    if geom.is_empty:
        return
    gg = clean(shape(mapping(site.geom(geom))))
    if gg.is_empty:
        return
    props = {"id": fid, "kind": kind or SUBKIND[sub], "positioning": positioning, "note": note, "sources": sources, "sub": sub}
    hh = SUBH[sub] if h is None else h
    props["h"] = hh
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


def build_osgiliath():
    c = at("gondor-osgiliath")
    s = Site(c)
    fs = S("II2", "V1", "IV7")
    hw = 0.06
    streets = []
    for sd in (-1, 1):
        streets.append([(sd * 0.11, -0.5), (sd * 0.11, 0.5)])
        for y in (0.29, -0.18, 0.08):
            streets.append([(sd * 0.065, y), (sd * 0.62, y)])
    zone = street_zone(streets, 0.014)
    river = box(-hw, -0.7, hw, 0.7)
    for sd, side in ((-1, "west"), (1, "east")):
        def samp(sd=sd):
            u = math.sqrt(rnd.random())
            return (sd * (0.07 + u * 0.58), rnd.uniform(-0.5, 0.5) * (1 - 0.35 * u))
        boxes = town_houses(30, samp, unary_union([zone, river]))
        F(s, "ruins-osgiliath-houses-" + side, "ruinwall", tile(houses_from_boxes(boxes)), "Broken house walls on the %s bank of the Anduin; the text says only that the city is in ruins on either side of the river, so the footprints are invented." % side, fs, place_id="gondor-osgiliath", state="ruined", h=2.8)
        rubble = scatter(26, lambda sd=sd: (sd * (0.07 + math.sqrt(rnd.random()) * 0.62), rnd.uniform(-0.5, 0.5)), (0.003, 0.008), (1.0, 2.0), avoid=zone)
        F(s, "ruins-osgiliath-rubble-" + side, "ruinblock", tile(rubble), "Fallen stones scattered between the houses.", fs, place_id="gondor-osgiliath", h=0.9)
        st = []
        for i in range(5):
            u = (i + 0.5) / 5
            st.append(blob(sd * (0.18 + 0.4 * rnd.random()), -0.46 + 0.92 * u + rnd.uniform(-0.04, 0.04), 0.011, 8, 0.25))
        F(s, "ruins-osgiliath-tower-stumps-" + side, "ruinstump", tile(st), "Stumps of towers of the old city, broken off short; the text speaks of its broken pinnacles and towers but gives no count or height.", fs, place_id="gondor-osgiliath", h=16, positioning="inferred")
        pave = [g for p in streets if (p[0][0] > 0) == (sd > 0) for g in broken_line(p, seg=(0.08, 0.2), gap=(0.01, 0.03), gapfrac=0.2)]
        F(s, "ruins-osgiliath-streets-" + side, "ruinpave", bank(pave, 0.014), "Paved streets of the dead city, broken and overgrown; their layout is invented.", fs, place_id="gondor-osgiliath", h=0.3)
        quay = broken_line([(sd * (hw + 0.006), -0.55), (sd * (hw + 0.006), 0.55)], seg=(0.05, 0.14), gap=(0.01, 0.04), gapfrac=0.3)
        F(s, "ruins-osgiliath-quay-" + side, "ruinwall", bank(quay, 0.01), "Broken quay wall along the %s bank." % side, fs, place_id="gondor-osgiliath", h=2.0)
    by = 0.29
    deck_w = 0.022
    piers = [rect(x, by, 0.014, 0.024) for x in (-0.042, 0.0, 0.042)]
    F(s, "ruins-osgiliath-bridge-piers", "ruinpier", tile(piers), "Piers of the last bridge standing in the stream; the text gives neither length nor number of spans, so three piers are drawn.", fs, place_id="gondor-osgiliath-bridge", h=3.0, positioning="inferred")
    decks = [box(-0.075, by - deck_w / 2, -0.012, by + deck_w / 2), box(0.016, by - deck_w / 2, 0.075, by + deck_w / 2)]
    decks[0] = decks[0].difference(Point(-0.02, by + 0.012).buffer(0.008))
    F(s, "ruins-osgiliath-bridge-deck-stubs", "ruinpier", tile(decks), "The two stubs of the broken bridge, reaching out from each bank with a gap between them.", fs, place_id="gondor-osgiliath-bridge", h=2.2)
    fallen = scatter(7, lambda: (rnd.uniform(-0.03, 0.04), by + rnd.uniform(-0.04, 0.04)), (0.005, 0.01), (1.0, 1.6), avoid=unary_union(piers))
    F(s, "ruins-osgiliath-bridge-fallen-stones", "ruinblock", tile(fallen), "Stones of the bridge fallen into the river.", fs, place_id="gondor-osgiliath-bridge", h=0.6)
    dome = ring_pieces(-0.2, -0.06, 0.04, 0.008, gapfrac=0.2, seg=(20, 60), gap=(8, 22), wob=0.03)
    F(s, "ruins-osgiliath-dome-of-stars", "ruinwall", dome, "Broken foundation ring of the Dome of Stars; the text names the Dome but does not say where it stood, so it is placed by the old centre of the city.", S("III11"), place_id="ruins-osgiliath-dome-of-stars", h=3.0)
    P("ruins-osgiliath-dome-of-stars", "Dome of Stars of Osgiliath", "ruin", 6, s.fwd(-0.2, -0.06), "inferred",
      "The text names the Dome of Stars at Osgiliath and says nothing of where it stood in the city; it is set near the old middle, by the river.",
      "The ruined Dome of Stars of Osgiliath, in which the palantír of the city was kept.",
      S("III11"), details="Gandalf says that the chief and master of the seven Stones was under the Dome of Stars at Osgiliath before its ruin. Drawn here as a broken ring of foundation walls.")


build_osgiliath()


RIVERS = json.load(open(ROOT / 'web' / 'data' / 'rivers.geojson'))


def river_near(pt, name_part, miles):
    best = None
    for f in RIVERS['features']:
        if name_part in (f['properties'].get('name') or ''):
            g = shape(f['geometry'])
            if g.distance(Point(pt)) / K <= miles:
                best = g
    return best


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
    seat = Site(at("tt4-statue-seat"))
    F(seat, "ruins-crossroads-statue-pedestal", "ruinblock", rect(0, 0, 0.011, 0.011, 8), "The pedestal of the seated stone king; the text says only that scrawls were about it.", fs, place_id="tt4-statue-seat", h=2.2, positioning="text-derived")
    F(seat, "ruins-crossroads-statue-body", "ruinstone", rect(0, 0.001, 0.0075, 0.0075, 8), "The seated body of the old king, still and solemn as the kings of Argonath, with the head gone.", fs, place_id="tt4-statue-seat", h=6.5, positioning="text-derived")
    F(seat, "ruins-crossroads-statue-mockery-stone", "ruinglobe", blob(0, 0.001, 0.0042, 10, 0.12), "The round rough-hewn stone set in mockery where the head was.", fs, place_id="tt4-statue-seat", h=1.4, positioning="text-derived")
    head = Site(at("tt4-statue-head"))
    F(head, "ruins-crossroads-fallen-head", "ruinblock", blob(0, 0, 0.0045, 10, 0.12), "The fallen carved head of the king, with its coronal of silver and gold, lying by the roadside.", S("IV7"), place_id="tt4-statue-head", h=0.9, positioning="text-derived")
    P("ruins-crossroads-headless-king", "Headless king of the Cross-roads", "ruin", 6, at("tt4-statue-seat"), "text-derived",
      "Set at the seat of the statue, which the text puts in the centre of the ring of trees where the four roads meet.",
      "The maimed stone statue of an old king, seated at the heart of the ring of trees at the Cross-roads.",
      S("IV7"),
      details="The years had gnawed the figure and violent hands had maimed it; a round rough-hewn stone, rudely painted, was set in mockery where the head had been. The fallen head lay by the road with a silver and gold coronal about its brow.",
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
    F(s, "ruins-fornost-outer-bank", "ruinbank", outer, "The grass-grown outer bank of the dike about the old city on its down, in long broken stretches; the text gives the name Deadmen's Dike and nothing of its size or outline, so the oval is invented.", fs, place_id="ruins-deadmens-dike", state="ruined", h=2.6, name="Deadmen's Dike")
    inner = ring_pieces(0, 0.01, 0.2, 0.012, gapfrac=0.1, seg=(20, 60), gap=(6, 16), squash=sq, wob=0.08, tj=0.3)
    F(s, "ruins-fornost-inner-bank", "ruinbank", inner, "A second, lower bank within the first, covered with grass; invented as the line of the old wall.", fs, place_id="ruins-deadmens-dike", h=1.6)
    mounds = []
    for _ in range(18):
        x, y = disc_pt(0.27, sq)
        mounds.append(blob(x, y, rnd.uniform(0.008, 0.017), 10, 0.25, squash=rnd.uniform(0.6, 1.0), rot=rnd.uniform(0, 180)))
    F(s, "ruins-fornost-green-mounds", "ruinmound", tile(mounds), "The green mounds that are all that is left of the lordship of Arnor, in the grassy hills; their number and places are invented.", fs, place_id="ruins-deadmens-dike", h=3.0, positioning="text-derived")
    boxes = town_houses(16, lambda: disc_pt(0.17, sq), None, wr=(0.02, 0.04), hr=(0.014, 0.026), snap=False)
    F(s, "ruins-fornost-grassed-footings", "ruinwall", tile(houses_from_boxes(boxes, t=0.004, keep=0.45)), "Low footings of the old city's houses, mostly under grass; the text says the ruins were covered with grass, so only stubs show.", fs, place_id="ruins-deadmens-dike", h=0.9)
    rb = scatter(14, lambda: disc_pt(0.2, sq), (0.003, 0.007), (1.0, 2.0))
    F(s, "ruins-fornost-stones", "ruinblock", tile(rb), "Stones showing through the turf.", fs, place_id="ruins-deadmens-dike", h=0.7)
    cross = broken_line([(-0.3 + i * 0.06, -0.19 + 0.012 * math.sin(i)) for i in range(11)], seg=(0.05, 0.12), gap=(0.012, 0.03), gapfrac=0.2)
    F(s, "ruins-fornost-neck-dike", "ruinbank", bank(cross, 0.014), "A straight stretch of dike across the foot of the down; the name Dike is the only cue, so its place on the south side is invented.", fs, place_id="ruins-deadmens-dike", h=2.0)
    P("ruins-deadmens-dike", "Deadmen's Dike", "ruin", 4, s.fwd(0.04, -0.04), "inferred",
      "Fornost is drawn at its map place on the North Downs; the ruins are set at the same hill, shifted a little so the icon does not cover the city name. The outline is invented.",
      "The desolate ruin of Fornost on the North Downs, once the seat of the kings of Arnor, now grass-grown banks and green mounds.",
      S("FRP", "II2", "AppA"),
      details="Men call it Deadmen's Dike, and they fear to tread there. The heirs of Valandil dwelt here after Annúminas fell into ruin; the city was taken by the Witch-king in the year 1974. Even in the Shire it was said that the ruins of Kings' Norbury were covered with grass.",
      quote="Men call it Deadmen's Dike, and they fear to tread there.", state="ruined", alt_names=["Fornost Erain", "Norbury of the Kings", "Kings' Norbury"])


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
    F(s, "ruins-dale-houses", "ruinwall", tile(houses_from_boxes(boxes, keep=0.5)), "Broken grey houses of the ruined town; the text gives only the grey ruins of ancient houses, towers and walls in the valley, so the footprints are invented.", fs, place_id="ruins-dale-grey-ruins", state="ruined", h=3.0)
    rb = scatter(34, lambda: disc_pt(0.46, 0.8), (0.003, 0.008), (1.0, 2.0), avoid=avoid)
    F(s, "ruins-dale-rubble", "ruinblock", tile(rb), "Fallen stones between the houses.", fs, place_id="ruins-dale-grey-ruins", h=0.9)
    tw = []
    for _ in range(6):
        for _t in range(40):
            x, y = disc_pt(0.36, 0.78)
            p = Point(x, y)
            if avoid is None or not p.buffer(0.02).intersects(avoid):
                tw.append(blob(x, y, 0.0105, 8, 0.2))
                break
    F(s, "ruins-dale-tower-stumps", "ruinstump", tile(tw), "Stumps of the towers of Dale, broken off; the text gives no count or height.", fs, place_id="ruins-dale-grey-ruins", h=14)
    wall = ring_pieces(0, 0, 0.5, 0.012, gapfrac=0.1, seg=(15, 45), gap=(8, 20), squash=0.8, wob=0.05, a0=100, a1=330)
    if avoid is not None:
        wall = wall.difference(avoid)
    F(s, "ruins-dale-town-walls", "ruinwall", wall, "Broken town walls on the side away from the river; the text speaks of walls among the ruins and gives no line, so this arc is invented.", fs, place_id="ruins-dale-grey-ruins", h=3.5)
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
    P("ruins-dale-grey-ruins", "Grey ruins of Dale", "ruin", 4, c, "text-derived",
      "The ruined town stands in the valley below the Mountain, in front of which the river loops; drawn on the existing Dale ruins.",
      "The grey ruins of ancient houses, towers and walls in the wide valley below the Lonely Mountain, left by the dragon.",
      S("HDS", "HNH", "HLS"),
      details="This is the town as it stood when the dragon was dead and nothing had yet been built. By the end of the tale Bard had rebuilt the town in Dale, men had gathered to him from the Lake and from South and West, and the valley had been tilled again and become rich.",
      quote="the grey ruins of ancient houses, towers, and walls", state="ruined")


build_dale()


def write():
    doc = {"region": "ruins", "places": PLACES, "features": {"type": "FeatureCollection", "features": FEATS}, "routes": []}
    with open(OUT, "w") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    print("ruins: %d places, %d features -> %s" % (len(PLACES), len(FEATS), OUT.relative_to(ROOT)))


write()
