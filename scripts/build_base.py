import json
import math
import sys
from pathlib import Path

from shapely.geometry import shape, mapping, Point, Polygon
from shapely.ops import transform, unary_union

sys.path.insert(0, str(Path(__file__).parent))
from canon import CANON, KIND, POINT_KINDS, RIVERS, MAJOR_RIVERS, ROADS, FOREST_NAMES, POSITION_FIX, canon_name
from coast import land_polygons
from geo import to_lonlat, round_geom

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/megis-geojson")
OUT = Path(__file__).resolve().parent.parent / "web" / "data"
OUT.mkdir(parents=True, exist_ok=True)


def load(name):
    return json.load(open(SRC / f"{name}.geojson"))["features"]


def ll(geom, tol=0):
    g = geom.simplify(tol, preserve_topology=True) if tol else geom
    return round_geom(mapping(transform(to_lonlat, g)))


def write(name, feats):
    fc = {"type": "FeatureCollection", "features": feats}
    path = OUT / f"{name}.geojson"
    path.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
    print(f"{name}: {len(feats)} features, {path.stat().st_size // 1024} KB")


def feat(geom, props):
    return {"type": "Feature", "geometry": geom, "properties": props}


SEA_LEVEL = 5486.4


def islands_from_contours(mainland):
    seen = set()
    out = []
    for f in load("Contours_18"):
        try:
            e = float(f["properties"]["Elevation"])
        except (TypeError, ValueError):
            continue
        c = f["geometry"]["coordinates"] if f["geometry"] else []
        if abs(e - SEA_LEVEL) > 0.5 or len(c) < 4 or math.dist(c[0], c[-1]) > 200:
            continue
        p = Polygon(c).buffer(0)
        key = (round(p.area), round(p.centroid.x), round(p.centroid.y))
        if p.area < 1e5 or key in seen:
            continue
        seen.add(key)
        if p.intersection(mainland).area / p.area < 0.5:
            out.append(p)
    print(f"islands from sea-level contours: {len(out)}")
    return out


def build_land():
    land, sea, _, dangling = land_polygons(SRC / "Coastline2.geojson", SRC / "Combined_Placenames.geojson")
    if dangling:
        print(f"warning: {dangling} dangling coastline nodes")
    mainland = unary_union([p.buffer(0) for p in land])
    merged = unary_union([mainland] + islands_from_contours(mainland))
    geoms = list(merged.geoms) if merged.geom_type == "MultiPolygon" else [merged]
    write("land", [feat(ll(g, 40), {}) for g in geoms if g.area > 50000])
    return merged


def build_polys(src, name, tol, prop_fn, min_area=0):
    out = []
    for f in load(src):
        if not f["geometry"]:
            continue
        g = shape(f["geometry"]).buffer(0)
        if g.is_empty or g.area < min_area:
            continue
        props = prop_fn(f["properties"])
        if props is None:
            continue
        out.append(feat(ll(g, tol), props))
    write(name, out)


def build_rivers():
    out = []
    for f in load("Rivers"):
        if not f["geometry"]:
            continue
        p = f["properties"]
        raw = (p.get("NAME") or "").strip() or None
        name = RIVERS.get(raw) if raw else None
        cls = "river" if (p.get("TYPE") or "").startswith("River") or name in MAJOR_RIVERS else "stream"
        if name in MAJOR_RIVERS:
            cls = "major"
        g = shape(f["geometry"])
        out.append(feat(ll(g, 25), {"name": name, "cls": cls}))
    write("rivers", out)


def build_roads():
    out = []
    for f in load("Roads"):
        p = f["properties"]
        if p.get("ORIGIN") == "MERP" or not f["geometry"]:
            continue
        name, cls = ROADS.get(p.get("NAME"), (p.get("NAME"), "primary"))
        out.append(feat(ll(shape(f["geometry"]), 20), {"name": name, "cls": cls}))
    write("roads", out)


def build_places():
    canon_rank = {}
    for layer, names in CANON.items():
        for n, r in names.items():
            canon_rank.setdefault(n, (layer, r))
    chosen = {}
    point_layers = [("Cities", "Name"), ("Citadels", "NAME"), ("Towers_and_Keeps", "NAME"), ("Ruins", "NAME"),
                    ("Towns", "Name"), ("Beacons", "NAME")]
    for layer, key in point_layers:
        for f in load(layer):
            n = canon_name(f["properties"].get(key))
            if n in canon_rank and n not in chosen and f["geometry"]:
                chosen[n] = f["geometry"]["coordinates"]
    for f in load("Combined_Placenames"):
        p = f["properties"]
        n = canon_name(p.get("NAME"))
        if n is None or not f["geometry"]:
            continue
        if n not in canon_rank:
            continue
        lay, _ = canon_rank[n]
        if KIND[lay] in POINT_KINDS and n in chosen:
            continue
        chosen.setdefault(n, f["geometry"]["coordinates"])
    out = []
    for n, (x, y) in chosen.items():
        lay, rank = canon_rank[n]
        kind = KIND[lay]
        lon, lat = POSITION_FIX.get(n) or to_lonlat(x, y)
        out.append(feat({"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]},
                        {"name": n, "kind": kind, "rank": rank, "src": "ME-GIS"}))
    missing = sorted(set(canon_rank) - set(chosen))
    if missing:
        print("canon names without a position:", ", ".join(missing))
    write("places", out)


def fix_text(s):
    try:
        return s.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def build_line_labels():
    out = []
    for layer, kind in (("Mountains_Anno", "mountains"), ("Regions_Anno", "realm")):
        for f in load(layer):
            name = fix_text(f["properties"]["name"])
            out.append(feat(ll(shape(f["geometry"]), 200), {"name": name, "kind": kind,
                                                            "size": f["properties"].get("fontsizeKm")}))
    write("line_labels", out)


def main():
    build_land()
    build_polys("Lakes", "lakes", 25, lambda p: {"name": canon_name(p.get("NAME")) if p.get("ORIGIN") != "MERP" or p.get("NAME") else None})
    build_polys("Wetlands02", "wetlands", 40, lambda p: {"name": None})
    build_polys("Forests", "forests", 40, lambda p: {
        "name": FOREST_NAMES.get((p.get("NAME") or "").strip()),
        "cls": "clearing" if p.get("TYPE") == "Forest Clearing" else "forest"})
    build_polys("Hills", "hills", 150, lambda p: {})
    build_polys("Vulcanism", "volcanic", 60, lambda p: {})
    build_polys("Stonefields", "stonefields", 100, lambda p: {})
    build_rivers()
    build_roads()
    build_places()
    build_line_labels()


if __name__ == "__main__":
    main()
