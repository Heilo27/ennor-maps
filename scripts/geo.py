import math

ORIGIN = 1_000_000.0
M_PER_DEG = 111_319.49
M_PER_MILE = 1609.344
TOLKIEN_SCALE = 1.65
MAP_M_PER_MILE = M_PER_MILE / TOLKIEN_SCALE


def to_lonlat(x, y, z=None):
    return (x - ORIGIN) / M_PER_DEG, (y - ORIGIN) / M_PER_DEG


def to_xy(lon, lat):
    return lon * M_PER_DEG + ORIGIN, lat * M_PER_DEG + ORIGIN


def miles(a, b):
    ax, ay = to_xy(*a)
    bx, by = to_xy(*b)
    return math.dist((ax, ay), (bx, by)) / MAP_M_PER_MILE


def offset(lonlat, miles_east=0.0, miles_north=0.0):
    x, y = to_xy(*lonlat)
    return to_lonlat(x + miles_east * MAP_M_PER_MILE, y + miles_north * MAP_M_PER_MILE)


def bearing_offset(lonlat, miles_dist, bearing_deg):
    r = math.radians(bearing_deg)
    return offset(lonlat, miles_dist * math.sin(r), miles_dist * math.cos(r))


def _round(c):
    if isinstance(c[0], (int, float)):
        return [round(c[0], 5), round(c[1], 5)]
    return [_round(x) for x in c]


def round_geom(g):
    g = dict(g)
    g["coordinates"] = _round(g["coordinates"])
    return g


def catmull(pts, n=8, closed=True):
    out = []
    m = len(pts)
    for i in range(m if closed else m - 1):
        p0, p1, p2, p3 = pts[(i - 1) % m], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        if not closed:
            p0 = pts[max(i - 1, 0)]
            p3 = pts[min(i + 2, m - 1)]
        for j in range(n):
            t = j / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2 + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3) for c in (0, 1)))
    if not closed:
        out.append(tuple(pts[-1]))
    return out
