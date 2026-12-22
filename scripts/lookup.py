import json
import sys
from pathlib import Path

from shapely.geometry import shape, Point
from shapely.ops import nearest_points

sys.path.insert(0, str(Path(__file__).parent))
from geo import miles, offset, bearing_offset

DATA = Path(__file__).resolve().parent.parent / "web" / "data"


def fc(name):
    return json.load(open(DATA / f"{name}.geojson"))["features"]


def places():
    out = [(f["properties"]["name"], f["geometry"]["coordinates"], "base") for f in fc("places") if f["properties"].get("name")]
    gz = DATA / "gazetteer"
    if gz.exists():
        for p in sorted(gz.glob("*.json")):
            for pl in json.load(open(p)).get("places", []):
                if pl.get("name"):
                    out.append((pl["name"], pl["coords"], pl["id"]))
    return out


def cmd_place(q):
    q = q.lower()
    for n, c, src in sorted(places(), key=lambda r: (r[0], r[2])):
        if q in n.lower():
            print(f"{n}: [{c[0]:.5f}, {c[1]:.5f}]  {src}")


def cmd_near(lon, lat, radius=25):
    p = Point(lon, lat)
    rows = []
    for n, c, _ in places():
        d = miles(c, (lon, lat))
        if d <= radius:
            rows.append((d, "place", n, c))
    for layer in ("rivers", "roads", "lakes", "forests", "wetlands"):
        for f in fc(layer):
            name = f["properties"].get("name")
            g = shape(f["geometry"])
            q = nearest_points(g, p)[0]
            d = miles((q.x, q.y), (lon, lat))
            if d <= radius and (name or layer in ("roads", "lakes")):
                rows.append((d, layer, name or f"(unnamed {layer[:-1]})", [round(q.x, 5), round(q.y, 5)]))
    seen = set()
    for d, layer, name, c in sorted(rows):
        key = (layer, name)
        if key in seen:
            continue
        seen.add(key)
        print(f"{d:6.1f} mi  {layer:8s} {name}  nearest point [{c[0]:.5f}, {c[1]:.5f}]")


def cmd_river(name, lon, lat):
    p = Point(lon, lat)
    best = None
    for f in fc("rivers") + fc("roads"):
        n = f["properties"].get("name") or ""
        if name.lower() in n.lower():
            q = nearest_points(shape(f["geometry"]), p)[0]
            d = miles((q.x, q.y), (lon, lat))
            if best is None or d < best[0]:
                best = (d, n, q)
    if best:
        print(f"{best[1]}: nearest point [{best[2].x:.5f}, {best[2].y:.5f}] at {best[0]:.2f} mi")
    else:
        print("no match")


def cmd_offset(lon, lat, east, north):
    c = offset((lon, lat), east, north)
    print(f"[{c[0]:.5f}, {c[1]:.5f}]")


def cmd_bearing(lon, lat, dist, deg):
    c = bearing_offset((lon, lat), dist, deg)
    print(f"[{c[0]:.5f}, {c[1]:.5f}]")


def cmd_dist(a_lon, a_lat, b_lon, b_lat):
    print(f"{miles((a_lon, a_lat), (b_lon, b_lat)):.2f} mi")


USAGE = """usage:
  lookup.py place <substring>                 canon + gazetteer place coordinates
  lookup.py near <lon> <lat> [radius_mi]      places, rivers, roads, lakes, forests near a point
  lookup.py river <name> <lon> <lat>          nearest point on a named river or road
  lookup.py offset <lon> <lat> <east_mi> <north_mi>
  lookup.py bearing <lon> <lat> <miles> <bearing_deg>   0=north 90=east
  lookup.py dist <lon> <lat> <lon> <lat>"""

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(USAGE)
    elif a[0] == "place":
        cmd_place(" ".join(a[1:]))
    elif a[0] == "near":
        cmd_near(float(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 25)
    elif a[0] == "river":
        cmd_river(a[1], float(a[2]), float(a[3]))
    elif a[0] == "offset":
        cmd_offset(*map(float, a[1:5]))
    elif a[0] == "bearing":
        cmd_bearing(*map(float, a[1:5]))
    elif a[0] == "dist":
        cmd_dist(*map(float, a[1:5]))
    else:
        print(USAGE)
