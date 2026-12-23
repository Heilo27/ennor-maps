import json
import sys
from pathlib import Path

from shapely.geometry import shape, Point

sys.path.insert(0, str(Path(__file__).parent))
from build_index import base_id
from geo import miles

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"
WORKS = {"H", "FR", "TT", "RK", "App", "UT", "Silm", "Letters", "Maps"}
PLACE_KINDS = {"city", "town", "village", "hamlet", "house", "inn", "farm", "mill", "fortress", "tower", "gate", "ruin",
               "beacon", "tomb", "bridge", "ford", "ferry", "pass", "stair", "cave", "mine", "peak", "hill", "rock",
               "falls", "spring", "pool", "lake", "island", "wood", "glade", "field", "marsh", "valley", "camp",
               "battlefield", "landmark", "region", "stone", "tree", "harbour", "hall", "well"}
FEATURE_KINDS = {"road", "lane", "path", "track", "stair", "wall", "hedge", "dike", "building", "river", "stream",
                 "bridge", "ford", "field", "wood", "marsh", "lake", "pool", "cliff", "cave", "ruin", "area", "garden",
                 "tunnel", "ridge", "valley", "earthwork", "quarry", "dam", "embankment", "causeway", "tower", "land"}
POSITIONING = {"canon-map", "text-derived", "inferred"}
STATES = {"ruined", "standing", "breached", "razed", "rebuilt"}
UNCHECKABLE_WORKS = {"UT", "Letters"}
LEG_TERRAINS = {"road", "off-road", "river", "lake", "beside-road"}
LEG_TERRAINS_NEEDING_NOTE = {"off-road", "river", "lake", "beside-road"}
BESIDE_SIDES = {"north", "south", "east", "west"}
ROUTE_KEYS = {"id", "name", "travellers", "color", "summary", "sources", "legs"}


def err(errors, where, msg):
    errors.append(f"{where}: {msg}")


def check_leg_terrain(errors, where, leg):
    terrain = leg.get("terrain")
    if terrain is not None and terrain not in LEG_TERRAINS:
        err(errors, where, f"terrain must be one of {sorted(LEG_TERRAINS)}")
    note = leg.get("terrain_note")
    if note is not None and not (isinstance(note, str) and note.strip()):
        err(errors, where, "terrain_note must be a non-empty string")
    if terrain in LEG_TERRAINS_NEEDING_NOTE and note is None:
        err(errors, where, f"terrain {terrain} needs a terrain_note")
    for key in ("via", "on_road"):
        names = leg.get(key)
        if names is not None and not (isinstance(names, list) and names and all(isinstance(n, str) for n in names)):
            err(errors, where, f"{key} must be a list of place names")
    if "fork" in leg and not isinstance(leg["fork"], bool):
        err(errors, where, "fork must be true or false")
    if terrain == "beside-road":
        offset = leg.get("offset_mi")
        if not isinstance(offset, (int, float)) or isinstance(offset, bool) or offset <= 0:
            err(errors, where, "beside-road needs offset_mi, a positive number of miles")
        if leg.get("offset_side") not in BESIDE_SIDES:
            err(errors, where, f"beside-road needs offset_side, one of {sorted(BESIDE_SIDES)}")
    elif "offset_mi" in leg or "offset_side" in leg or "on_road" in leg:
        err(errors, where, "offset_mi, offset_side and on_road belong to terrain beside-road")


def check_sources(errors, where, sources):
    if not isinstance(sources, list) or not sources:
        err(errors, where, "needs at least one source")
        return
    for s in sources:
        if s.get("work") not in WORKS:
            err(errors, where, f"unknown work {s.get('work')!r}; use one of {sorted(WORKS)}")
        if not s.get("ref"):
            err(errors, where, "source needs a ref (book.chapter and chapter title)")
        if "checked" in s and not isinstance(s["checked"], bool):
            err(errors, where, "source checked must be true or false")
        if s.get("work") in UNCHECKABLE_WORKS and s.get("checked") is not False:
            err(errors, where, f"{s.get('work')} is not available to check against; set checked: false")


def check_text(errors, where, obj):
    q = obj.get("quote")
    if q and len(q.split()) > 30:
        err(errors, where, f"quote is {len(q.split())} words; keep quotes to 30 words or fewer")
    for key in ("summary", "details"):
        if key in obj and not isinstance(obj[key], str):
            err(errors, where, f"{key} must be a string")


def check_state(errors, where, obj):
    if "state" in obj and obj["state"] not in STATES:
        err(errors, where, f"state must be one of {sorted(STATES)}")


def check_render(errors, where, props):
    if "sub" in props and not (isinstance(props["sub"], str) and props["sub"]):
        err(errors, where, "sub must be a non-empty string")
    if "h" in props:
        h = props["h"]
        if isinstance(h, bool) or not isinstance(h, (int, float)) or not 0 <= h <= 60:
            err(errors, where, "h must be a number of metres from 0 to 60")


def load_land():
    feats = json.load(open(DATA / "land.geojson"))["features"]
    return [shape(f["geometry"]) for f in feats]


def on_land(land, lonlat):
    p = Point(lonlat)
    return any(g.contains(p) or g.distance(p) < 0.01 for g in land)


def check_notes(errors, warnings, name, notes, land, base_ids):
    for pid, note in notes.items():
        where = f"{name} note {pid}"
        if pid not in base_ids:
            err(errors, where, "no base place has this id")
        if "same_as" in note:
            if note["same_as"] not in notes:
                err(errors, where, "same_as must name another note")
            continue
        if not note.get("summary"):
            err(errors, where, "missing summary")
        if "coords" in note:
            if note.get("positioning") == "canon-map" or not note.get("position_note"):
                err(errors, where, "a moved base place needs a positioning and a position_note")
            if not on_land(land, note["coords"]):
                warnings.append(f"{where}: coords {note['coords']} are not on land")
        if "kind" in note and note["kind"] not in PLACE_KINDS:
            err(errors, where, f"kind {note['kind']!r} not in {sorted(PLACE_KINDS)}")
        check_sources(errors, where, note.get("sources"))
        check_text(errors, where, note)


def validate_file(path, land, all_ids, base_ids):
    errors, warnings = [], []
    doc = json.load(open(path))
    for i, p in enumerate(doc.get("places", [])):
        where = f"{path.name} place[{i}] {p.get('id')}"
        for key in ("id", "name", "kind", "rank", "coords", "positioning", "summary", "sources"):
            if key not in p:
                err(errors, where, f"missing {key}")
        if p.get("kind") not in PLACE_KINDS:
            err(errors, where, f"kind {p.get('kind')!r} not in {sorted(PLACE_KINDS)}")
        if p.get("positioning") not in POSITIONING:
            err(errors, where, f"positioning must be one of {sorted(POSITIONING)}")
        if p.get("positioning") != "canon-map" and not p.get("position_note"):
            err(errors, where, "non canon-map positions need a position_note explaining the derivation")
        if not isinstance(p.get("rank"), int) or not 1 <= p.get("rank", 0) <= 10:
            err(errors, where, "rank must be an int 1..10")
        c = p.get("coords")
        if not (isinstance(c, list) and len(c) == 2 and all(isinstance(v, (int, float)) for v in c)):
            err(errors, where, "coords must be [lon, lat]")
        elif p.get("kind") not in {"island", "lake", "pool", "harbour"} and not on_land(land, c):
            warnings.append(f"{where}: coords {c} are not on land")
        if p.get("id") in all_ids:
            err(errors, where, f"duplicate id {p.get('id')} (also in {all_ids[p.get('id')]})")
        all_ids[p.get("id")] = path.name
        check_sources(errors, where, p.get("sources"))
        check_text(errors, where, p)
        check_state(errors, where, p)
    check_notes(errors, warnings, path.name, doc.get("notes", {}), land, base_ids)
    fc = doc.get("features", {"type": "FeatureCollection", "features": []})
    for i, f in enumerate(fc.get("features", [])):
        pr = f.get("properties", {})
        where = f"{path.name} feature[{i}] {pr.get('id') or pr.get('name')}"
        try:
            g = shape(f["geometry"])
            if not g.is_valid:
                err(errors, where, "invalid geometry")
        except Exception as e:
            err(errors, where, f"bad geometry: {e}")
        if pr.get("kind") not in FEATURE_KINDS:
            err(errors, where, f"kind {pr.get('kind')!r} not in {sorted(FEATURE_KINDS)}")
        if pr.get("positioning") not in POSITIONING:
            err(errors, where, f"positioning must be one of {sorted(POSITIONING)}")
        check_sources(errors, where, pr.get("sources"))
        check_state(errors, where, pr)
        check_render(errors, where, pr)
    for i, r in enumerate(doc.get("routes", [])):
        where = f"{path.name} route[{i}] {r.get('id')}"
        missing = ROUTE_KEYS - set(r)
        if missing:
            err(errors, where, f"missing {sorted(missing)}")
        check_sources(errors, where, r.get("sources"))
        for j, leg in enumerate(r.get("legs", [])):
            lw = f"{where} leg[{j}]"
            for key in ("date", "to", "path", "summary"):
                if key not in leg:
                    err(errors, lw, f"missing {key}")
            check_leg_terrain(errors, lw, leg)
            pts = leg.get("path", [])
            if len(pts) < 2:
                err(errors, lw, "path needs at least 2 [lon, lat] points")
            else:
                d = sum(miles(pts[k], pts[k + 1]) for k in range(len(pts) - 1))
                if d > 600:
                    warnings.append(f"{lw}: leg is {d:.0f} miles; split long legs by day or stage")
    return errors, warnings


def main():
    files = [Path(a) for a in sys.argv[1:]] or sorted((DATA / "gazetteer").glob("*.json"))
    land = load_land()
    ids = {}
    base_ids = {base_id(f["properties"]["name"]) for f in json.load(open(DATA / "places.geojson"))["features"]}
    total_e = 0
    for f in files:
        e, w = validate_file(f, land, ids, base_ids)
        total_e += len(e)
        doc = json.load(open(f))
        print(f"{f.name}: {len(doc.get('places', []))} places, "
              f"{len(doc.get('features', {}).get('features', []))} features, {len(doc.get('routes', []))} routes, "
              f"{len(e)} errors, {len(w)} warnings")
        for line in e + w:
            print("  " + line)
    sys.exit(1 if total_e else 0)


if __name__ == "__main__":
    main()
