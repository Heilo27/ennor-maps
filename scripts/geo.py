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
