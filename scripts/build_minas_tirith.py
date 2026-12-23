import json, math, random, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / 'scripts'))
import geo
import numpy as np
import build_terrain as bt
from geo import catmull
from shapely.geometry import Point, Polygon, LineString, MultiLineString, MultiPoint, MultiPolygon, box, mapping, shape
from shapely.ops import unary_union, voronoi_diagram, substring, nearest_points
from shapely import affinity
from shapely.prepared import prep
from shapely.strtree import STRtree

GAZ = ROOT / 'web' / 'data' / 'gazetteer'
OUT = GAZ / 'minas-tirith.json'
C = (1.16369, -3.38114)
K = geo.MAP_M_PER_MILE / geo.M_PER_DEG
rnd = random.Random(2026)

SRC = [{"work": "RK", "ref": "V.1 Minas Tirith"}]
REF = {"work": "Maps", "ref": "Tolkien Gateway: Minas Tirith, seven levels about 100 ft apart; layout reference only", "checked": False}
SRC_REF = SRC + [REF]


def ll(x, y):
    return [round(C[0] + x * K, 5), round(C[1] + y * K, 5)]


def loc(lon, lat):
    return ((lon - C[0]) / K, (lat - C[1]) / K)


def cmap(c, fn):
    if isinstance(c[0], (int, float)):
        return fn(c[0], c[1])
    return [cmap(x, fn) for x in c]


def to_ll_geom(g):
    m = mapping(g)
    return {"type": m["type"], "coordinates": cmap(m["coordinates"], ll)}


def to_local_geom(gj):
    return shape({"type": gj["type"], "coordinates": cmap(gj["coordinates"], lambda a, b: list(loc(a, b)))})


FEATS = []
bt.set_extent()
ELEVATION = np.load(ROOT / "build" / "terrain" / "elevation_z10.npy", mmap_mode="r")
TILTH_MAX_SLOPE = 10.0


def tillable(x, y):
    px, py = bt.px_of(C[0] + x * K, C[1] + y * K)
    i, j = int(py - bt.Y0), int(px - bt.X0)
    rise = math.hypot(float(ELEVATION[i, j + 1]) - float(ELEVATION[i, j - 1]), float(ELEVATION[i + 1, j]) - float(ELEVATION[i - 1, j]))
    return math.degrees(math.atan(rise / (2 * bt.MPX))) <= TILTH_MAX_SLOPE


def F(fid, kind, geom, note, sources=SRC_REF, name=None, positioning="inferred", **extra):
    if geom.is_empty:
        return
    if not geom.is_valid:
        geom = geom.buffer(0)
    props = {"id": fid, "kind": kind, "positioning": positioning, "note": note, "sources": sources}
    if name:
        props["name"] = name
    props.update(extra)
    gjson = to_ll_geom(geom)
    sg = shape(gjson)
    if not sg.is_valid:
        sg = sg.buffer(0)
        if sg.is_empty:
            return
        gjson = {"type": sg.geom_type, "coordinates": json.loads(json.dumps(mapping(sg)["coordinates"]))}
        gjson["coordinates"] = cmap(gjson["coordinates"], lambda a, b: [round(a, 5), round(b, 5)])
    FEATS.append({"type": "Feature", "properties": props, "geometry": gjson})


def tilth(at, *args, **kwargs):
    if tillable(*at):
        F(*args, **kwargs)


def pol(r, a):
    t = math.radians(a)
    return (r * math.cos(t), r * math.sin(t))


def arc(r, a0, a1, step=3.0):
    n = max(2, int(abs(a1 - a0) / step) + 1)
    return [pol(r, a0 + (a1 - a0) * i / (n - 1)) for i in range(n)]


def quad(r0, r1, a0, a1):
    return Polygon([pol(r0, a0), pol(r0, a1), pol(r1, a1), pol(r1, a0)])


def parts(g, kinds=("Polygon",)):
    if g.is_empty:
        return []
    if g.geom_type in kinds:
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for p in g.geoms:
            out += parts(p, kinds)
        return out
    return []


def lines_of(g):
    return parts(g, ("LineString",))


def ml(g):
    ls = [l for l in lines_of(g) if l.length > 0.004]
    if not ls:
        return None
    return ls[0] if len(ls) == 1 else MultiLineString(ls)


R = [None, 0.55, 0.47, 0.39, 0.31, 0.23, 0.15, 0.07]
RS = [None, 0.51, 0.43, 0.35, 0.27, 0.19, 0.095]
GATE_ANG = {1: 0, 2: -45, 3: 45, 4: -45, 5: 45, 6: -45}
CIT_GATE_ANG = -35
GATES = {k: pol(R[k], GATE_ANG[k]) for k in range(1, 7)}
CIT_GATE = pol(R[7], CIT_GATE_ANG)
FEN_GATE = (-0.15, 0.0)
GATEWORD = {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth", 6: "Sixth"}


FOOT_N = [(0.08, 0.70), (-0.12, 0.575), (-0.232, 0.498), (-0.289, 0.370), (-0.299, 0.251), (-0.274, 0.146), (-0.219, 0.071), (-0.165, 0.018)]
FOOT_S = [(0.08, -0.70), (-0.10, -0.585), (-0.236, -0.494), (-0.280, -0.377), (-0.302, -0.246), (-0.270, -0.150), (-0.223, -0.068), (-0.165, -0.018)]
FOOT_PTS = catmull(FOOT_N, 8, closed=False)[:-1] + [(-0.153, 0.0)] + catmull(FOOT_S[::-1], 8, closed=False)[1:]
FOOT = LineString(FOOT_PTS)
EF = Polygon(FOOT_PTS + [(2.0, -0.7), (2.0, 0.7)])
PIER_TIP = 0.48
PIER_W = 0.2


def pw(x):
    return PIER_W * ((PIER_TIP - x) / (PIER_TIP - 0.07)) ** 0.92


px = [0.065 + (PIER_TIP - 0.065) * i / 60 for i in range(61)]
pier_pts_n = [(x, pw(x) if x > 0.07 else pw(0.07)) for x in px]
PIER = Polygon(pier_pts_n + [(x, -y) for x, y in reversed(pier_pts_n)])
PIER = PIER.buffer(0)
DISC = {k: Point(0, 0).buffer(R[k], 64) for k in range(1, 8)}
PROW = box(0.065, -0.1, 0.14, 0.1).intersection(PIER)

TERR = {}
for k in range(1, 7):
    TERR[k] = DISC[k].difference(DISC[k + 1]).intersection(EF).difference(PIER)
TERR[7] = DISC[7]
WIDE_COURT = box(0.47, -0.06, 0.548, 0.06).difference(PIER)


NOTE_CITY = "Schematic layout of Minas Tirith in the text's frame: seven walled levels cut into the east knee of Mindolluin, gates not in a line, the rock pier dividing every circle but the first. Street and building detail is invented to fit the text; reference layouts agree on seven levels."

for k in range(1, 8):
    F(f"mt-terrace-{k}", "area", TERR[k], f"Level {k} of the City, the ground between wall {k} and wall {k + 1 if k < 7 else 'the mountain'}: paved terrace of houses. {NOTE_CITY}" if k < 7 else f"Level 7, the Citadel enclosure behind the seventh wall. {NOTE_CITY}",
      SRC_REF, sub="terrace", lvl=k)

PIER_REST = PIER.difference(PROW)
F("mt-pier-lit", "area", PIER_REST.intersection(box(-1, 0, 3, 1)), "The great pier of rock, 'its edge sharp as a ship-keel', that begins behind the wide court at the Gate and rises to the Citadel level, dividing every circle but the first (RK V.1, line 231). Lit flank. Width and taper are inferred.", SRC_REF, sub="prowlit")
F("mt-pier-shade", "area", PIER_REST.intersection(box(-1, -1, 3, 0)), "The great pier of rock, shadowed flank (RK V.1, line 231). Width and taper are inferred.", SRC_REF, sub="prowshade")
CASTSHADOW = affinity.translate(PIER, 0.035, -0.045).difference(PIER).intersection(EF).difference(DISC[7])
F("mt-pier-castshadow", "area", CASTSHADOW, "Shadow thrown by the rock pier across the lower levels. Drawn for relief only.", SRC, sub="castshadow")
F("mt-prow", "area", PROW, "Top of the rock pier at the Citadel level, crowned by a battlement; the Citadel's prow (RK V.1, line 231).", SRC_REF, sub="prow")
keel = LineString([(0.07, 0), (PIER_TIP, 0)])
F("mt-keel", "cliff", keel, "Keel edge of the pier, facing east like the prow of a ship (RK V.1, line 231).", SRC, sub="keel")
bat = [(x, pw(x)) for x in [0.07 + 0.07 * i / 14 for i in range(15)]]
F("mt-battlement", "wall", LineString([(0.14, -pw(0.14))] + [(x, -pw(x)) for x in [0.14 - 0.07 * i / 14 for i in range(1, 15)]]),
  "Battlement on the pier's southern edge at the Citadel level.", SRC, sub="battlement")
F("mt-battlement-n", "wall", LineString([(0.07, pw(0.07))] + [(x, pw(x)) for x in [0.07 + 0.07 * i / 14 for i in range(1, 15)]] + [(0.14, -pw(0.14))]),
  "Battlement on the pier's northern edge and across the prow end at the Citadel level, from which men could look down on the Gate (RK V.1, line 231).", SRC, sub="battlement")
F("mt-court-wide", "area", WIDE_COURT, "The wide court inside the Great Gate, behind which the pier begins (RK V.1, line 231).", SRC, sub="court", lvl=1)

wall_notes = {1: "First wall, the outermost, with the Great Gate facing east (RK V.1, line 231).",
              7: "Seventh wall enclosing the Citadel (RK V.1, line 231)."}
gap = 0.011
for k in range(1, 8):
    ring = LineString(arc(R[k], -180, 180, 2.0))
    g = ring.intersection(EF) if k < 7 else ring
    if 2 <= k <= 7:
        g = g.difference(PIER.buffer(0.002))
    gate = GATES[k] if k < 7 else CIT_GATE
    g = g.difference(Point(gate).buffer(gap))
    if k == 6:
        g = g.difference(Point(FEN_GATE).buffer(gap))
    geo_ = ml(g)
    F(f"mt-wall-{k}", "wall", geo_, wall_notes.get(k, f"Wall {k}, an arc of the great circles carven by giants that ends against the mountain's face or on the flank of the pier (RK V.1, line 231). The circle is incomplete where the hill falls away to Mindolluin."), SRC_REF, sub="citywall", lvl=k)

for k in range(1, 8):
    by_tone = {}
    for a0 in range(-180, 180, 10):
        tone = int(max(0.0, math.cos(math.radians(a0 + 5 + 45))) * 3.99)
        if tone:
            by_tone.setdefault(tone, []).append(quad(R[k] + 0.001, R[k] + 0.012, a0, a0 + 10))
    for tone, qs in by_tone.items():
        g = unary_union(qs).intersection(EF).difference(PIER.buffer(0.002)).difference(WIDE_COURT)
        gate = GATES[k] if k < 7 else CIT_GATE
        g = g.difference(Point(gate).buffer(0.014))
        if k == 6:
            g = g.difference(Point(FEN_GATE).buffer(0.014))
        F(f"mt-wallshade-{k}-{tone}", "area", g, f"Shaded face of wall {k}, drawn for relief only.", SRC, sub="wallshade", tone=tone, lvl=k)


for k in range(1, 7):
    gx, gy = GATES[k]
    ang = GATE_ANG[k]
    gh = affinity.rotate(box(-0.011, -0.015, 0.011, 0.015), ang, origin=(0, 0)).buffer(0)
    gh = affinity.translate(gh, gx, gy)
    F(f"mt-gatehouse-{k}", "building", gh, f"Gatehouse of the {GATEWORD[k].lower()} gate; gates do not stand in a line, the next alternating half south, half north of the Great Gate (RK V.1, line 231).", SRC, sub="gatehouse", lvl=k)
for s in (1, -1):
    F(f"mt-gatetower-{'n' if s > 0 else 's'}", "tower", box(0.541, s * 0.018 - 0.008, 0.559, s * 0.018 + 0.008), "Flanking tower of the Great Gate.", SRC, sub="gatetower", lvl=1)
gx, gy = CIT_GATE
F("mt-gatehouse-7", "building", affinity.translate(affinity.rotate(box(-0.008, -0.011, 0.008, 0.011), CIT_GATE_ANG, origin=(0, 0)), gx, gy), "Gatehouse of the Citadel, whose entrance faces east (RK V.1, line 231).", SRC, sub="gatehouse", lvl=7)
gx, gy = FEN_GATE
F("mt-gatehouse-fen", "building", box(gx - 0.008, gy - 0.011, gx + 0.008, gy + 0.011), "Gate of Fen Hollen in the rearward wall of the sixth circle (RK V.5, line 1612).", [{"work": "RK", "ref": "V.4 The Siege of Gondor"}], sub="gatehouse", lvl=6)

paved_pts = [(0.62, 0.0), (0.55, 0.0), (0.51, 0.0)] + arc(0.51, 0, -45, 3)[1:] + [pol(0.47, -45)] + arc(0.43, -45, 45, 3) + [pol(0.39, 45)] + arc(0.35, 45, -45, 3) + [pol(0.31, -45)] + arc(0.27, -45, 45, 3) + [pol(0.23, 45)] + arc(0.19, 45, -45, 3) + [pol(0.15, -45), pol(0.095, -45)] + arc(0.095, -45, -35, 2) + [CIT_GATE]
paved = LineString(paved_pts)
tun = paved.intersection(PIER.buffer(0.003))
paved_open = paved.difference(PIER.buffer(0.003))
for i, l in enumerate(lines_of(paved_open)):
    F(f"mt-paved-{i}", "road", l, "The paved way that winds from the Great Gate up through the levels, passing each gate in turn (RK V.1, line 231).", SRC_REF, sub="paved")
for i, l in enumerate(lines_of(tun)):
    F(f"mt-tunnel-{i}", "tunnel", l, "Arched tunnel pierced through the rock pier where the paved way crosses the line of the Great Gate (RK V.1, line 231).", SRC, part="pier-tunnel")

citadel_way = LineString([CIT_GATE, (0.047, -0.022), (0.022, -0.006), (-0.012, 0.006)])
F("mt-citadel-way", "lane", citadel_way, "Way from the Citadel gate across the Court of the Fountain to the White Tower.", SRC, sub="street")
fen_route = LineString([pol(0.07, -35), pol(0.095, -35)] + arc(0.095, -35, -180, 3)[0:] + [(-0.15, 0.0)])
F("mt-fen-hollen-street", "lane", fen_route, "Street round the sixth circle from the Citadel gate, turning westward to the door of Fen Hollen (RK V.4, line 1612).", [{"work": "RK", "ref": "V.4 The Siege of Gondor"}], sub="street")

lane_shapes = {}
blocked_parts = [PIER.buffer(0.006), Point(0, 0).buffer(0.071).buffer(0), paved.buffer(0.007), citadel_way.buffer(0.007), fen_route.buffer(0.006), WIDE_COURT.buffer(0.002)]
for k in range(1, 7):
    for kk in (k, k + 1):
        if kk <= 6:
            blocked_parts.append(Point(GATES[kk]).buffer(0.03))
blocked_parts.append(Point(CIT_GATE).buffer(0.03))

stairs = []
stair_ids = 0
for k in range(2, 7):
    cand = [a for a in (100, 120, 140, 160, 175, -100, -125, -150, -170)]
    rnd.shuffle(cand)
    got = 0
    for a in cand:
        a += rnd.uniform(-5, 5)
        p = Point(pol(R[k], a))
        if not EF.buffer(-0.02).contains(p):
            continue
        if p.distance(Point(GATES[k])) < 0.06 or p.distance(PIER) < 0.04:
            continue
        sl = LineString([pol(R[k] + 0.014, a), pol(R[k] - 0.014, a)])
        stairs.append(sl)
        F(f"mt-stair-{k}-{got}", "stair", sl, f"Stair cutting through wall {k} between level {k - 1} and level {k}.", SRC, part="city-stair", lvl=k)
        blocked_parts.append(sl.buffer(0.005))
        got += 1
        if got >= 3:
            break

BLOCKED = unary_union(blocked_parts)

for k in range(1, 7):
    rs = RS[k]
    ring_st = LineString(arc(rs, -180, 180, 2.0)).intersection(EF.buffer(-0.01)).difference(PIER.buffer(0.001))
    g = ml(ring_st)
    nm = None
    if k == 1:
        sec = LineString(arc(rs, 3, 62, 2.0))
        F("mt-lampwrights-street", "lane", sec, "Lampwrights' Street in the lowest circle, on which the Old Guesthouse of Rath Celerdain stands (RK V.1 and V.2 lines 504 to 510).", SRC, name="Lampwrights' Street", sub="street", lvl=1)
        ring_st = ring_st.difference(sec.buffer(0.0015))
        g = ml(ring_st)
    F(f"mt-street-{k}", "lane", g, f"Street running round level {k}.", SRC, sub="street", lvl=k)
    n = max(6, int(round(2 * math.pi * rs / 0.1)))
    ang0 = rnd.uniform(0, 360 / n)
    angs = sorted(((ang0 + 360 * i / n + rnd.uniform(-6, 6) / 1) + 180) % 360 - 180 for i in range(n))
    lane_shapes[k] = angs
    lanes = [LineString([pol(R[k + 1] + 0.003, a), pol(R[k] - 0.003, a)]) for a in angs]
    lg = unary_union(lanes).intersection(TERR[k].buffer(-0.002)).difference(PIER.buffer(0.004))
    lg = lg.difference(paved.buffer(0.004)).difference(WIDE_COURT)
    F(f"mt-lanes-{k}", "lane", ml(lg), f"Cross lanes of level {k}.", SRC, sub="street", lvl=k)

NAMED = {
    "tower": box(-0.037, 0.005, -0.023, 0.019),
    "hall": box(-0.062, -0.015, -0.028, -0.001),
    "armouries": box(-0.045, 0.031, -0.005, 0.045),
    "messes": box(-0.058, 0.009, -0.046, 0.035),
}
COURT = box(-0.015, -0.03, 0.05, 0.03).intersection(DISC[7].buffer(-0.002))
FOUNT = Point(0.03, 0).buffer(0.0045, 12)
HEAL_B = box(0.008, -0.122, 0.048, -0.106)
HEAL_G = box(0.008, -0.138, 0.048, -0.126)

gl = 22
ga0 = math.radians(gl)
GU = (math.cos(ga0), math.sin(ga0))
GV = (-math.sin(ga0), math.cos(ga0))


def gp(u, v):
    return (u * GU[0] + v * GV[0], u * GU[1] + v * GV[1])


def gbox(u0, u1, v0, v1):
    return Polygon([gp(u0, v0), gp(u1, v0), gp(u1, v1), gp(u0, v1)])


GH_BACK = gbox(0.524, 0.541, -0.018, 0.018)
GH_W1 = gbox(0.514, 0.524, -0.018, -0.010)
GH_W2 = gbox(0.514, 0.524, 0.010, 0.018)
GH_GREEN = gbox(0.514, 0.524, -0.010, 0.010)

F("mt-old-guesthouse", "building", unary_union([GH_BACK, GH_W1, GH_W2]), "The Old Guesthouse of Rath Celerdain in Lampwrights' Street, modelled as a back block with two wings round a greensward (RK V.2, lines 504 to 510).", SRC, name="Old Guesthouse", sub="grand", lvl=1, tone=2)
F("mt-old-guesthouse-green", "garden", GH_GREEN, "Greensward between the wings of the Old Guesthouse.", SRC, sub="greensward", lvl=1)
F("mt-white-tower", "tower", NAMED["tower"], "The White Tower of Ecthelion, fifty fathoms from base to pinnacle, on the Citadel's topmost level (RK V.1, line 231).", SRC, name="White Tower", sub="whitetower", lvl=7)
F("mt-tower-hall", "building", NAMED["hall"], "The Hall of the Tower, throne room of the Kings (RK V.1).", SRC, sub="hall", lvl=7)
F("mt-citadel-armouries", "building", NAMED["armouries"], "Armouries of the Citadel.", SRC, sub="grand", lvl=7, tone=3)
F("mt-citadel-messes", "building", NAMED["messes"], "Messes of the Citadel guard.", SRC, sub="grand", lvl=7, tone=3)
F("mt-court-fountain", "area", COURT, "The High Court and Place of the Fountain, white-paved, before the White Tower (RK V.1, line 231).", SRC, sub="court", lvl=7)
F("mt-fountain-pool", "pool", FOUNT, "Pool of the fountain, beside which the dead White Tree stood (RK V.1).", SRC, sub="pool", lvl=7)
F("mt-healing-house", "building", HEAL_B, "The Houses of Healing, in the sixth circle near its southward wall (RK V.4 and V.7).", SRC, sub="grand", lvl=6, tone=3)
F("mt-healing-garden", "garden", HEAL_G, "Garden of the Houses of Healing, with a view south.", SRC, sub="greensward", lvl=6)

NAMED_BLOCK = unary_union(list(NAMED.values()) + [COURT, FOUNT.buffer(0.004), HEAL_B.buffer(0.004), HEAL_G, GH_BACK.buffer(0.003), GH_W1.buffer(0.003), GH_W2.buffer(0.003), GH_GREEN]).buffer(0.003)
ALL_BLOCK = unary_union([BLOCKED, NAMED_BLOCK])
PB = prep(ALL_BLOCK)

bld_count = 0
for k in range(1, 7):
    allowed = TERR[k].buffer(-0.003)
    pa = prep(allowed)
    rs = RS[k]
    angs = lane_shapes[k]
    bands = [(rs + 0.006, R[k] - 0.007, "out"), (R[k + 1] + 0.007, rs - 0.006, "in")]
    pg = 0.02 + (k - 1) / 5 * 0.48
    for (r0, r1, side) in bands:
        width = r1 - r0
        if width < 0.012:
            continue
        for i in range(len(angs)):
            a_s = angs[i]
            a_e = angs[(i + 1) % len(angs)]
            if a_e <= a_s:
                a_e += 360
            rm = (r0 + r1) / 2
            gd = math.degrees(0.0035 / rm)
            cur = a_s + gd
            end = a_e - gd
            while cur < end:
                L = rnd.uniform(0.022, 0.036)
                da = math.degrees(L / rm)
                if cur + da > end:
                    da = end - cur
                    if math.radians(da) * rm < 0.016:
                        break
                d = min(width, rnd.uniform(0.018, 0.028)) if side == "out" else min(width, rnd.uniform(0.018, 0.028))
                if side == "out":
                    q = quad(r0, r0 + d, cur, cur + da)
                else:
                    q = quad(r1 - d, r1, cur, cur + da)
                step = da + math.degrees(rnd.uniform(0.004, 0.007) / rm)
                cur += step
                cq = q
                if not pa.contains(q):
                    cq = q.intersection(allowed)
                    if cq.is_empty or cq.area < 0.6 * q.area:
                        continue
                if PB.intersects(cq):
                    cq = cq.difference(ALL_BLOCK)
                    if cq.is_empty or cq.area < 0.6 * q.area:
                        continue
                for pp in parts(cq):
                    if pp.area < 0.5 * q.area:
                        continue
                    bld_count += 1
                    sub = "grand" if rnd.random() < pg else "house"
                    F(f"mt-bld-{bld_count:04d}", "building", pp.simplify(0.0003), f"House or hall on level {k}, invented to fill the terrace between the cross lanes.", SRC, sub=sub, lvl=k, tone=rnd.randint(0, 3))

cit_blocks = 0
cur = 45.0
while cur < 315.0:
    L = rnd.uniform(0.022, 0.034)
    da = math.degrees(L / 0.056)
    q = quad(0.046, 0.064, cur, cur + da)
    cur += da + math.degrees(0.005 / 0.056)
    if NAMED_BLOCK.intersects(q) or not DISC[7].buffer(-0.003).contains(q):
        continue
    cit_blocks += 1
    F(f"mt-cit-bld-{cit_blocks:03d}", "building", q, "Building inside the Citadel wall.", SRC, sub="grand", lvl=7, tone=rnd.randint(2, 3))

ring_ctrl = [(-1.50, 3.45), (-0.90, 3.91), (-0.23, 4.34), (0.53, 4.61), (1.34, 4.66), (2.34, 5.18), (3.51, 5.46), (5.57, 6.53), (8.92, 7.84), (9.99, 7.44), (10.10, 6.26), (7.92, 3.13), (6.24, 1.30), (5.58, 0.28), (4.79, -0.52), (4.29, -1.18), (3.63, -1.67), (3.14, -2.13), (2.46, -2.33), (1.88, -2.46), (1.75, -2.51), (1.44, -2.81), (0.96, -3.32), (0.36, -3.50), (-0.27, -3.65), (-0.92, -3.61), (-1.52, -3.40), (-2.06, -3.08), (-2.54, -2.67), (-2.91, -2.17)]
ring_pts = catmull(ring_ctrl, 6, closed=False)
RING = LineString(ring_pts)
print("ring length miles", RING.length, "leagues", RING.length / 3)

EXT_N = catmull([ring_ctrl[0], (-1.12, 2.75), (-0.73, 2.06), (-0.28, 1.42), (-0.05, 0.99), FOOT_PTS[0]], 8, closed=False)
EXT_S = catmull([FOOT_PTS[-1], (-0.58, -1.00), (-1.30, -1.35), (-2.08, -1.75), ring_ctrl[-1]], 8, closed=False)
FOOTLINE_PTS = EXT_N[:-1] + FOOT_PTS + EXT_S[1:]
FOOTLINE = LineString(FOOTLINE_PTS)
WEST = [(-3.59, -2.28), (-3.91, -1.05), (-3.73, 0.60), (-3.19, 2.12), (-2.26, 3.42), (-1.84, 3.78)]
WEST_SMOOTH = catmull([FOOTLINE_PTS[-1]] + WEST + [FOOTLINE_PTS[0]], 10, closed=False)[1:-1]
MOUNT = Polygon(FOOTLINE_PTS + WEST_SMOOTH).buffer(0)
MOUNT_P = prep(MOUNT)
SHOULDER = Polygon([(-0.95, -0.065), (-0.95, 0.065), (-0.30, 0.065), (-0.20, 0.085), (-0.14, 0.085), (-0.14, -0.085), (-0.20, -0.085), (-0.30, -0.065)])
F("mt-mountain", "area", MOUNT, "Lower slopes of Mindolluin, the mountain whose out-thrust knee carries the City (RK V.1, line 231). Extent and outline schematic.", SRC_REF, sub="mountain")
for tone, (r_in, r_out) in {3: (0, 0.15), 2: (0.15, 0.5), 1: (0.5, 1.2)}.items():
    band = MOUNT.intersection(FOOTLINE.buffer(r_out))
    if r_in:
        band = band.difference(FOOTLINE.buffer(r_in))
    F(f"mt-rock-{tone}", "area", band, "Rock of the mountain's foot, darker where the City is cut against it (RK V.1, line 231). Banding schematic.", SRC, sub="rock", tone=tone)
F("mt-shoulder", "area", SHOULDER, "The narrow shoulder joining the Hill of Guard to the mountain mass, rising to the height of the fifth wall (RK V.1, line 247). Width inferred; the text's narrow land under the precipice of Rath Dinen is modelled on the same strip.", SRC, sub="shoulder")
F("mt-face", "cliff", FOOT, "Foot of the mountain against which the City is cut; every circle ends in it, and it curves round the City like a bay (RK V.1, line 231).", SRC, sub="face")
F("mt-precipice", "cliff", LineString([(-0.95, -0.075), (-0.955, -0.03), (-0.945, 0.02), (-0.955, 0.075)]), "Precipice at the western end of the shoulder (RK V.1, line 247).", SRC, sub="precipice")
for s in (1, -1):
    F(f"mt-rampart-{'n' if s > 0 else 's'}", "wall", LineString([(-0.22, s * 0.065), (-0.95, s * 0.065)]), "Great ramparts hedging the shoulder up to the precipice (RK V.1, line 247).", SRC, sub="rampart")


def unit(dx, dy):
    n = math.hypot(dx, dy) or 1.0
    return dx / n, dy / n


def march(line, step, jitter):
    out = []
    d = step * 0.5
    while d < line.length:
        p = line.interpolate(d)
        a = line.interpolate(max(0.0, d - 0.01))
        b = line.interpolate(min(line.length, d + 0.01))
        tx, ty = unit(b.x - a.x, b.y - a.y)
        out.append((p.x, p.y, -ty, tx))
        d += step * rnd.uniform(1 - jitter, 1 + jitter)
    return out


def stroke(x, y, nx, ny, length, bend):
    if not MOUNT_P.contains(Point(x + nx * 0.006, y + ny * 0.006)):
        nx, ny = -nx, -ny
        if not MOUNT_P.contains(Point(x + nx * 0.006, y + ny * 0.006)):
            return None
    ex, ey = x + nx * length + ny * bend, y + ny * length - nx * bend
    return LineString([(x + nx * 0.002, y + ny * 0.002), (ex, ey)])


hach = []
for i, (x, y, nx, ny) in enumerate(march(FOOT, 0.0105, 0.35)):
    if abs(y) < 0.09 and x > -0.36:
        continue
    length = rnd.uniform(0.045, 0.075) if i % 2 == 0 else rnd.uniform(0.02, 0.036)
    h = stroke(x, y, nx, ny, length, rnd.uniform(-0.006, 0.006))
    if h is not None:
        hach.append(h)
for line in (LineString(EXT_N), LineString(EXT_S)):
    for i, (x, y, nx, ny) in enumerate(march(line, 0.034, 0.4)):
        length = rnd.uniform(0.16, 0.42) if i % 2 == 0 else rnd.uniform(0.05, 0.12)
        h = stroke(x, y, nx, ny, length, rnd.uniform(-0.04, 0.04))
        if h is not None:
            hach.append(h)
for s in (1, -1):
    x = -0.32
    while x > -0.94:
        h = LineString([(x, s * 0.067), (x + rnd.uniform(-0.006, 0.006), s * (0.067 + rnd.uniform(0.02, 0.05)))])
        hach.append(h)
        x -= rnd.uniform(0.016, 0.024)
y = -0.07
while y < 0.07:
    hach.append(LineString([(-0.957, y), (-0.957 - rnd.uniform(0.02, 0.05), y + rnd.uniform(-0.008, 0.008))]))
    y += rnd.uniform(0.012, 0.018)
x = 0.09
while x < PIER_TIP + 0.01:
    w = pw(min(x, PIER_TIP))
    for s in (1, -1):
        length = rnd.uniform(0.014, 0.026)
        hach.append(LineString([(x, s * (w + 0.002)), (x + rnd.uniform(0.002, 0.008), s * (w + length))]))
    x += rnd.uniform(0.011, 0.016)
hach = [h.difference(DISC[7]) for h in hach]
hach = [h for h in hach if not h.is_empty and h.geom_type == "LineString" and not h.intersects(PIER.buffer(-0.0005))]
F("mt-hachure", "cliff", MultiLineString(hach), "Cliff hachures along the mountain's foot, the flanks of the shoulder and spurs, and the sides of the rock pier.", SRC, sub="hachure")

descent = LineString([(-0.155, 0), (-0.19, 0.035), (-0.225, 0.01), (-0.245, -0.035), (-0.275, -0.005), (-0.30, 0.0), (-0.72, 0.0)])
F("mt-fen-hollen-descent", "road", descent, "The winding road in many curves from Fen Hollen to the narrow land under Mindolluin's precipice, then straight along Rath Dinen (RK V.4, lines 1612 to 1614).", [{"work": "RK", "ref": "V.4 The Siege of Gondor"}, REF], sub="street")
for s in (1, -1):
    F(f"mt-baluster-{'n' if s > 0 else 's'}", "wall", LineString([(-0.30, s * 0.014), (-0.55, s * 0.014)]), "Many-pillared balusters beside the road (RK V.4, line 1614).", [{"work": "RK", "ref": "V.4 The Siege of Gondor"}], sub="baluster")
for i, hx in enumerate([-0.35, -0.40, -0.45, -0.55]):
    for s in (1, -1):
        if s < 0 and abs(hx + 0.5) < 0.1:
            continue
        F(f"mt-empty-hall-{i}{'n' if s > 0 else 's'}", "building", box(hx - 0.014, s * 0.026 if s > 0 else -0.036, hx + 0.014, 0.036 if s > 0 else -0.026), "Pale empty hall beside Rath Dinen (RK V.4, line 1614).", [{"work": "RK", "ref": "V.4 The Siege of Gondor"}], sub="hall", lvl=0)
F("mt-house-of-stewards", "building", box(-0.515, -0.053, -0.485, -0.037), "House of the Stewards in Rath Dinen, under a great dome (RK V.7).", [{"work": "RK", "ref": "V.7 The Pyre of Denethor"}], sub="grand", lvl=0, tone=3)
dome_i = 0
for hx in [-0.62, -0.68, -0.74, -0.80, -0.85]:
    for s in (1, -1):
        dome_i += 1
        if abs(hx + 0.68) < 0.01 and s < 0:
            continue
        F(f"mt-dome-{dome_i}", "building", Point(hx + rnd.uniform(-0.01, 0.01), s * rnd.uniform(0.03, 0.042)).buffer(0.007, 8), "Domed tomb of a bygone king or lord (RK V.1, line 247).", SRC, sub="dome", lvl=0)

ne = Point(9.99, 7.44)


def ring_pt(p):
    return RING.interpolate(RING.project(Point(p)))


def ring_tangent(pt):
    d = RING.project(pt)
    a = RING.interpolate(max(0, d - 0.05))
    b = RING.interpolate(min(RING.length, d + 0.05))
    return math.degrees(math.atan2(b.y - a.y, b.x - a.x))


def gate_on_ring(fid, p, note, positioning, place_id=None, sources=SRC):
    pt = ring_pt(p)
    ang = ring_tangent(pt)
    gh = affinity.rotate(box(-0.09, -0.04, 0.09, 0.04), ang, origin=(0, 0))
    gh = affinity.translate(gh, pt.x, pt.y)
    extra = {"place_id": place_id} if place_id else {}
    F(fid, "building", gh, note, sources, positioning=positioning, sub="rgatehouse", **extra)
    F(fid + "-mark", "tower", Point(pt.x, pt.y), note, sources, positioning=positioning, sub="gatemark", **extra)
    return pt


gp_ne = gate_on_ring("mt-rammas-gate-ne", (9.99, 7.44), "Guarded gate of the walled causeway from Osgiliath, between embattled towers (RK V.1, line 227).", "text-derived", "gondor-causeway-forts")
gp_n = gate_on_ring("mt-rammas-gate-north", (2.06, 5.03), "Gate of the Rammas Echor where the Anorien road enters (RK V.5).", "inferred", None, [{"work": "RK", "ref": "V.5 The Ride of the Rohirrim"}])
gp_s = gate_on_ring("mt-rammas-gate-south", (-0.66, -3.65), "Gate of the Rammas Echor where the road to the south passes the out-wall. The text names a north-gate but no south gate, so this one is inferred from the road.", "inferred", None, SRC)
gp_g = gate_on_ring("mt-rammas-grimbold-breach", (3.94, 5.59), "Gap in the Rammas Echor where Grimbold's company held the line before the host of Mordor broke in (RK V.5).", "inferred", None, [{"work": "RK", "ref": "V.5 The Ride of the Rohirrim"}])

new_roads = {
    "mt-road-anorien-link": [(0.55, 0.00), (0.82, 0.37), (1.23, 0.86)],
    "mt-road-harlond": [(0.55, 0.00), (0.85, -0.86), (1.27, -1.83), (1.65, -2.37), (2.11, -2.77)],
    "mt-road-south-approach": [(-0.55, -0.48), (-0.12, -0.69), (0.33, -0.62), (0.61, -0.26), (0.57, -0.02)],
}
road_notes = {
    "mt-road-anorien-link": "Road from the Great Gate to the Anorien road, along which the fire-pits and the muster of the Rohirrim lay (RK V.4, V.5).",
    "mt-road-harlond": "Road from the Great Gate south-east to the quays of the Harlond (RK V.1, line 227; V.9).",
    "mt-road-south-approach": "Southern approach by which the South Road reaches the Great Gate under the wall of the City (RK V.4).",
}
road_geoms = {}
for rid, pts in new_roads.items():
    road_geoms[rid] = LineString(pts)
    F(rid, "road", LineString(pts), road_notes[rid], SRC, part="pelennor-road")

hr = road_geoms["mt-road-harlond"]
hx_ = hr.intersection(RING)
if not hx_.is_empty:
    gate_on_ring("mt-rammas-gate-harlond", (hx_.centroid.x, hx_.centroid.y), "Gate by which the road from the City meets the Harlond quays on the Anduin's brink (RK V.1, line 227).", "inferred")

WITHIN = Polygon(list(RING.coords) + list(reversed(FOOTLINE_PTS))).buffer(0)
print("within valid", WITHIN.is_valid, "area sq mi", round(WITHIN.area, 2), WITHIN.geom_type)
WITHIN_P = prep(WITHIN)
F("gondor-rammas-echor-ring", "wall", RING, "Circuit of the Rammas Echor, the out-wall that ran from the mountains' feet round the east and so back again, ten leagues or more, enclosing the Pelennor (RK V.1, line 227). Open at the mountain: it begins and ends against the foot of Mindolluin. Control points follow the text's distances: four leagues from the Great Gate at the north-east, a little over a league at the south-east, on the Anduin's brink.",
  SRC, positioning="text-derived", sub="rammas", place_id="gondor-rammas-echor")


def outward(p):
    pt = ring_pt(p)
    a = math.radians(ring_tangent(pt))
    nx, ny = -math.sin(a), math.cos(a)
    if WITHIN_P.contains(Point(pt.x + nx * 0.05, pt.y + ny * 0.05)):
        nx, ny = -nx, -ny
    return pt, nx, ny


road_kinds = ("road", "lane", "causeway", "track", "path")
existing_roads = []
zone = WITHIN.buffer(1.0)
for fpath in sorted(GAZ.glob("*.json")):
    if fpath == OUT:
        continue
    for f in json.load(open(fpath))["features"]["features"]:
        if f["properties"]["kind"] in road_kinds and f["geometry"]["type"] == "LineString":
            g = to_local_geom(f["geometry"])
            if g.intersects(zone):
                existing_roads.append(g)
ROADS = unary_union(existing_roads + list(road_geoms.values()))
ROADS_IN = ROADS.intersection(WITHIN)
guide_lines = existing_roads + list(road_geoms.values()) + [RING]
guide_tree = STRtree(guide_lines)

cityhalo = Point(0, 0).buffer(0.72)
REGION = WITHIN.buffer(-0.03).difference(cityhalo).difference(MOUNT.buffer(0.02))
REGION_P = prep(REGION)
print("region area", round(REGION.area, 2))

rill_defs = [
    ((1.49, 2.82), (1.55, -2.61)), ((4.34, 4.74), (1.97, -2.49)), ((6.62, 2.29), (2.67, -2.24)),
    ((8.05, 4.55), (3.03, -2.18)), ((4.54, -0.10), (2.35, -2.35)), ((-2.18, -1.74), (1.12, -3.21)), ((1.14, -1.12), (1.68, -2.68)),
]
rills = []
for ri, (a, b) in enumerate(rill_defs):
    n = 40
    ph = rnd.uniform(0, 6.28)
    amp = rnd.uniform(0.08, 0.18)
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    nx, ny = -dy / L, dx / L
    pts = []
    for i in range(n + 1):
        t = i / n
        w = amp * math.sin(t * 9 + ph) * math.sin(math.pi * t) + 0.04 * math.sin(t * 23 + ph * 2)
        pts.append((a[0] + dx * t + nx * w, a[1] + dy * t + ny * w))
    rg = LineString(pts).intersection(WITHIN).difference(cityhalo)
    ls = sorted(lines_of(rg), key=lambda l: -l.length)
    if ls:
        rills.append(ls[0])
        F(f"mt-rill-{ri}", "stream", ls[0], "One of the many rills that ran down across the townlands to the Anduin (RK V.1, line 227).", SRC, part="rill")
RILLS = unary_union(rills)

seeds = []
cell = 0.15
grid = {}


def near(p, d):
    cx, cy = int(p[0] // cell), int(p[1] // cell)
    rr = int(d // cell) + 1
    for i in range(cx - rr, cx + rr + 1):
        for j in range(cy - rr, cy + rr + 1):
            for q in grid.get((i, j), []):
                if math.dist(p, q) < d:
                    return True
    return False


minx, miny, maxx, maxy = REGION.bounds
tries = 0
while tries < 150000 and len(seeds) < 1000:
    tries += 1
    p = (rnd.uniform(minx, maxx), rnd.uniform(miny, maxy))
    if not REGION_P.contains(Point(p)):
        continue
    if near(p, 0.42 + 0.02 * math.hypot(*p)):
        continue
    seeds.append(p)
    grid.setdefault((int(p[0] // cell), int(p[1] // cell)), []).append(p)
print("seeds", len(seeds))

vd = voronoi_diagram(MultiPoint(seeds), envelope=REGION.buffer(2).envelope)
blocks = []
for poly in vd.geoms:
    for pp in parts(poly.intersection(REGION)):
        if pp.area > 0.02:
            blocks.append(pp)
print("blocks", len(blocks))


def block_heading(c):
    idx = guide_tree.query_nearest(Point(c.x, c.y), max_distance=1.0)
    if len(idx):
        line = guide_lines[int(idx[0])]
        d = line.project(Point(c.x, c.y))
        a = line.interpolate(max(0.0, d - 0.03))
        b = line.interpolate(min(line.length, d + 0.03))
        if a.distance(b) > 0.01:
            return math.degrees(math.atan2(b.y - a.y, b.x - a.x)) % 180.0
    return (math.degrees(math.atan2(c.y, c.x)) + rnd.uniform(-10, 10)) % 180.0


headings = [block_heading(b.centroid) for b in blocks]

farm_pts = []
farm_blocks = []
order = list(range(len(blocks)))
rnd.shuffle(order)
safe = WITHIN.buffer(-0.5)
for i in order:
    c = blocks[i].centroid
    if math.hypot(c.x, c.y) < 1.3 or not safe.contains(c):
        continue
    if any(math.dist((c.x, c.y), q) < 0.9 for q in farm_pts):
        continue
    if ROADS_IN.distance(c) < 0.08 or (not RILLS.is_empty and RILLS.distance(c) < 0.1):
        continue
    farm_pts.append((c.x, c.y))
    farm_blocks.append(i)
    if len(farm_pts) >= 36:
        break
print("farms", len(farm_pts))

yards = []
tracks = []
farm_buildings = 0
for n_, (fi, (cx, cy)) in enumerate(zip(farm_blocks, farm_pts)):
    hdg = headings[fi]
    ch, sh_ = math.cos(math.radians(hdg)), math.sin(math.radians(hdg))
    yard = Point(cx, cy).buffer(0.055, 12)
    yards.append(yard)
    tilth((cx, cy), f"mt-farmyard-{n_:02d}", "area", yard, "Farmyard of a homestead of the townlands, with oast and garner, fold and byre (RK V.1, line 227).", SRC, sub="yard")
    specs = [("house", 0.016, 0.009, -0.02, 0.0), ("garner", 0.012, 0.008, 0.016, 0.014), ("oast", 0.007, 0.007, 0.022, -0.016), ("byre", 0.018, 0.008, -0.01, -0.026), ("fold", 0.016, 0.016, 0.0, 0.03)]
    for nm_, w_, h_, ox, oy in specs:
        b = Point(0, 0).buffer(0.0045, 6) if nm_ == "oast" else box(-w_ / 2, -h_ / 2, w_ / 2, h_ / 2)
        b = affinity.translate(affinity.rotate(b, hdg, origin=(0, 0)), cx + ox * ch - oy * sh_, cy + ox * sh_ + oy * ch)
        farm_buildings += 1
        tilth((cx, cy), f"mt-farm-{n_:02d}-{nm_}", "building", b, f"{nm_.capitalize()} of a Pelennor homestead.", SRC, sub="farm", tone=rnd.randint(0, 2))
    if not ROADS_IN.is_empty:
        a, b = nearest_points(Point(cx, cy), ROADS_IN)
        tr = LineString([(cx, cy), (b.x, b.y)])
        if tr.length > 0.02:
            tracks.append(tr)
            tilth((cx, cy), f"mt-farmtrack-{n_:02d}", "track", tr, "Farm track from a homestead to the nearest road.", SRC, part="farmtrack")
TRACKS = unary_union(tracks) if tracks else Point(0, 0).buffer(0)
KEEPOUT = unary_union([ROADS.buffer(0.02), TRACKS.buffer(0.012), RILLS.buffer(0.02)])

orchards = []
orchard_n = 0
for n_, (cx, cy) in enumerate(farm_pts):
    hdg = headings[farm_blocks[n_]]
    ch, sh_ = math.cos(math.radians(hdg)), math.sin(math.radians(hdg))
    placed = 0
    for sgn, side in ((1, 0.145), (-1, 0.145), (1, 0.21), (-1, 0.21)):
        for perp in (0.0, 0.07, -0.07):
            ox, oy = cx + sgn * side * ch - perp * sh_, cy + sgn * side * sh_ + perp * ch
            ob = affinity.translate(affinity.rotate(box(-0.08, -0.055, 0.08, 0.055), hdg, origin=(0, 0)), ox, oy)
            if not REGION_P.contains(ob) or ob.intersects(KEEPOUT) or ob.intersects(yards[n_].buffer(0.01)) or any(ob.intersects(o) for o in orchards):
                continue
            orchards.append(ob)
            orchard_n += 1
            placed += 1
            tilth((ox, oy), f"mt-orchard-{orchard_n:02d}", "garden", ob, "Orchard of the townlands (RK V.1, line 227).", SRC, sub="orchard")
            pts = []
            u = -0.07
            rowi = 0
            while u <= 0.07:
                v = -0.045 + (0.015 if rowi % 2 else 0)
                while v <= 0.045:
                    lu, lv = u + rnd.uniform(-0.004, 0.004), v + rnd.uniform(-0.004, 0.004)
                    pts.append((ox + lu * ch - lv * sh_, oy + lu * sh_ + lv * ch))
                    v += 0.03
                u += 0.03
                rowi += 1
            tilth((ox, oy), f"mt-orchard-trees-{orchard_n:02d}", "garden", MultiPoint(pts), "Trees of an orchard of the townlands.", SRC, sub="orchardtree")
            break
        if placed:
            break

CUT = unary_union([KEEPOUT] + yards + orchards)
CUT_P = prep(CUT)
FIELD_NOTE = "Strip of tilth or pasture in the townlands within the Rammas Echor (RK V.1, line 227). Pattern invented to fit the text."
field_n = 0
for blk, hdg in zip(blocks, headings):
    c = blk.centroid
    rot = affinity.rotate(blk, -hdg, origin=(c.x, c.y))
    bx0, by0, bx1, by1 = rot.bounds
    cut_local = CUT.intersection(blk.buffer(0.05)) if CUT_P.intersects(blk) else None
    y = by0 + rnd.uniform(0, 0.05)
    while y < by1:
        w = rnd.uniform(0.08, 0.14)
        x = bx0 - rnd.uniform(0, 0.2)
        while x < bx1:
            ln = rnd.uniform(0.30, 0.70)
            piece = box(x, y, x + ln, y + w).intersection(rot)
            x += ln
            if piece.is_empty:
                continue
            for pp in parts(piece):
                pp = affinity.rotate(pp, hdg, origin=(c.x, c.y)).buffer(-0.005)
                if cut_local is not None:
                    pp = pp.difference(cut_local)
                for q in parts(pp):
                    if q.area < 0.006:
                        continue
                    field_n += 1
                    tilth((q.centroid.x, q.centroid.y), f"mt-field-{field_n:04d}", "field", q.simplify(0.003), FIELD_NOTE, SRC, sub="field", tone=rnd.randint(0, 3))
        y += w
print("fields", field_n, "orchards", orchard_n, "bld", bld_count, "farm bld", farm_buildings)

bank = substring(RING, RING.project(Point(8.92, 7.84)), RING.project(Point(10.10, 6.26)))
F("mt-frowning-bank", "embankment", bank, "The frowning bank on which the north-eastern Rammas stood above the long flats (RK V.1, line 227).", SRC, part="frowningbank")

q0 = RING.project(Point(2.46, -2.33))
q1 = RING.project(Point(0.96, -3.32))
quay = substring(RING, min(q0, q1), max(q0, q1))
mid = quay.interpolate(0.5, normalized=True)
_, onx, ony = outward((mid.x, mid.y))


def side_offset(line, dist):
    o = line.offset_curve(dist)
    if o.geom_type == "MultiLineString":
        o = max(o.geoms, key=lambda g: g.length)
    return o


off = side_offset(quay, 0.04)
if off.interpolate(0.5, normalized=True).distance(Point(mid.x + onx * 0.04, mid.y + ony * 0.04)) > 0.02:
    off = side_offset(quay, -0.04)
inside = side_offset(quay, 1.25 * 0.04)
if inside.interpolate(0.5, normalized=True).distance(Point(mid.x - onx * 0.05, mid.y - ony * 0.05)) > 0.02:
    inside = side_offset(quay, -1.25 * 0.04)
F("mt-quay", "embankment", off, "Quays and landings of the Harlond where the Rammas stands upon the very brink of the Anduin (RK V.1, line 227).", SRC, part="quay")
piers = []
dist = 0.05
while dist < off.length:
    pt = off.interpolate(dist)
    piers.append(LineString([(pt.x + onx * 0.0, pt.y + ony * 0.0), (pt.x + onx * 0.07, pt.y + ony * 0.07)]))
    dist += 0.15
F("mt-quay-piers", "embankment", MultiLineString(piers), "Landing stages jutting into the Anduin at the Harlond.", SRC, part="quay")
for whn in range(1, 7):
    pt = inside.interpolate(min(inside.length, inside.length * (0.12 + 0.15 * (whn - 1))))
    ang = ring_tangent(Point(pt.x, pt.y))
    b = affinity.translate(affinity.rotate(box(-0.022, -0.008, 0.022, 0.008), ang, origin=(0, 0)), pt.x, pt.y)
    F(f"mt-warehouse-{whn}", "building", b, "Warehouse of the Harlond haven.", SRC, sub="farm", tone=1)


def ground(k):
    return 3 + 35 * (k - 1)


def shoulder_top(x):
    return max(0, round(ground(5) - max(0, (-0.55 - x) / 0.15) * 103))


def lift(props, x):
    sub, lvl, tone = props.get("sub"), props.get("lvl", 0), props.get("tone", 0)
    base = ground(lvl) if lvl else 0
    if sub == "terrace":
        return 0, base, "citypave"
    if sub in ("prowlit", "prowshade", "prow"):
        return 0, ground(7), "rock"
    if sub == "court":
        return base, base + 0.5, "whitemarble"
    if sub == "greensward":
        return base, base + 0.8, "turf"
    if sub == "pool":
        return base, base + 1.2, "water"
    if sub == "house":
        return base, base + 6 + tone, "cityhouse"
    if sub == "grand":
        return base, base + 9 + tone, "whitemarble"
    if sub in ("hall", "dome") and not lvl:
        base = shoulder_top(x)
        return base, base + (10 if sub == "hall" else 9), "gondorstone"
    if sub == "hall":
        return base, base + 16, "whitemarble"
    if sub == "gatehouse":
        return base, base + (16 if lvl == 1 else 13), "gondorstone"
    if sub == "gatetower":
        return base, base + 26, "gondorstone"
    if sub == "whitetower":
        return base, base + 62, "whitemarble"
    return None


for feature in FEATS:
    props = feature["properties"]
    lifted = lift(props, to_local_geom(feature["geometry"]).centroid.x) if feature["geometry"]["type"].endswith("Polygon") else None
    if lifted:
        eb, eh, props["mat"] = lifted
        if eb:
            props["eb"] = eb
        props["eh"] = eh


def mass(fid, kind, geom, eb, eh, mat, note):
    F(fid, kind, geom, note, SRC, sub="mass", mat=mat, eh=eh, **({"eb": eb} if eb else {}))


for k in range(1, 8):
    line = LineString(arc(R[k], -180, 180, 2.0))
    line = line if k == 7 else line.intersection(EF)
    line = line.difference(PIER.buffer(0.002)) if k > 1 else line
    line = line.difference(Point(GATES[k] if k < 7 else CIT_GATE).buffer(gap))
    if k == 6:
        line = line.difference(Point(FEN_GATE).buffer(gap))
    note = "The main wall, its outward face 'like to the Tower of Orthanc, hard and dark and smooth' (RK V.4). Height above the ground inside is invented." if k == 1 else f"Wall {k} standing above the level below. Height above the ground inside is invented."
    mass(f"mt-mass-wall-{k}", "wall", line.buffer(0.006 if k == 1 else 0.004, cap_style=2), 0, ground(k) + (15 if k == 1 else 8), "orthanc" if k == 1 else "gondorstone", note)
    if k < 7:
        way = paved.buffer(0.004, cap_style=2).intersection(TERR[k])
        mass(f"mt-mass-way-{k}", "area", way, ground(k), ground(k) + 0.8, "paveochre", f"The paved way across level {k}, climbing from gate to gate (RK V.1).")
mass("mt-mass-prow-battlement", "wall", PROW.boundary.buffer(0.002).intersection(PIER).difference(DISC[7]), ground(7), ground(7) + 3, "gondorstone", "Battlement that crowns the bastion at the level of the topmost circle (RK V.1).")
RIDGE = unary_union([SHOULDER, box(-1.02, -0.065, -0.9, 0.065)]).difference(DISC[6])
mass("mt-mass-shoulder", "ridge", RIDGE, 0, ground(5), "rock", "The narrow shoulder joining the Hill of Guard to the mountain at the height of the fifth wall (RK V.1). Form and width are invented.")
mass("mt-mass-rath-dinen", "road", descent.buffer(0.005).intersection(RIDGE), ground(5), ground(5) + 0.8, "pavegrey", "The winding road down from Fen Hollen, then Rath Dínen between its halls (RK V.4).")
for s in (1, -1):
    for i in range(6):
        x = -0.3 - 0.1 * i
        top = shoulder_top(x - 0.05)
        mass(f"mt-mass-rampart-{'n' if s > 0 else 's'}{i + 1}", "wall", box(x - 0.1, s * 0.063 - 0.003, x, s * 0.063 + 0.003), top, top + 6, "gondorstone", "Great ramparts hedging the shoulder up to the precipice (RK V.1).")
TOWER = NAMED["tower"]
for i, (scale, low, high) in enumerate(((0.82, 62, 72), (0.6, 72, 79), (0.38, 79, 86), (0.16, 86, 91.4))):
    mass(f"mt-mass-tower-{i + 1}", "tower", affinity.scale(TOWER, scale, scale), ground(7) + low, ground(7) + high, "whitemarble", "Stage of the White Tower, fifty fathoms from its base to the pinnacle, a thousand feet above the plain (RK V.1). The stages are invented.")
HALL = NAMED["hall"]
for i in range(3):
    mass(f"mt-mass-hall-roof-{i + 1}", "building", affinity.scale(HALL, 1.02, 0.95 - 0.3 * i), ground(7) + 16 + 2.5 * i, ground(7) + 18.5 + 2.5 * i, "gondorroof", "Roof of the Hall of the Tower. Its form is invented.")

doc = {"region": "minas-tirith", "places": [], "features": {"type": "FeatureCollection", "features": FEATS}, "routes": []}
with open(OUT, "w") as fh:
    json.dump(doc, fh, separators=(",", ":"))
print("features written", len(FEATS), "bytes", OUT.stat().st_size)
