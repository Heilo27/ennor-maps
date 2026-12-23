import json
import sys
from pathlib import Path

from shapely.geometry import mapping, shape
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"
PATCH = ROOT / "scripts" / "line_fixes.json"


def key(feature):
    coords = feature["geometry"]["coordinates"]
    return (tuple(coords[0]), tuple(coords[-1]), feature["properties"].get("n0", len(coords)))


def apply(layer, patch):
    path = DATA / f"{layer}.geojson"
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    features = data["features"]
    index = {key(f): i for i, f in enumerate(features) if f["geometry"]["type"] == "LineString"}
    applied = 0
    missing = []
    for entry in patch.get("replace", []):
        i = index.get((tuple(entry["from"][0]), tuple(entry["from"][1]), entry["from"][2]))
        if i is not None:
            features[i] = entry["feature"]
            applied += 1
        elif key(entry["feature"]) not in index:
            missing.append(entry["from"])
    for feature in patch.get("add", []):
        if key(feature) not in index:
            features.append(feature)
            applied += 1
    if missing:
        sys.exit(f"{len(missing)} {layer} lines no longer match the patch: {missing[:3]}")
    kwargs = {"ensure_ascii": False, "indent": 1} if "\n " in raw else {"ensure_ascii": False, "separators": (",", ":")}
    path.write_text(json.dumps(data, **kwargs) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    print(f"{layer} fixes applied: {applied}")


def repair_land():
    path = DATA / "land.geojson"
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    repaired = 0
    for feature in data["features"]:
        geometry = shape(feature["geometry"])
        if geometry.is_valid:
            continue
        fixed = make_valid(geometry)
        parts = getattr(fixed, "geoms", [fixed])
        polygon = max((part for part in parts if part.geom_type == "Polygon"), key=lambda part: part.area)
        feature["geometry"] = mapping(polygon)
        repaired += 1
    if repaired:
        kwargs = {"ensure_ascii": False, "indent": 1} if "\n " in raw else {"ensure_ascii": False, "separators": (",", ":")}
        path.write_text(json.dumps(data, **kwargs) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    print(f"land polygons repaired: {repaired}")


def main():
    for layer, patch in json.loads(PATCH.read_text(encoding="utf-8")).items():
        apply(layer, patch)
    repair_land()


if __name__ == "__main__":
    main()
