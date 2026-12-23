import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from geo import TOLKIEN_SCALE, M_PER_DEG, ORIGIN, miles

HOMONYMS = {"Harlond"}
DATA = Path(__file__).resolve().parent.parent / "web" / "data"
AREA_CAPABLE = {"region", "valley", "wood", "marsh", "field", "hill", "lake", "island", "mountains", "hills", "sea"}
BASE_KIND_MAP = {"mountains": "mountains", "hills": "hills", "sea": "sea", "lake": "lake", "region": "region",
                 "forest": "wood", "marsh": "marsh", "island": "island"}


def norm(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def keys_for(name, alts=()):
    if not name:
        return set()
    out = {norm(name)}
    for m in re.findall(r"\((.*?)\)", name):
        out.add(norm(m))
    for a in alts or ():
        if a:
            out.add(norm(a))
    return {k for k in out if k}


def base_id(name):
    return "base-" + norm(name).replace(" ", "-")


def apply_notes(features, notes):
    by_id = {f["properties"]["id"]: f for f in features if f["properties"]["src"] == "base"}
    unknown = sorted(set(notes) - set(by_id))
    if unknown:
        sys.exit(f"notes for places that are not in the index: {unknown}")
    for pid, note in notes.items():
        note = dict(note)
        coords = note.pop("coords", None)
        if coords:
            by_id[pid]["geometry"] = {"type": "Point", "coordinates": coords}
        by_id[pid]["properties"].update(note)
    return [f for f in features if "same_as" not in f["properties"]]


def main():
    base = json.load(open(DATA / "places.geojson"))["features"]
    gaz_places, gaz_features, routes, notes = [], [], [], {}
    for path in sorted((DATA / "gazetteer").glob("*.json")):
        doc = json.load(open(path))
        region = doc.get("region") or path.stem
        for p in doc.get("places", []):
            p = dict(p)
            p["region"] = region
            gaz_places.append(p)
        for f in doc.get("features", {}).get("features", []):
            f["properties"]["region"] = region
            gaz_features.append(f)
        routes += doc.get("routes", [])
        notes |= doc.get("notes", {})

    gaz_keys = {}
    for p in gaz_places:
        for k in keys_for(p["name"], p.get("alt_names", [])):
            gaz_keys.setdefault(k, []).append(p)

    out = []
    for f in base:
        pr = f["properties"]
        cands = [g for k in keys_for(pr["name"]) for g in gaz_keys.get(k, [])]
        near = [g for g in cands if pr["name"] not in HOMONYMS or miles(g["coords"], f["geometry"]["coordinates"]) < 40]
        match = near[0] if near else None
        if match is not None:
            match["rank"] = min(match.get("rank", pr["rank"]), pr["rank"])
            if pr["kind"] in BASE_KIND_MAP and match["kind"] in AREA_CAPABLE:
                match["_area"] = True
            continue
        pid = base_id(pr["name"])
        out.append({"type": "Feature", "geometry": f["geometry"], "properties": {
            "id": pid, "name": pr["name"], "kind": BASE_KIND_MAP.get(pr["kind"], pr["kind"]),
            "area": pr["kind"] in BASE_KIND_MAP, "rank": pr["rank"], "positioning": "canon-map",
            "summary": "", "src": "base"}})
    out = apply_notes(out, notes)
    lined = {}
    for f in json.load(open(DATA / "line_labels.geojson"))["features"]:
        for k in keys_for(f["properties"]["name"]):
            lined[k.removeprefix("the ")] = f["properties"]["name"]
    kept = []
    for p in gaz_places:
        twin = next((q for q in kept if p.get("name") and q.get("name") == p["name"] and miles(q["coords"], p["coords"]) < 15), None)
        if twin is not None:
            twin["sources"] = twin.get("sources", []) + [s for s in p.get("sources", []) if s not in twin.get("sources", [])]
            twin["events"] = twin.get("events", []) + p.get("events", [])
            continue
        kept.append(p)
    for p in kept:
        props = {k: v for k, v in p.items() if k not in ("coords", "_area")}
        props["area"] = bool(p.get("_area")) or (p["kind"] in ("region", "valley", "wood", "marsh", "field") and p["rank"] <= 4)
        props["src"] = "text"
        out.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": p["coords"]}, "properties": props})

    for f in out:
        pr = f["properties"]
        if pr["area"]:
            label = next((lined[k] for k in map(lambda k: k.removeprefix("the "), keys_for(pr["name"], pr.get("alt_names", []))) if k in lined), None)
            if label:
                pr["line_label"] = label

    (DATA / "places_all.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": out},
                                                        ensure_ascii=False, separators=(",", ":")))
    (DATA / "features_all.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": gaz_features},
                                                          ensure_ascii=False, separators=(",", ":")))
    (DATA / "routes.json").write_text(json.dumps(routes, ensure_ascii=False, separators=(",", ":")))
    (DATA / "meta.json").write_text(json.dumps({"tolkien_scale": TOLKIEN_SCALE, "m_per_deg": M_PER_DEG,
                                                "origin_m": ORIGIN}))
    print(f"places {len(out)} ({len(kept)} from texts), features {len(gaz_features)}, routes {len(routes)}")


if __name__ == "__main__":
    main()
