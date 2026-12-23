import argparse
import ast
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import geo
from apply_warp import APPLIED, ROOT, check_field, field_hash, load_state, snapshot_path, take_snapshot
from warp import Warp

SCRIPTS = ROOT / "scripts"
K = geo.MAP_M_PER_MILE / geo.M_PER_DEG
CITY_OLD = (1.08461, -3.42369)
CITY_CORE = 0.55
CITY_FEATHER = 1.0

TERRAIN_SPEC_NAMES = ["RANGES", "SUMMITS", "VOLCANO", "GAPS", "DALES", "WALL", "ISLANDS", "EASE", "VALES", "PADS", "TORS", "UPLAND", "LAKE_LEVELS", "CLIFFS"]


class Edit:
    def __init__(self, node, value):
        self.node = node
        self.value = value


def number(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        return -float(node.operand.value)
    return None


def decimals(source, node):
    text = ast.get_source_segment(source, node)
    body = text.lstrip("-")
    return len(body.split(".")[1]) if "." in body else 0


def pair_nodes(node, kinds=(ast.Tuple,)):
    if isinstance(node, kinds) and len(node.elts) >= 2:
        a, b = node.elts[0], node.elts[1]
        if number(a) is not None and number(b) is not None:
            return a, b
    return None


def collect_pairs(root, kinds=(ast.Tuple,)):
    out = []
    for node in ast.walk(root):
        p = pair_nodes(node, kinds)
        if p and not any(isinstance(e, (ast.Tuple, ast.List)) for e in node.elts):
            out.append(p)
    return out


def assignment_values(tree, names):
    found = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            if stmt.targets[0].id in names:
                found[stmt.targets[0].id] = stmt.value
    missing = set(names) - set(found)
    if missing:
        raise SystemExit(f"assignments not found: {sorted(missing)}")
    return found


def fmt(value, places):
    return f"{value:.{places}f}"


def world_edit(w, source, pair, min_places):
    a, b = pair
    lon, lat = number(a), number(b)
    nlon, nlat = (float(v) for v in w.forward(lon, lat))
    places = max(decimals(source, a), decimals(source, b), min_places)
    return [Edit(a, fmt(nlon, places)), Edit(b, fmt(nlat, places))]


def local_warp(w, c_new, point):
    x, y = point
    wl = (CITY_OLD[0] + x * K, CITY_OLD[1] + y * K)
    nlon, nlat = (float(v) for v in w.forward(*wl))
    nx, ny = (nlon - c_new[0]) / K, (nlat - c_new[1]) / K
    r = math.hypot(x, y)
    weight = min(max((r - CITY_CORE) / CITY_FEATHER, 0.0), 1.0)
    return x + weight * (nx - x), y + weight * (ny - y)


def local_edit(w, c_new, source, pair, places=2):
    a, b = pair
    nx, ny = local_warp(w, c_new, (number(a), number(b)))
    return [Edit(a, fmt(nx, places)), Edit(b, fmt(ny, places))]


def apply_edits(source, edits):
    lines = source.split("\n")
    spans = []
    for e in edits:
        n = e.node
        if n.lineno != n.end_lineno:
            raise SystemExit(f"multi-line literal at line {n.lineno}")
        spans.append((n.lineno - 1, n.col_offset, n.end_col_offset, e.value))
    for row, start, end, value in sorted(spans, reverse=True):
        line = lines[row]
        lines[row] = line[:start] + value + line[end:]
    return "\n".join(lines)


def relax_edits(w, source, tree):
    edits = []
    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and getattr(call.func, "id", "") == "dict"):
            continue
        kw = {k.arg: k.value for k in call.keywords}
        if not {"lon0", "lon1", "lat0", "lat1"} <= set(kw):
            continue
        lon0, lon1, lat0, lat1 = (number(kw[k]) for k in ("lon0", "lon1", "lat0", "lat1"))
        n = 21
        lats = [lat0 + (lat1 - lat0) * i / (n - 1) for i in range(n)]
        lons = [lon0 + (lon1 - lon0) * i / (n - 1) for i in range(n)]
        new = {
            "lon0": sum(float(w.forward(lon0, la)[0]) for la in lats) / n,
            "lon1": sum(float(w.forward(lon1, la)[0]) for la in lats) / n,
            "lat0": sum(float(w.forward(lo, lat0)[1]) for lo in lons) / n,
            "lat1": sum(float(w.forward(lo, lat1)[1]) for lo in lons) / n,
        }
        for key, value in new.items():
            edits.append(Edit(kw[key], fmt(value, max(decimals(source, kw[key]), 3))))
    return edits


def terrain_specs(w, source):
    tree = ast.parse(source)
    edits = []
    values = assignment_values(tree, TERRAIN_SPEC_NAMES)
    for name, node in values.items():
        for pair in collect_pairs(node):
            edits += world_edit(w, source, pair, 3)
    edits += relax_edits(w, source, ast.parse(source))
    return edits


def canon(w, source):
    tree = ast.parse(source)
    node = assignment_values(tree, ["POSITION_FIX"])["POSITION_FIX"]
    edits = []
    for pair in collect_pairs(node):
        edits += world_edit(w, source, pair, 3)
    return edits


def build_terrain(w, source):
    tree = ast.parse(source)
    values = assignment_values(tree, ["WASTE_ASH", "WASTE_BARREN", "WASTE_DUN"])
    edits = []
    for node in values.values():
        for pair in collect_pairs(node):
            edits += world_edit(w, source, pair, 2)
    circles = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "circle"
               and len(n.args) >= 2 and number(n.args[0]) is not None and number(n.args[1]) is not None
               and abs(number(n.args[0]) - 2.11) < 1e-9]
    if len(circles) != 1:
        raise SystemExit("expected exactly one circle(2.11, ...) call in build_terrain.py")
    edits += world_edit(w, source, (circles[0].args[0], circles[0].args[1]), 2)
    return edits


def warp_fit(w, source):
    tree = ast.parse(source)
    values = assignment_values(tree, ["VIA_COORDS", "PIN_POINT"])
    edits = []
    for node in values.values():
        for pair in collect_pairs(node, (ast.Tuple, ast.List)):
            edits += world_edit(w, source, pair, 4)
    return edits


def new_city(w):
    lon, lat = (float(v) for v in w.forward(*CITY_OLD))
    return round(lon, 5), round(lat, 5)


def minas_tirith(w, source):
    tree = ast.parse(source)
    c_new = new_city(w)
    edits = []
    c_assign = assignment_values(tree, ["C"])["C"]
    a, b = c_assign.elts
    edits += [Edit(a, fmt(c_new[0], 5)), Edit(b, fmt(c_new[1], 5))]
    values = assignment_values(tree, ["ring_ctrl", "WEST", "new_roads", "rill_defs"])
    for node in values.values():
        for pair in collect_pairs(node):
            edits += local_edit(w, c_new, source, pair)
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id in ("EXT_N", "EXT_S"):
            for pair in collect_pairs(stmt.value):
                edits += local_edit(w, c_new, source, pair)
        if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id in ("ne", "bank", "q0", "q1"):
            for call in ast.walk(stmt.value):
                if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "Point" and len(call.args) == 2:
                    if number(call.args[0]) is not None and number(call.args[1]) is not None:
                        edits += local_edit(w, c_new, source, (call.args[0], call.args[1]))
        if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id.startswith("gp_"):
            call = stmt.value
            if getattr(call.func, "id", "") == "gate_on_ring":
                pair = pair_nodes(call.args[1])
                edits += local_edit(w, c_new, source, pair)
    return edits


def fix_anduin(w, source):
    tree = ast.parse(source)
    c_new = new_city(w)
    values = assignment_values(tree, ["CITY", "HARLOND_REACH"])
    a, b = values["CITY"].elts
    edits = [Edit(a, fmt(c_new[0], 5)), Edit(b, fmt(c_new[1], 5))]
    for pair in collect_pairs(values["HARLOND_REACH"]):
        edits += local_edit(w, c_new, source, pair, 4)
    return edits


TARGETS = {
    "terrain_specs.py": terrain_specs,
    "canon.py": canon,
    "build_terrain.py": build_terrain,
    "warp_fit.py": warp_fit,
    "build_minas_tirith.py": minas_tirith,
    "fix_anduin.py": fix_anduin,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    state = load_state()
    if state.get("literals") and not args.force:
        raise SystemExit("script literals already warped; --force re-warps from the pre-warp snapshots and discards later hand edits")
    check_field(args.force)
    w = Warp.load()
    paths = [SCRIPTS / n for n in TARGETS]
    take_snapshot(paths)
    for path in paths:
        source = snapshot_path(path).read_text()
        edits = TARGETS[path.name](w, source)
        out = apply_edits(source, edits)
        ast.parse(out)
        path.write_text(out)
        print(f"{path.name}: {len(edits)} numbers")
    state["literals"] = True
    state["field"] = field_hash()
    APPLIED.write_text(json.dumps(state, indent=1))


if __name__ == "__main__":
    main()
