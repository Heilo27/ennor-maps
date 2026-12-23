import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from geo import miles
from warp import MILES_PER_DEG, ROOT, SCALE_DIR, Grid, Warp

K = MILES_PER_DEG
DATA = ROOT / "web" / "data"
CONSTRAINTS_JSON = SCALE_DIR / "constraints.json"
LOCAL_JSON = SCALE_DIR / "local_distances.json"
FIT_TABLE_JSON = SCALE_DIR / "warp_fit_table.json"
LOCAL_TABLE_JSON = SCALE_DIR / "warp_local_table.json"
PREVIEW_PNG = SCALE_DIR / "warp_preview.png"

CLASS_PARAMS = {
    "appendix": {"band": 0.02, "weight": 1.0, "delta": 0.25},
    "narrator": {"band": 0.03, "weight": 1.0, "delta": 0.25},
    "firm": {"band": 0.04, "weight": 0.7, "delta": 0.25},
    "estimate": {"band": 0.15, "weight": 0.12, "delta": 0.08},
    "guess": {"band": 0.20, "weight": 0.05, "delta": 0.08},
    "unverified": {"band": 0.20, "weight": 0.0, "delta": 0.08},
    "local": {"band": 0.015, "weight": 0.6, "delta": 0.25},
}

STATEMENT = {
    "shire-moors-marshes": ("narrator", "and fifty"),
    "trollshaws-ravine": ("narrator", "A mile further on"),
    "moria-westgate-hall": ("estimate", "some"),
    "mordor-spring-isenmouthe": ("narrator", "twenty miles away"),
    "shire-fardowns-bridge": ("narrator", "stretched"),
    "shire-bridge-bagend": ("estimate", "a good"),
    "shire-bridge-frogmorton": ("estimate", "about"),
    "shire-frogmorton-bywater": ("estimate", "about"),
    "shire-bywater-tuckborough": ("estimate", "or so"),
    "shire-bywater-waymeet": ("estimate", "Cotton"),
    "shire-glade-ferry": ("firm", "straight line"),
    "shire-maggot-ferry": ("estimate", "or more"),
    "shire-ferry-bridge": ("estimate", "ten north"),
    "eriador-bree-fornost": ("firm", "or more"),
    "eriador-forochel-shire": ("unverified", "hardly more"),
    "eriador-rivendell-hollin": ("estimate", "crow"),
    "wild-caradhras-doors": ("guess", "some, maybe"),
    "wild-moria-doors-gates": ("firm", "cannot be less"),
    "wild-gates-lorien": ("estimate", "little more"),
    "lorien-caras-hythe": ("estimate", "some"),
    "lorien-cerin-sarn": ("guess", "I guess"),
    "route-boromir": ("guess", "reckoned"),
    "rohan-emynmuil-fangorn": ("firm", "measured"),
    "rohan-edoras-fords": ("narrator", "bird flies"),
    "rohan-coomb-fords": ("firm", "five"),
    "rohan-fords-isengardgate": ("firm", "ten more"),
    "rohan-nancurunir-gate": ("narrator", "or more"),
    "whole-barad-orthanc": ("estimate", "or more"),
    "rohan-isengard-edoras": ("firm", "more than"),
    "whole-isengard-minastirith": ("firm", "wind speed"),
    "whole-edoras-minastirith": ("firm", "Theoden"),
    "rohan-edoras-willows": ("narrator", "twelve"),
    "rohan-erech-pelargir": ("firm", "Aragorn"),
    "gondor-pelargir-harlond": ("firm", "forty-two"),
    "gondor-faramir-parting-mt": ("guess", "some, bird"),
    "gondor-osgiliath-halt": ("narrator", "five"),
    "gondor-crossroads-morannon": ("estimate", "some"),
    "mordor-morannon-crossroads": ("guess", "nearly"),
    "gondor-glade-anduin": ("estimate", "close on"),
    "gondor-glade-henneth": ("estimate", "somewhat less"),
    "mordor-morgai-orodruin": ("estimate", "at least"),
    "mordor-isenmouthe-orodruin": ("guess", "looks"),
}

VIA_COORDS = {"Fords of Isen": [-1.82162, -1.99538], "Tharbad": [-2.93401, -0.86848]}

LOCAL_TOLERANCE = 0.03
PIN_POINT = (-4.33064, 0.41886)
BAND_SCALE = 0.03
SOFT_EPS = 0.004
SPEC_STEP = 0.05
PASS_EPS = 0.004


@dataclass
class Constraint:
    id: str
    kind: str
    precision: str
    text: float
    cls: str
    cue: str
    band: float
    weight: float
    delta: float
    points: np.ndarray
    axis: str = ""
    a_name: str = ""
    b_name: str = ""
    quote: str = ""
    ref: str = ""
    map_now_recorded: float = 0.0
    seg_matrix: object = field(default=None, repr=False)


def load_features(layer):
    return json.load(open(DATA / f"{layer}.geojson"))["features"]


def nearest_vertex(coords, p):
    best = min(range(len(coords)), key=lambda i: miles(p, coords[i]))
    return best, miles(p, coords[best])


def route_points(layer_features, name, a, b):
    best = None
    for f in layer_features:
        if f["properties"].get("name") != name:
            continue
        coords = f["geometry"]["coordinates"]
        ia, da = nearest_vertex(coords, a)
        ib, db = nearest_vertex(coords, b)
        if best is None or da + db < best[0]:
            best = (da + db, coords, ia, ib)
    if best is None:
        return None
    _, coords, ia, ib = best
    lo, hi = sorted((ia, ib))
    pts = coords[lo : hi + 1]
    if ia > ib:
        pts = pts[::-1]
    return np.array(pts, dtype=float)


def sub_path(coords, start, end):
    coords = np.array(coords, dtype=float)
    if start is None or end is None:
        return coords
    ia, _ = nearest_vertex(coords, start)
    ib, _ = nearest_vertex(coords, end)
    lo, hi = sorted((ia, ib))
    pts = coords[lo : hi + 1]
    return pts[::-1] if ia > ib else pts


def spec_part(part, roads, journeys):
    start, end = part.get("start"), part.get("end")
    if "waypoints" in part:
        return np.array(part["waypoints"], dtype=float)
    if "journey" in part:
        coords = journeys[part["journey"]]["legs"][part["leg"]]["path"]
    else:
        key = part["road"]
        feature = roads[key] if isinstance(key, int) else next(f for f in roads if f["properties"].get("name") == key)
        coords = feature["geometry"]["coordinates"]
    pts = sub_path(coords, start, end)
    return pts[::-1] if part.get("reverse") else pts


def densify(points, step=SPEC_STEP):
    out = [points[0]]
    for p, q in zip(points[:-1], points[1:]):
        n = max(1, int(np.ceil(np.hypot(*(q - p)) / step)))
        for t in range(1, n + 1):
            out.append(p + (q - p) * t / n)
    return np.array(out)


def path_from_spec(spec, a, b, roads, journeys):
    parts = [np.array([a], dtype=float)]
    parts += [spec_part(part, roads, journeys) for part in spec]
    parts.append(np.array([b], dtype=float))
    return densify(np.concatenate(parts))


def build_constraints(overrides=None):
    overrides = overrides or {}
    raw = json.load(open(CONSTRAINTS_JSON))
    missing = [c["id"] for c in raw if c["id"] not in STATEMENT]
    extra = [k for k in STATEMENT if k not in {c["id"] for c in raw}]
    if missing or extra:
        raise SystemExit(f"STATEMENT mismatch: missing {missing} extra {extra}")
    rivers = load_features("rivers")
    roads = load_features("roads")
    journeys = {j["id"]: j for j in json.load(open(DATA / "routes.json"))}
    out = []
    for c in raw:
        cls, cue = overrides.get(c["id"], STATEMENT[c["id"]])
        prm = CLASS_PARAMS[cls]
        a, b = c["a_coords"], c["b_coords"]
        axis = c.get("axis") or ""
        pts = None
        if c.get("path_spec"):
            pts = path_from_spec(c["path_spec"], a, b, roads, journeys)
        elif c.get("via"):
            pts = np.array([a] + [VIA_COORDS[v] for v in c["via"]] + [b], dtype=float)
        elif c["kind"] == "by-road" and c.get("route"):
            pts = route_points(roads, c["route"], a, b)
        elif c["kind"] == "by-river" and c.get("route"):
            pts = route_points(rivers, c["route"], a, b)
        if pts is None:
            pts = np.array([a, b], dtype=float)
        out.append(
            Constraint(
                id=c["id"], kind=c["kind"], precision=c["precision"], text=float(c["text_miles"]), cls=cls, cue=cue,
                band=prm["band"], weight=prm["weight"], delta=prm["delta"], points=pts, axis=axis,
                a_name=c["a"], b_name=c["b"], quote=c["quote"], ref=c["ref"], map_now_recorded=float(c["map_miles_now"]),
            )
        )
    return out


def build_local_constraints():
    out = []
    prm = CLASS_PARAMS["local"]
    for e in json.load(open(LOCAL_JSON)):
        pts = np.array([e["a_coords"], e["b_coords"]], dtype=float)
        before = path_miles(pts)
        out.append(
            Constraint(
                id="local:" + e["id"], kind="straight", precision="exact", text=before, cls="local", cue="keep",
                band=prm["band"], weight=prm["weight"], delta=prm["delta"], points=pts,
            )
        )
    return out


def path_miles(points, axis=""):
    d = np.diff(points, axis=0)
    if axis == "ns":
        return K * abs(d[:, 1].sum())
    if axis == "ew":
        return K * abs(d[:, 0].sum())
    return K * np.hypot(d[:, 0], d[:, 1]).sum()


def warped_points(warp, points):
    x, y = warp.forward(points[:, 0], points[:, 1])
    return np.stack([x, y], axis=1)


def sparse():
    import scipy.sparse as sp
    return sp


def segment_matrix(grid, points):
    sp = sparse()
    idx, w, _, _ = grid.stencil(points[:, 0], points[:, 1])
    m = len(points)
    rows = np.repeat(np.arange(m), 4)
    interp = sp.csr_matrix((w.ravel(), (rows, idx.ravel())), shape=(m, grid.count))
    diff = sp.diags([-np.ones(m - 1), np.ones(m - 1)], [0, 1], shape=(m - 1, m), format="csr")
    return diff @ interp


def soft_hinge(v, eps=SOFT_EPS):
    root = np.sqrt(v * v + eps * eps)
    return 0.5 * (v + root), 0.5 * (1.0 + v / root)


def excess_of(c, d):
    e = d / c.text - 1.0
    if c.precision == "at-least":
        x, dx = soft_hinge(-e - c.band)
        return x, -dx / c.text
    if c.precision == "at-most":
        x, dx = soft_hinge(e - c.band)
        return x, dx / c.text
    xp, dp = soft_hinge(e - c.band)
    xm, dm = soft_hinge(-e - c.band)
    return xp + xm, (dp - dm) / c.text


def robust(c, x, dx_dd):
    s = np.sqrt(c.weight) / BAND_SCALE
    if x <= c.delta:
        return s * x, s * dx_dd
    root = np.sqrt(2.0 * c.delta * x - c.delta**2)
    return s * root, s * c.delta / root * dx_dd




def density_field(grid, sigma_deg):
    from scipy.ndimage import gaussian_filter
    pts = np.array([f["geometry"]["coordinates"][:2] for f in load_features("places_all")])
    hist, _, _ = np.histogram2d(
        pts[:, 1], pts[:, 0],
        bins=[grid.ny, grid.nx],
        range=[[grid.y0 - grid.h / 2, grid.y1 + grid.h / 2], [grid.x0 - grid.h / 2, grid.x1 + grid.h / 2]],
    )
    dens = gaussian_filter(hist, sigma_deg / grid.h, mode="constant")
    ref = np.percentile(dens[dens > 1e-6], 90)
    return np.clip(dens / ref, 0.0, 1.0).ravel(), dens


class Problem:
    def __init__(self, grid, constraints, lam_lo, lam_hi, rho_gamma, plate, dmin, dmax, hinge, logdet, border_weight, border_margin, density_sigma):
        sp = sparse()
        self.sp = sp
        self.grid = grid
        self.constraints = constraints
        self.n = grid.count
        self.dmin = dmin
        self.dmax = dmax
        self.hinge = hinge
        self.logdet0 = logdet
        self.rho, _ = density_field(grid, density_sigma)
        for c in constraints:
            c.seg_matrix = segment_matrix(grid, c.points)
        self.build_cells(lam_lo, lam_hi, rho_gamma)
        self.build_plate(plate)
        self.build_anchors(border_weight, border_margin)

    def build_cells(self, lam_lo, lam_hi, rho_gamma):
        sp, g = self.sp, self.grid
        gp = 0.5 / np.sqrt(3.0)
        ci, cj = np.meshgrid(np.arange(g.nx - 1), np.arange(g.ny - 1))
        ci, cj = ci.ravel(), cj.ravel()
        xs, ys = [], []
        for ox in (0.5 - gp, 0.5 + gp):
            for oy in (0.5 - gp, 0.5 + gp):
                xs.append(g.x0 + (ci + ox) * g.h)
                ys.append(g.y0 + (cj + oy) * g.h)
        x = np.concatenate(xs)
        y = np.concatenate(ys)
        idx, w, wdx, wdy = g.stencil(x, y)
        m = len(x)
        rows = np.repeat(np.arange(m), 4)
        self.Dx = sp.csr_matrix((wdx.ravel(), (rows, idx.ravel())), shape=(m, self.n))
        self.Dy = sp.csr_matrix((wdy.ravel(), (rows, idx.ravel())), shape=(m, self.n))
        rho_gp = (self.rho[idx] * w).sum(-1) ** rho_gamma
        self.lam0 = lam_lo + (lam_hi - lam_lo) * rho_gp
        self.lam = self.lam0
        self.logdet = self.logdet0
        cx, cy = g.nx - 1, g.ny - 1
        cell = np.arange(cx * cy).reshape(cy, cx)
        rows, cols, vals = [], [], []
        r = 0
        for k in range(4):
            base = k * cx * cy
            for a, b in ((cell[:, 1:], cell[:, :-1]), (cell[1:, :], cell[:-1, :])):
                count = a.size
                rr = np.arange(r, r + count)
                rows += [rr, rr]
                cols += [base + a.ravel(), base + b.ravel()]
                vals += [np.ones(count), -np.ones(count)]
                r += count
        self.S = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r, 4 * cx * cy))

    def build_plate(self, plate):
        sp, g = self.sp, self.grid
        nx, ny = g.nx, g.ny
        ii, jj = np.meshgrid(np.arange(nx), np.arange(ny))
        node = (jj * nx + ii)

        def stencil_matrix(mask, offsets, scale):
            rows_idx = np.nonzero(mask.ravel())[0]
            r = np.arange(len(rows_idx))
            cols, vals, rr = [], [], []
            for (di, dj), coef in offsets:
                cols.append(node.ravel()[rows_idx] + dj * nx + di)
                vals.append(np.full(len(rows_idx), coef * scale))
                rr.append(r)
            return sp.csr_matrix((np.concatenate(vals), (np.concatenate(rr), np.concatenate(cols))), shape=(len(rows_idx), self.n))

        inner_x = (ii >= 1) & (ii <= nx - 2)
        inner_y = (jj >= 1) & (jj <= ny - 2)
        cell = (ii <= nx - 2) & (jj <= ny - 2)
        s = plate / g.h
        dxx = stencil_matrix(inner_x, [((-1, 0), 1.0), ((0, 0), -2.0), ((1, 0), 1.0)], s)
        dyy = stencil_matrix(inner_y, [((0, -1), 1.0), ((0, 0), -2.0), ((0, 1), 1.0)], s)
        dxy = stencil_matrix(cell, [((0, 0), 1.0), ((1, 0), -1.0), ((0, 1), -1.0), ((1, 1), 1.0)], s * np.sqrt(2.0))
        T = sp.vstack([dxx, dyy, dxy]).tocsr()
        self.plate_J0 = sp.block_diag([T, T]).tocsr()
        self.plate_J = self.plate_J0

    def build_anchors(self, border_weight, border_margin):
        sp, g = self.sp, self.grid
        gx, gy = g.node_xy()
        edge = np.minimum.reduce([gx - g.x0, g.x1 - gx, gy - g.y0, g.y1 - gy])
        t = np.clip(1.0 - edge / border_margin, 0.0, 1.0)
        smooth = t * t * (3 - 2 * t)
        a = (1e-3 + border_weight * smooth) / 0.05
        self.anchor_J = sp.diags(np.concatenate([a, a]))
        idx, w, wdx, wdy = g.stencil(np.array([PIN_POINT[0]]), np.array([PIN_POINT[1]]))
        pin = sp.csr_matrix((w.ravel(), (np.zeros(4, dtype=int), idx.ravel())), shape=(1, self.n))
        gx_row = sp.csr_matrix((wdx.ravel(), (np.zeros(4, dtype=int), idx.ravel())), shape=(1, self.n))
        gy_row = sp.csr_matrix((wdy.ravel(), (np.zeros(4, dtype=int), idx.ravel())), shape=(1, self.n))
        zero = sp.csr_matrix((1, self.n))
        scale = 200.0
        self.pin_J = sp.vstack([sp.hstack([pin, zero]), sp.hstack([zero, pin]), sp.hstack([-gy_row, gx_row])]).tocsr() * scale

    def set_stiffness(self, factor):
        self.lam = self.lam0 * factor
        self.plate_J = self.plate_J0 * factor
        self.logdet = self.logdet0 * factor

    def constraint_block(self, ux, uy):
        sp = self.sp
        rs, rows = [], []
        for c in self.constraints:
            pts = c.points
            ix, iy = c.seg_matrix @ ux, c.seg_matrix @ uy
            dx = np.diff(pts[:, 0]) + ix
            dy = np.diff(pts[:, 1]) + iy
            if c.axis == "ns":
                d = K * abs(dy.sum())
                direction = np.sign(dy.sum())
                gx = np.zeros(self.n)
                gy = K * direction * (c.seg_matrix.T @ np.ones_like(dy))
            else:
                ln = np.maximum(np.hypot(dx, dy), 1e-12)
                d = K * ln.sum()
                gx = K * (c.seg_matrix.T @ (dx / ln))
                gy = K * (c.seg_matrix.T @ (dy / ln))
            x, dxdd = excess_of(c, d)
            rv, drv = robust(c, x, dxdd)
            rs.append(rv)
            rows.append(sp.csr_matrix(np.concatenate([gx, gy]) * drv))
        return np.array(rs), sp.vstack(rows).tocsr()

    def arap_block(self, ux, uy):
        sp = self.sp
        a, b = self.Dx @ ux, self.Dy @ ux
        c, d = self.Dx @ uy, self.Dy @ uy
        c11 = (1 + a) ** 2 + c**2 - 1
        c22 = b**2 + (1 + d) ** 2 - 1
        c12 = (1 + a) * b + c * (1 + d)
        lam = self.lam
        r2 = np.sqrt(2.0)
        r = np.concatenate([lam * c11, lam * c22, lam * r2 * c12])
        L = sp.diags(lam)
        dg = sp.diags
        Dx, Dy = self.Dx, self.Dy
        row11 = sp.hstack([dg(2 * (1 + a)) @ Dx, dg(2 * c) @ Dx])
        row22 = sp.hstack([dg(2 * b) @ Dy, dg(2 * (1 + d)) @ Dy])
        row12 = sp.hstack([dg(b) @ Dx + dg(1 + a) @ Dy, dg(1 + d) @ Dx + dg(c) @ Dy])
        J = sp.vstack([L @ row11, L @ row22, (L * r2) @ row12]).tocsr()
        return r, J

    def det_block(self, ux, uy):
        sp = self.sp
        dg = sp.diags
        a, b = self.Dx @ ux, self.Dy @ ux
        c, d = self.Dx @ uy, self.Dy @ uy
        det = (1 + a) * (1 + d) - b * c
        Dx, Dy = self.Dx, self.Dy
        Jdet = sp.hstack([dg(1 + d) @ Dx - dg(c) @ Dy, -dg(b) @ Dx + dg(1 + a) @ Dy]).tocsr()
        wf = self.hinge
        low = np.maximum(0.0, self.dmin - det)
        high = np.maximum(0.0, det - self.dmax)
        r_low = wf * low
        r_high = wf * high
        J_low = dg(-wf * (low > 0)) @ Jdet
        J_high = dg(wf * (high > 0)) @ Jdet
        safe = np.maximum(det, 0.05)
        logd = np.log(safe)
        JL = dg(np.where(det > 0.05, 1.0 / safe, 0.0)) @ Jdet
        r_s = self.logdet * (self.S @ logd)
        J_s = (self.S @ JL) * self.logdet
        return np.concatenate([r_low, r_high, r_s]), sp.vstack([J_low, J_high, J_s]).tocsr()

    def evaluate(self, U):
        sp = self.sp
        ux, uy = U[: self.n], U[self.n :]
        rc, Jc = self.constraint_block(ux, uy)
        ra, Ja = self.arap_block(ux, uy)
        rd, Jd = self.det_block(ux, uy)
        rp = self.plate_J @ U
        rn = self.anchor_J @ U
        rpin = self.pin_J @ U
        r = np.concatenate([rc, ra, rd, rp, rn, rpin])
        J = sp.vstack([Jc, Ja, Jd, self.plate_J, self.anchor_J, self.pin_J]).tocsr()
        parts = {
            "constraints": 0.5 * rc @ rc,
            "arap": 0.5 * ra @ ra,
            "det": 0.5 * rd @ rd,
            "plate": 0.5 * rp @ rp,
            "anchor": 0.5 * (rn @ rn + rpin @ rpin),
        }
        return r, J, parts


def levenberg_marquardt(problem, U0, iterations=120, verbose=True):
    from scipy.sparse.linalg import splu
    sp = problem.sp
    U = U0.copy()
    r, J, parts = problem.evaluate(U)
    cost = 0.5 * r @ r
    mu = 1e-2
    for it in range(iterations):
        g = J.T @ r
        H = (J.T @ J).tocsc()
        diag = H.diagonal() + 1e-9
        improved = False
        while mu < 1e12:
            A = (H + sp.diags(mu * diag)).tocsc()
            step = splu(A).solve(-g)
            Un = U + step
            rn, Jn, pn = problem.evaluate(Un)
            cn = 0.5 * rn @ rn
            if cn < cost:
                rel = (cost - cn) / max(cost, 1e-12)
                U, r, J, parts, cost = Un, rn, Jn, pn, cn
                mu = max(mu / 3.0, 1e-9)
                improved = True
                break
            mu *= 4.0
        if verbose:
            print(f"  it {it:3d} cost {cost:10.4f} mu {mu:9.2e} " + " ".join(f"{k}={v:.3f}" for k, v in parts.items()), flush=True)
        if not improved or rel < 1e-6:
            break
    return U, parts


def fit(constraints, grid, params, verbose=True):
    problem = Problem(
        grid, constraints, params["lam_lo"], params["lam_hi"], params["rho_gamma"], params["plate"], params["dmin"],
        params["dmax"], params["hinge"], params["logdet"], params["border_weight"], params["border_margin"], params["density_sigma"],
    )
    U = np.zeros(2 * grid.count)
    stages = max(int(params["stages"]), 1)
    for k in range(stages):
        frac = k / (stages - 1) if stages > 1 else 1.0
        factor = params["stiff_start"] ** (1.0 - frac)
        problem.set_stiffness(factor)
        if verbose:
            print(f"stage {k + 1}/{stages} stiffness x{factor:.2f}", flush=True)
        U, parts = levenberg_marquardt(problem, U, params["iterations"], verbose)
    return Warp(grid, U[: grid.count], U[grid.count :]), problem, parts


def residual_costs(problem, warp):
    U = np.concatenate([warp.ux, warp.uy])
    rc, _ = problem.constraint_block(U[: problem.n], U[problem.n :])
    return {c.id: 0.5 * float(r) ** 2 for c, r in zip(problem.constraints, rc)}


def fit_table(constraints, warp):
    rows = []
    for c in constraints:
        before = path_miles(c.points, c.axis)
        after = path_miles(warped_points(warp, c.points), c.axis)
        x_before, _ = excess_of(c, before)
        x_after, _ = excess_of(c, after)
        rows.append(
            {
                "id": c.id, "kind": c.kind, "precision": c.precision, "class": c.cls, "cue": c.cue, "band": c.band, "weight": c.weight,
                "text": c.text, "now": round(before, 1), "after": round(after, 1),
                "err_now_pct": round(100 * (before / c.text - 1), 1), "err_after_pct": round(100 * (after / c.text - 1), 1),
                "pass_now": bool(x_before <= PASS_EPS), "pass_after": bool(x_after <= PASS_EPS), "quote": c.quote, "ref": c.ref,
            }
        )
    return rows


def local_table(warp):
    rows = []
    for e in json.load(open(LOCAL_JSON)):
        a = np.array([e["a_coords"]], dtype=float)
        b = np.array([e["b_coords"]], dtype=float)
        pts = np.vstack([a, b])
        before = path_miles(pts)
        after = path_miles(warped_points(warp, pts))
        change = after / before - 1
        text = e["text_miles"]
        rows.append(
            {
                "id": e["id"], "text": text, "before": round(before, 2), "after": round(after, 2), "change_pct": round(100 * change, 2),
                "after_vs_text_pct": None if text is None else round(100 * (after / text - 1), 1),
                "pass": bool(abs(change) <= LOCAL_TOLERANCE),
            }
        )
    return rows


def determinant_range(warp, samples=4):
    g = warp.grid
    t = (np.arange(samples) + 0.5) / samples
    xs = (g.x0 + (np.arange(g.nx - 1)[:, None] + t[None, :]) * g.h).ravel()
    ys = (g.y0 + (np.arange(g.ny - 1)[:, None] + t[None, :]) * g.h).ravel()
    gx, gy = np.meshgrid(xs, ys)
    det = warp.determinant(gx.ravel(), gy.ravel())
    return float(det.min()), float(det.max()), float(np.median(det))


def print_fit_table(rows):
    print(f"{'id':32s} {'class':8s} {'cue':13s} {'band':>5s} {'w':>5s} {'text':>6s} {'now':>7s} {'after':>7s} {'now%':>6s} {'aft%':>6s}  now  after")
    for r in rows:
        print(
            f"{r['id']:32s} {r['class']:8s} {r['cue']:13s} {r['band']*100:4.0f}% {r['weight']:5.2f} {r['text']:6.0f} {r['now']:7.1f} {r['after']:7.1f} "
            f"{r['err_now_pct']:+6.1f} {r['err_after_pct']:+6.1f}  {'pass' if r['pass_now'] else 'FAIL'} {'pass' if r['pass_after'] else 'FAIL'}"
        )


def print_local_table(rows):
    print(f"{'id':36s} {'text':>6s} {'before':>8s} {'after':>8s} {'chg%':>7s} {'vs text%':>9s}")
    for r in rows:
        t = "-" if r["text"] is None else f"{r['text']:.1f}"
        vt = "-" if r["after_vs_text_pct"] is None else f"{r['after_vs_text_pct']:+.1f}"
        print(f"{r['id']:36s} {t:>6s} {r['before']:8.2f} {r['after']:8.2f} {r['change_pct']:+7.2f} {vt:>9s}  {'pass' if r['pass'] else 'FAIL'}")


def verify_measurement(constraints):
    bad = []
    for c in constraints:
        mine = path_miles(c.points, c.axis)
        if abs(mine - c.map_now_recorded) > 0.15 + 0.002 * c.map_now_recorded:
            bad.append((c.id, round(mine, 2), c.map_now_recorded))
    return bad


def plot_preview(warp, path, constraints=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection

    land = load_features("land")
    rivers = [f for f in load_features("rivers") if f["properties"].get("name")]
    roads = load_features("roads")
    places = [f for f in load_features("places") if f["properties"].get("rank", 9) <= 2 or f["properties"].get("name") in KEY_PLACES]

    def rings(f):
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        return [np.array(r) for p in polys for r in p]

    def lines(f):
        g = f["geometry"]
        parts = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        return [np.array(p) for p in parts]

    def warp_xy(a):
        x, y = warp.forward(a[:, 0], a[:, 1])
        return np.stack([x, y], axis=1)

    land_rings = [r for f in land for r in rings(f)]
    river_lines = [l for f in rivers for l in lines(f)]
    road_lines = [l for f in roads for l in lines(f)]
    g = warp.grid
    fig, axes = plt.subplots(1, 3, figsize=(30, 11), dpi=100)
    for k, (ax, tf, title) in enumerate(zip(axes[:2], (lambda a: a, warp_xy), ("Map now", "After warp"))):
        ax.add_collection(LineCollection([tf(r) for r in land_rings], colors="#555555", linewidths=0.6))
        ax.add_collection(LineCollection([tf(l) for l in river_lines], colors="#3a78c2", linewidths=0.6))
        ax.add_collection(LineCollection([tf(l) for l in road_lines], colors="#b5651d", linewidths=0.8))
        if k == 1:
            gl = []
            for v in np.arange(-9.0, 9.01, 1.0):
                t = np.linspace(-9.2, 9.2, 200)
                gl.append(warp_xy(np.stack([np.full_like(t, v), t], axis=1)))
                gl.append(warp_xy(np.stack([t, np.full_like(t, v)], axis=1)))
            ax.add_collection(LineCollection(gl, colors="#bbbbbb", linewidths=0.4))
        for f in places:
            p = np.array([f["geometry"]["coordinates"][:2]])
            q = tf(p)[0]
            ax.plot(q[0], q[1], "o", color="#aa2222", ms=3)
            ax.annotate(f["properties"]["name"].split(" (")[0], q, fontsize=6, xytext=(2, 2), textcoords="offset points")
        ax.set_xlim(-9.2, 9.2)
        ax.set_ylim(-9.2, 5.5)
        ax.set_aspect("equal")
        ax.set_title(title)
    ax = axes[2]
    xs = np.linspace(g.x0, g.x1, 360)
    ys = np.linspace(g.y0, g.y1, 360)
    gx, gy = np.meshgrid(xs, ys)
    det = warp.determinant(gx.ravel(), gy.ravel()).reshape(gx.shape)
    im = ax.pcolormesh(gx, gy, det, cmap="RdBu_r", vmin=0.7, vmax=1.5, shading="auto")
    ax.add_collection(LineCollection([r for r in land_rings], colors="#222222", linewidths=0.4))
    qs = 4
    ux, uy = warp.displacement(gx[::qs * 4, ::qs * 4].ravel(), gy[::qs * 4, ::qs * 4].ravel())
    ax.quiver(gx[::qs * 4, ::qs * 4], gy[::qs * 4, ::qs * 4], ux, uy, angles="xy", scale_units="xy", scale=1.0, width=0.0018, color="#222222")
    fig.colorbar(im, ax=ax, shrink=0.6, label="area scale (det F)")
    ax.set_xlim(-9.2, 9.2)
    ax.set_ylim(-9.2, 5.5)
    ax.set_aspect("equal")
    ax.set_title("Area scale and displacement")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


KEY_PLACES = {
    "Bree", "Hobbiton", "Bag End", "Weathertop (Amon Sûl)", "Edoras", "Helm's Deep", "Isengard", "Minas Tirith", "Barad-dûr",
    "Morannon (Black Gate)", "Rivendell", "Moria (Khazad-dûm)", "Caras Galadhon", "Pelargir", "Erebor", "Fornost", "Tharbad",
}

DEFAULTS = {
    "grid_h": 0.2, "extent": 9.2, "lam_lo": 0.002, "lam_hi": 0.002, "rho_gamma": 1.0, "plate": 0.01, "dmin": 0.75, "dmax": 1.4, "hinge": 30.0, "logdet": 0.07,
    "border_weight": 0.1, "border_margin": 0.8, "density_sigma": 0.35, "iterations": 40, "stages": 8, "stiff_start": 40.0,
}


def make_grid(params):
    e, h = params["extent"], params["grid_h"]
    n = int(round(2 * e / h)) + 1
    return Grid(-e, -e, h, n, n)


def run(argv):
    ap = argparse.ArgumentParser()
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=type(v), default=v)
    ap.add_argument("--no-locals", action="store_true")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--no-plot", action="store_true")
    ap.add_argument("--sensitivity", action="store_true")
    ap.add_argument("--drop", type=str, default="")
    ap.add_argument("--keep", type=str, default="")
    ap.add_argument("--probe", type=str, default="-3.4,-1.0,1.5")
    args = ap.parse_args(argv)
    params = {k: getattr(args, k) for k in DEFAULTS}
    SCALE_DIR.mkdir(parents=True, exist_ok=True)
    constraints = build_constraints()
    drop = [t for t in args.drop.split(",") if t]
    keep = [t for t in args.keep.split(",") if t]
    constraints = [c for c in constraints if not any(t in c.id for t in drop) and (not keep or any(t in c.id for t in keep))]
    bad = verify_measurement(constraints)
    print("measurement check:", "all 38 reproduce map_miles_now" if not bad else bad)
    grid = make_grid(params)
    print(f"grid {grid.nx}x{grid.ny} h={grid.h}")
    fit_set = constraints if args.no_locals else constraints + build_local_constraints()
    warp, problem, parts = fit(fit_set, grid, params)
    table = fit_table(constraints, warp)
    local = local_table(warp)
    dmin, dmax, dmed = determinant_range(warp)
    print_fit_table(table)
    costs = residual_costs(problem, warp)
    print("\nconstraint cost, largest first:", ", ".join(f"{k} {v:.2f}" for k, v in sorted(costs.items(), key=lambda kv: -kv[1])[:12]))
    print()
    print_local_table(local)
    print(f"\nlocal distances within {LOCAL_TOLERANCE*100:.0f}%: {sum(r['pass'] for r in local)}/{len(local)}; max |change| {max(abs(r['change_pct']) for r in local):.2f}%")
    print(f"constraints inside band: now {sum(r['pass_now'] for r in table)}/{len(table)} after {sum(r['pass_after'] for r in table)}/{len(table)}")
    print(f"det F min {dmin:.3f} median {dmed:.3f} max {dmax:.3f}")
    px, py, pr = (float(v) for v in args.probe.split(","))
    ts = np.linspace(-pr, pr, 61)
    qx, qy = np.meshgrid(px + ts, py + ts)
    inside = (qx - px) ** 2 + (qy - py) ** 2 <= pr**2
    pdet = warp.determinant(qx[inside], qy[inside])
    lo, hi = int(np.argmin(pdet)), int(np.argmax(pdet))
    print(f"probe ({px},{py}) r={pr}: det F {pdet.min():.3f} at ({qx[inside][lo]:.2f},{qy[inside][lo]:.2f}) .. {pdet.max():.3f} at ({qx[inside][hi]:.2f},{qy[inside][hi]:.2f})")
    ux, uy = warp.ux, warp.uy
    print(f"max displacement {np.hypot(ux, uy).max():.3f} deg ({np.hypot(ux, uy).max()*K:.0f} mi)")
    if not args.no_save:
        warp.save()
        FIT_TABLE_JSON.write_text(json.dumps(table, indent=1))
        LOCAL_TABLE_JSON.write_text(json.dumps(local, indent=1))
    if not args.no_plot:
        plot_preview(warp, PREVIEW_PNG)
        print("preview", PREVIEW_PNG)
    if args.sensitivity:
        sens = build_constraints({"eriador-forochel-shire": ("appendix", "hardly more")})
        w2, _, p2 = fit(sens if args.no_locals else sens + build_local_constraints(), grid, params, verbose=False)
        t2 = fit_table(sens, w2)
        print("\nsensitivity: Forochel at appendix weight")
        for a, b in zip(table, t2):
            if abs(a["after"] - b["after"]) > 1.0 or b["id"] == "eriador-forochel-shire":
                print(f"  {a['id']:32s} {a['after']:7.1f} -> {b['after']:7.1f} (text {a['text']:.0f})")
        l2 = local_table(w2)
        print(f"  local max |change| {max(abs(r['change_pct']) for r in l2):.2f}%  det F min {determinant_range(w2)[0]:.3f}")
