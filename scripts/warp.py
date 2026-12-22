import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from geo import M_PER_DEG, MAP_M_PER_MILE

ROOT = Path(__file__).resolve().parent.parent
SCALE_DIR = ROOT / "build" / "scale"
FIELD_NPZ = SCALE_DIR / "warp_field.npz"
GRID_JSON = SCALE_DIR / "warp_grid.json"

MILES_PER_DEG = M_PER_DEG / MAP_M_PER_MILE


class Grid:
    def __init__(self, x0, y0, h, nx, ny):
        self.x0 = float(x0)
        self.y0 = float(y0)
        self.h = float(h)
        self.nx = int(nx)
        self.ny = int(ny)

    @property
    def count(self):
        return self.nx * self.ny

    @property
    def x1(self):
        return self.x0 + (self.nx - 1) * self.h

    @property
    def y1(self):
        return self.y0 + (self.ny - 1) * self.h

    def node_xy(self):
        xs = self.x0 + self.h * np.arange(self.nx)
        ys = self.y0 + self.h * np.arange(self.ny)
        gx, gy = np.meshgrid(xs, ys)
        return gx.ravel(), gy.ravel()

    def to_json(self):
        return {"x0": self.x0, "y0": self.y0, "h": self.h, "nx": self.nx, "ny": self.ny}

    def stencil(self, x, y):
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        fx = (np.clip(x, self.x0, self.x1) - self.x0) / self.h
        fy = (np.clip(y, self.y0, self.y1) - self.y0) / self.h
        i = np.minimum(np.floor(fx).astype(int), self.nx - 2)
        j = np.minimum(np.floor(fy).astype(int), self.ny - 2)
        tx = fx - i
        ty = fy - j
        idx = np.stack([j * self.nx + i, j * self.nx + i + 1, (j + 1) * self.nx + i, (j + 1) * self.nx + i + 1], axis=-1)
        w = np.stack([(1 - tx) * (1 - ty), tx * (1 - ty), (1 - tx) * ty, tx * ty], axis=-1)
        wdx = np.stack([-(1 - ty), (1 - ty), -ty, ty], axis=-1) / self.h
        wdy = np.stack([-(1 - tx), -tx, (1 - tx), tx], axis=-1) / self.h
        return idx, w, wdx, wdy


class Warp:
    def __init__(self, grid, ux, uy):
        self.grid = grid
        self.ux = np.asarray(ux, dtype=float).ravel()
        self.uy = np.asarray(uy, dtype=float).ravel()

    @classmethod
    def load(cls, path=FIELD_NPZ):
        z = np.load(path)
        grid = Grid(z["x0"], z["y0"], z["h"], z["nx"], z["ny"])
        return cls(grid, z["ux"], z["uy"])

    def save(self, path=FIELD_NPZ, grid_json=GRID_JSON):
        g = self.grid
        np.savez_compressed(path, x0=g.x0, y0=g.y0, h=g.h, nx=g.nx, ny=g.ny, ux=self.ux.reshape(g.ny, g.nx), uy=self.uy.reshape(g.ny, g.nx))
        Path(grid_json).write_text(json.dumps(g.to_json(), indent=1))

    def displacement(self, x, y):
        idx, w, _, _ = self.grid.stencil(x, y)
        return (self.ux[idx] * w).sum(-1), (self.uy[idx] * w).sum(-1)

    def jacobian(self, x, y):
        idx, _, wdx, wdy = self.grid.stencil(x, y)
        a = (self.ux[idx] * wdx).sum(-1)
        b = (self.ux[idx] * wdy).sum(-1)
        c = (self.uy[idx] * wdx).sum(-1)
        d = (self.uy[idx] * wdy).sum(-1)
        return 1 + a, b, c, 1 + d

    def determinant(self, x, y):
        fxx, fxy, fyx, fyy = self.jacobian(x, y)
        return fxx * fyy - fxy * fyx

    def forward(self, lon, lat):
        dx, dy = self.displacement(lon, lat)
        return np.asarray(lon, dtype=float) + dx, np.asarray(lat, dtype=float) + dy

    def inverse(self, lon, lat, iterations=30, tol=1e-10):
        tx = np.asarray(lon, dtype=float)
        ty = np.asarray(lat, dtype=float)
        dx, dy = self.displacement(tx, ty)
        x = tx - dx
        y = ty - dy
        for _ in range(iterations):
            ux, uy = self.displacement(x, y)
            rx = x + ux - tx
            ry = y + uy - ty
            if max(np.max(np.abs(rx), initial=0.0), np.max(np.abs(ry), initial=0.0)) < tol:
                break
            fxx, fxy, fyx, fyy = self.jacobian(x, y)
            det = fxx * fyy - fxy * fyx
            x = x - (fyy * rx - fxy * ry) / det
            y = y - (-fyx * rx + fxx * ry) / det
        return x, y

    def forward_coords(self, coords):
        arr = np.asarray(coords, dtype=float)
        if arr.ndim == 1:
            x, y = self.forward(arr[0], arr[1])
            return [float(x), float(y)] + arr[2:].tolist()
        flat = arr.reshape(-1, arr.shape[-1])
        x, y = self.forward(flat[:, 0], flat[:, 1])
        out = flat.copy()
        out[:, 0] = x
        out[:, 1] = y
        return out.reshape(arr.shape).tolist()

    def forward_geometry(self, geometry):
        t = geometry["type"]
        if t == "GeometryCollection":
            return {"type": t, "geometries": [self.forward_geometry(g) for g in geometry["geometries"]]}
        return {"type": t, "coordinates": self._map_nested(geometry["coordinates"])}

    def _map_nested(self, c):
        if isinstance(c[0], (int, float)):
            return self.forward_coords(c)
        if isinstance(c[0][0], (int, float)):
            return self.forward_coords(c)
        return [self._map_nested(part) for part in c]

    def resample(self, array, src_west, src_north, src_step_x, src_step_y, out_west, out_north, out_step_x, out_step_y, out_cols, out_rows, fill=np.nan):
        cols = out_west + out_step_x * (np.arange(out_cols) + 0.5)
        rows = out_north - out_step_y * (np.arange(out_rows) + 0.5)
        gx, gy = np.meshgrid(cols, rows)
        sx, sy = self.inverse(gx.ravel(), gy.ravel())
        return sample_bilinear(array, src_west, src_north, src_step_x, src_step_y, sx, sy, fill).reshape(out_rows, out_cols)


def sample_bilinear(array, west, north, step_x, step_y, x, y, fill=np.nan):
    arr = np.asarray(array, dtype=float)
    h, w = arr.shape[-2:]
    fx = (np.asarray(x) - west) / step_x - 0.5
    fy = (north - np.asarray(y)) / step_y - 0.5
    inside = (fx >= -0.5) & (fx <= w - 0.5) & (fy >= -0.5) & (fy <= h - 0.5)
    fx = np.clip(fx, 0, w - 1)
    fy = np.clip(fy, 0, h - 1)
    i0 = np.minimum(np.floor(fx).astype(int), max(w - 2, 0))
    j0 = np.minimum(np.floor(fy).astype(int), max(h - 2, 0))
    i1 = np.minimum(i0 + 1, w - 1)
    j1 = np.minimum(j0 + 1, h - 1)
    tx = fx - i0
    ty = fy - j0
    top = arr[..., j0, i0] * (1 - tx) + arr[..., j0, i1] * tx
    bot = arr[..., j1, i0] * (1 - tx) + arr[..., j1, i1] * tx
    out = top * (1 - ty) + bot * ty
    return np.where(inside, out, fill)


def main(argv):
    from warp_fit import run
    run(argv)


if __name__ == "__main__":
    main(sys.argv[1:])
