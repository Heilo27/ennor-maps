import json
from pathlib import Path

from shapely.geometry import LineString, Point, box, mapping, shape
from shapely.ops import unary_union

DATA = Path(__file__).resolve().parent.parent / "web" / "data"
REACH, END_REACH, TAPER, RINGS, STRIP, STEP = 5.0, 0.25, 9.0, 32, 0.02, 0.4


def reach_at(along, length):
    t = min(1.0, min(along, length - along) / TAPER)
    return END_REACH + (REACH - END_REACH) * t * t * (3 - 2 * t)


def spread(line, share):
    count = max(2, round(line.length / STEP))
    stops = [line.length * k / count for k in range(count + 1)]
    discs = [Point(line.interpolate(s)).buffer(share * reach_at(s, line.length), quad_segs=16) for s in stops]
    return unary_union([unary_union(pair).convex_hull for pair in zip(discs, discs[1:])])


def main():
    land = json.load(open(DATA / "land.geojson"))["features"]
    world = unary_union([shape(f["geometry"]).buffer(0) for f in land])
    _, south, east, _ = world.bounds
    top = world.intersection(box(east - STRIP, south, east, 90)).bounds[3]
    coast = world.intersection(box(-180, south, east, south + STRIP)).bounds[0]
    line = LineString([(coast, south), (east, south), (east, top)])
    features, inner = [], None
    for i in range(RINGS):
        outer = spread(line, (i + 1) / RINGS)
        ring = outer if inner is None else outer.difference(inner)
        inner = outer
        fade = 1 - i / RINGS
        alpha = round(fade * fade * (3 - 2 * fade), 3)
        geometry = mapping(ring.simplify(0.002).segmentize(2.0))
        features.append({"type": "Feature", "properties": {"alpha": alpha}, "geometry": geometry})
    text = json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":"))
    (DATA / "edge.geojson").write_text(text)
    print(f"edge: {RINGS} bands from {top:.2f} N to {coast:.2f} on the south side, {len(text) // 1024} KB")


if __name__ == "__main__":
    main()
