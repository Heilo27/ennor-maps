import json
import math
import sys
from pathlib import Path

from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parent.parent
ROADS = ROOT / "web" / "data" / "roads.geojson"
HILLS = ROOT / "web" / "data" / "hills.geojson"
MILES_PER_DEG = 114.13169

GREAT_EAST_ROAD = 0
SOUTH_ROAD = 4
PELARGIR_ROAD = 3

EASINGS = [
    (SOUTH_ROAD, 0, 57, 1.04),
    (SOUTH_ROAD, 57, 85, 1.04),
    (SOUTH_ROAD, 85, 167, 1.04),
    (PELARGIR_ROAD, 0, 53, 1.03),
]

WEATHERTOP = (-2.94391, 0.46456)
WEATHERTOP_GAP_MILES = 0.5
BUMP_SIGMA = 0.03


def seg_len(c):
    return sum(math.dist(a, b) for a, b in zip(c, c[1:])) * MILES_PER_DEG


def chord_points(c):
    cum = [0.0]
    for a, b in zip(c, c[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    total = cum[-1]
    a, b = c[0], c[-1]
    return [[a[0] + (b[0] - a[0]) * s / total, a[1] + (b[1] - a[1]) * s / total] for s in cum]


def eased(c, k):
    ch = chord_points(c)
    return [[(1 - k) * p[0] + k * q[0], (1 - k) * p[1] + k * q[1]] for p, q in zip(c, ch)]


def ease_segment(coords, i, j, ratio):
    c = coords[i:j + 1]
    chord = math.dist(c[0], c[-1]) * MILES_PER_DEG
    target = chord * ratio
    before = seg_len(c)
    if before <= target * 1.001:
        return before, before
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if seg_len(eased(c, mid)) > target:
            lo = mid
        else:
            hi = mid
    new = eased(c, hi)
    coords[i:j + 1] = [[round(p[0], 5), round(p[1], 5)] for p in new]
    return before, seg_len(coords[i:j + 1])


def foot_south_lat():
    pt = Point(WEATHERTOP)
    for f in json.load(open(HILLS))["features"]:
        g = shape(f["geometry"])
        if g.geom_type in ("Polygon", "MultiPolygon") and g.contains(pt):
            return g.bounds[1]
    sys.exit("no hill polygon contains Weathertop")


def lift_weathertop(coords):
    lon0 = WEATHERTOP[0]
    nearest = min(range(len(coords)), key=lambda i: abs(coords[i][0] - lon0))
    road_lat = coords[nearest][1]
    want = foot_south_lat() - WEATHERTOP_GAP_MILES / MILES_PER_DEG
    lift = want - road_lat
    if lift <= 0.0005:
        return 0.0
    for p in coords:
        w = math.exp(-((p[0] - lon0) ** 2) / (2 * BUMP_SIGMA ** 2))
        p[1] = round(p[1] + lift * w, 5)
    return lift


def main():
    data = json.load(open(ROADS))
    feats = data["features"]
    for idx, i, j, ratio in EASINGS:
        coords = feats[idx]["geometry"]["coordinates"]
        before, after = ease_segment(coords, i, j, ratio)
        print("road %d vertices %d..%d: %.1f -> %.1f mi" % (idx, i, j, before, after))
    lift = lift_weathertop(feats[GREAT_EAST_ROAD]["geometry"]["coordinates"])
    print("Weathertop lift: %.4f deg" % lift)
    with open(ROADS, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))


if __name__ == "__main__":
    main()
