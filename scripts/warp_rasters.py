import sys
from pathlib import Path

import numpy as np
from osgeo import gdal

sys.path.insert(0, str(Path(__file__).parent))
from warp import sample_bilinear

gdal.UseExceptions()
CREATION = ["COMPRESS=DEFLATE", "TILED=YES"]


def source_grid(ds):
    gt = ds.GetGeoTransform()
    return gt[0], gt[3], gt[1], -gt[5]


def pull_back(w, ds):
    west, north, sx, sy = source_grid(ds)
    cols = west + sx * (np.arange(ds.RasterXSize) + 0.5)
    rows = north - sy * (np.arange(ds.RasterYSize) + 0.5)
    gx, gy = np.meshgrid(cols, rows)
    return w.inverse(gx.ravel(), gy.ravel())


def warp_band(band, grid, px, py, shape):
    array = band.ReadAsArray().astype(np.float64)
    west, north, sx, sy = grid
    out = sample_bilinear(array, west, north, sx, sy, px, py).reshape(shape)
    out = np.where(np.isnan(out), array, out)
    if band.DataType == gdal.GDT_Byte:
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)
    return out.astype(np.float32)


def apply_rasters(w, sources, take_snapshot, snapshot_path):
    take_snapshot(sources)
    report = []
    pulled = {}
    for path in sources:
        src = gdal.Open(str(snapshot_path(path)))
        grid = source_grid(src)
        key = (src.RasterXSize, src.RasterYSize, src.GetGeoTransform())
        if key not in pulled:
            pulled = {key: pull_back(w, src)}
        px, py = pulled[key]
        shape = (src.RasterYSize, src.RasterXSize)
        mem = gdal.GetDriverByName("MEM").CreateCopy("", src)
        for b in range(1, src.RasterCount + 1):
            mem.GetRasterBand(b).WriteArray(warp_band(src.GetRasterBand(b), grid, px, py, shape))
        tmp = Path(str(path) + ".tmp")
        gdal.GetDriverByName("GTiff").CreateCopy(str(tmp), mem, options=CREATION)
        mem = None
        src = None
        tmp.replace(path)
        report.append((path.name, shape[0] * shape[1]))
    return report
