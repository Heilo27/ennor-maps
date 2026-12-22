import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RIVERS = ROOT / "web" / "data" / "rivers.geojson"
PATCH = ROOT / "scripts" / "river_fixes.json"


def key(coords):
    return (tuple(coords[0]), tuple(coords[-1]), len(coords))


def main():
    raw = RIVERS.read_text(encoding="utf-8")
    data = json.loads(raw)
    patch = json.loads(PATCH.read_text(encoding="utf-8"))
    features = data["features"]
    index = {key(f["geometry"]["coordinates"]): i for i, f in enumerate(features) if f["geometry"]["type"] == "LineString"}
    applied = 0
    missing = []
    for entry in patch["replace"]:
        i = index.get((tuple(entry["from"][0]), tuple(entry["from"][1]), entry["from"][2]))
        if i is not None:
            features[i] = entry["feature"]
            applied += 1
        elif key(entry["feature"]["geometry"]["coordinates"]) not in index:
            missing.append(entry["from"])
    for feature in patch["add"]:
        if key(feature["geometry"]["coordinates"]) not in index:
            features.append(feature)
            applied += 1
    if missing:
        sys.exit(f"{len(missing)} rivers no longer match the patch: {missing[:3]}")
    RIVERS.write_text(json.dumps(data, indent=1, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    print(f"river fixes applied: {applied}")


if __name__ == "__main__":
    main()
