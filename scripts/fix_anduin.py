import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import geo

RIVERS = ROOT / "web" / "data" / "rivers.geojson"
CITY = (1.08461, -3.42369)
HARLOND_REACH = [
    (11.73, -3.27), (10.2, -3.05), (8.6, -2.95), (7.2, -2.9), (5.8, -2.78), (4.6, -2.55),
    (3.7243, -1.8843), (3.0516, -2.1825), (2.4898, -2.3732), (2.1908, -2.7251), (1.7998, -3.3196),
    (1.2036, -3.5918), (0.6, -4.0), (0.0, -4.55), (-0.57, -5.12),
]


def reach():
    return [list(geo.offset(CITY, x, y)) for x, y in geo.catmull(HARLOND_REACH, 8, closed=False)]


def nearest(coords, pt):
    return min(range(len(coords)), key=lambda i: math.dist(coords[i], pt))


def main():
    data = json.load(open(RIVERS))
    new = reach()
    start, end = new[0], new[-1]
    for f in data["features"]:
        if f["geometry"]["type"] != "LineString" or f["properties"].get("name") != "Anduin (Great River)":
            continue
        c = f["geometry"]["coordinates"]
        i, j = nearest(c, start), nearest(c, end)
        if i >= j or max(math.dist(c[i], start), math.dist(c[j], end)) > 0.02:
            continue
        f["geometry"]["coordinates"] = c[:i] + [[round(a, 5), round(b, 5)] for a, b in new] + c[j + 1:]
        with open(RIVERS, "w") as fh:
            json.dump(data, fh, separators=(",", ":"))
        print("anduin reach replaced: vertices", j - i + 1, "->", len(new))
        return
    sys.exit("no Anduin line spans the Harlond reach")


if __name__ == "__main__":
    main()
