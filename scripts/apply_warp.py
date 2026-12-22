import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from warp import FIELD_NPZ, ROOT, Warp

DATA = ROOT / "web" / "data"
GAZ = DATA / "gazetteer"
SCALE = ROOT / "build" / "scale"
PREWARP = ROOT / "build" / "prewarp"
APPLIED = SCALE / "applied.json"
STEP = 0.05
DECIMALS = 5

GEOJSON_LAYERS = [
    "land", "rivers", "roads", "lakes", "forests", "hills", "wetlands", "stonefields", "volcanic",
    "places", "places_all", "line_labels", "features_all",
]
WARPED_GAZETTEER_EXCLUDE = {"minas-tirith.json"}
SCALE_FILES = ["constraints.json", "local_distances.json"]
RASTER_FILES = ["dem.tif", "dem_sculpt.tif", "shade.tif", "relief.tif"]


def field_hash():
    z = np.load(FIELD_NPZ)
    h = hashlib.sha1()
    for key in ("x0", "y0", "h", "nx", "ny", "ux", "uy"):
        h.update(np.ascontiguousarray(z[key]).tobytes())
    return h.hexdigest()


def vector_sources():
    out = [DATA / f"{n}.geojson" for n in GEOJSON_LAYERS]
    out += [DATA / "routes.json", DATA / "meta.json", DATA / "elevation.json"]
    out += sorted(GAZ.glob("*.json"))
    out += [SCALE / n for n in SCALE_FILES]
    return out


def raster_sources():
    return [ROOT / "build" / n for n in RASTER_FILES]


def snapshot_path(path):
    return PREWARP / path.relative_to(ROOT)


def take_snapshot(paths):
    for p in paths:
        dst = snapshot_path(p)
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)


def load_state():
    return json.loads(APPLIED.read_text()) if APPLIED.exists() else {}


def check_field(force):
    state = load_state()
    current = field_hash()
    if state.get("field") and state["field"] != current and not force:
        raise SystemExit(f"applied.json records field {state['field'][:12]}, found {current[:12]}; use --force")
    return state, current


def densify(coords):
    pts = np.asarray(coords, dtype=float)
    if len(pts) < 2:
        return pts.tolist()
    out = [pts[0]]
    for p, q in zip(pts[:-1], pts[1:]):
        n = max(1, int(np.ceil(np.hypot(q[0] - p[0], q[1] - p[1]) / STEP)))
        for t in range(1, n + 1):
            out.append(p + (q - p) * (t / n))
    return np.array(out).tolist()


def densify_nested(c, depth):
    if depth == 1:
        return densify(c)
    return [densify_nested(part, depth - 1) for part in c]


GEOM_DEPTH = {"LineString": 1, "MultiPoint": 0, "Polygon": 2, "MultiLineString": 2, "MultiPolygon": 3}


def densify_geometry(g):
    t = g["type"]
    if t == "GeometryCollection":
        return {"type": t, "geometries": [densify_geometry(x) for x in g["geometries"]]}
    depth = GEOM_DEPTH.get(t, 0)
    if depth == 0:
        return g
    return {"type": t, "coordinates": densify_nested(g["coordinates"], depth)}


def round_nested(c):
    if isinstance(c[0], (int, float)):
        return [round(v, DECIMALS) for v in c[:2]] + list(c[2:])
    return [round_nested(x) for x in c]


def warp_geometry(w, g):
    if g is None:
        return None
    out = w.forward_geometry(densify_geometry(g))
    if out["type"] == "GeometryCollection":
        out["geometries"] = [{"type": x["type"], "coordinates": round_nested(x["coordinates"])} for x in out["geometries"]]
        return out
    out["coordinates"] = round_nested(out["coordinates"])
    return out


def warp_point(w, c):
    x, y = w.forward(c[0], c[1])
    return [round(float(x), DECIMALS), round(float(y), DECIMALS)] + list(c[2:])


def warp_line(w, c):
    return round_nested(w.forward_coords(densify(c)))


def warp_geojson(w, doc):
    for f in doc["features"]:
        f["geometry"] = warp_geometry(w, f.get("geometry"))
    return doc


def warp_gazetteer(w, doc):
    count = [0]

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "coords" and isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
                    o[k] = warp_point(w, v)
                    count[0] += 1
                elif k == "geometry" and isinstance(v, dict) and "type" in v:
                    o[k] = warp_geometry(w, v)
                    count[0] += 1
                elif k == "path" and isinstance(v, list) and v and isinstance(v[0], list):
                    o[k] = warp_line(w, v)
                    count[0] += 1
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(doc)
    return doc, count[0]


def warp_scale_entries(w, entries):
    for e in entries:
        for k in ("a_coords", "b_coords"):
            if k in e:
                e[k] = warp_point(w, e[k])
        for part in e.get("path_spec", []):
            for k in ("start", "end"):
                if part.get(k) is not None:
                    part[k] = warp_point(w, part[k])
            if "waypoints" in part:
                part["waypoints"] = [warp_point(w, p) for p in part["waypoints"]]
    return entries


def detect_format(raw):
    doc = json.loads(raw)
    for indent in (1, 2, None):
        kw = {"ensure_ascii": False}
        if indent:
            kw["indent"] = indent
        else:
            kw["separators"] = (",", ":")
        s = json.dumps(doc, **kw)
        for tail in ("", "\n"):
            if s + tail == raw:
                return kw, tail
    return {"ensure_ascii": False, "indent": 1}, ""


def write_like(path, doc, kw, tail):
    path.write_text(json.dumps(doc, **kw) + tail, encoding="utf-8")


def apply_vectors(w):
    sources = vector_sources()
    take_snapshot(sources)
    report = []
    for src in sources:
        snap = snapshot_path(src)
        name = src.name
        if name == "elevation.json" or (src.parent == GAZ and name in WARPED_GAZETTEER_EXCLUDE):
            continue
        raw = snap.read_text(encoding="utf-8")
        kw, tail = detect_format(raw)
        doc = json.loads(raw)
        if src.suffix == ".geojson":
            doc = warp_geojson(w, doc)
            n = len(doc["features"])
        elif src.parent == GAZ:
            doc, n = warp_gazetteer(w, doc)
        elif name == "routes.json":
            doc, n = warp_gazetteer(w, doc)
        elif name == "meta.json":
            continue
        else:
            doc = warp_scale_entries(w, doc)
            n = len(doc)
        write_like(src, doc, kw, tail)
        report.append((str(src.relative_to(ROOT)), n))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--rasters", action="store_true")
    args = ap.parse_args()
    state, current = check_field(args.force)
    w = Warp.load()
    if args.rasters:
        from warp_rasters import apply_rasters
        report = apply_rasters(w, raster_sources(), take_snapshot, snapshot_path)
        state["rasters"] = True
    else:
        report = apply_vectors(w)
        state["vectors"] = True
    state["field"] = current
    SCALE.mkdir(parents=True, exist_ok=True)
    APPLIED.write_text(json.dumps(state, indent=1))
    for name, n in report:
        print(f"{name}: {n}")


if __name__ == "__main__":
    main()
