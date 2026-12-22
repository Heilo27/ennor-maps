import json
import math
import os
import re
import sys
from collections import Counter

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_terrain as bt

ROOT = os.path.dirname(HERE)
ELEVATION = os.path.join(bt.WORK, "elevation_z10.npy")
REPORT = os.path.join(bt.WORK, "audit.txt")
FINDINGS = os.path.join(ROOT, "build", "briefs", "terrain-findings.md")
PX_KM = bt.MPX / 1000.0
SERIOUS = 60

PEAKS = {"peak"}
HILLS = {"hill", "beacon"}
PASSES = {"pass"}
SLOPE_LIMIT = {"valley": 14.0, "glade": 14.0, "field": 12.0, "marsh": 8.0, "lake": 5.0, "ford": 14.0, "bridge": 22.0,
               "harbour": 8.0, "town": 14.0, "city": 20.0, "village": 14.0}
CREST_LIMIT = {"valley": 120.0, "glade": 150.0, "field": 100.0, "marsh": 80.0, "lake": 40.0, "ford": 120.0,
               "bridge": 180.0, "harbour": 60.0, "town": 150.0, "city": 220.0, "village": 150.0}
LOW_KINDS = set(SLOPE_LIMIT)
LOCAL_KINDS = {"valley", "glade", "lake", "ford", "bridge"}
LOCAL_CREST = {"valley": 60.0, "glade": 80.0, "lake": 25.0, "ford": 60.0, "bridge": 120.0}
ACCEPTED = {
    "gondor-minas-tirith": "built into the Mindolluin spur, tiers finer than the 153 m grid",
    "gondor-court-of-the-fountain": "tier of Minas Tirith, finer than the 153 m grid",
    "rk5-minas-tirith-wide-court": "tier of Minas Tirith, finer than the 153 m grid",
    "rk5-minas-tirith-high-court": "tier of Minas Tirith, finer than the 153 m grid",
    "rk5-minas-tirith-gate-approach": "tier of Minas Tirith, finer than the 153 m grid",
    "rk6-coronation-wide-space": "tier of Minas Tirith, finer than the 153 m grid",
    "rk5-pelennor-muster-east-of-city": "tier of Minas Tirith, finer than the 153 m grid",
    "gondor-pelennor-townlands": "gazetteer point sits on the Mindolluin spur under Minas Tirith, not on the Pelennor floor; gazetteer owns the position",
    "rk5-eomer-green-hillock": "a 70 m hillock on the Pelennor plain by the Harlond; the 3-6 km ring takes in the Mindolluin foot, which stands higher, so the local-relief test cannot pass on a plain",
    "rk6-mindolluin-high-field": "high pasture on Mindolluin's flank, steep by design",
    "rk5-dimholt-glen": "gazetteer point lies within 1 km of the Dwimorberg summit; the glen is a mountain-side feature",
    "gondor-harlond": "quay cut into the foot of the Mindolluin south slope, finer than the 153 m grid",
    "rk5-harlond-quays": "quay cut into the foot of the Mindolluin south slope, finer than the 153 m grid",
    "fr1-ridge-pass-wind": "gazetteer point lies on the low plain west of the ridge, not on the pass; gazetteer owns the position",
    "rohan-irensaga": "ridge crest on the Dunharrow flank of the White Mountains; jagged by design, the gazetteer point sits on the ridge shoulder and owns the position",
    "tt3-orc-heaps": "Helm's Deep foothills stand near 1000 m in the source DEM; the plain at 500 m lies 5 km east",
    "rk5-hornburg-green": "Helm's Deep foothills stand near 1000 m in the source DEM; the plain at 500 m lies 5 km east",
    "tt3-meeting-by-deeping-stream": "Helm's Deep foothills stand near 1000 m in the source DEM; the plain at 500 m lies 5 km east",
    "tt3-coomb-orc-trap": "Helm's Deep foothills stand near 1000 m in the source DEM; the plain at 500 m lies 5 km east",
}

ACCEPTED_RIVERS = {
    "-1.4704,2.3159": "unnamed tributary in the source river layer runs straight through the Mount Gram massif; the layer is not aligned with the ridge and the gorge cut is capped",
    "-1.3596,2.3064": "unnamed tributary in the source river layer runs straight through the Mount Gram massif; the layer is not aligned with the ridge and the gorge cut is capped",
    "-0.1857,0.2767": "the source river layer starts on the Misty Mountains crest and runs along it for about 20 km before descending east, so its first reach sits on the range; the hump is that reach, not a river crossing a ridge",
    "3.4482,1.0292": "the source river layer starts on the Iron Hills crest and runs west along it for about 15 km before turning south, so its first reach sits on the range; the hump is that reach, not a river crossing a ridge",
}


class Field:
    def __init__(self, z):
        self.z = z
        self.h, self.w = z.shape

    def window(self, cx, cy, r):
        r = int(math.ceil(r))
        xa, xb = max(int(cx) - r, 0), min(int(cx) + r + 1, self.w)
        ya, yb = max(int(cy) - r, 0), min(int(cy) + r + 1, self.h)
        return np.asarray(self.z[ya:yb, xa:xb], dtype=np.float32), cx - xa, cy - ya

    def disk(self, cx, cy, r_km):
        win, lx, ly = self.window(cx, cy, r_km / PX_KM)
        yy, xx = np.mgrid[0:win.shape[0], 0:win.shape[1]]
        d = np.hypot(xx - lx, yy - ly) * PX_KM
        m = (d <= r_km) & (win > 0)
        return win, d, m, lx, ly, xx, yy


def pixel_of(lon, lat):
    x, y = bt.px_of(lon, lat)
    return float(x - bt.X0), float(y - bt.Y0)


def severity(shortfall, scale):
    return float(np.clip(100.0 * shortfall / scale, 0.0, 100.0))


def centre_height(win, d, m):
    sel = (d <= 0.5) & m
    return float(np.median(win[sel])) if sel.any() else float(win[m].max())


def check_peak(fld, cx, cy, rank):
    win, d, m, lx, ly, xx, yy = fld.disk(cx, cy, 5.0)
    if m.sum() < 10:
        return None
    zmax_near = float(win[m].max())
    wide, dw, mw, *_ = fld.disk(cx, cy, 20.0)
    around = wide[mw & (dw >= 8.0)]
    if around.size == 0:
        return None
    zc = centre_height(win, d, m)
    prom = zc - float(np.percentile(around, 50))
    above = zmax_near - zc
    p90 = float(np.percentile(around, 90))
    need = 450.0 if rank <= 3 else 300.0
    problems = []
    sev = 0.0
    if above > 60.0:
        sev = max(sev, severity(above, 600.0))
        problems.append("not the local maximum: %d m higher within 5 km" % above)
    if prom < need:
        sev = max(sev, severity(need - prom, need))
        problems.append("only %d m above the median ground 8-20 km away (needs %d)" % (prom, need))
    if zc < p90 - 50.0:
        sev = max(sev, severity(p90 - zc, 700.0))
        problems.append("%d m below the 90th percentile of the ground 8-20 km away" % (p90 - zc))
    return sev, problems, zc


def check_hill(fld, cx, cy):
    win, d, m, lx, ly, xx, yy = fld.disk(cx, cy, 6.0)
    ring = win[m & (d >= 3.0)]
    if ring.size < 10 or not ((d <= 0.5) & m).any():
        return None
    zc = centre_height(win, d, m)
    rel = zc - float(np.median(ring))
    if rel < 25.0:
        return severity(25.0 - rel, 120.0), ["only %d m above the ground 3-6 km around (a hill needs 25)" % rel], zc
    return 0.0, [], zc


def check_pass(fld, cx, cy):
    win, d, m, lx, ly, xx, yy = fld.disk(cx, cy, 6.0)
    core = (d <= 1.0) & m
    if not core.any():
        return None
    zc = float(win[core].min())
    ring = m & (d >= 3.0)
    if ring.sum() < 20:
        return None
    sector = ((np.degrees(np.arctan2(yy - ly, xx - lx)) % 360.0) // 45.0).astype(int)
    high = [bool((ring & (sector == k)).any() and float(win[ring & (sector == k)].max()) > zc + 120.0) for k in range(8)]
    opposite = any(high[k] and high[(k + 4) % 8] for k in range(8))
    ring_mean = float(win[ring].mean())
    problems = []
    sev = 0.0
    if not opposite:
        sev = 55.0 + (10.0 if sum(high) < 2 else 0.0)
        problems.append("no higher ground on opposite sides within 3-6 km: not a saddle (%d of 8 sectors higher)" % sum(high))
    if zc > ring_mean + 150.0:
        sev = max(sev, 20.0 + severity(zc - ring_mean, 500.0))
        problems.append("%d m above the mean of the ground 3-6 km around: on a summit, not a saddle" % (zc - ring_mean))
    return min(sev, 100.0), problems, zc


def check_low(fld, cx, cy, kind):
    win, d, m, lx, ly, xx, yy = fld.disk(cx, cy, 12.0)
    if m.sum() < 20:
        return None
    zc = centre_height(win, d, m)
    ring = win[m]
    med = float(np.median(ring))
    p80 = float(np.percentile(ring, 80))
    near4 = win[m & (d <= 4.0)]
    sm = ndi.gaussian_filter(win, 1.5)
    gy, gx = np.gradient(sm, bt.MPX)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    near = (d <= 0.7) & m
    slope_here = float(np.median(slope[near])) if near.any() else 0.0
    rel = zc - med
    problems = []
    sev = 0.0
    if slope_here > SLOPE_LIMIT[kind]:
        sev = max(sev, severity(slope_here - SLOPE_LIMIT[kind], 30.0))
        problems.append("slope %.0f deg (limit %.0f for a %s)" % (slope_here, SLOPE_LIMIT[kind], kind))
    if kind in LOCAL_KINDS:
        rel4 = zc - float(np.median(near4))
        if rel4 > LOCAL_CREST[kind]:
            sev = max(sev, severity(rel4 - LOCAL_CREST[kind], 500.0))
            problems.append("%d m above the median of the ground within 4 km (limit %d): on a rise, not low ground" % (rel4, LOCAL_CREST[kind]))
    else:
        if rel > CREST_LIMIT[kind]:
            sev = max(sev, severity(rel - CREST_LIMIT[kind], 600.0))
            problems.append("%d m above the median of the ground within 12 km (limit %d): on a rise, not low ground" % (rel, CREST_LIMIT[kind]))
        if zc >= p80 and zc > med + 60.0:
            sev = max(sev, 35.0)
            problems.append("in the top fifth of the ground within 12 km")
    return sev, problems, zc


def line_points(coords, step_km):
    pts = np.asarray([pixel_of(lon, lat) for lon, lat in coords])
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] <= 0:
        return pts[:1]
    n = max(int(s[-1] * PX_KM / step_km) + 1, 2)
    t = np.linspace(0.0, s[-1], n)
    return np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], axis=1)


def check_river(fld, coords, cls):
    pts = line_points(coords, 4.0)
    if len(pts) < 3:
        return None
    zs = np.full(len(pts), np.nan)
    rels = np.full(len(pts), np.nan)
    half = 4.0 / PX_KM
    offs = np.linspace(-half, half, 21)
    for k, (cx, cy) in enumerate(pts):
        a = pts[max(k - 1, 0)]
        b = pts[min(k + 1, len(pts) - 1)]
        tan = b - a
        tan = tan / (np.hypot(*tan) + 1e-9)
        sx = cx - tan[1] * offs
        sy = cy + tan[0] * offs
        if min(sx.min(), sy.min()) < 2 or sx.max() > fld.w - 3 or sy.max() > fld.h - 3:
            continue
        win, lx, ly = fld.window(cx, cy, half + 3)
        prof = ndi.map_coordinates(win, [sy - (cy - ly), sx - (cx - lx)], order=1)
        zc = float(prof[len(prof) // 2])
        if zc <= 0:
            continue
        zs[k] = zc
        rels[k] = zc - float(np.median(prof))
    ok = ~np.isnan(zs)
    if ok.sum() < 3:
        return None
    problems = []
    sev = 0.0
    frac = float(((rels > 80.0) & ok).sum()) / float(ok.sum())
    worst = float(np.nanmax(rels))
    if frac > 0.25 and worst > 120.0:
        sev = max(sev, severity(worst - 80.0, 500.0) * 0.6 + 40.0 * frac)
        problems.append("%d%% of its length is above the median of its cross-section (worst %d m): riding a ridge, not the valley floor" % (100 * frac, worst))
    zf = zs[ok]
    rise_left = zf - np.minimum.accumulate(zf)
    rise_right = zf - np.minimum.accumulate(zf[::-1])[::-1]
    hump = float(np.minimum(rise_left, rise_right).max())
    if hump > 200.0 and cls != "stream":
        sev = max(sev, severity(hump, 700.0) * 0.7 + 25.0)
        problems.append("profile humps %d m above both ends: crosses a ridge" % hump)
    return sev, problems, float(np.nanmedian(zs))


def parse_findings():
    if not os.path.exists(FINDINGS):
        return []
    out = []
    with open(FINDINGS) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.search(r"\[\s*([-+]?\d+\.\d+)\s*,\s*([-+]?\d+\.\d+)\s*\]", line) or re.search(r"([-+]?\d+\.\d+)\s*,\s*([-+]?\d+\.\d+)", line)
            out.append((line, (float(m.group(1)), float(m.group(2))) if m else None))
    return out


def finding_terrain(fld, pos):
    if pos is None:
        return None
    cx, cy = pixel_of(*pos)
    if not (30 < cx < fld.w - 30 and 30 < cy < fld.h - 30):
        return None
    win, d, m, lx, ly, xx, yy = fld.disk(cx, cy, 6.0)
    return float(win[int(round(ly)), int(round(lx))]), float(np.median(win[m])), float(win[m].max())


def audit_places(fld, skipped):
    with open(os.path.join(bt.DATA, "places_all.geojson")) as f:
        places = json.load(f)["features"]
    rows = []
    for feat in places:
        p = feat["properties"]
        kind = p.get("kind")
        if kind not in PEAKS | HILLS | PASSES | LOW_KINDS:
            continue
        lon, lat = feat["geometry"]["coordinates"][:2]
        cx, cy = pixel_of(lon, lat)
        if not (30 < cx < fld.w - 30 and 30 < cy < fld.h - 30):
            skipped["outside"] += 1
            continue
        if fld.z[int(cy), int(cx)] <= 0.0:
            skipped["sea"] += 1
            continue
        rank = p.get("rank") or 3
        if kind in PEAKS:
            res = check_peak(fld, cx, cy, rank)
        elif kind in HILLS:
            res = check_hill(fld, cx, cy)
        elif kind in PASSES:
            res = check_pass(fld, cx, cy)
        else:
            res = check_low(fld, cx, cy, kind)
        if res is None:
            skipped["no data"] += 1
            continue
        sev, problems, zc = res
        if p.get("id") in ACCEPTED and sev > 0.0:
            problems = problems + ["ACCEPTED: " + ACCEPTED[p.get("id")]]
            sev = 0.0
        rows.append((sev, "place", kind, p.get("id"), p.get("name"), lon, lat, zc, problems))
    return rows


def audit_rivers(fld, skipped):
    with open(os.path.join(bt.DATA, "rivers.geojson")) as f:
        rivers = json.load(f)["features"]
    rows = []
    for feat in rivers:
        p = feat["properties"]
        cls = p.get("cls")
        g = feat["geometry"]
        if g["type"] != "LineString" or len(g["coordinates"]) < 3:
            continue
        coords = g["coordinates"]
        if cls == "stream" and not p.get("name"):
            continue
        res = check_river(fld, coords, cls)
        if res is None:
            skipped["river no data"] += 1
            continue
        sev, problems, zc = res
        mid = coords[len(coords) // 2]
        key = "%.4f,%.4f" % (mid[0], mid[1])
        if key in ACCEPTED_RIVERS and sev > 0.0:
            problems = problems + ["ACCEPTED: " + ACCEPTED_RIVERS[key]]
            sev = 0.0
        rows.append((sev, "river", cls, "river", p.get("name") or "(unnamed)", mid[0], mid[1], zc, problems))
    return rows


def main():
    bt.set_extent()
    fld = Field(np.load(ELEVATION, mmap_mode="r"))
    skipped = Counter()
    rows = audit_places(fld, skipped) + audit_rivers(fld, skipped)
    rows.sort(key=lambda r: -r[0])
    bad = [r for r in rows if r[0] > 0.0]
    serious = [r for r in rows if r[0] >= SERIOUS]
    lines = ["terrain audit: %d items checked, %d flagged, %d serious (severity >= %d)" % (len(rows), len(bad), len(serious), SERIOUS)]
    by_kind = Counter(r[2] for r in serious)
    lines.append("serious by kind: " + ", ".join("%s %d" % kv for kv in sorted(by_kind.items(), key=lambda kv: -kv[1])))
    checked = Counter(r[2] for r in rows)
    lines.append("checked by kind: " + ", ".join("%s %d" % kv for kv in sorted(checked.items(), key=lambda kv: -kv[1])))
    lines.append("skipped: " + ", ".join("%s %d" % kv for kv in skipped.items()))
    lines.append("")
    for sev, what, kind, ident, name, lon, lat, zc, problems in bad:
        lines.append("%5.1f  %-6s %-9s %-34s %-34s (%.4f, %.4f) z=%d m" % (sev, what, kind, str(ident)[:34], str(name)[:34], lon, lat, zc))
        for pr in problems:
            lines.append("         - " + pr)
    accepted = [r for r in rows if any(pr.startswith("ACCEPTED") for pr in r[8])]
    if accepted:
        lines.append("")
        lines.append("accepted leftovers:")
        for r in accepted:
            lines.append("  %-34s %-30s %s" % (str(r[3])[:34], str(r[4])[:30], r[8][-1]))
    findings = parse_findings()
    if findings:
        lines.append("")
        lines.append("text findings from terrain-findings.md (z here, median and max within 6 km):")
        for line, pos in findings:
            st = finding_terrain(fld, pos)
            tag = "" if st is None else "  [z=%d median=%d max=%d]" % st
            lines.append(line[:230] + tag)
    with open(REPORT, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:4]))
    print("report:", REPORT)


if __name__ == "__main__":
    main()
