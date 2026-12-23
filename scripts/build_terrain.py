#!/usr/bin/env python3
import argparse
import ctypes
import glob
import hashlib
import inspect
import json
import math
import os
import subprocess
import sys
import time
import multiprocessing

import cv2
import numpy as np
from osgeo import gdal
from scipy import ndimage as ndi
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
gdal.UseExceptions()
from terrain_specs import RANGES, SUMMITS, VOLCANO, SUMMIT_NAMES, WALL, GAPS, DALES, INDIVIDUAL, DISSECT, CROWN, HEIGHT_CAP, GRADE, ISLANDS, LAKE_LEVELS, RELAX, EASE, EASE_BOX, UPLAND, PLAIN, VALES, PADS, TORS, CLIFFS
import geo
cv2.setNumThreads(1)
Pool = multiprocessing.get_context("fork").Pool

DEM_SRC = os.path.join(ROOT, "build", "dem_sculpt.tif")
WORK = os.path.join(ROOT, "build", "terrain")
DATA = os.path.join(ROOT, "web", "data")
TILES = os.path.join(ROOT, "web", "tiles")

Z = 10
TS = 256
WORLD = TS * 2 ** Z
R_EARTH = 6378137.0
MPX = 2 * math.pi * R_EARTH / WORLD
IMG_Z = 11
IMG_ZMIN = 4
DEM_ZMIN = 4

ERODE = dict(iters=150, kd=0.03, uplift=1.5, eps=1.0, jitter=0.3, amax=2500.0, dif=0.15, kvar=0.4, noise_amp=300.0, noise_wl=60.0, halo=48, seed=7)
HALF = 0.17
SHAPE_SEED = 31
RAW_SIGMA_PX = 9.0
SNOW_BASE_PX = 41
SNOW_REL_STEP = 8.0

P_F = ctypes.POINTER(ctypes.c_float)
P_D = ctypes.POINTER(ctypes.c_double)
P_B = ctypes.POINTER(ctypes.c_uint8)
LIB = None
BASE = None
FIN = None
LC = None
CFG = None


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def px_of(lon, lat):
    lon = np.asarray(lon, dtype=np.float64)
    lat = np.asarray(lat, dtype=np.float64)
    x = (lon + 180.0) / 360.0 * WORLD
    y = (0.5 - np.arcsinh(np.tan(np.radians(lat))) / (2 * math.pi)) * WORLD
    return x, y


def lonlat_of(x, y):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    lon = x / WORLD * 360.0 - 180.0
    lat = np.degrees(np.arctan(np.sinh((0.5 - y / WORLD) * 2 * math.pi)))
    return lon, lat


def load_kernel():
    src = os.path.join(HERE, "terrain_kernel.c")
    ext = ".dylib" if sys.platform == "darwin" else ".so"
    out = os.path.join(WORK, "kernel" + ext)
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        subprocess.run(["clang", "-O3", "-shared", "-fPIC", "-o", out, src, "-lm"], check=True)
    return ctypes.CDLL(out)


def ptr(a, t):
    return a.ctypes.data_as(t)


def fbm(w, h, x0, y0, wavelength, octaves=4, mode=0, seed=1, gain=0.5, lac=2.0):
    out = np.empty((h, w), np.float32)
    LIB.fbm(ptr(out, P_F), w, h, ctypes.c_double(x0), ctypes.c_double(y0), ctypes.c_double(wavelength),
            octaves, ctypes.c_double(gain), ctypes.c_double(lac), mode, seed)
    return out


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def extent():
    ds = gdal.Open(DEM_SRC)
    gt = ds.GetGeoTransform()
    w, h = ds.RasterXSize, ds.RasterYSize
    lon0, lon1 = gt[0], gt[0] + gt[1] * w
    lat1, lat0 = gt[3], gt[3] + gt[5] * h
    xa, ya = px_of(lon0, lat1)
    xb, yb = px_of(lon1, lat0)
    x0t, y0t = int(xa // TS), int(ya // TS)
    x1t, y1t = int(xb // TS), int(yb // TS)
    return x0t, y0t, x1t - x0t + 1, y1t - y0t + 1


X0T, Y0T, NTX, NTY = 0, 0, 0, 0
X0 = Y0 = 0
NX = NY = 0


def set_extent():
    global X0T, Y0T, NTX, NTY, X0, Y0, NX, NY
    X0T, Y0T, NTX, NTY = extent()
    X0, Y0 = X0T * TS, Y0T * TS
    NX, NY = NTX * TS, NTY * TS


def merc_bounds():
    ox = -math.pi * R_EARTH
    return (ox + X0 * MPX, math.pi * R_EARTH - (Y0 + NY) * MPX, ox + (X0 + NX) * MPX, math.pi * R_EARTH - Y0 * MPX)


def warp_raw_base():
    path = os.path.join(WORK, "base.npy")
    if os.path.exists(path) and os.path.getmtime(path) > os.path.getmtime(DEM_SRC):
        return path
    log("warping DEM to web mercator z10")
    ds = gdal.Warp("", DEM_SRC, format="MEM", dstSRS="EPSG:3857", outputBounds=merc_bounds(), width=NX, height=NY,
                   resampleAlg="cubicspline", outputType=gdal.GDT_Float32)
    b = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    b[b < 0.5] = 0.0
    np.save(path, b)
    return path


class Guide:
    def __init__(self, pts, smooth_px):
        seg = np.hypot(*np.diff(pts, axis=0).T)
        s = np.concatenate([[0.0], np.cumsum(seg)])
        t = np.append(np.arange(0.0, s[-1], 1.0), s[-1])
        dense = np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], axis=1)
        if smooth_px > 0:
            dense = ndi.gaussian_filter1d(dense, smooth_px, axis=0, mode="nearest")
        step = np.hypot(*np.diff(dense, axis=0).T)
        tan = np.gradient(dense, axis=0)
        tan /= np.hypot(tan[:, 0], tan[:, 1])[:, None] + 1e-9
        self.pts = dense
        self.s = np.concatenate([[0.0], np.cumsum(step)])
        self.tan = tan
        self.tree = cKDTree(dense)

    def window(self, margin):
        lo = self.pts.min(axis=0) - margin
        hi = self.pts.max(axis=0) + margin
        return max(int(lo[0]), 0), min(int(hi[0]) + 1, NX), max(int(lo[1]), 0), min(int(hi[1]) + 1, NY)

    def field(self, win, dmax):
        xa, xb, ya, yb = win
        yy, xx = np.mgrid[ya:yb, xa:xb]
        q = np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], axis=1)
        d, i = self.tree.query(q, distance_upper_bound=dmax, workers=-1)
        d[~np.isfinite(d)] = 1e9
        i = np.minimum(i, len(self.pts) - 1)
        rel = q - self.pts[i]
        cross = self.tan[i, 0] * rel[:, 1] - self.tan[i, 1] * rel[:, 0]
        along = np.clip(i + rel[:, 0] * self.tan[i, 0] + rel[:, 1] * self.tan[i, 1], 0, len(self.pts) - 1)
        shape = (yb - ya, xb - xa)
        return d.reshape(shape).astype(np.float32), along.reshape(shape).astype(np.float32), (cross >= 0).reshape(shape)

    def at(self, values, along):
        return np.interp(along, np.arange(len(self.pts)), values).astype(np.float32)


def px_array(lonlat):
    a = np.asarray(lonlat, dtype=np.float64)
    x, y = px_of(a[:, 0], a[:, 1])
    return np.stack([x - X0, y - Y0], axis=1)


def snap_polyline(pts, snap_km, snap_min, small):
    s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    t = np.linspace(0.0, s[-1], max(int(s[-1] // 26.0) + 1, 3))
    line = np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], axis=1)
    tan = np.gradient(line, axis=0)
    tan /= np.hypot(tan[:, 0], tan[:, 1])[:, None] + 1e-9
    nrm = np.stack([-tan[:, 1], tan[:, 0]], axis=1)
    offs = np.arange(-snap_km * 1000.0 / MPX, snap_km * 1000.0 / MPX + 0.5, 1.0)
    cx = line[:, 0, None] + nrm[:, 0, None] * offs[None, :]
    cy = line[:, 1, None] + nrm[:, 1, None] * offs[None, :]
    vals = ndi.map_coordinates(small, [(cy + 0.5) / 8.0 - 0.5, (cx + 0.5) / 8.0 - 0.5], order=1, mode="nearest")
    pick = offs[(vals - 0.5 * np.abs(offs)[None, :]).argmax(axis=1)]
    pick[vals.max(axis=1) < snap_min] = 0.0
    pick = ndi.gaussian_filter1d(ndi.median_filter(pick, size=5, mode="nearest"), 1.5, mode="nearest")
    return line + nrm * pick[:, None]


def soft_max(a, b, k_max):
    k = k_max * np.clip(b / 200.0, 0.0, 1.0)
    return (0.5 * (a + b + np.sqrt((a - b) ** 2 + k * k))).astype(np.float32)


def apply_range(b, spec, small, seed):
    pts = px_array(spec["pts"])
    chord = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    snapped = spec["snap"] > 0
    if snapped:
        pts = snap_polyline(pts, spec["snap"], spec["snap_min"], small)
    g = Guide(pts, 6.0 if snapped else 3.0)
    height = np.interp(g.s / g.s[-1], chord / chord[-1], spec["h"])
    wmax = max(spec["w_pos"], spec["w_neg"])
    dmax = wmax * 1000.0 / MPX / (1.0 - spec["spur"])
    win = g.window(dmax)
    xa, xb, ya, yb = win
    d, i, pos = g.field(win, dmax)
    w, h = xb - xa, yb - ya
    noise = np.clip(fbm(w, h, xa + X0, ya + Y0, 48.0, 4, 0, seed) / HALF, -1.0, 1.0)
    rid = fbm(w, h, xa + X0, ya + Y0, 24.0, 3, 1, seed + 1)
    u = d * (MPX / 1000.0) * (1.0 + spec["spur"] * noise) / np.where(pos, spec["w_pos"], spec["w_neg"]).astype(np.float32)
    t = g.at(height, i) * np.clip(1.0 - u, 0.0, 1.0) ** spec["q"] * (1.0 + spec["jag"] * (rid - 0.7))
    sub = b[ya:yb, xa:xb]
    np.copyto(sub, soft_max(sub, t, 40.0), where=sub > 0)
    log("range", spec["name"], "window", w, "x", h)


def apply_wall(b, spec, seed):
    key = spec["key"]
    g = Guide(px_array([k["pt"] for k in key]), 3.0)
    ki = g.tree.query(px_array([k["pt"] for k in key]))[1]
    step = 0.05
    reach = spec["flat_reach_km"]
    grid = np.arange(0.0, max(k["plain_off"] for k in key) + step, step)
    table = np.empty((len(key), len(grid)))
    for j, k in enumerate(key):
        o = [0.0, k["trough_off"], k["morgai_off"], k["plain_off"]]
        v = [k["crest"], k["trough_h"], k["morgai_h"], k["plain_h"]]
        table[j] = np.where(grid <= o[-1], PchipInterpolator(o, v)(np.minimum(grid, o[-1])), v[-1])

    def along(name):
        return np.interp(np.arange(len(g.pts)), ki, [k[name] for k in key]).astype(np.float32)

    crest, plain_h, plain_off, morgai_off = along("crest"), along("plain_h"), along("plain_off"), along("morgai_off")
    kidx = np.interp(np.arange(len(g.pts)), ki, np.arange(len(key))).astype(np.float32)
    dmax = (max(k["plain_off"] for k in key) + reach) * 1000.0 / MPX
    win = g.window(dmax)
    xa, xb, ya, yb = win
    d, i, pos = g.field(win, dmax)
    w, h = xb - xa, yb - ya
    dk = d * (MPX / 1000.0)
    sub = b[ya:yb, xa:xb]
    rid = fbm(w, h, xa + X0, ya + Y0, 14.0, 4, 1, seed)
    jit = spec["jag_m"] * (2.0 * rid - 1.0) * (0.6 * np.exp(-(dk / 1.2) ** 2) + np.exp(-((dk - g.at(morgai_off, i)) / 0.6) ** 2))
    prof = ndi.map_coordinates(table, [g.at(kidx, i), dk / step], order=1, mode="nearest").astype(np.float32)
    ph, po = g.at(plain_h, i), g.at(plain_off, i)
    far = lerp(ph, np.minimum(ph, spec["far_h"]), smooth(dk, po, po + spec["far_km"]))
    flat = np.minimum(sub, far + (sub - far) * smooth(dk, po, po + reach))
    east_val = np.where(dk <= po, prof + jit, flat)
    sa = g.at(g.s, i)
    fade = smooth(np.minimum(sa, g.s[-1] - sa), 0.0, spec["fade_km"] * 1000.0 / MPX)
    east = lerp(sub, east_val, fade)
    west = g.at(crest, i) * np.clip(1.0 - dk / spec["west_w"], 0.0, 1.0) ** spec["west_q"] + jit
    out = np.where(~pos, east, np.maximum(sub, np.where(dk < spec["west_w"], west, 0.0)))
    np.copyto(sub, out.astype(np.float32), where=sub > 0)
    log("wall", spec["name"], "window", w, "x", h)


def apply_gap(b, lon, lat, r_km, floor):
    cx, cy = px_of(lon, lat)
    cx -= X0
    cy -= Y0
    r = r_km * 1000.0 / MPX
    xa, xb, ya, yb = int(cx - r - 2), int(cx + r + 3), int(cy - r - 2), int(cy + r + 3)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    gate = 1.0 - smooth(np.hypot(xx + 0.5 - cx, yy + 0.5 - cy), 0.0, r)
    sub = b[ya:yb, xa:xb]
    np.copyto(sub, lerp(sub, np.minimum(sub, floor), gate).astype(np.float32), where=sub > 0)


def relax_massifs(b, spec):
    xa, ya = px_of(spec["lon0"], spec["lat1"])
    xb, yb = px_of(spec["lon1"], spec["lat0"])
    xa, xb, ya, yb = int(xa - X0), int(xb - X0) + 1, int(ya - Y0), int(yb - Y0) + 1
    sub = b[ya:yb, xa:xb]
    f = max(px_of(spec["lon0"] + spec["feather"], 0.0)[0] - px_of(spec["lon0"], 0.0)[0], 1.0)
    yy, xx = np.mgrid[0:yb - ya, 0:xb - xa]
    edge = np.minimum(np.minimum(xx, xb - xa - 1 - xx), np.minimum(yy, yb - ya - 1 - yy))
    gate = smooth(edge, 0.0, f)
    h, w = sub.shape
    amp = spec["warp_km"] * 1000.0 / MPX
    wl = spec["warp_wl_km"] * 1000.0 / MPX
    dx = np.clip(fbm(w, h, xa + X0, ya + Y0, wl, 3, 0, SHAPE_SEED + 611) / HALF, -1.0, 1.0)
    dy = np.clip(fbm(w, h, xa + X0, ya + Y0, wl, 3, 0, SHAPE_SEED + 612) / HALF, -1.0, 1.0)
    gx = (xx + amp * dx * gate).astype(np.float32)
    gy = (yy + amp * dy * gate).astype(np.float32)
    moved = cv2.remap(np.ascontiguousarray(sub), gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    excess = np.maximum(moved - spec["knee"], 0.0)
    rounded = cv2.GaussianBlur(excess, (0, 0), spec["sigma_km"] * 1000.0 / MPX, borderType=cv2.BORDER_REFLECT)
    land = sub > 0
    np.copyto(sub, (np.minimum(moved, spec["knee"]) + rounded * gate + excess * (1.0 - gate)).astype(np.float32), where=land)


def apply_ease(b, spec):
    cx, cy = px_of(*spec["pt"])
    cx -= X0
    cy -= Y0
    r_in = spec["r_in_km"] * 1000.0 / MPX
    r_out = spec["r_out_km"] * 1000.0 / MPX
    xa, xb, ya, yb = int(cx - r_out - 2), int(cx + r_out + 3), int(cy - r_out - 2), int(cy + r_out + 3)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    d = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy)
    w = 1.0 - smooth(d, r_in, r_out)
    sub = b[ya:yb, xa:xb]
    knee = spec["knee"]
    peak = float(sub[d <= r_in].max())
    g0 = (spec["top_h"] - knee) / max(peak - knee, 1.0)
    if g0 >= 1.0:
        return
    gain = 1.0 - (1.0 - g0) * w
    eased = knee + (sub - knee) * gain
    np.copyto(sub, eased.astype(np.float32), where=sub > knee)


def soften_raw(b, sigma_px):
    land = (b > 0).astype(np.float32)
    num = cv2.GaussianBlur(b, (0, 0), sigma_px, borderType=cv2.BORDER_REFLECT)
    den = cv2.GaussianBlur(land, (0, 0), sigma_px, borderType=cv2.BORDER_REFLECT)
    np.copyto(b, (num / np.maximum(den, 1e-3)).astype(np.float32), where=b > 0)
    np.copyto(b, np.float32(0.5), where=(land > 0) & (b < 0.5))


def apply_ease_box(b, spec):
    xa, ya = px_of(spec["lon0"], spec["lat1"])
    xb, yb = px_of(spec["lon1"], spec["lat0"])
    xa, xb = max(int(xa - X0), 0), min(int(xb - X0) + 1, NX)
    ya, yb = max(int(ya - Y0), 0), min(int(yb - Y0) + 1, NY)
    f = spec["feather_km"] * 1000.0 / MPX
    yy, xx = np.mgrid[ya:yb, xa:xb]
    edge = np.minimum(xx - xa, yb - 1 - yy).astype(np.float32)
    gain = 1.0 - (1.0 - spec["gain"]) * smooth(edge, 0.0, f)
    sub = b[ya:yb, xa:xb]
    knee = spec["knee"]
    np.copyto(sub, (knee + (sub - knee) * gain).astype(np.float32), where=sub > knee)


def apply_upland(b, spec):
    outer = px_array(spec["outer"])
    inner = px_array(spec["inner"])
    xa, ya = np.floor(outer.min(axis=0)).astype(int) - 2
    xb, yb = np.ceil(outer.max(axis=0)).astype(int) + 3
    shape = (yb - ya, xb - xa)
    masks = []
    for poly in (outer, inner):
        m = np.zeros(shape, np.uint8)
        ring = ((poly - [xa, ya]) * 16.0).round().astype(np.int32).reshape(-1, 1, 2)
        cv2.fillPoly(m, [ring], 255, lineType=cv2.LINE_8, shift=4)
        masks.append(m)
    d_out = cv2.distanceTransform(masks[0], cv2.DIST_L2, 5)
    d_in = cv2.distanceTransform(255 - masks[1], cv2.DIST_L2, 5)
    f = d_out / np.maximum(d_out + d_in, 1e-3)
    f = f * f * (3.0 - 2.0 * f)
    lat = lonlat_of(np.zeros(shape[0]), np.arange(ya, yb) + 0.5 + Y0)[1]
    level = np.interp(lat, spec["lat"], spec["rise"]).astype(np.float32)[:, None]
    sub = b[ya:yb, xa:xb]
    np.copyto(sub, (sub + f * level).astype(np.float32), where=sub > 0)


def apply_summit(b, spec, seed):
    cx, cy = px_of(*spec["pt"])
    cx -= X0
    cy -= Y0
    r = spec["r"] * 1000.0 / MPX
    xa, xb, ya, yb = int(cx - r - 2), int(cx + r + 3), int(cy - r - 2), int(cy + r + 3)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    t = np.clip(1.0 - np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) / r, 0.0, 1.0)
    rid = fbm(xb - xa, yb - ya, xa + X0, ya + Y0, max(r * 0.45, 8.0), 4, 1, seed)
    sub = b[ya:yb, xa:xb]
    core = 1.0 - smooth(t, 0.6, 0.9)
    factor = 1.0 + (0.8 + 0.4 * rid - 1.0) * core
    np.maximum(sub, np.where(sub > 0, spec["h"] * t ** spec["p"] * factor, 0.0), out=sub)


def disc_window(pt, r_km):
    cx, cy = px_of(*pt)
    cx -= X0
    cy -= Y0
    r = r_km * 1000.0 / MPX
    xa, xb = max(int(cx - r - 2), 0), min(int(cx + r + 3), NX)
    ya, yb = max(int(cy - r - 2), 0), min(int(cy + r + 3), NY)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    return xa, xb, ya, yb, np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) * (MPX / 1000.0)


def apply_volcano(b, v, seed, crown=False):
    xa, xb, ya, yb, dk = disc_window(v["pt"], v["mound_r"])
    w, h = xb - xa, yb - ya
    noise = np.clip(fbm(w, h, xa + X0, ya + Y0, 14.0, 4, 0, seed) / HALF, -1.0, 1.0)
    out = np.clip((dk - v["cone_r"]) / (v["mound_r"] - v["cone_r"]), 0.0, 1.0)
    rough = 1.0 + v["rough"] * noise * 4.0 * out * (1.0 - out)
    z = v["plain_h"] + v["mound_h"] * (1.0 - out) ** v["mound_q"] * rough
    z += v["cone_h"] * np.clip((v["cone_r"] - dk) / (v["cone_r"] - v["rim_r"]), 0.0, 1.0)
    z += v["jag"] * noise * np.exp(-((dk - v["rim_r"]) / 0.2) ** 2)
    z -= v["crater_depth"] * np.clip(1.0 - dk / v["rim_r"], 0.0, 1.0)
    sub = b[ya:yb, xa:xb]
    keep = np.maximum(sub, z)
    if crown:
        keep = lerp(z, keep, smooth(dk, v["cone_r"] * 1.2, v["cone_r"] * 2.5))
    np.copyto(sub, keep.astype(np.float32), where=sub > 0)


def apply_pads(fin):
    for spec in PADS:
        xa, xb, ya, yb, dk = disc_window(spec["pt"], spec["r_km"])
        sub = fin[ya:yb, xa:xb]
        z = lerp(np.float32(spec["level"]), sub, smooth(dk, spec["flat_km"], spec["r_km"]))
        np.copyto(sub, z.astype(np.float32), where=sub > 0)
    return len(PADS)


def apply_tors(fin):
    for k, spec in enumerate(TORS):
        xa, xb, ya, yb, dk = disc_window(spec["pt"], spec["r_km"])
        t = np.clip((dk - spec["flat_km"]) / (spec["r_km"] - spec["flat_km"]), 0.0, 1.0)
        noise = np.clip(fbm(xb - xa, yb - ya, xa + X0, ya + Y0, 7.0, 3, 0, 51 + k) / HALF, -1.0, 1.0)
        sub = fin[ya:yb, xa:xb]
        foot = np.minimum(sub, spec["foot"])
        z = foot + (spec["top"] - foot) * (1.0 - t) ** spec["p"] * (1.0 + 0.5 * noise * t * (1.0 - t))
        np.copyto(sub, np.maximum(sub, z).astype(np.float32), where=sub > 0)
    return len(TORS)


def apply_cliffs(fin):
    for k, spec in enumerate(CLIFFS):
        key = spec["key"]
        pts = px_array([e["pt"] for e in key])
        g = Guide(pts, 2.0)
        ki = g.tree.query(pts)[1]
        crest = np.interp(np.arange(len(g.pts)), ki, [e["crest"] for e in key]).astype(np.float32)
        foot = np.interp(np.arange(len(g.pts)), ki, [e["foot"] for e in key]).astype(np.float32)
        dmax = spec["reach_km"] * 1000.0 / MPX
        win = g.window(dmax)
        xa, xb, ya, yb = win
        d, i, pos = g.field(win, dmax)
        dk = d * (MPX / 1000.0)
        sub = fin[ya:yb, xa:xb]
        sa = g.at(g.s, i)
        fade = smooth(np.minimum(sa, g.s[-1] - sa), 0.0, spec["fade_km"] * 1000.0 / MPX)
        jag = spec["jag_m"] * np.clip(fbm(xb - xa, yb - ya, xa + X0, ya + Y0, 5.0, 3, 0, 71 + k) / HALF, -1.0, 1.0)
        top, low = g.at(crest, i) + jag, g.at(foot, i)
        west = np.where(dk < spec["west_km"], np.maximum(sub, top - spec["west_drop"] * dk / spec["west_km"]), sub)
        drop = low + (top - low) * np.clip(1.0 - dk / spec["east_km"], 0.0, 1.0)
        east = np.where(dk < spec["east_km"], drop, np.minimum(sub, low + np.maximum(sub - low, 0.0) * smooth(dk, spec["reach_km"] * 0.6, spec["reach_km"])))
        z = lerp(sub, np.where(pos, west, east), fade)
        np.copyto(sub, z.astype(np.float32), where=(sub > 0) & (dk < spec["reach_km"]))
    return len(CLIFFS)


def apply_dale(b, spec, seed):
    pts = px_array(spec["pts"])
    chord = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    g = Guide(pts, 3.0)
    floor = np.interp(g.s / g.s[-1], chord / chord[-1], spec["floor"]).astype(np.float32)
    reach = spec["reach"]
    dmax = reach * 1000.0 / MPX
    win = g.window(dmax)
    xa, xb, ya, yb = win
    d, i, pos = g.field(win, dmax)
    w, h = xb - xa, yb - ya
    dk = np.minimum(d * (MPX / 1000.0), reach)
    noise = np.clip(fbm(w, h, xa + X0, ya + Y0, 30.0, 4, 0, seed) / HALF, -1.0, 1.0)
    slope = np.where(pos, spec["slope_pos"], spec["slope_neg"]).astype(np.float32)
    rise = np.maximum(dk - spec["floor_w"], 0.0)
    target = g.at(floor, i) + slope * rise * (1.0 + spec["noise"] * noise)
    target = lerp(target, cv2.GaussianBlur(target, (0, 0), 7.0, borderType=cv2.BORDER_REPLICATE), smooth(dk, 1.5, 4.0))
    gate = 1.0 - smooth(dk, reach * 0.55, reach)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    for px, py in px_array([summit["pt"] for summit in SUMMITS if summit["name"] in SUMMIT_NAMES]):
        if xa - 14 < px < xb + 14 and ya - 14 < py < yb + 14:
            gate = gate * smooth(np.hypot(xx - px, yy - py) * (MPX / 1000.0), 0.6, 2.0)
    sub = b[ya:yb, xa:xb]
    np.copyto(sub, lerp(sub, np.minimum(sub, target), gate).astype(np.float32), where=sub > 0)
    log("dale", spec["name"], "window", w, "x", h)


def individualize(b, spec, seed):
    f = spec["cell"]
    h, w = b.shape
    small = cv2.resize(b, (w // f, h // f), interpolation=cv2.INTER_AREA)
    ps = MPX * f / 1000.0
    base = cv2.GaussianBlur(small, (0, 0), spec["seed_sigma_km"] / ps, borderType=cv2.BORDER_REFLECT)
    size = max(int(spec["spacing_km"] / ps) | 1, 3)
    hit = (base == ndi.maximum_filter(base, size=size, mode="nearest")) & (base > spec["min_h"])
    sy, sx = np.nonzero(hit)
    rng = np.random.default_rng(seed)
    n = len(sx)
    amp = rng.uniform(spec["amp_lo"], spec["amp_hi"], n).astype(np.float32)
    rad = (spec["radius_km"] * rng.uniform(0.75, 1.25, n) / ps).astype(np.float32)
    ang = rng.uniform(0.0, math.pi, n).astype(np.float32)
    stretch = rng.uniform(1.0, spec["stretch"], n).astype(np.float32)
    seeds = [(sx[k] + 0.5, sy[k] + 0.5, amp[k], rad[k], ang[k], stretch[k]) for k in range(n)]
    for k in range(n):
        for _ in range(int(rng.integers(1, 3))):
            a = float(rng.uniform(0.0, 2.0 * math.pi))
            dist = float(rng.uniform(0.7, 1.15)) * rad[k]
            seeds.append((sx[k] + 0.5 + dist * math.cos(a), sy[k] + 0.5 + dist * math.sin(a), amp[k] * float(rng.uniform(0.45, 0.75)),
                          rad[k] * float(rng.uniform(0.4, 0.65)), float(rng.uniform(0.0, math.pi)), float(rng.uniform(1.0, spec["stretch"]))))
    sh, sw = small.shape
    warp = np.clip(fbm(sw, sh, X0 / f, Y0 / f, spec["warp_km"] / ps, 3, 0, seed + 1) / HALF, -1.0, 1.0)
    cone = np.zeros_like(small)
    cir = np.zeros_like(small)
    for cx, cy, a, r, th, st in seeds:
        reach = int(r * 1.6 * st) + 2
        xa, xb, ya, yb = max(int(cx) - reach, 0), min(int(cx) + reach + 1, sw), max(int(cy) - reach, 0), min(int(cy) + reach + 1, sh)
        if xa >= xb or ya >= yb:
            continue
        yy, xx = np.mgrid[ya:yb, xa:xb]
        dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
        u = (dx * math.cos(th) + dy * math.sin(th)) / (r * st)
        v = (-dx * math.sin(th) + dy * math.cos(th)) / (r / math.sqrt(st))
        dd = np.hypot(u, v) * (1.0 + spec["warp"] * warp[ya:yb, xa:xb])
        k = a * np.clip(1.0 - dd, 0.0, 1.0) ** spec["power"]
        np.maximum(cone[ya:yb, xa:xb], k.astype(np.float32), out=cone[ya:yb, xa:xb])
        if a >= spec["cirque_amp"]:
            ca = float(rng.uniform(0.0, 2.0 * math.pi))
            ccx, ccy = cx + 0.5 * r * math.cos(ca), cy + 0.5 * r * math.sin(ca)
            cd = np.hypot(xx + 0.5 - ccx, yy + 0.5 - ccy) / (0.36 * r)
            np.maximum(cir[ya:yb, xa:xb], np.exp(-cd * cd).astype(np.float32), out=cir[ya:yb, xa:xb])
    full_c = cv2.resize(cone, (w, h), interpolation=cv2.INTER_LINEAR)
    full_q = cv2.resize(cir, (w, h), interpolation=cv2.INTER_LINEAR)
    pivot = spec["pivot"]
    band = 512
    for y in range(0, h, band):
        sub = b[y:y + band]
        gain = lerp(spec["col_gain"], spec["peak_gain"], np.clip(full_c[y:y + band], 0.0, 1.0))
        wgt = smooth(sub, spec["w0"], spec["w1"])
        out = pivot + (sub - pivot) * lerp(1.0, gain, wgt)
        out -= spec["cirque_depth"] * full_q[y:y + band] * smooth(sub, spec["cirque_h0"], spec["cirque_h1"])
        np.copyto(sub, out.astype(np.float32), where=sub > 0)
    log("individual peaks", len(seeds))


def dissect(b, spec, seed):
    f = spec["cell"]
    h, w = b.shape
    sw, sh = w // f, h // f
    small = cv2.resize(b, (sw, sh), interpolation=cv2.INTER_AREA)
    noise = fbm(sw, sh, X0 // f, Y0 // f, spec["noise_wl"], 5, 0, seed) / HALF
    z = (small + noise * spec["noise_amp"] * np.clip(small / 1200.0, 0.0, 1.0)).astype(np.float64)
    fixed = (small <= spec["foot"]).astype(np.uint8)
    LIB.fill_pits(ptr(z, P_D), ptr(fixed, P_B), sw, sh, ctypes.c_double(0.5))
    uplift = (np.clip(small - spec["foot"], 0.0, None) / 1000.0 * spec["uplift"]).astype(np.float32)
    LIB.stream_power(ptr(z, P_D), ptr(fixed, P_B), ptr(uplift, P_F), None, sw, sh, spec["iters"], ctypes.c_double(spec["kd"]),
                     ctypes.c_double(0.5), ctypes.c_double(1.0), ctypes.c_double(0.3), ctypes.c_double(spec["amax"]), None,
                     ctypes.c_double(spec["dif"]))
    cut = z.astype(np.float32)
    ps = MPX * f / 1000.0
    mean_b = cv2.GaussianBlur(small, (0, 0), spec["level_km"] / ps, borderType=cv2.BORDER_REFLECT)
    mean_c = cv2.GaussianBlur(cut, (0, 0), spec["level_km"] / ps, borderType=cv2.BORDER_REFLECT)
    cut *= np.clip(spec["gain"] * mean_b / np.maximum(mean_c, 1.0), 0.2, 2.5)
    over = np.maximum(cut - spec["knee"], 0.0)
    cut = np.minimum(cut, spec["knee"]) + spec["head"] * np.tanh(over / spec["knee_scale"])
    sway = [np.clip(fbm(sw, sh, X0 // f, Y0 // f, spec["sway_wl"], 3, 0, seed + 1 + k) / HALF, -1.0, 1.0) * spec["sway"] for k in range(2)]
    gy, gx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    cut = cv2.remap(cv2.GaussianBlur(cut, (0, 0), 0.6), gx + sway[0].astype(np.float32), gy + sway[1].astype(np.float32), cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_REPLICATE)
    delta = cv2.resize((cut - small) * smooth(small, spec["w0"], spec["w1"]), (w, h), interpolation=cv2.INTER_CUBIC)
    delta = cv2.GaussianBlur(delta, (0, 0), 2.0)
    np.copyto(b, np.maximum(b + delta, np.minimum(b, spec["foot"])), where=b > spec["foot"])
    log("dissected massifs")


def align_coast(b):
    land = poly_mask(read_geojson("land")) > 0
    np.copyto(b, np.float32(0.0), where=~land)
    np.copyto(b, np.float32(1.0), where=land & (b <= 0))


def shape_base(raw):
    log("shaping base")
    b = raw.copy()
    align_coast(b)
    soften_raw(b, RAW_SIGMA_PX)
    small = cv2.GaussianBlur(cv2.resize(raw, (NX // 8, NY // 8), interpolation=cv2.INTER_AREA), (0, 0), 1.2,
                             borderType=cv2.BORDER_REFLECT)
    for spec in RELAX:
        relax_massifs(b, spec)
    for k, spec in enumerate(RANGES):
        apply_range(b, spec, small, SHAPE_SEED + 3 * k)
    dissect(b, DISSECT, SHAPE_SEED + 701)
    apply_wall(b, WALL, SHAPE_SEED + 97)
    individualize(b, INDIVIDUAL, SHAPE_SEED + 313)
    for k, spec in enumerate(DALES):
        apply_dale(b, spec, SHAPE_SEED + 401 + k)
    for lon, lat, r_km, floor in GAPS:
        apply_gap(b, lon, lat, r_km, floor)
    for spec in EASE:
        apply_ease(b, spec)
    for spec in EASE_BOX:
        apply_ease_box(b, spec)
    apply_upland(b, UPLAND)
    for k, spec in enumerate(SUMMITS):
        apply_summit(b, spec, SHAPE_SEED + 201 + k)
    for k, spec in enumerate(VALES):
        apply_dale(b, spec, SHAPE_SEED + 501 + k)
    apply_volcano(b, VOLCANO, SHAPE_SEED + 601)
    return b


def shape_digest():
    h = hashlib.sha1()
    h.update(repr([RANGES, SUMMITS, VOLCANO, WALL, GAPS, DALES, INDIVIDUAL, DISSECT, RELAX, EASE, EASE_BOX, UPLAND, VALES, RAW_SIGMA_PX]).encode())
    for fn in (shape_base, align_coast, soften_raw, soft_max, apply_ease_box, apply_upland, snap_polyline, apply_range, apply_wall, apply_dale, dissect, individualize, apply_gap, relax_massifs, apply_ease, apply_summit, apply_volcano, disc_window, px_array, Guide):
        h.update(inspect.getsource(fn).encode())
    return h.hexdigest()


def base_stamp():
    return {"spec": shape_digest(), "raw": os.path.getmtime(warp_raw_base())}


def load_base():
    raw_path = warp_raw_base()
    path = os.path.join(WORK, "base_shaped.npy")
    meta = os.path.join(WORK, "base_shaped.json")
    stamp = base_stamp()
    if os.path.exists(path) and os.path.exists(meta):
        with open(meta) as f:
            if json.load(f) == stamp:
                return np.load(path)
    b = shape_base(np.load(raw_path))
    np.save(path, b)
    with open(meta, "w") as f:
        json.dump(stamp, f)
    return b


def read_geojson(name):
    with open(os.path.join(DATA, name + ".geojson")) as f:
        return json.load(f)["features"]


def ring_px(ring):
    a = np.asarray(ring, dtype=np.float64)
    x, y = px_of(a[:, 0], a[:, 1])
    return np.stack([(x - X0) * 16.0, (y - Y0) * 16.0], axis=1).round().astype(np.int32).reshape(-1, 1, 2)


def polygons_of(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def poly_mask(features, cls=None):
    m = np.zeros((NY, NX), np.uint8)
    for f in features:
        if cls is not None and f["properties"].get("cls") != cls:
            continue
        for rings in polygons_of(f["geometry"]):
            cv2.fillPoly(m, [ring_px(r) for r in rings], 255, lineType=cv2.LINE_8, shift=4)
    return m


def line_mask(features, classes):
    m = np.zeros((NY, NX), np.uint8)
    for f in features:
        if f["properties"].get("cls") not in classes:
            continue
        g = f["geometry"]
        lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        for line in lines:
            cv2.polylines(m, [ring_px(line)], False, 255, thickness=1, lineType=cv2.LINE_8, shift=4)
    return m


def soft(m, sigma):
    return cv2.GaussianBlur(m, (0, 0), sigma)


WASTE_ASH = [
    [(1.83, -2.64), (2.16, -2.62), (2.58, -2.68), (3.11, -2.77), (3.16, -3.36), (2.88, -3.68), (2.31, -3.72), (1.94, -3.55), (1.79, -3.33), (1.80, -3.00)],
]
WASTE_BARREN = [
    [(1.20, -2.05), (1.89, -2.01), (2.09, -2.47), (1.71, -2.54), (1.35, -2.45)],
    [(0.25, -1.00), (0.75, -0.98), (1.05, -1.35), (1.00, -1.75), (0.74, -1.85), (0.71, -1.825), (0.655, -1.75), (0.463, -1.675), (0.39, -1.60), (0.40, -1.525), (0.443, -1.45), (0.40, -1.375), (0.00, -1.30), (-0.06, -1.20), (0.02, -1.08)],
    [(1.70, -2.49), (2.94, -2.57), (3.06, -2.78), (1.83, -2.67)],
]
WASTE_DUN = [
    [(2.20, -3.75), (3.22, -3.76), (3.27, -4.53), (2.44, -4.62), (2.03, -4.20)],
]


def circle(lon, lat, r, n=36):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return [(lon + r * math.cos(a), lat + r * math.sin(a)) for a in t]


def region_mask(polys):
    feats = [{"properties": {}, "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in poly] + [list(poly[0])]]}} for poly in polys]
    return poly_mask(feats)


def build_landcover(base):
    log("rasterizing land cover")
    forests = read_geojson("forests")
    lc = {
        "forest": soft(poly_mask(forests, "forest"), 2.4),
        "clearing": soft(poly_mask(forests, "clearing"), 1.0),
        "wet": soft(poly_mask(read_geojson("wetlands")), 1.0),
        "stone": soft(poly_mask(read_geojson("stonefields")), 1.0),
        "hills": soft(poly_mask(read_geojson("hills")), 2.0),
        "lake": poly_mask(read_geojson("lakes")),
        "ash": soft(region_mask(WASTE_ASH), 14.0),
        "barren": soft(region_mask(WASTE_BARREN), 32.0),
        "dun": soft(region_mask(WASTE_DUN), 40.0),
        "cinder": soft(region_mask([circle(2.26, -3.09, 0.2)]), 18.0),
    }
    rivers = read_geojson("rivers")
    lc["river"] = soft(line_mask(rivers, {"river", "major"}), 0.8)
    lc["stream"] = soft(line_mask(rivers, {"stream"}), 0.8)
    lc["river_raw"] = line_mask(rivers, {"river", "major"})
    lc["stream_raw"] = line_mask(rivers, {"stream"})
    land = (base > 0).astype(np.uint8) * 255
    local_base = cv2.GaussianBlur(cv2.erode(base, np.ones((SNOW_BASE_PX, SNOW_BASE_PX), np.uint8)), (0, 0), SNOW_BASE_PX / 4.0)
    lc["relief"] = np.clip((base - local_base) / SNOW_REL_STEP, 0, 255).astype(np.uint8)
    lc["land"] = land
    lc["landblur"] = soft(land, 6.0)
    lc["landnear"] = cv2.dilate(land, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (49, 49)))
    return lc


def erode_job(job):
    ya, yb, xa, xb = job
    b = BASE[ya:yb, xa:xb]
    h, w = b.shape
    e = ERODE
    noise = fbm(w, h, xa + X0, ya + Y0, e["noise_wl"], 6, 0, e["seed"])
    rng = np.random.default_rng(1000 + ya * 7 + xa)
    z = (b + noise * np.clip(b / 800.0, 0, 1) * e["noise_amp"] + rng.normal(0, 1.5, b.shape)).astype(np.float64)
    fixed = (b <= 0.01).astype(np.uint8)
    LIB.fill_pits(ptr(z, P_D), ptr(fixed, P_B), w, h, ctypes.c_double(e["eps"]))
    uplift = (np.clip(b, 0, None) / 1000.0 * e["uplift"]).astype(np.float32)
    kmul = np.clip(1.0 + e["kvar"] * fbm(w, h, xa + X0, ya + Y0, 45.0, 3, 0, 19) / HALF, 0.3, 3.0).astype(np.float32)
    LIB.stream_power(ptr(z, P_D), ptr(fixed, P_B), ptr(uplift, P_F), None, w, h, e["iters"],
                     ctypes.c_double(e["kd"]), ctypes.c_double(0.5), ctypes.c_double(1.0), ctypes.c_double(e["jitter"]), ctypes.c_double(e["amax"]), ptr(kmul, P_F), ctypes.c_double(e["dif"]))
    return job, z.astype(np.float32)


def stage_erode(force):
    global BASE
    path = os.path.join(WORK, "eroded.npy")
    meta = os.path.join(WORK, "eroded.json")
    stamp = {"erode": ERODE, "base": base_stamp(),
             "kernel": os.path.getmtime(os.path.join(HERE, "terrain_kernel.c"))}
    if not force and os.path.exists(path) and os.path.exists(meta):
        with open(meta) as f:
            if json.load(f) == stamp:
                log("eroded cache is current")
                return
    BASE = load_base()
    region = cv2.dilate((BASE > 150).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61)))
    labels, n = ndi.label(region, structure=np.ones((3, 3)))
    halo = ERODE["halo"]
    jobs = []
    for k, sl in enumerate(ndi.find_objects(labels), start=1):
        ya = max(sl[0].start - halo, 0)
        yb = min(sl[0].stop + halo, NY)
        xa = max(sl[1].start - halo, 0)
        xb = min(sl[1].stop + halo, NX)
        jobs.append((k, (ya, yb, xa, xb)))
    jobs.sort(key=lambda j: -(j[1][1] - j[1][0]) * (j[1][3] - j[1][2]))
    log("eroding", len(jobs), "regions, largest", jobs[0][1])
    out = BASE.copy()
    ids = {j[1]: j[0] for j in jobs}
    with Pool(min(len(jobs), os.cpu_count() or 4)) as pool:
        for win, z in pool.imap_unordered(erode_job, [j[1] for j in jobs]):
            ya, yb, xa, xb = win
            mask = labels[ya:yb, xa:xb] == ids[win]
            sub = out[ya:yb, xa:xb]
            sub[mask] = z[mask]
            log("region done", win)
    np.save(path, out)
    with open(meta, "w") as f:
        json.dump(stamp, f)


def lowpass(a, f=8, sigma=2.5):
    h, w = a.shape
    small = cv2.resize(a, (w // f, h // f), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), sigma, borderType=cv2.BORDER_REFLECT)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def place_features():
    out = []
    for f in read_geojson("places_all"):
        kind = f["properties"].get("kind")
        if kind in ("peak", "hill", "beacon"):
            out.append((kind, f["properties"].get("rank") or 3, f["properties"]["name"], f["geometry"]["coordinates"]))
    return out


def gazetteer_peaks():
    out = []
    for path in sorted(glob.glob(os.path.join(DATA, "gazetteer", "*.json"))):
        with open(path) as f:
            for place in json.load(f).get("places", []):
                if place.get("kind") == "peak":
                    out.append((place["id"], place["coords"]))
    return out


def pin_summits(fin):
    count = 0
    for spec in SUMMITS:
        pin = spec.get("pin")
        if not pin:
            continue
        cx, cy = px_of(*spec["pt"])
        cx -= X0
        cy -= Y0
        r = spec["r"] * 1000.0 / MPX
        xa, xb, ya, yb = int(cx - r - 2), int(cx + r + 3), int(cy - r - 2), int(cy + r + 3)
        yy, xx = np.mgrid[ya:yb, xa:xb]
        t = np.clip(1.0 - np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) / r, 0.0, 1.0)
        sub = fin[ya:yb, xa:xb]
        cone = spec["h"] * pin * t ** spec["p"]
        if spec.get("pin_km"):
            rid = fbm(xb - xa, yb - ya, xa + X0, ya + Y0, 14.0, 4, 1, 77)
            cone *= 1.0 - spec["pin_rough"] * (1.0 - rid) * smooth(1.0 - t, 0.02, 0.2)
            cone *= 1.0 - smooth((1.0 - t) * spec["r"], spec["pin_km"] * 0.65, spec["pin_km"])
        np.maximum(sub, np.where(sub > 0, cone, 0.0), out=sub)
        count += 1
    return count


def cap_heights(fin, knee, head):
    fin[:] = np.where(fin > knee, knee + head * np.tanh((fin - knee) / head), fin)


def crown_peaks(fin):
    spec = CROWN
    count = 0
    for name, (lon, lat) in gazetteer_peaks():
        if name in spec["skip"]:
            continue
        cx, cy = px_of(lon, lat)
        cx -= X0
        cy -= Y0
        r = spec["r1"] * 1000.0 / MPX
        xa, xb, ya, yb = int(cx - r - 2), int(cx + r + 3), int(cy - r - 2), int(cy + r + 3)
        if xa < 0 or ya < 0 or xb > NX or yb > NY:
            continue
        yy, xx = np.mgrid[ya:yb, xa:xb]
        km = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) * MPX / 1000.0
        sub = fin[ya:yb, xa:xb]
        top = float(sub[km < 0.6].max())
        high = float(sub[km < spec["r0"]].max())
        if top <= 0 or high <= top - spec["margin"]:
            continue
        rid = fbm(xb - xa, yb - ya, xa + X0, ya + Y0, 14.0, 4, 1, 78)
        lift = max(spec["share"] * (high - top), 0.0)
        t = np.clip(1.0 - km / spec["cone"], 0.0, 1.0)
        sub += np.where(sub > 0, lift * t ** 1.3 * (1.0 - 0.3 * (1.0 - rid) * smooth(1.0 - t, 0.02, 0.2)), 0.0)
        top += lift
        limit = top - spec["margin"] * smooth(km, 0.3, 1.5)
        head = spec["head"]
        knee = limit - head
        capped = np.where(sub > knee, knee + head * np.tanh((sub - knee) / head), sub)
        w = (1.0 - smooth(km, spec["r0"], spec["r1"])) * smooth(km, 0.2, 1.2)
        sub += w * (capped - sub)
        log("  crowned", name, "%d -> %d m, ground was %d m" % (top - lift, top, high))
        count += 1
    return count


def raise_summits(fin, places):
    count = {"peak": 0, "hill": 0, "beacon": 0}
    for kind, rank, name, (lon, lat) in places:
        if name in SUMMIT_NAMES:
            continue
        cx, cy = px_of(lon, lat)
        cx -= X0
        cy -= Y0
        if kind == "peak":
            height = max(1650.0 - 190.0 * rank, 500.0)
            radius_m = 6500.0 if rank <= 2 else 5200.0
            power = 1.6
            seed = 21
        elif kind == "hill":
            height = max(300.0 - 35.0 * rank, 120.0)
            radius_m = 2600.0
            power = 1.4
            seed = 22
        else:
            height = 260.0
            radius_m = 3000.0
            power = 1.5
            seed = 23
        r = radius_m / MPX
        xa, xb = int(cx - r - 2), int(cx + r + 3)
        ya, yb = int(cy - r - 2), int(cy + r + 3)
        if xa < 0 or ya < 0 or xb > NX or yb > NY:
            continue
        if fin[int(cy), int(cx)] <= 0:
            continue
        w, h = xb - xa, yb - ya
        yy, xx = np.mgrid[ya:yb, xa:xb]
        d = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy)
        t = np.clip(1.0 - d / r, 0.0, 1.0)
        rid = fbm(w, h, xa + X0, ya + Y0, max(r * 0.45, 8.0), 4, 1, seed)
        bump = height * t ** power * (0.65 + 0.7 * rid)
        sub = fin[ya:yb, xa:xb]
        land = sub > 0
        sub[land] += bump[land]
        count[kind] += 1
    return count


def apply_plain(fin, rivers, places):
    spec = PLAIN
    mile_deg = geo.MAP_M_PER_MILE / geo.M_PER_DEG
    lon0, lat0 = spec["city"]
    cx0, cy0 = px_of(lon0, lat0)
    cx0 -= X0
    cy0 -= Y0
    ex, ey = px_of(lon0 + mile_deg, lat0 + mile_deg)
    ppm_x = ex - X0 - cx0
    ppm_y = cy0 - (ey - Y0)
    bx0, bx1, by0, by1 = spec["river_box_mi"]
    xa, xb = int(cx0 + bx0 * ppm_x), int(cx0 + bx1 * ppm_x)
    ya, yb = int(cy0 - by1 * ppm_y), int(cy0 - by0 * ppm_y)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    xm = (xx + 0.5 - cx0) / ppm_x
    ym = (cy0 - (yy + 0.5)) / ppm_y

    def to_win(lonlat):
        a = px_array(lonlat)
        return np.stack([(a[:, 0] - xa), (a[:, 1] - ya)], axis=1).round().astype(np.int32).reshape(-1, 1, 2)

    with open(os.path.join(DATA, "gazetteer", spec["ring_file"])) as f:
        ring = next(g["geometry"]["coordinates"] for g in json.load(f)["features"]["features"] if g["properties"].get("id") == spec["ring_id"])
    close = [[lon0 + x * mile_deg, lat0 + y * mile_deg] for x, y in spec["close_mi"]]
    shape_win = (yb - ya, xb - xa)
    poly = np.zeros(shape_win, np.uint8)
    cv2.fillPoly(poly, [to_win(list(ring) + close)], 255)
    grow = int(round(spec["grow_mi"] * ppm_x))
    poly = cv2.dilate(poly, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1)))
    sigma = spec["feather_mi"] * ppm_x
    ring_m = cv2.GaussianBlur(poly.astype(np.float32) / 255.0, (0, 0), sigma)
    t0, t1 = spec["west_taper_mi"]
    taper = np.clip((xm - t0) / (t1 - t0), 0.0, 1.0)
    taper = taper * taper * (3.0 - 2.0 * taper)
    line = np.zeros(shape_win, np.uint8)
    for fe in rivers:
        if fe["properties"].get("name") != spec["river"]:
            continue
        g = fe["geometry"]
        for part in ([g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]):
            cv2.polylines(line, [to_win(part)], False, 255, 1)
    dr = cv2.distanceTransform(255 - line, cv2.DIST_L2, 3) / ppm_x
    valley = np.clip(1.0 - (dr - spec["river_reach_mi"] * 0.5) / (spec["river_reach_mi"] * 0.5), 0.0, 1.0)
    valley = cv2.GaussianBlur(valley, (0, 0), sigma * 0.5)
    plain = np.minimum(spec["river_bed_m"] + spec["fall_m_per_mi"] * dr, spec["cap_m"])
    ramp = spec["spur_m"] * np.clip((spec["gate_x_mi"] - xm) / spec["spur_mi"], 0.0, 1.0)
    ramp += spec["mountain_m_per_mi"] * np.maximum(spec["gate_x_mi"] - spec["spur_mi"] - xm, 0.0)
    sub = fin[ya:yb, xa:xb]
    land = sub > 0
    before = float(sub[land].mean())
    for mask, target in ((ring_m * taper, plain + ramp), (valley, plain)):
        sub[:] = np.where(land, sub * (1.0 - mask) + np.minimum(sub, target) * mask, sub).astype(np.float32)
    flat = np.maximum(ring_m * taper, valley)
    hr = spec["hillock_r_mi"] * ppm_x
    for kind, rank, name, (lon, lat) in places:
        if kind != "hill":
            continue
        hx, hy = px_of(lon, lat)
        hx -= xa + X0
        hy -= ya + Y0
        if not (0 <= int(hy) < shape_win[0] and 0 <= int(hx) < shape_win[1]) or flat[int(hy), int(hx)] < 0.5:
            continue
        t = np.clip(1.0 - np.hypot(np.arange(shape_win[1])[None, :] + 0.5 - hx, np.arange(shape_win[0])[:, None] + 0.5 - hy) / hr, 0.0, 1.0)
        sub += np.where(land, spec["hillock_m"] * t * t * (3.0 - 2.0 * t), 0.0).astype(np.float32)
    return before, float(sub[land].mean())


def river_lines(rivers):
    out = []
    for f in rivers:
        g = f["geometry"]
        for line in [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]:
            pts = px_array(line)
            seg = np.hypot(*np.diff(pts, axis=0).T)
            s = np.concatenate([[0.0], np.cumsum(seg)])
            if s[-1] < 2.0:
                continue
            t = np.linspace(0.0, s[-1], int(math.ceil(s[-1])) + 1)
            xy = np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], axis=1)
            keep = (xy[:, 0] > 12) & (xy[:, 1] > 12) & (xy[:, 0] < NX - 12) & (xy[:, 1] < NY - 12)
            if keep.all():
                out.append((f["properties"], xy))
    return out


def orient_rivers(lines, z, sea, lake_id):
    n = len(lines)
    first = np.concatenate([[0], np.cumsum([len(xy) for _, xy in lines])])
    allxy = np.concatenate([xy for _, xy in lines])
    owner = np.repeat(np.arange(n), np.diff(first))
    tree = cKDTree(allxy)
    ends = [(first[k], first[k + 1] - 1) for k in range(n)]
    touch = []
    for k in range(n):
        pair = []
        for node in ends[k]:
            near = [j for j in tree.query_ball_point(allxy[node], GRADE["join_px"]) if owner[j] != k]
            best = {}
            for j in near:
                d = float(np.hypot(*(allxy[j] - allxy[node])))
                if owner[j] not in best or d < best[owner[j]][0]:
                    best[owner[j]] = (d, j)
            pair.append([j for _, j in best.values()])
        touch.append(pair)
    by_line = [set() for _ in range(n)]
    for k in range(n):
        for side in (0, 1):
            for j in touch[k][side]:
                by_line[owner[j]].add((k, side))

    def at(a, node):
        x, y = allxy[node]
        return a[int(y), int(x)]

    mouth = np.full(n, -1)
    queue = []

    def settle(k, side):
        mouth[k] = side
        queue.append(k)

    def spread():
        while queue:
            k = queue.pop(0)
            lake = at(lake_id, ends[k][1 - mouth[k]])
            for other, side in sorted(by_line[k]):
                if mouth[other] < 0:
                    settle(other, side)
            for side in (0, 1):
                for j in touch[k][side]:
                    o = owner[j]
                    if mouth[o] < 0 and side != mouth[k] and j in ends[o]:
                        settle(o, ends[o].index(j))
            if lake:
                for other in lake_ends.get(lake, []):
                    if mouth[other[0]] < 0:
                        settle(*other)

    lake_ends = {}
    for k in range(n):
        for side in (0, 1):
            lake = at(lake_id, ends[k][side])
            if lake:
                lake_ends.setdefault(lake, []).append((k, side))
    rank = {"major": 0, "river": 1, "stream": 2}
    order = sorted(range(n), key=lambda k: (rank.get(lines[k][0].get("cls"), 2), -len(lines[k][1])))
    for k in order:
        hit = [bool(at(sea, e)) for e in ends[k]]
        if hit[0] != hit[1] and mouth[k] < 0:
            settle(k, int(hit[1]))
    spread()
    while (mouth < 0).any():
        rest = [k for k in order if mouth[k] < 0]
        lakes = [(len(v), lake) for lake, v in lake_ends.items() if any(mouth[k] < 0 for k, _ in v)]
        if lakes:
            for k, side in lake_ends[max(lakes)[1]]:
                if mouth[k] < 0:
                    settle(k, side)
        else:
            k, side = min(((k, side) for k in rest for side in (0, 1)), key=lambda e: z[ends[e[0]][e[1]]])
            settle(k, side)
        spread()
    return allxy, first, owner, ends, touch, mouth, lake_ends


def grade_rivers(fin, rivers, lake_raw):
    lines = river_lines(rivers)
    lake_id, _ = ndi.label((lake_raw > 127) & ~island_mask(lake_raw.shape))
    sea = cv2.dilate((fin <= 0).astype(np.uint8), np.ones((9, 9), np.uint8))
    low = cv2.erode(fin, np.ones((3, 3), np.uint8))
    allxy = np.concatenate([xy for _, xy in lines])
    ix, iy = allxy[:, 0].astype(int), allxy[:, 1].astype(int)
    z = low[iy, ix].astype(np.float64)
    allxy, first, owner, ends, touch, mouth, lake_ends = orient_rivers(lines, z, sea, lake_id)
    n_nodes = len(allxy)
    down = [[] for _ in range(n_nodes)]
    for k in range(len(lines)):
        a, b = ends[k]
        if mouth[k] == 1:
            for i in range(a, b):
                down[i].append(i + 1)
        else:
            for i in range(b, a, -1):
                down[i].append(i - 1)
    for k in range(len(lines)):
        for side in (0, 1):
            node = ends[k][side]
            for j in touch[k][side]:
                if side == mouth[k]:
                    down[node].append(j)
                elif j != ends[owner[j]][1 - mouth[owner[j]]]:
                    down[j].append(node)
    for lake, members in lake_ends.items():
        exits = [ends[k][s] for k, s in members if s != mouth[k]]
        for k, s in members:
            if s == mouth[k]:
                down[ends[k][s]].extend(exits)
    bed = np.full(n_nodes, np.inf)
    for i in np.argsort(z, kind="stable"):
        if z[i] <= 0.0 or np.isfinite(bed[i]):
            continue
        stack = [i]
        while stack:
            j = stack.pop()
            if np.isfinite(bed[j]):
                continue
            bed[j] = z[i]
            stack.extend(down[j])
    guard = np.zeros(fin.shape, bool)
    for spec in SUMMITS:
        if spec.get("pin") or spec["name"] in GRADE["guard"]:
            xa, xb, ya, yb, dk = disc_window(spec["pt"], GRADE["guard_km"])
            guard[ya:yb, xa:xb] |= dk <= GRADE["guard_km"]
    for spec in PADS:
        xa, xb, ya, yb, dk = disc_window(spec["pt"], spec["r_km"])
        guard[ya:yb, xa:xb] |= dk <= spec["flat_km"] * 0.8
    cut = np.where((z > 0.0) & ~guard[iy, ix], z - np.where(np.isfinite(bed), np.minimum(bed + GRADE["slack_m"], z), z), 0.0)
    limit = np.array([GRADE["max_named_m"] if p.get("name") or p.get("cls") != "stream" else GRADE["max_stream_m"] for p, _ in lines])[owner]
    over = cut > limit
    cut = np.minimum(cut, limit)
    proud = (z > 0.0) & ~guard[iy, ix] & (fin[iy, ix] - (z - cut) > GRADE["proud_m"])
    hit = np.nonzero((cut > GRADE["min_cut_m"]) | proud)[0]
    for i in hit[np.argsort(cut[hit], kind="stable")]:
        target = z[i] - cut[i]
        wall = lerp(GRADE["wall_m_per_px"], GRADE["wide_wall_m_per_px"], float(smooth(cut[i], 100.0, 600.0)))
        half = int(cut[i] * 1.4 / wall) + 4
        if i % max(half // 8, 1):
            half = 4
        cx, cy = ix[i], iy[i]
        xa, xb, ya, yb = max(cx - half, 0), min(cx + half + 1, NX), max(cy - half, 0), min(cy + half + 1, NY)
        yy, xx = np.mgrid[ya:yb, xa:xb]
        d = np.hypot(xx + 0.5 - allxy[i, 0], yy + 0.5 - allxy[i, 1])
        side = wall * np.maximum(d - 1.5, 0.0)
        sub = fin[ya:yb, xa:xb]
        np.copyto(sub, np.minimum(sub, target + side).astype(np.float32), where=(sub > 0) & ~guard[ya:yb, xa:xb])
    log("graded", len(lines), "lines", len(hit), "samples, deepest", round(float(cut.max())), "over the limit", len(set(owner[over])))


def carve_rivers(fin, w, lc):
    dist_r = cv2.distanceTransform(255 - lc["river_raw"], cv2.DIST_L2, 3)
    dist_s = cv2.distanceTransform(255 - lc["stream_raw"], cv2.DIST_L2, 3)
    depth = 12.0 * (1.0 + 2.5 * w) * np.exp(-(dist_r / 2.4) ** 2) + 5.0 * (1.0 + 4.0 * w) * np.exp(-(dist_s / 1.6) ** 2)
    land = fin > 0
    fin -= np.where(land, depth, 0).astype(np.float32)
    np.maximum(fin, np.where(land, 0.5, 0.0).astype(np.float32), out=fin)


def island_mask(shape):
    keep = np.zeros(shape, dtype=bool)
    for lon, lat, r_km in ISLANDS:
        cx, cy = px_of(lon, lat)
        cx -= X0
        cy -= Y0
        r = r_km * 1000.0 / MPX
        xa, xb, ya, yb = int(cx - r - 2), int(cx + r + 3), int(cy - r - 2), int(cy + r + 3)
        yy, xx = np.mgrid[ya:yb, xa:xb]
        keep[ya:yb, xa:xb] |= np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) <= r
    return keep


def flatten_lakes(fin, lake_raw):
    lake = (lake_raw > 127) & ~island_mask(lake_raw.shape)
    labels, n = ndi.label(lake)
    if n == 0:
        return 0
    idx = np.arange(1, n + 1)
    level = ndi.minimum(fin, labels, idx)
    table = np.concatenate([[0.0], level - 1.5]).astype(np.float32)
    for spec in LAKE_LEVELS:
        x, y = px_array([spec["pt"]])[0].astype(int)
        table[labels[y, x]] = spec["level"]
    table = np.maximum(table, 0.5)
    lw = table[labels]
    fin[lake] = lw[lake]
    return n


def stage_elevation():
    global BASE
    BASE = load_base()
    eroded = np.load(os.path.join(WORK, "eroded.npy"), mmap_mode="r")
    lc = build_landcover(BASE)
    log("composing elevation")
    base = BASE
    hp_e = np.asarray(eroded) - lowpass(np.asarray(eroded))
    hp_b = base - lowpass(base)
    lb = lowpass(base)
    gyb, gxb = np.gradient(lb, MPX)
    slope_b = np.hypot(gxb, gyb)
    del gyb, gxb, lb
    w = smooth(base, 200.0, 800.0) * (0.3 + 0.7 * smooth(slope_b, 0.04, 0.16))
    del slope_b
    fin = base + w * (hp_e - hp_b)
    del hp_e, hp_b
    rid = fbm(NX, NY, X0, Y0, 40.0, 5, 1, 11)
    rid -= float(rid[::16, ::16].mean())
    fin += w * rid * 60.0
    hills = lc["hills"].astype(np.float32) / 255.0
    rid2 = fbm(NX, NY, X0, Y0, 70.0, 4, 1, 12)
    rid2 -= float(rid2[::16, ::16].mean())
    fin += hills * (1.0 - w) * rid2 * 40.0
    del rid, rid2, hills
    fin[base <= 0] = 0.0
    places = place_features()
    log("summits", raise_summits(fin, places))
    cap_heights(fin, **HEIGHT_CAP)
    log("plain", apply_plain(fin, read_geojson("rivers"), places))
    apply_volcano(fin, VOLCANO, SHAPE_SEED + 601, crown=True)
    log("cliffs", apply_cliffs(fin), "tors", apply_tors(fin), "pads", apply_pads(fin))
    carve_rivers(fin, w, lc)
    flatten_lakes(fin, lc["lake"])
    grade_rivers(fin, read_geojson("rivers"), lc["lake"])
    log("pinned summits", pin_summits(fin))
    log("crowned peaks", crown_peaks(fin))
    log("lakes flattened", flatten_lakes(fin, lc["lake"]))
    sea = (base <= 0).astype(np.uint8)
    log("thermal pass")
    LIB.thermal(ptr(fin, P_F), ptr(sea, P_B), NX, NY, 6, ctypes.c_double(MPX * math.tan(math.radians(52.0))), ctypes.c_double(0.5))
    fin[base <= 0] = 0.0
    np.save(os.path.join(WORK, "elevation_z10.npy"), fin)
    log("elevation max", float(fin.max()), "land px", int((fin > 0).sum()))


def terrarium(h, q):
    v = np.round((h.astype(np.float64) + 32768.0) / q) * q
    r = np.floor(v / 256.0)
    g = np.floor(v) - r * 256.0
    b = np.floor((v - np.floor(v)) * 256.0)
    return np.dstack([b, g, r]).astype(np.uint8)


def write_png(job):
    path, tile, q = job
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ok, buf = cv2.imencode(".png", terrarium(tile, q), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    with open(path, "wb") as f:
        f.write(buf.tobytes())
    return len(buf)


def halve(a, x0t, y0t):
    pl, pt = x0t % 2, y0t % 2
    h, w = a.shape
    nx = (w // TS + pl)
    ny = (h // TS + pt)
    pr = nx % 2
    pb = ny % 2
    a = np.pad(a, ((pt * TS, pb * TS), (pl * TS, pr * TS)))
    h, w = a.shape
    a = a.reshape(h // 2, 2, w // 2, 2).mean((1, 3), dtype=np.float32)
    return a, (x0t - pl) // 2, (y0t - pt) // 2


def stage_dem(q, workers):
    fin = np.load(os.path.join(WORK, "elevation_z10.npy"))
    out = os.path.join(TILES, "terrain")
    sizes = {}
    a, x0t, y0t = fin, X0T, Y0T
    with Pool(workers) as pool:
        for z in range(Z, DEM_ZMIN - 1, -1):
            jobs = []
            for j in range(a.shape[0] // TS):
                for i in range(a.shape[1] // TS):
                    tile = a[j * TS:(j + 1) * TS, i * TS:(i + 1) * TS]
                    if tile.max() <= 0:
                        continue
                    jobs.append((os.path.join(out, str(z), str(x0t + i), "%d.png" % (y0t + j)), np.ascontiguousarray(tile), q))
            res = pool.map(write_png, jobs, chunksize=16)
            sizes[z] = (len(res), sum(res))
            log("dem z%d: %d tiles, %.1f MB" % (z, len(res), sum(res) / 1e6))
            if z > DEM_ZMIN:
                a, x0t, y0t = halve(a, x0t, y0t)
    return sizes


def window(arr, y0, y1, x0, x1):
    h, w = arr.shape
    if y0 >= 0 and x0 >= 0 and y1 <= h and x1 <= w:
        return np.asarray(arr[y0:y1, x0:x1])
    out = np.zeros((y1 - y0, x1 - x0), arr.dtype)
    ya, yb = max(y0, 0), min(y1, h)
    xa, xb = max(x0, 0), min(x1, w)
    if ya < yb and xa < xb:
        out[ya - y0:yb - y0, xa - x0:xb - x0] = arr[ya:yb, xa:xb]
    return out


def hillshade(z, res, az=315.0, alt=38.0):
    gy, gx = np.gradient(z, res)
    sl = np.arctan(np.hypot(gx, gy))
    asp = np.arctan2(-gx, gy)
    a = math.radians(az)
    l = math.radians(alt)
    hs = np.sin(l) * np.cos(sl) + np.cos(l) * np.sin(sl) * np.cos(a - asp)
    return np.clip(hs, 0, 1), np.degrees(sl), gx, gy


def col(r, g, b):
    return np.array([r, g, b], np.float32).reshape(1, 1, 3)


C = dict(
    grass_lush=col(88, 116, 52), grass_mid=col(132, 128, 72), steppe=col(156, 138, 88), desert=col(196, 166, 112),
    tundra=col(122, 114, 86), forest=col(54, 86, 42), forest_dry=col(62, 74, 38), marsh=col(76, 92, 60),
    marsh_pool=col(52, 70, 68), stone=col(142, 134, 120), rock=col(108, 98, 88), rock_hi=col(150, 138, 122),
    rock_dry=col(138, 108, 84), snow=col(238, 242, 250), rock_red=col(150, 76, 58), rock_grey=col(122, 122, 128), ash=col(50, 46, 44), tuff=col(84, 78, 72),
    cinder=col(104, 60, 40), sand=col(218, 202, 154), lake_deep=col(24, 52, 72), lake_shallow=col(58, 98, 106),
    river=col(56, 96, 108), sea_deep=col(10, 30, 54), sea_shallow=col(34, 92, 112),
)
SEA_DEEP_BGR = (54, 30, 10)


def n3(a):
    return a[..., None]


def summit_proximity(spec, xs, ys, r_km):
    cx, cy = px_of(*spec["pt"])
    d = np.hypot(xs[None, :] - cx, ys[:, None] - cy) * (MPX / 1000.0)
    return 1.0 - smooth(d / r_km, 0.45, 1.0)


def render_tile(tx, ty):
    ox = tx * 128 - X0
    oy = ty * 128 - Y0
    hl = 16
    z10 = window(FIN, oy - hl, oy + 128 + hl, ox - hl, ox + 128 + hl)
    if z10.max() <= 0 and window(LC["landnear"], oy, oy + 128, ox, ox + 128).max() == 0:
        return None
    S = 320
    X0w, Y0w = tx * 256 - 32, ty * 256 - 32

    def up(a, interp=cv2.INTER_LINEAR):
        return cv2.resize(window(a, oy - hl, oy + 128 + hl, ox - hl, ox + 128 + hl), (S, S), interpolation=interp)

    e = np.maximum(cv2.resize(z10, (S, S), interpolation=cv2.INTER_CUBIC), 0)
    land = smooth(cv2.resize((z10 > 0).astype(np.float32), (S, S), interpolation=cv2.INTER_LINEAR), 0.35, 0.65)
    e *= (land > 0.02)
    mount = smooth(e, 250.0, 1400.0)
    hillw = up(LC["hills"]) / 255.0
    rid = fbm(S, S, X0w, Y0w, 26.0, 4, 1, 31)
    rough = fbm(S, S, X0w, Y0w, 7.0, 3, 0, 32) / HALF
    e2 = e + mount * (rid - 0.43) * 38.0 + mount * rough * 3.0 + hillw * (rid - 0.43) * 6.0
    res = MPX / 2.0
    hs, slope, gx, gy = hillshade(e2, res)
    shade = np.clip(1.0 + 1.55 * (hs - math.sin(math.radians(38.0))), 0.22, 1.4)
    cav = e2 - cv2.GaussianBlur(e2, (0, 0), 5.0)
    shade *= np.clip(1.0 + cav / 140.0, 0.72, 1.12)

    lon, lat = lonlat_of(np.array([X0w + S / 2]) / 2, np.array([Y0w + S / 2]) / 2)
    xs = (X0w + np.arange(S)) / 2.0
    ys = (Y0w + np.arange(S)) / 2.0
    lon_a, _ = lonlat_of(xs, np.full(S, ys[S // 2]))
    _, lat_a = lonlat_of(np.full(S, xs[S // 2]), ys)
    aridity = np.maximum(smooth(-lat_a[:, None], 4.6, 7.2) * np.ones((1, S)), smooth(lon_a[None, :], 4.2, 6.6) * np.ones((S, 1)))
    broad = fbm(S, S, X0w, Y0w, 240.0, 3, 0, 41) / HALF
    aridity = np.clip(aridity + 0.18 * broad, 0, 1) * (1.0 - 0.55 * smooth(e, 900.0, 2200.0))
    aridity = np.maximum(aridity, 0.85 * smooth(up(LC["barren"]) / 255.0 + 0.3 * broad, 0.25, 0.85))
    aridity = np.maximum(aridity, 0.32 * smooth(up(LC["dun"]) / 255.0 + 0.3 * broad, 0.2, 0.8))

    patch = np.clip(0.5 + 0.28 * fbm(S, S, X0w, Y0w, 90.0, 3, 0, 42) / HALF, 0, 1)
    speck = fbm(S, S, X0w, Y0w, 3.2, 2, 0, 43) / HALF
    mid = fbm(S, S, X0w, Y0w, 14.0, 3, 0, 44) / HALF

    a2 = n3(np.clip(aridity * 2.0, 0, 1))
    a3 = n3(np.clip(aridity * 2.0 - 1.0, 0, 1))
    ground = lerp(lerp(C["grass_lush"], C["steppe"], a2), C["desert"], a3)
    ground = lerp(ground, C["grass_mid"], n3(patch * 0.5 * (1.0 - aridity)))
    ground = ground * n3(0.92 + 0.14 * patch)
    tund = n3(smooth(e, 1500.0, 2500.0))
    ground = lerp(ground, C["tundra"], tund)
    ground = lerp(ground, C["grass_mid"] * 0.92, n3(hillw * 0.4))

    rock_edge = 31.0 + 5.0 * mid
    rockf = np.maximum(smooth(slope, rock_edge - 6.0, rock_edge + 7.0), smooth(e, 1900.0, 2900.0) * 0.55)
    rock_c = lerp(C["rock"], C["rock_hi"], n3(np.clip(0.5 + 0.35 * mid, 0, 1)))
    rock_c = lerp(rock_c, C["rock_dry"], n3(aridity * 0.8))
    ground = lerp(ground, rock_c, n3(rockf))
    for spec in SUMMITS:
        tint = spec.get("tint")
        if tint:
            near = summit_proximity(spec, xs, ys, tint["r"])
            ground = lerp(ground, C[tint["color"]], n3(near * tint["amount"] * rockf * smooth(e, 2400.0, 3400.0) * np.clip(0.8 + 0.5 * mid, 0.3, 1.2)))

    def lcm(key):
        return up(LC[key]) / 255.0

    forest = lcm("forest") * (1.0 - lcm("clearing"))
    tree = smooth(forest + 0.22 * fbm(S, S, X0w, Y0w, 18.0, 2, 0, 45) / HALF * 0.5, 0.3, 0.78)
    tree *= 1.0 - smooth(e, 2300.0, 2900.0)
    tree *= 1.0 - smooth(np.maximum(lcm("ash"), lcm("barren")), 0.3, 0.8)
    tree *= 1.0 - smooth(slope, 38.0, 52.0)
    crowns = np.clip(0.72 + 0.5 * (0.7 * speck + 0.5 * mid), 0.35, 1.5)
    fcol = lerp(C["forest"], C["forest_dry"], n3(aridity * 0.9)) * n3(crowns)
    ground = lerp(ground, fcol, n3(tree))

    wet = smooth(lcm("wet") + 0.2 * mid, 0.5, 0.62)
    pools = smooth(fbm(S, S, X0w, Y0w, 11.0, 3, 0, 46) / HALF, 0.15, 0.5)
    marsh_c = lerp(C["marsh"], C["marsh_pool"], n3(pools)) * n3(0.9 + 0.12 * speck)
    ground = lerp(ground, marsh_c, n3(wet))

    stone = smooth(lcm("stone") + 0.2 * mid, 0.5, 0.62)
    stone_c = C["stone"] * n3(0.82 + 0.28 * np.clip(0.5 + 0.5 * speck, 0, 1))
    ground = lerp(ground, stone_c, n3(stone))

    ashw = lcm("ash")
    volc = smooth(ashw + 1.2 * mid * ashw * (1.0 - ashw), 0.4, 0.6)
    cone = smooth(lcm("cinder"), 0.15, 0.6)
    massif = np.maximum(smooth(slope, 20.0, 36.0), smooth(e, 800.0, 1500.0)) * (1.0 - cone)
    volc = volc * (1.0 - 0.7 * massif)
    flows = fbm(S, S, X0w, Y0w, 110.0, 3, 1, 49)
    tuff = np.clip(0.5 + 0.22 * mid + 1.1 * (flows - 0.4), 0, 1)
    ash = lerp(C["ash"], C["tuff"], n3(tuff))
    cind = np.clip(0.55 + 0.6 * fbm(S, S, X0w, Y0w, 70.0, 3, 0, 47) / HALF, 0, 1) * lcm("cinder")
    ash = lerp(ash, C["cinder"], n3(cind * 0.55)) * n3(0.8 + 0.3 * np.clip(0.5 + 0.5 * speck, 0, 1))
    ground = lerp(ground, ash, n3(volc))
    ground = lerp(ground, ground * np.array([0.88, 1.02, 0.96], np.float32).reshape(1, 1, 3), n3(np.clip(up(LC["stream"]) / 255.0 * 0.6, 0, 0.5)))

    tex = 1.0 + 0.09 * speck * (0.6 + 0.8 * rockf)
    ground = ground * n3(tex)
    color = ground * n3(shade)

    sline = 2550.0 + 300.0 * (fbm(S, S, X0w, Y0w, 160.0, 3, 0, 48) / HALF) - 200.0 * np.clip(gy / (np.hypot(gx, gy) + 1e-6), -1, 1)
    rel = up(LC["relief"]) * SNOW_REL_STEP
    steep = np.clip(smooth(slope, 15.0, 30.0) + 0.45 * smooth(rel, 800.0, 1500.0), 0.0, 1.0)
    snow = smooth(e - sline, -120.0, 260.0) * steep * (1.0 - smooth(slope, 40.0, 60.0) * 0.85)
    for spec in SUMMITS:
        local = spec.get("snow")
        if local:
            near = summit_proximity(spec, xs, ys, local["r"])
            lsteep = lerp(steep, 1.0, local["flat"])
            lsnow = local["gain"] * smooth(e - local["floor"], -0.5 * local["soft"], local["soft"]) * lsteep
            lsnow *= 1.0 - smooth(slope, 40.0, 60.0) * 0.85 * local["cliff"]
            snow = lerp(snow, lsnow, near)
    snow *= (1.0 - cone) * (1.0 - 0.6 * volc)
    snow_c = C["snow"] * n3(np.clip(0.42 + 0.7 * shade, 0.3, 1.08)) * n3(1.0 + 0.03 * speck)
    color = lerp(color, snow_c, n3(snow))

    beach = (1.0 - smooth(e, 2.0, 9.0)) * smooth(land, 0.5, 1.0) * (1.0 - smooth(cv2.GaussianBlur(land, (0, 0), 4.0), 0.9, 0.99))
    color = lerp(color, C["sand"] * n3(shade), n3(beach * 0.7 * (1.0 - tree)))

    lake = smooth(cv2.GaussianBlur(up(LC["lake"]).astype(np.float32) / 255.0, (0, 0), 0.8), 0.4, 0.6)
    lake_in = cv2.GaussianBlur(lake, (0, 0), 5.0)
    lake_c = lerp(C["lake_shallow"], C["lake_deep"], n3(smooth(lake_in, 0.3, 0.95)))
    lake_c = lake_c * n3(1.0 + 0.05 * mid)
    color = lerp(color, lake_c, n3(lake))
    riv = smooth(up(LC["river"]) / 255.0, 0.28, 0.5)
    color = lerp(color, C["river"] * n3(1.0 + 0.05 * mid), n3(riv * (1.0 - lake)))

    sb = up(LC["landblur"]) / 255.0
    sb = cv2.GaussianBlur(sb, (0, 0), 2.0)
    depth = np.clip(1.0 - sb * 1.7, 0, 1)
    sea = lerp(C["sea_shallow"], C["sea_deep"], n3(depth ** 0.7))
    waves = fbm(S, S, X0w, Y0w, 16.0, 2, 0, 49) / HALF
    sea = sea * n3(1.0 + 0.035 * waves)
    color = lerp(sea, color, n3(land))

    img = np.clip(color, 0, 255).astype(np.uint8)[32:288, 32:288, ::-1]
    ok, buf = cv2.imencode(".webp", np.ascontiguousarray(img), [cv2.IMWRITE_WEBP_QUALITY, CFG["quality"]])
    return buf.tobytes()


def tile_job(job):
    tx, ty = job
    data = render_tile(tx, ty)
    if data is None:
        return 0
    path = os.path.join(TILES, "imagery", str(IMG_Z), str(tx), "%d.webp" % ty)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def pyramid_job(job):
    z, x, y, quality = job
    base = os.path.join(TILES, "imagery", str(z + 1))
    canvas = np.empty((512, 512, 3), np.uint8)
    canvas[:] = SEA_DEEP_BGR
    any_child = False
    for dy in range(2):
        for dx in range(2):
            p = os.path.join(base, str(2 * x + dx), "%d.webp" % (2 * y + dy))
            if os.path.exists(p):
                img = cv2.imread(p, cv2.IMREAD_COLOR)
                canvas[dy * 256:(dy + 1) * 256, dx * 256:(dx + 1) * 256] = img
                any_child = True
    if not any_child:
        return 0
    small = cv2.resize(canvas, (256, 256), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".webp", small, [cv2.IMWRITE_WEBP_QUALITY, quality])
    path = os.path.join(TILES, "imagery", str(z), str(x), "%d.webp" % y)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(buf.tobytes())
    return len(buf)


def only_tiles(args_tiles):
    if not args_tiles:
        return None
    out = []
    for t in args_tiles:
        x, y = t.split(",")
        out.append((int(x), int(y)))
    return out


def stage_imagery(workers, quality, subset):
    global FIN, LC, BASE, CFG
    CFG = {"quality": quality}
    FIN = np.load(os.path.join(WORK, "elevation_z10.npy"), mmap_mode="r")
    BASE = load_base()
    LC = build_landcover(np.asarray(FIN))
    BASE = None
    jobs = []
    for ty in range(2 * Y0T, 2 * (Y0T + NTY)):
        for tx in range(2 * X0T, 2 * (X0T + NTX)):
            jobs.append((tx, ty))
    if subset:
        jobs = subset
    log("imagery z%d candidates %d" % (IMG_Z, len(jobs)))
    sizes = {}
    with Pool(workers) as pool:
        res = pool.map(tile_job, jobs, chunksize=8)
        made = [r for r in res if r]
        sizes[IMG_Z] = (len(made), sum(made))
        log("imagery z%d: %d tiles, %.1f MB" % (IMG_Z, len(made), sum(made) / 1e6))
        if subset:
            return sizes
        coords = {(tx, ty) for (tx, ty), r in zip(jobs, res) if r}
        for z in range(IMG_Z - 1, IMG_ZMIN - 1, -1):
            coords = {(x // 2, y // 2) for x, y in coords}
            res = pool.map(pyramid_job, [(z, x, y, quality) for x, y in sorted(coords)], chunksize=8)
            made = [r for r in res if r]
            sizes[z] = (len(made), sum(made))
            log("imagery z%d: %d tiles, %.1f MB" % (z, len(made), sum(made) / 1e6))
    return sizes


def write_meta(args):
    lon0, lat1 = lonlat_of(X0, Y0)
    lon1, lat0 = lonlat_of(X0 + NX, Y0 + NY)
    meta = {
        "bounds": [round(float(lon0), 4), round(float(lat0), 4), round(float(lon1), 4), round(float(lat1), 4)],
        "terrain": {"minzoom": DEM_ZMIN, "maxzoom": Z, "encoding": "terrarium", "tileSize": TS},
        "imagery": {"minzoom": IMG_ZMIN, "maxzoom": IMG_Z, "tileSize": TS, "format": "webp"},
        "seaColor": "#0a1e36",
    }
    os.makedirs(TILES, exist_ok=True)
    with open(os.path.join(TILES, "earth.json"), "w") as f:
        json.dump(meta, f)


def main():
    global LIB
    ap = argparse.ArgumentParser(description="Earth mode terrain and imagery tiles")
    ap.add_argument("stages", nargs="*", default=["erode", "elevation", "dem", "imagery"],
                    choices=["shape", "erode", "elevation", "dem", "imagery"])
    ap.add_argument("--reerode", action="store_true")
    ap.add_argument("--quant", type=float, default=1.0)
    ap.add_argument("--quality", type=int, default=72)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--tiles", nargs="*", help="z11 tiles as x,y to render only (imagery stage)")
    args = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    set_extent()
    LIB = load_kernel()
    log("extent tiles x%d..%d y%d..%d" % (X0T, X0T + NTX - 1, Y0T, Y0T + NTY - 1))
    if "shape" in args.stages:
        load_base()
    if "erode" in args.stages:
        stage_erode(args.reerode)
    if "elevation" in args.stages:
        stage_elevation()
    if "dem" in args.stages:
        stage_dem(args.quant, args.workers)
    if "imagery" in args.stages:
        stage_imagery(args.workers, args.quality, only_tiles(args.tiles))
    write_meta(args)


if __name__ == "__main__":
    main()
