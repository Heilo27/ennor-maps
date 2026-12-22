import json
import math
import sys
from pathlib import Path

from shapely.geometry import Point, shape

from apply_warp import detect_format, snapshot_path, warp_line, warp_point, write_like
from warp import Warp

ROOT = Path(__file__).resolve().parent.parent
ROADS = ROOT / "web" / "data" / "roads.geojson"
GAZETTEER = ROOT / "web" / "data" / "gazetteer"
FR1 = GAZETTEER / "text-fr1.json"
RK6 = GAZETTEER / "text-rk6.json"
JOURNEYS = GAZETTEER / "journeys.json"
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

ROAD_KEYED_PLACES = {
    RK6: {
        "rk6-weathertop-shadow-road": None,
    },
    FR1: {
        "fr1-weathertop-old-road-ribbon": "Beneath them on the southern side the Old Road ran like a ribbon from the west and faded behind a ridge of dark land to the east; placed on the Great East Road where it passes beneath the hill.",
        "fr1-weathertop-sw-slopes-to-road": "Strider led them slowly round the south-western slopes of the hill to the edge of the Road; placed on the south-western slope just above the Road.",
        "fr1-road-crossing-south-of-weathertop": None,
        "fr1-south-of-road-thickets-bushes": None,
        "fr1-south-of-road-athelas-thickets": None,
    },
}
ROAD_KEYED_TRACK = "fr1-weathertop-to-last-bridge-route"

JOURNEY_ENDS = [
    ("route-frodo", 7, "eriador-prancing-pony", False),
    ("route-return", 12, "rk6-woody-end-ruined-oak", True),
]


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


def bump(lon, peak):
    return peak * math.exp(-((lon - WEATHERTOP[0]) ** 2) / (2 * BUMP_SIGMA ** 2))


def warped_snapshot_lift():
    snap = json.load(open(snapshot_path(ROADS)))
    coords = warp_line(Warp.load(), snap["features"][GREAT_EAST_ROAD]["geometry"]["coordinates"])
    nearest = min(range(len(coords)), key=lambda i: abs(coords[i][0] - WEATHERTOP[0]))
    return max(0.0, foot_south_lat() - WEATHERTOP_GAP_MILES / MILES_PER_DEG - coords[nearest][1])


def follow_road_lift():
    peak = warped_snapshot_lift()
    if peak <= 0.0005:
        return 0.0
    w = Warp.load()
    for path, wanted in ROAD_KEYED_PLACES.items():
        snap = json.load(open(snapshot_path(path)))
        snap_places = {x["id"]: x for x in snap["places"]}
        snap_tracks = {f["properties"]["id"]: f for f in snap["features"]["features"]}
        raw = path.read_text(encoding="utf-8")
        kw, tail = detect_format(raw)
        doc = json.loads(raw)
        for place in doc["places"]:
            if place["id"] not in wanted:
                continue
            lon, lat = warp_point(w, snap_places[place["id"]]["coords"])
            place["coords"] = [lon, round(lat + bump(lon, peak), 5)]
            if wanted[place["id"]]:
                place["position_note"] = wanted[place["id"]]
        if path == FR1:
            for feat in doc["features"]["features"]:
                if feat["properties"]["id"] != ROAD_KEYED_TRACK:
                    continue
                line = warp_line(w, snap_tracks[ROAD_KEYED_TRACK]["geometry"]["coordinates"])
                feat["geometry"]["coordinates"] = [[x, round(y + bump(x, peak), 5)] for x, y in line]
        write_like(path, doc, kw, tail)
    return peak


def snap_journey_ends():
    places = {}
    for path in sorted(GAZETTEER.glob("*.json")):
        for place in json.load(open(path))["places"]:
            places[place["id"]] = place
    raw = JOURNEYS.read_text(encoding="utf-8")
    kw, tail = detect_format(raw)
    doc = json.loads(raw)
    routes = {r["id"]: r for r in doc["routes"]}
    moved = 0
    for route_id, index, place_id, rename in JOURNEY_ENDS:
        legs = routes[route_id]["legs"]
        place = places[place_id]
        end = list(place["coords"])
        moved += legs[index]["path"][-1] != end
        legs[index]["path"][-1] = end
        legs[index + 1]["path"][0] = end
        if rename:
            legs[index]["to"] = place["name"]
    write_like(JOURNEYS, doc, kw, tail)
    return moved


def main():
    data = json.load(open(ROADS))
    feats = data["features"]
    for idx, i, j, ratio in EASINGS:
        coords = feats[idx]["geometry"]["coordinates"]
        before, after = ease_segment(coords, i, j, ratio)
        print("road %d vertices %d..%d: %.1f -> %.1f mi" % (idx, i, j, before, after))
    lift = lift_weathertop(feats[GREAT_EAST_ROAD]["geometry"]["coordinates"])
    print("Weathertop lift: %.4f deg" % lift)
    print("Weathertop road-keyed gazetteer lift: %.4f deg" % follow_road_lift())
    print("Journey legs snapped to the places they name: %d" % snap_journey_ends())
    with open(ROADS, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))


if __name__ == "__main__":
    main()
