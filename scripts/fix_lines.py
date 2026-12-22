import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"
PATCH = ROOT / "scripts" / "line_fixes.json"


def key(coords):
    return (tuple(coords[0]), tuple(coords[-1]), len(coords))


def apply(layer, patch):
    path = DATA / f"{layer}.geojson"
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    features = data["features"]
    index = {key(f["geometry"]["coordinates"]): i for i, f in enumerate(features) if f["geometry"]["type"] == "LineString"}
    applied = 0
    missing = []
    for entry in patch.get("replace", []):
        i = index.get((tuple(entry["from"][0]), tuple(entry["from"][1]), entry["from"][2]))
        if i is not None:
            features[i] = entry["feature"]
            applied += 1
        elif key(entry["feature"]["geometry"]["coordinates"]) not in index:
            missing.append(entry["from"])
    for feature in patch.get("add", []):
        if key(feature["geometry"]["coordinates"]) not in index:
            features.append(feature)
            applied += 1
    if missing:
        sys.exit(f"{len(missing)} {layer} lines no longer match the patch: {missing[:3]}")
    kwargs = {"ensure_ascii": False, "indent": 1} if "\n " in raw else {"ensure_ascii": False, "separators": (",", ":")}
    path.write_text(json.dumps(data, **kwargs) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    print(f"{layer} fixes applied: {applied}")


def main():
    for layer, patch in json.loads(PATCH.read_text(encoding="utf-8")).items():
        apply(layer, patch)


if __name__ == "__main__":
    main()
