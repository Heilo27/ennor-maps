import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import geo

RIVERS = ROOT / "web" / "data" / "rivers.geojson"
CITY = (1.16369, -3.38114)
HARLOND_REACH = [
    (10.6451, -4.4721), (9.2113, -4.0853), (7.6838, -3.8099), (6.3390, -3.6062), (5.0095, -3.3341), (3.8977, -2.9772),
    (3.1947, -2.2317), (2.4785, -2.4491), (1.8930, -2.5734), (1.5269, -2.8830), (1.0188, -3.4179),
    (0.3822, -3.6161), (-0.2913, -3.9448), (-0.9923, -4.4106), (-1.6686, -4.8980),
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
