from sitekit import *

BOOKS = {
    "I1": ("FR", "I.1 A Long-expected Party"),
    "I9": ("FR", "I.9 At the Sign of the Prancing Pony"),
    "II1": ("FR", "II.1 Many Meetings"),
    "II7": ("FR", "II.7 The Mirror of Galadriel"),
    "III7": ("TT", "III.7 Helm's Deep"),
    "IV8": ("TT", "IV.8 The Stairs of Cirith Ungol"),
    "V9": ("RK", "V.9 The Last Debate"),
    "VI1": ("RK", "VI.1 The Tower of Cirith Ungol"),
    "HRH": ("H", "XVIII The Return Journey"),
    "HLT": ("H", "X A Warm Welcome"),
}
CH.update(BOOKS)


class Town:
    def __init__(self, key, centre, place_id, refs):
        self.key, self.site, self.place_id, self.refs = key, Site(centre), place_id, S(*refs)
        self.bins = {}

    def add(self, part, mat, eb, eh, *geoms, kind="building", lane=0):
        self.bins.setdefault((part, mat, round(eb, 1), round(eh, 1), kind, lane), []).extend(g for g in geoms if g is not None and not g.is_empty)

    def flat(self, part, mat, *geoms):
        self.add(part, mat, 0, 0, *geoms, kind="area")

    def house(self, part, cx, cy, w, d, ang, wall, roof, wallmat, roofmat, base=0, hipped=False, slices=3):
        self.add(part, wallmat, base, base + wall, rect(cx, cy, w, d, ang))
        for i in range(slices):
            f = i / slices
            wr = w * 1.06 * (1 - 0.55 * f if hipped else 1)
            self.add(part, roofmat, base + wall + roof * f, base + wall + roof * (i + 1) / slices, rect(cx, cy, wr, d * 1.12 * (1 - 0.9 * f), ang))

    def tower(self, part, cx, cy, r, wall, roof, wallmat, roofmat, base=0, sides=8, slices=4):
        self.add(part, wallmat, base, base + wall, ngon(cx, cy, r, sides), kind="tower")
        for i in range(slices):
            f = i / slices
            self.add(part, roofmat, base + wall + roof * f, base + wall + roof * (i + 1) / slices, ngon(cx, cy, r * 1.12 * (1 - f), sides), kind="tower")

    def wall(self, part, mat, line, t, h, base=0, step=0.03, avoid=None, kind="wall"):
        for i, piece in enumerate(pieces_of(line, step)):
            g = piece.buffer(t / 2, cap_style=2)
            self.add(part, mat, base, base + h, g.difference(avoid) if avoid is not None else g, kind=kind, lane=i % 2)

    def tree(self, part, cx, cy, r, h, bark, leaf, crown=0.35):
        self.add(part, bark, 0, h * crown, ngon(cx, cy, r * 0.16, 6), kind="wood")
        for f0, f1, k in ((crown, 0.6, 0.85), (0.6, 0.82, 1.0), (0.82, 1.0, 0.55)):
            self.add(part, leaf, h * f0, h * f1, ngon(cx, cy, r * k, 9), kind="wood")

    def emit(self, notes, state="standing"):
        seq = {}
        for (part, mat, eb, eh, kind, _), geoms in sorted(self.bins.items()):
            seq[part] = seq.get(part, 0) + 1
            note, positioning = notes[part]
            extra = {"mat": mat}
            if eb:
                extra["eb"] = eb
            if eh:
                extra["eh"] = eh
            F(self.site, "town-%s-%s-%d" % (self.key, part, seq[part]), "site", tile(geoms), note, self.refs, place_id=self.place_id,
              state=state, h=False, positioning=positioning, kind=kind, extra=extra)


def ngon(cx, cy, r, n, a0=22.5):
    return Polygon([(cx + r * math.cos(math.radians(a0 + 360 * i / n)), cy + r * math.sin(math.radians(a0 + 360 * i / n))) for i in range(n)])


def ellipse(cx, cy, a, b, a0=0, a1=360, n=72):
    return LineString([(cx + a * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + b * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)])


def pieces_of(line, step):
    lines = line.geoms if hasattr(line, "geoms") else [line]
    for ln in lines:
        n = max(1, round(ln.length / step))
        for i in range(n):
            yield substring(ln, max(0, ln.length * i / n - 0.0008), min(ln.length, ln.length * (i + 1) / n + 0.0008))


def on_ring(line, n, off=0.0):
    return [line.interpolate((i + off) / n, normalized=True).coords[0] for i in range(n)]


def plots(n, area, avoid, wr, dr, angle, gap=0.004, tries=60):
    x0, y0, x1, y1 = area.bounds
    out, taken = [], []
    for _ in range(n * tries):
        if len(out) == n:
            break
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        w, d = rnd.uniform(*wr), rnd.uniform(*dr)
        a = angle(x, y) + rnd.uniform(-7, 7)
        b = rect(x, y, w + gap, d + gap, a)
        if not area.contains(b) or (avoid is not None and b.intersects(avoid)) or any(b.intersects(o) for o in taken):
            continue
        taken.append(b)
        out.append((x, y, w, d, a))
    return out


def along(line, off=0):
    return lambda x, y: tangent_at(line, line.project(Point(x, y))) + off


def facing(cx=0, cy=0):
    return lambda x, y: math.degrees(math.atan2(y - cy, x - cx)) + 90


INVENTED = "inferred"
TEXT = "text-derived"


def build_dale():
    t = Town("dale", at("wild-dale-ruins"), "wild-dale-ruins", ("II1", "HRH", "AppB"))
    a, b = 0.5, 0.4
    ring = ellipse(0, 0, a, b)
    inside = Polygon(ring.coords)
    streets = [LineString([(0, -b), (0.02, -0.2), (0, 0), (-0.03, 0.2), (0, b)]), LineString([(-a, 0), (-0.2, 0.03), (0, 0), (0.24, -0.03), (a, 0)]),
               ellipse(0, 0, 0.3, 0.235)]
    canals = [LineString(chaikin([(-0.4, 0.25), (-0.2, 0.12), (-0.13, -0.09), (0.02, -0.12), (0.17, -0.1), (0.36, -0.29)], 2)),
              LineString(chaikin([(-0.2, 0.12), (0.05, 0.12), (0.18, 0.1), (0.17, -0.1)], 2))]
    square = ngon(0, 0, 0.065, 8)
    canal = unary_union([c.buffer(0.008, cap_style=2) for c in canals]).intersection(inside)
    pools = [ngon(0.17, 0.105, 0.024, 12), ngon(-0.19, 0.115, 0.024, 12), ngon(-0.13, -0.09, 0.018, 12), ngon(0.19, -0.115, 0.02, 12)]
    for st in streets:
        for i, piece in enumerate(pieces_of(st, 0.022)):
            t.flat("paving", ("pavered", "paveochre", "paveblue", "pavegrey")[i % 4], piece.buffer(0.008, cap_style=2).difference(square))
    for i in range(4):
        t.flat("paving", ("paveochre", "pavered", "pavegrey", "paveblue")[i], ngon(0, 0, 0.065 - 0.012 * i, 8).difference(ngon(0, 0, 0.053 - 0.012 * i, 8)))
    t.flat("water", "water", canal.difference(unary_union([s.buffer(0.009) for s in streets])), *pools)
    t.add("water", "dalestone", 0, 1.2, ngon(0, 0, 0.017, 12).difference(ngon(0, 0, 0.013, 12)))
    t.flat("water", "water", ngon(0, 0, 0.013, 12))
    t.add("water", "dalestone", 0, 5, ngon(0, 0, 0.003, 6))
    hall = (0.075, 0.065)
    t.house("hall", *hall, 0.07, 0.034, 0, 11, 9, "dalestone", "daleroof", slices=5)
    t.house("hall", hall[0] + 0.04, hall[1] + 0.002, 0.02, 0.05, 0, 9, 6, "dalestone", "daleroof", hipped=True)
    bell = (-0.05, -0.055)
    t.tower("belltower", *bell, 0.0085, 32, 9, "dalestone", "gold", sides=8)
    avoid = unary_union([s.buffer(0.011) for s in streets] + [canal.buffer(0.004), square.buffer(0.004), rect(*hall, 0.12, 0.065), Point(*bell).buffer(0.014), ring.buffer(0.02)] + [p.buffer(0.005) for p in pools])
    for x, y, w, d, ang in plots(150, inside, avoid, (0.018, 0.03), (0.012, 0.018), facing()):
        t.house("houses", x, y, w, d, ang, rnd.choice((5, 7, 8)), 4.5, "dalestone", "daleroof")
    gates = [(0, -b), (a, 0), (-a, 0), (0, b)]
    gap = unary_union([Point(*g).buffer(0.014) for g in gates])
    t.wall("walls", "dalestone", ring, 0.007, 9, avoid=gap)
    for gx, gy in gates:
        ux, uy = (1, 0) if gx == 0 else (0, 1)
        for k in (-1, 1):
            t.tower("walls", gx + ux * k * 0.017, gy + uy * k * 0.017, 0.008, 15, 6, "dalestone", "daleroof")
        t.add("walls", "dalestone", 6, 12, rect(gx, gy, 0.03 if gx == 0 else 0.008, 0.008 if gx == 0 else 0.03))
    for x, y in on_ring(ring, 12, 0.5):
        t.tower("walls", x, y, 0.0085, 14, 6, "dalestone", "daleroof")
    t.emit({
        "paving": ("Streets paved in stones of many colours. The text gives the paving; the street plan and the colours are invented.", TEXT),
        "water": ("Waterways, pools and a fountain of the new Dale. The text gives them in general words; their places are invented.", TEXT),
        "hall": ("Hall of the King in Dale, for Brand son of Bain. The text names the kings but no hall, so the building is invented.", INVENTED),
        "belltower": ("Bell tower with a gilded roof. Bard thought of a Dale rebuilt and filled with golden bells; the text does not say that they were hung, so the tower is a guess.", INVENTED),
        "houses": ("Stone houses of the rebuilt town. The text says that Dale was rebuilt and that its people build well in stone; the count, plan and tiled roofs are invented.", INVENTED),
        "walls": ("Town wall with towers and gates. The old town had towers and walls; that the new town has them, and their line, is a guess.", INVENTED),
    }, state="rebuilt")


def build_new_lake_town():
    c = at("wild-lake-town-new")
    t = Town("laketown", c, "wild-lake-town-new", ("HRH", "HLS", "HLT"))
    deck = box(-0.05, -0.2, 0.33, 0.2)
    pool = box(0.1, -0.05, 0.2, 0.05)
    lanes = unary_union([box(0.02, -0.2, 0.034, 0.2), box(0.262, -0.2, 0.276, 0.2), box(-0.05, 0.105, 0.33, 0.119), box(-0.05, -0.119, 0.33, -0.105)])
    bridges = [box(x0, y - 0.006, x1, y + 0.006) for x0, x1 in ((0.018, 0.036), (0.26, 0.278)) for y in (0, 0.16, -0.16)]
    bridges += [box(x - 0.006, y0, x + 0.006, y1) for y0, y1 in ((0.103, 0.121), (-0.121, -0.103)) for x in (-0.01, 0.15, 0.3)]
    floor = deck.difference(pool).difference(lanes)
    pier = box(-0.21, -0.009, -0.05, 0.009)
    t.add("decks", "laketimber", 0, 2.5, *(floor.geoms if hasattr(floor, "geoms") else [floor]), kind="bridge")
    t.add("decks", "laketimber", 0, 2.5, pier, *bridges, kind="bridge")
    for x in (0.0, 0.08, 0.16, 0.24, 0.3):
        for y0, y1 in ((0.2, 0.235), (-0.235, -0.2)):
            t.add("decks", "laketimber", 0, 2, box(x - 0.004, y0, x + 0.004, y1), kind="bridge")
    posts = on_ring(deck.exterior, 90) + on_ring(pool.exterior, 28) + [(x, y) for x in [-0.2 + 0.02 * i for i in range(8)] for y in (-0.01, 0.01)]
    t.add("piles", "lakeroof", 0, 4, *[ngon(x, y, 0.0016, 6) for x, y in posts], kind="bridge")
    t.house("hall", 0.15, 0.076, 0.075, 0.034, 0, 8, 9, "laketimber", "lakeroof", base=2.5, slices=5)
    for y in (-0.017, 0.017):
        t.tower("gate", -0.045, y, 0.006, 9, 4, "laketimber", "lakeroof", base=2.5, sides=4)
    avoid = unary_union([pool.buffer(0.013), lanes.buffer(0.003), rect(0.15, 0.076, 0.085, 0.05), box(-0.06, -0.012, 0.1, 0.012), box(0.2, -0.008, 0.33, 0.008), box(0.145, -0.2, 0.155, -0.05), box(0.145, 0.1, 0.155, 0.2), Point(-0.045, 0).buffer(0.028)])
    for x, y, w, d, ang in plots(120, deck.buffer(-0.004), avoid, (0.016, 0.026), (0.011, 0.016), lambda x, y: 90 * rnd.randint(0, 1)):
        t.house("houses", x, y, w, d, ang, rnd.choice((4, 5.5, 7)), 4.5, "laketimber", "lakeroof", base=2.5)
    for x, y in ((-0.235, 0.045), (-0.25, -0.04), (-0.27, 0.0), (-0.24, 0.09)):
        t.house("houses", x, y, 0.016, 0.011, rnd.uniform(0, 90), 3, 3, "laketimber", "lakeroof")
    t.emit({
        "decks": ("Timber decks and water lanes of the new Lake-town. The text says that it was planned anew, larger and fairer, higher up the shore; the plan is invented after the old town on its bridges.", TEXT),
        "piles": ("Piles that carry the town over the water, after the building of the old town.", INVENTED),
        "hall": ("Great house on the market-pool, invented after the old town.", INVENTED),
        "gate": ("Gate at the landward end of the town, invented after the old town.", INVENTED),
        "houses": ("Timber houses on the decks and a few huts on the shore. Their count and places are invented.", INVENTED),
    })


def build_edoras():
    c = at("rohan-edoras-meduseld")
    t = Town("edoras", c, "rohan-edoras", ("III6", "V3", "VI6"))
    s = t.site
    g = lambda k: frame_geom(s, GEOMS[k])
    wall, dike, fence, street = g("rohan-edoras-wall"), g("rohan-edoras-dike"), g("tt3-edoras-thorn-fence"), g("rohan-edoras-street")
    stream, stair = g("tt3-edoras-street-stream"), g("tt3-meduseld-stair")
    gate = Point(0.134, -0.025)
    gap = gate.buffer(0.014)
    inside = Polygon(wall.coords)
    t.wall("wall", "rohanstone", wall, 0.007, 7, avoid=gap)
    t.wall("dike", "earth", dike, 0.012, 2, avoid=gate.buffer(0.06), kind="dike")
    t.wall("fence", "hedge", fence, 0.004, 2.5, avoid=gate.buffer(0.012), kind="hedge")
    for k in (-1, 1):
        t.add("wall", "rohanstone", 0, 10, rect(0.134, -0.025 + 0.015 * k, 0.011, 0.01), kind="tower")
    t.add("wall", "timber", 0, 6, rect(0.1345, -0.025, 0.003, 0.02), kind="wall")
    terrace = rect(0, 0.004, 0.056, 0.102)
    t.add("terrace", "turf", 0, 4, terrace, kind="earthwork")
    t.add("hall", "rohanstone", 4, 5.5, rect(0, 0, 0.036, 0.074))
    t.add("hall", "timber", 5.5, 13, rect(0, 0, 0.028, 0.064))
    for i in range(6):
        t.add("hall", "goldthatch", 13 + 2 * i, 15 + 2 * i, rect(0, 0, 0.034 * (1 - 0.16 * i), 0.072))
    t.add("hall", "gold", 5.5, 13, *[rect(x, 0.0352, 0.0022, 0.0022) for x in (-0.012, -0.0045, 0.0045, 0.012)])
    mounds = [Point(*p).buffer(0.02) for p in ((0.092, 0.131),)]
    avoid = unary_union([street.buffer(0.012), stream.buffer(0.006), stair.buffer(0.01), terrace.buffer(0.006), wall.buffer(0.011), Point(0.016, 0.094).buffer(0.014)] + mounds)
    for x, y, w, d, ang in plots(95, inside, avoid, (0.014, 0.025), (0.009, 0.0125), facing()):
        t.house("houses", x, y, w, d, ang, rnd.choice((2.8, 3.6)), 4.8, "timber", "thatch")
    t.emit({
        "wall": ("The mighty wall of Edoras with its gate; the height and the stone are invented.", TEXT),
        "dike": ("The dike outside the wall; its size is invented.", TEXT),
        "fence": ("The thorny fence of Edoras.", TEXT),
        "terrace": ("The green terrace that carries Meduseld.", TEXT),
        "hall": ("Meduseld, the great hall of Men, with a gold thatch and golden door-posts. The text gives the thatch, the posts and the stone terrace before the doors; the measures are invented.", TEXT),
        "houses": ("Houses of Edoras. The text gives only their roofs within the wall, so the timber walls, the thatch, the count and the places are invented for a people of timber halls.", INVENTED),
    })


def build_hornburg():
    c = at("rohan-hornburg")
    t = Town("hornburg", c, "rohan-hornburg", ("III7",))
    s = t.site
    g = lambda k: frame_geom(s, GEOMS[k])
    rock, burg, deep = g("tt3-hornrock-outline"), g("rohan-hornburg-outline"), g("rohan-deeping-wall")
    old = Site((-1.7665, -2.1207))
    loc = lambda x, y: s.loc(*old.fwd(x, y))
    base = 14
    t.add("rock", "rock", 0, base * 0.6, rock, kind="land")
    t.add("rock", "rock", base * 0.6, base, rock.buffer(-0.004).union(burg), kind="land")
    gate = Point(*loc(0.247, 0.14))
    rear = Point(*loc(0.16, 0.115))
    court = burg.difference(burg.buffer(-0.007))
    t.add("burg", "rohanstone", base, base + 13, court.difference(unary_union([gate.buffer(0.007), rear.buffer(0.004)])), kind="wall")
    t.add("burg", "rohanstone", base + 7, base + 13, court.intersection(gate.buffer(0.0075)), kind="wall")
    tx, ty = loc(0.214, 0.145)
    inner = ngon(tx - 0.002, ty, 0.026, 8).intersection(burg.buffer(-0.007))
    t.add("burg", "rohanstone", base, base + 9, inner.difference(inner.buffer(-0.004)).difference(rect(tx, ty - 0.026, 0.01, 0.012)), kind="wall")
    t.add("tower", "rohanstone", base, base + 34, ngon(tx, ty, 0.0125, 12), kind="tower")
    t.add("tower", "rohanstone", base + 34, base + 38, ngon(tx, ty, 0.0145, 12), kind="tower")
    for x, y, w, d, ang in plots(5, burg.buffer(-0.009), inner.buffer(0.003), (0.012, 0.018), (0.007, 0.009), lambda x, y: 90 * rnd.randint(0, 1)):
        t.house("burg", x, y, w, d, ang, 4, 3.5, "rohanstone", "timber", base=base)
    line = deep.difference(rock.buffer(0.001))
    t.wall("deepingwall", "rohanstone", line, 0.007, 6.1, step=0.02)
    for side in (-0.003, 0.003):
        t.wall("deepingwall", "rohanstone", line.parallel_offset(abs(side), "left" if side > 0 else "right"), 0.001, 1.8, base=6.1, step=0.02)
    wx, wy = loc(0.26, 0.023)
    t.add("deepingwall", "rohanstone", 0, 11, ngon(wx, wy, 0.0085, 8), kind="tower")
    ramp = g("tt3-hornburg-ramp")
    pcs = list(pieces_of(ramp, 0.012))
    near_first = Point(pcs[0].coords[0]).distance(gate) < Point(pcs[-1].coords[-1]).distance(gate)
    for i, p in enumerate(pcs if near_first else pcs[::-1]):
        t.add("ramp", "rock", 0, max(1, base * (1 - (i + 0.5) / len(pcs))), p.buffer(0.004, cap_style=2), kind="causeway")
    dl = g("rohan-helms-dike")
    road = g("tt3-helms-road").union(g("rohan-deeping-stream"))
    t.wall("dike", "earth", dl, 0.018, 5, step=0.03, avoid=road.buffer(0.012), kind="dike")
    t.emit({
        "rock": ("The Hornrock, the heel of rock on which the Hornburg stands. The text gives no height.", TEXT),
        "burg": ("High walls of ancient stone round the inner and outer courts of the Hornburg; the heights and the small roofs are invented.", TEXT),
        "tower": ("The lofty tower within the walls of the Hornburg; its height is invented.", TEXT),
        "deepingwall": ("The Deeping Wall, twenty feet high and broad enough for four men abreast, with its parapet and the tower on the wall. The tower height is invented.", TEXT),
        "ramp": ("The ramp from the causeway to the great gate of the Hornburg.", TEXT),
        "dike": ("The rampart of Helm's Dike across the coomb, with the openings of the road and the stream; its height is invented.", TEXT),
    })


def build_orthanc():
    t = Town("orthanc", at("rohan-orthanc"), "rohan-orthanc", ("III8", "III10"))
    piers = [(dx, dy) for dx in (-0.0125, 0.0125) for dy in (-0.0125, 0.0125)]
    t.add("rock", "orthanc", 0, 112, *[ngon(x, y, 0.0165, 7, 10 + 20 * i) for i, (x, y) in enumerate(piers)], kind="tower")
    t.add("rock", "orthanc", 0, 152, *[ngon(x * 0.92, y * 0.92, 0.0145, 7, 10 + 20 * i) for i, (x, y) in enumerate(piers)], kind="tower")
    for i in range(6):
        k, r = 0.95 + 0.075 * i, 0.0105 * (1 - 0.165 * i)
        t.add("horns", "orthanc", 152 + 4.5 * i, 156.5 + 4.5 * i, *[ngon(x * k, y * k, r, 5, 45 * j) for j, (x, y) in enumerate(piers)], kind="tower")
    t.emit({
        "rock": ("Orthanc, four many-sided piers of black rock welded into one. The floor between the horns is five hundred feet above the plain, as the text says; the width is invented.", TEXT),
        "horns": ("The four horns of Orthanc about the narrow floor at the top; their height is invented.", TEXT),
    })


def build_bree():
    c = (-3.596, 0.299)
    t = Town("bree", c, "eriador-bree-hill", ("I9",))
    s = t.site
    g = lambda k: frame_geom(s, GEOMS[k])
    hedge, inn, dike = g("eriador-bree-hedge"), g("fr1-bree-inn-building"), g("eriador-bree-dike")
    road = LineString(chaikin([(-0.82, -0.08), (-0.68, -0.12), (-0.3, -0.33), (0.1, -0.5), (0.444, -0.63), (0.62, -0.66), (0.72, -1.05)], 1))
    lanes = [LineString(chaikin(p, 2)) for p in ([(-0.4, -0.28), (-0.35, 0.1), (-0.1, 0.45)], [(0.0, -0.46), (-0.02, -0.1), (0.15, 0.1)], [(0.3, -0.38), (0.25, -0.15), (0.38, 0.03)])]
    for ln in lanes:
        t.flat("lanes", "paveochre", ln.buffer(0.006))
    gates = unary_union([Point(-0.7, -0.09).buffer(0.035), Point(0.58, -0.6).buffer(0.04)])
    t.wall("hedge", "hedge", hedge, 0.011, 3.5, step=0.04, avoid=gates, kind="hedge")
    t.flat("dike", "earth", dike.buffer(0.012).difference(gates.buffer(0.02)))
    t.add("inn", "breestone", 0, 9, inn)
    for i in range(3):
        t.add("inn", "breeroof", 9 + 1.8 * i, 10.8 + 1.8 * i, inn.buffer(-0.002 - 0.0065 * i, join_style=2))
    hill = Polygon(hedge.coords).buffer(-0.03)
    above = Polygon([(-0.75, 0.0), *[(x, y + 0.03) for x, y in road.coords if y > -0.62], (0.62, -0.56), (0.62, 0.0), (0.3, 0.42), (-0.3, 0.62), (-0.7, 0.35)]).intersection(hill)
    below = hill.difference(above).intersection(box(-0.8, -0.65, 0.5, -0.1))
    avoid = unary_union([road.buffer(0.022), inn.buffer(0.012), hedge.buffer(0.02)] + [l.buffer(0.012) for l in lanes])
    for x, y, w, d, ang in plots(88, above, avoid, (0.018, 0.026), (0.011, 0.014), along(road)):
        t.house("houses", x, y, w, d, ang, rnd.choice((4, 5.5)), 4, "breestone", "breeroof")
    for x, y, w, d, ang in plots(12, below, avoid, (0.018, 0.026), (0.011, 0.014), along(road)):
        t.house("houses", x, y, w, d, ang, rnd.choice((4, 5.5)), 4, "breestone", "breeroof")
    upper = box(0.05, 0.12, 0.58, 0.75).intersection(hill)
    for x, y, w, d, ang in plots(26, upper, avoid, (0.015, 0.022), (0.009, 0.011), facing(0.6, 0.314)):
        t.house("holes", x, y, w, d, ang, 1.8, 2.2, "breestone", "turf")
    for x, y, a in ((-0.672, -0.065, 60), (0.545, -0.55, 20)):
        t.house("houses", x, y, 0.014, 0.01, a, 3, 3, "breestone", "breeroof")
    t.emit({
        "lanes": ("Lanes that climb from the Road to the houses on the hill, invented.", INVENTED),
        "hedge": ("The thick hedge of Bree on the inner side of the dike, with openings at the two gates; its height is invented.", TEXT),
        "dike": ("The deep dike of Bree outside the hedge.", TEXT),
        "inn": ("The Prancing Pony, an old house of three storeys with two wings that run back towards the hill; the roof is invented.", TEXT),
        "houses": ("The stone houses of the Big Folk, about a hundred, mostly above the Road on the hillside. The text gives the count, stone and side; each place is invented.", TEXT),
        "holes": ("Hobbit dwellings higher on the slopes, invented in number and place.", INVENTED),
    })


def build_hobbiton():
    c = (-4.331, 0.4125)
    t = Town("hobbiton", c, "eriador-hobbiton-mill", ("FRP", "I1"))
    mill, bridge = (-0.168, -0.627), (-0.067, -0.623)
    lane = LineString([(-0.067, -0.6), (-0.064, -0.509), (0.0, -0.3), (0.04, 0.05), (0.07, 0.3), (0.15, 0.5), (0.334, 0.705)])
    t.house("mill", mill[0], mill[1] + 0.012, 0.02, 0.013, 0, 7, 4.5, "brick", "thatch")
    t.add("mill", "timber", 0, 6, rect(mill[0], mill[1] + 0.003, 0.009, 0.002))
    t.house("grange", -0.08, 0.12, 0.034, 0.013, 80, 4, 6, "brick", "thatch")
    t.tree("partytree", 0.08, 0.366, 0.016, 22, "bark", "leaf")
    for i in range(12):
        for off in (-0.009, 0.009):
            t.tree("avenue", -0.2 - 0.022 * i, -0.6 + off + 0.002 * i, 0.0065, 12, "bark", "leaf")
    avoid = unary_union([lane.buffer(0.011), Point(*mill).buffer(0.03), Point(-0.08, 0.12).buffer(0.03), Point(*bridge).buffer(0.02), Point(0.08, 0.38).buffer(0.09)])
    village = Polygon([(-0.24, -0.57), (-0.04, -0.585), (0.28, -0.57), (0.26, -0.33), (0.12, -0.12), (-0.12, -0.12), (-0.26, -0.35)])
    for i, (x, y, w, d, ang) in enumerate(plots(38, village, avoid, (0.016, 0.03), (0.008, 0.0105), along(lane), gap=0.01)):
        t.house("houses", x, y, w, d, ang, 2.4, 2.4, ("brick", "timber", "breestone")[i % 3], "turf" if i % 2 else "thatch", hipped=True)
    for i in range(3):
        t.house("row", -0.028 + 0.026 * i, 0.537, 0.02, 0.009, 4, 1.6, 2.2, "brick", "turf", hipped=True)
    t.house("bagend", 0.04, 0.706, 0.05, 0.014, 0, 2, 3, "brick", "turf", hipped=True)
    t.emit({
        "mill": ("The old mill of Hobbiton on the Water, before the new mill of Saruman's men; its form is invented.", TEXT),
        "grange": ("The Old Grange on the west side of the Hill lane, which still stands in 3018; its form is invented.", TEXT),
        "partytree": ("The Party Tree in the field below Bag End, still standing in 3018.", TEXT),
        "avenue": ("The avenue of trees beyond the Mill, still standing in 3018; its line and count are invented.", TEXT),
        "houses": ("Houses of Hobbiton: long, low, of wood, brick or stone, roofed with turf or thatch, as the text describes hobbit houses. Their count and places are invented.", TEXT),
        "row": ("The three holes of Bagshot Row, dug in the side of the Hill below Bag End; only the fronts and turf show.", TEXT),
        "bagend": ("Bag End, a hole in the Hill under a turf roof; the visible front is invented.", TEXT),
    })


def build_rivendell():
    t = Town("rivendell", at("eriador-house-of-elrond"), "eriador-house-of-elrond", ("II1", "II3"))
    e, r = "elfwall", "elfroof"
    t.house("house", 0, 0, 0.03, 0.09, 0, 10, 8, e, r, hipped=True, slices=5)
    t.house("house", 0.036, 0.028, 0.05, 0.022, 8, 8, 6, e, r, hipped=True, slices=4)
    t.house("house", 0.03, -0.042, 0.046, 0.02, -10, 8, 6, e, r, hipped=True, slices=4)
    t.house("house", -0.034, 0.012, 0.045, 0.02, 4, 7, 6, e, r, hipped=True, slices=4)
    t.house("house", -0.03, -0.055, 0.04, 0.016, -18, 6, 5, e, r, hipped=True, slices=4)
    t.tower("house", 0.0, 0.056, 0.008, 19, 11, e, r, slices=5)
    t.add("porch", e, 0, 1, rect(0.068, -0.006, 0.03, 0.05, 0))
    t.add("porch", e, 1, 5, *[rect(0.08, -0.028 + 0.009 * i, 0.0015, 0.0015) for i in range(6)])
    t.add("porch", r, 5, 6, rect(0.071, -0.006, 0.024, 0.052, 0))
    for i in range(3):
        t.add("terraces", "turf", 0, 3 - i, rect(0.02, -0.1 - 0.022 * i, 0.12 - 0.015 * i, 0.02, -4), kind="garden")
    for x, y, w, d, a in ((-0.09, 0.05, 0.024, 0.013, 30), (-0.1, -0.02, 0.022, 0.012, -20), (0.03, 0.1, 0.026, 0.013, 10)):
        t.house("house", x, y, w, d, a, 5, 5, e, r, hipped=True)
    t.emit({
        "house": ("The Last Homely House. The text describes its rooms, halls and gardens but not its outer form, so the wings, the roofs and the small tower are invented.", INVENTED),
        "porch": ("The porch on the east side where the Council met; its form is invented.", TEXT),
        "terraces": ("Terraced gardens above the bank of the Bruinen; their number is invented.", TEXT),
    })


def build_minas_morgul():
    c = (1.635, -3.239)
    t = Town("morgul", c, "mordor-minas-morgul-city", ("IV8", "II2"))
    cx, cy, r = 0.2, -0.16, 0.226
    ring = ellipse(cx, cy, r, r)
    inside = Polygon(ring.coords)
    gate = Point(cx + r * math.cos(math.radians(118)), cy + r * math.sin(math.radians(118)))
    t.wall("walls", "morgul", ring, 0.012, 22, avoid=gate.buffer(0.013))
    for k in (-1, 1):
        a = 118 + 5 * k
        t.add("walls", "morgul", 0, 30, ngon(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)), 0.011, 8), kind="tower")
    for x, y in on_ring(ring, 14, 0.25):
        if Point(x, y).distance(gate) > 0.05:
            t.add("walls", "morgul", 0, 29, ngon(x, y, 0.01, 8), kind="tower")
    tx, ty = 0.3, -0.13
    for i, (h0, h1, rr) in enumerate(((0, 40, 0.034), (40, 80, 0.029), (80, 118, 0.024))):
        t.add("tower", "morgul", h0, h1, ngon(tx, ty, rr, 12), kind="tower")
    t.add("tower", "ungol", 118, 121, ngon(tx, ty, 0.02, 12), kind="tower")
    t.add("tower", "morgul", 121, 132, ngon(tx, ty, 0.027, 12, 5), kind="tower")
    t.add("tower", "morgul", 132, 138, *[ngon(tx + 0.023 * math.cos(math.radians(a)), ty + 0.023 * math.sin(math.radians(a)), 0.003, 4) for a in range(0, 360, 45)], kind="tower")
    way = LineString([(gate.x, gate.y), (0.16, -0.05), (tx, ty)])
    avoid = unary_union([way.buffer(0.012), Point(tx, ty).buffer(0.052), ring.buffer(0.022)])
    for x, y, w, d, ang in plots(62, inside, avoid, (0.02, 0.036), (0.014, 0.022), facing(cx, cy)):
        t.house("houses", x, y, w, d, ang, rnd.choice((8, 11, 15)), 4, "morgul", "ungol", hipped=True)
    t.emit({
        "walls": ("The white marble walls of Minas Morgul, once Minas Ithil. The text gives the walls and the gate; the ring, the wall-towers and the heights are invented.", TEXT),
        "tower": ("The tower of Minas Morgul, tall and pale, with a topmost course that turns; its height is invented.", TEXT),
        "houses": ("Buildings of the old city of Gondor inside the walls. The text does not describe them, so they are invented.", INVENTED),
    })


def build_barad_dur():
    t = Town("baraddur", at("mordor-barad-dur"), "mordor-barad-dur", ("II10", "VI3"))
    for r, h0, h1, n, thick in ((0.5, 0, 60, 16, 0.03), (0.36, 0, 130, 12, 0.035), (0.24, 0, 230, 10, None), (0.13, 230, 390, 8, None), (0.085, 390, 520, 8, None), (0.055, 520, 650, 8, None)):
        body = ngon(0, 0, r, n)
        gate = rect(-r, 0.01, 0.12, 0.024)
        p = "walls" if thick else "tower"
        if thick:
            body = body.difference(ngon(0, 0, r - thick, n)).difference(gate)
        t.add(p, "blackstone", h0, h1, body, kind="tower")
        crown = body.difference(ngon(0, 0, (r - 0.012) if thick else r * 0.88, n))
        teeth = unary_union([rect(*pol(r, 360 * i / (n * 3)), 0.05, r * 0.8 / n, 360 * i / (n * 3)) for i in range(n * 3)])
        t.add(p, "iron", h1, h1 + 9, crown.intersection(teeth), kind="wall")
        if r > 0.1:
            m = n
            t.add(p, "blackstone", h0, h1 + 28, *[ngon(*pol(r * 0.985, 22.5 + 360 * i / m), 0.02 + r * 0.02, 6) for i in range(m)], kind="tower")
            for j in range(3):
                t.add(p, "iron", h1 + 28 + 10 * j, h1 + 38 + 10 * j, *[ngon(*pol(r * 0.985, 22.5 + 360 * i / m), (0.02 + r * 0.02) * (0.75 - 0.25 * j), 6) for i in range(m)], kind="tower")
    keeps = plots(40, ngon(0, 0, 0.46, 16), ngon(0, 0, 0.375, 12), (0.03, 0.05), (0.02, 0.03), facing())
    for x, y, w, d, ang in keeps:
        t.add("walls", "blackstone", 0, rnd.choice((35, 50, 70)), rect(x, y, w, d, ang))
    for j in range(4):
        t.add("crown", "iron", 650 + 18 * j, 668 + 18 * j, *[ngon(*pol(0.05 + 0.002 * j, 45 * i), 0.011 * (1 - 0.24 * j), 4) for i in range(8)], kind="tower")
    t.add("eye", "eye", 655, 672, rect(-0.03, 0, 0.006, 0.02), kind="tower")
    t.add("eye", "iron", 650, 655, rect(-0.03, 0, 0.012, 0.03), kind="tower")
    t.add("bridge", "iron", 0, 4, *[p.buffer(0.012, cap_style=2) for p in pieces_of(LineString([(-0.78, 0.02), (-0.5, 0.01)]), 0.04)], kind="bridge")
    t.emit({
        "walls": ("Wall upon wall and battlement upon battlement of Barad-dûr, black. The text gives no plan and no measure, so the rings and the heights are invented.", TEXT),
        "tower": ("The great tower of Barad-dûr in rising stages; the count of the stages and the heights are invented.", TEXT),
        "crown": ("The cruel pinnacles and iron crown of the topmost tower; their number is invented.", TEXT),
        "eye": ("The window of the Eye, which looks west to Mount Doom.", TEXT),
        "bridge": ("The vast bridge of iron at the western gate; its length is invented.", TEXT),
    })


def build_cirith_ungol():
    t = Town("cirithungol", at("mordor-cirith-ungol-tower"), "mordor-cirith-ungol-tower", ("VI1",))
    bastion = lambda k: Polygon([(-0.11, -0.105 * k), (0.02 * k, -0.105 * k), (0.14 * k, 0), (0.02 * k, 0.105 * k), (-0.11, 0.105 * k)])
    for k, h0, h1 in ((1.0, 0, 61), (0.74, 61, 98), (0.5, 98, 130)):
        b = bastion(k)
        t.add("tiers", "ungol", h0, h1, b, kind="tower")
        rim = b.difference(b.buffer(-0.005))
        t.add("tiers", "ungol", h1, h1 + 2.5, rim, kind="wall")
    t.add("turret", "ungol", 130, 162, ngon(-0.035, 0, 0.017, 10), kind="tower")
    t.add("turret", "ungol", 162, 166, ngon(-0.035, 0, 0.02, 10), kind="tower")
    court = Polygon([(-0.09, -0.105), (0.02, -0.105), (0.14, 0.0), (0.19, -0.05), (0.15, -0.18), (-0.04, -0.2)])
    gate = Point(0.15, -0.165)
    wall = court.difference(court.buffer(-0.006)).difference(bastion(1.0).buffer(0.001))
    t.add("court", "ungol", 0, 9, wall.difference(gate.buffer(0.014)), kind="wall")
    t.add("court", "ungol", 0, 12, ngon(0.135, -0.187, 0.007, 6), ngon(0.163, -0.143, 0.007, 6), kind="tower")
    t.emit({
        "tiers": ("The Tower of Cirith Ungol in three great tiers of pointed bastions with sheer sides that look north-east and south-east. The lowest tier is about two hundred feet, as the text says; the upper heights are invented.", TEXT),
        "turret": ("The turret on the topmost tier; its height is invented.", TEXT),
        "court": ("The battlemented wall round the narrow court, with the gate on the south-east side.", TEXT),
    })


def build_dol_amroth():
    t = Town("dolamroth", at("gondor-dol-amroth"), "gondor-dol-amroth", ("V1", "V9"))
    w, r = "whitemarble", "gondorroof"
    ring = ellipse(0, 0, 0.17, 0.15)
    gates = unary_union([Point(0.17, 0).buffer(0.012), Point(-0.17, 0).buffer(0.012)])
    t.wall("castle", w, ring, 0.008, 12, avoid=gates)
    for x, y in on_ring(ring, 12, 0.5):
        t.tower("castle", x, y, 0.01, 17, 8, w, r)
    keep = ngon(0, 0, 0.055, 8)
    t.add("castle", w, 0, 18, keep.difference(keep.buffer(-0.008)), kind="wall")
    t.house("castle", 0, 0.008, 0.055, 0.026, 0, 17, 9, w, r, slices=5)
    for i, (x, y) in enumerate(((0.05, 0), (0, 0.05), (-0.05, 0), (0, -0.05))):
        t.tower("castle", x, y, 0.0105, (52, 34, 30, 34)[i], 14, w, r, slices=6)
    street = [LineString([(-0.17, 0), (-0.06, 0)]), LineString([(0.06, 0), (0.17, 0)]), ellipse(0, 0, 0.11, 0.095)]
    for st in street:
        t.flat("streets", "pavegrey", st.buffer(0.006))
    avoid = unary_union([s.buffer(0.009) for s in street] + [Point(0, 0).buffer(0.066), ring.buffer(0.015)])
    for x, y, ww, d, ang in plots(60, Polygon(ring.coords), avoid, (0.018, 0.027), (0.012, 0.016), facing()):
        t.house("houses", x, y, ww, d, ang, rnd.choice((6, 8)), 4, "gondorstone", r)
    t.emit({
        "castle": ("The castle of Prince Imrahil at Dol Amroth. The text gives a castle by the sea and walls that the sea washes, but no form; the ring, keep and towers are invented in Númenórean stone.", INVENTED),
        "streets": ("Streets inside the walls, invented.", INVENTED),
        "houses": ("Houses inside the walls, invented; Dol Amroth is a city and castle of Gondor in the text.", INVENTED),
    })


def build_pelargir():
    t = Town("pelargir", at("gondor-pelargir"), "gondor-pelargir", ("V9", "AppA"))
    river = frame_geom(t.site, mapping(river_near(at("gondor-pelargir"), "Anduin", 2)))
    water = river.buffer(0.045)
    ang = math.degrees(math.atan2(0.17, 1.09))
    turn = lambda g: affinity.rotate(g, ang, origin=(0, 0))
    ring = turn(ellipse(0.42, 0.06, 0.36, 0.33, 0, 180))
    front = turn(LineString([(0.06, 0.06), (0.78, 0.06)]))
    inside = Polygon(list(ring.coords))
    gates = [ring.interpolate(f, normalized=True) for f in (0.2, 0.5, 0.8)]
    gap = unary_union([p.buffer(0.013) for p in gates])
    w, r = "gondorstone", "gondorroof"
    t.wall("walls", w, ring, 0.009, 12, avoid=gap)
    for x, y in on_ring(ring, 14, 0.5):
        t.tower("walls", x, y, 0.011, 18, 5, w, r)
    t.add("quays", w, 0, 2, turn(box(0.06, 0.046, 0.78, 0.064)), kind="wall")
    for i in range(9):
        t.add("quays", w, 0, 2, turn(box(0.1 + 0.08 * i, 0.012, 0.11 + 0.08 * i, 0.05)), kind="wall")
    basin = turn(box(0.33, 0.066, 0.51, 0.13))
    t.flat("haven", "water", basin, turn(box(0.4, 0.04, 0.44, 0.07)))
    c0 = affinity.rotate(Point(0.42, 0.06), ang, origin=(0, 0))
    streets = [LineString([(c0.x, c0.y), (p.x, p.y)]) for p in gates] + [turn(ellipse(0.42, 0.06, k, k * 0.92, 0, 180)) for k in (0.17, 0.265)]
    streets = [s.difference(basin.buffer(0.01)) for s in streets]
    for st in streets:
        t.flat("streets", "pavegrey", st.buffer(0.008))
    hx, hy = turn(Point(0.42, 0.185)).coords[0]
    t.house("hall", hx, hy, 0.07, 0.032, ang, 14, 8, w, r, slices=5)
    t.tower("hall", *turn(Point(0.3, 0.1)).coords[0], 0.012, 40, 10, w, r)
    avoid = unary_union([s.buffer(0.012) for s in streets] + [basin.buffer(0.014), Point(hx, hy).buffer(0.05), turn(Point(0.3, 0.1)).buffer(0.02), ring.buffer(0.017), water, turn(box(0.04, 0, 0.8, 0.078))])
    for x, y, ww, d, a in plots(190, inside, avoid, (0.02, 0.032), (0.013, 0.018), facing(c0.x, c0.y)):
        t.house("houses", x, y, ww, d, a, rnd.choice((6, 8, 10)), 4, w, r)
    t.emit({
        "walls": ("Walls of the haven of Pelargir. The text names a great haven of Gondor on Anduin but gives no plan, so the walls are invented.", INVENTED),
        "quays": ("Quays and piers on Anduin, where the ships of the Corsairs lay. The text gives the havens and the ships; the piers are invented.", TEXT),
        "haven": ("An inner basin of the haven, invented.", INVENTED),
        "streets": ("Streets, invented.", INVENTED),
        "hall": ("Hall and tower of the haven, invented.", INVENTED),
        "houses": ("Houses of Númenórean stone, invented in number and place.", INVENTED),
    })


def build_caras_galadhon():
    c = (-0.46848, -0.70396)
    t = Town("caras", c, "wild-caras-mallorn", ("II6", "II7"))
    g = lambda k: frame_geom(t.site, GEOMS[k])
    wall = g("wild-caras-wall")
    gate = Point(*t.site.loc(*at("wild-caras-gate")))
    t.wall("wall", "greenwall", LineString(wall.exterior.coords), 0.03, 14, step=0.05, avoid=gate.buffer(0.03), kind="earthwork")
    inside = wall.buffer(-0.07)
    lawn = Point(*t.site.loc(*at("fr2-caras-fountain-lawn")))
    great = Point(*t.site.loc(*at("wild-caras-mallorn")))
    spots = []
    for _ in range(9000):
        if len(spots) == 230:
            break
        x, y = disc_pt(1.05)
        p = Point(x, y)
        if inside.contains(p) and p.distance(lawn) > 0.07 and p.distance(great) > 0.07 and all(math.hypot(x - a, y - b) > 0.048 for a, b in spots):
            spots.append((x, y))
    for i, (x, y) in enumerate(spots):
        h = 55 + 5 * (i % 4)
        t.tree("trees", x, y, 0.024 + 0.002 * (i % 3), h, "bark", "mallorn", crown=0.4)
        if i % 5 == 0:
            t.add("flets", "elfwall", h * 0.3, h * 0.3 + 1.2, ngon(x, y, 0.011, 10))
    t.tree("greattree", great.x, great.y, 0.05, 95, "bark", "mallorn", crown=0.5)
    t.add("greattree", "elfwall", 44, 45.5, ngon(great.x, great.y, 0.026, 12))
    t.house("greattree", great.x, great.y, 0.026, 0.017, 0, 5, 3, "elfwall", "elfroof", base=45.5, hipped=True)
    t.emit({
        "wall": ("The green wall round the hill of Caras Galadhon, which rises to a great height behind the fosse; its height is invented.", TEXT),
        "trees": ("The mallorn-trees of the City of the Trees, taller than any other in Lórien, in their golden winter leaf; their count and height are invented.", TEXT),
        "flets": ("Flets in the trees; the text speaks of dwellings in the boughs, but their count is invented.", TEXT),
        "greattree": ("The greatest tree with the hall of Celeborn and Galadriel among its boughs; the measures are invented.", TEXT),
    })


for build in (build_dale, build_new_lake_town, build_edoras, build_hornburg, build_orthanc, build_bree, build_hobbiton, build_rivendell,
              build_minas_morgul, build_barad_dur, build_cirith_ungol, build_dol_amroth, build_pelargir, build_caras_galadhon):
    rnd.seed(build.__name__)
    build()

write("towns")
