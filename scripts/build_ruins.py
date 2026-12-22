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
