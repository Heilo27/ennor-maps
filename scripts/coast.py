import json, math, collections
from shapely.geometry import shape, box, Point, LineString
from shapely.ops import polygonize, unary_union, nearest_points

W = 2000400.0
SEA_SEEDS = ["Belegaer", "Bay of Balfalas", "Ekkaia", "Hûb Forochel", "Gulf of Lhun", "Bay of Umbar"]


def _dead_ends(noded):
    deg = collections.Counter()
    for g in noded.geoms:
        deg[g.coords[0]] += 1
        deg[g.coords[-1]] += 1
    return [k for k, v in deg.items() if v == 1]


def land_polygons(coast_path, placenames_path, max_gap=15000):
    lines = [shape(f["geometry"]) for f in json.load(open(coast_path))["features"]]
    frame = box(0, 0, W, W)
    parts = lines + [frame.exterior]
    for _ in range(6):
        noded = unary_union(parts)
        ends = _dead_ends(noded)
        if not ends:
            break
        added = set()
        for a in ends:
            p = Point(a)
            if p.distance(frame.exterior) < 600 or not frame.contains(p):
                q = nearest_points(frame.exterior, p)[0]
                parts.append(LineString([a, (q.x, q.y)]))
                continue
            others = [(math.dist(a, b), b) for b in ends if b != a]
            if not others:
                continue
            d, b = min(others)
            key = tuple(sorted([a, b]))
            if d < max_gap and key not in added:
                added.add(key)
                parts.append(LineString([a, b]))
    noded = unary_union(parts)
    faces = list(polygonize(noded))
    names = {f["properties"]["NAME"]: f["geometry"]["coordinates"] for f in json.load(open(placenames_path))["features"] if f["properties"]["NAME"]}
    seeds = [Point(names[n]) for n in SEA_SEEDS if n in names]
    sea = [p for p in faces if any(p.contains(s) for s in seeds)]
    land = [p for p in faces if p not in sea]
    return land, sea, faces, len(_dead_ends(noded))


if __name__ == "__main__":
    import sys
    land, sea, faces, dangling = land_polygons(sys.argv[1], sys.argv[2])
    print("faces", len(faces), "land", len(land), "sea", len(sea), "dangling", dangling)
    for p in sorted(land, key=lambda p: -p.area)[:8]:
        print(round(p.area / 1e6), "km2", p.representative_point())
    print("sea km2", [round(p.area / 1e6) for p in sea])
