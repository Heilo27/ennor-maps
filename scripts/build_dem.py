import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from osgeo import gdal, ogr, osr

sys.path.insert(0, str(Path(__file__).parent))
from geo import M_PER_DEG, ORIGIN

gdal.UseExceptions()

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/megis-geojson")
ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
WEB = ROOT / "web"
SEA_LEVEL = 5486.4
RES_M = 500.0
SIZE_M = 2_000_400.0


def write_contour_points():
    out = BUILD / "contours_z.geojson"
    feats = []
    for f in json.load(open(SRC / "Contours_18.geojson"))["features"]:
        try:
            z = float(f["properties"]["Elevation"]) - SEA_LEVEL
        except (TypeError, ValueError):
            continue
        if f["geometry"]:
            feats.append({"type": "Feature", "geometry": f["geometry"], "properties": {"z": max(z, -50.0)}})
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    return out


def grid(src):
    n = int(SIZE_M / RES_M)
    out = BUILD / "dem_m.tif"
    gdal.Grid(str(out), str(src), format="GTiff", outputType=gdal.GDT_Float32, width=n, height=n,
              outputBounds=[0, SIZE_M, SIZE_M, 0], zfield="z", algorithm="linear:radius=0:nodata=-9999",
              creationOptions=["COMPRESS=DEFLATE", "TILED=YES"])
    return out


def to_lonlat_raster(dem_m):
    ds = gdal.Open(str(dem_m))
    arr = ds.GetRasterBand(1).ReadAsArray()
    arr[arr == -9999] = 0
    n = arr.shape[0]
    out = BUILD / "dem.tif"
    drv = gdal.GetDriverByName("GTiff").Create(str(out), n, n, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE", "TILED=YES"])
    px = RES_M / M_PER_DEG
    drv.SetGeoTransform([(0 - ORIGIN) / M_PER_DEG, px, 0, (SIZE_M - ORIGIN) / M_PER_DEG, 0, -px])
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    drv.SetProjection(srs.ExportToWkt())
    drv.GetRasterBand(1).WriteArray(arr)
    drv.FlushCache()
    return out


def land_mask(ref):
    ds = gdal.Open(str(ref))
    mem = gdal.GetDriverByName("MEM").Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Byte)
    mem.SetGeoTransform(ds.GetGeoTransform())
    mem.SetProjection(ds.GetProjection())
    v = ogr.Open(str(WEB / "data" / "land.geojson"))
    gdal.RasterizeLayer(mem, [1], v.GetLayer(), burn_values=[1], options=["ALL_TOUCHED=TRUE"])
    return mem.GetRasterBand(1).ReadAsArray().astype(bool)


def rasterize_like(ref_ds, vector_path):
    mem = gdal.GetDriverByName("MEM").Create("", ref_ds.RasterXSize, ref_ds.RasterYSize, 1, gdal.GDT_Byte)
    mem.SetGeoTransform(ref_ds.GetGeoTransform())
    mem.SetProjection(ref_ds.GetProjection())
    v = ogr.Open(str(vector_path))
    gdal.RasterizeLayer(mem, [1], v.GetLayer(), burn_values=[1], options=["ALL_TOUCHED=TRUE"])
    return mem.GetRasterBand(1).ReadAsArray().astype(np.float32)


def fractal_noise(shape, seed=7):
    rng = np.random.default_rng(seed)
    total = np.zeros(shape, np.float32)
    for octave, amp in ((64, 1.0), (24, 0.5), (8, 0.25), (3, 0.12)):
        total += ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), octave) * amp * octave
    return total / np.abs(total).max()


def crest_raster(ds):
    mem = gdal.GetDriverByName("MEM").Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Float32)
    mem.SetGeoTransform(ds.GetGeoTransform())
    mem.SetProjection(ds.GetProjection())
    src = ogr.Open(str(BUILD / "contours_ll.geojson"))
    gdal.RasterizeLayer(mem, [1], src.GetLayer(), options=["ATTRIBUTE=z", "ALL_TOUCHED=TRUE", "MERGE_ALG=REPLACE"])
    return mem.GetRasterBand(1).ReadAsArray().astype(np.float32)


def write_contours_ll():
    from shapely.geometry import shape, mapping
    from shapely.ops import transform
    from geo import to_lonlat
    feats = []
    for f in json.load(open(BUILD / "contours_z.geojson"))["features"]:
        z = f["properties"]["z"]
        if z < 250:
            continue
        g = transform(to_lonlat, shape(f["geometry"]))
        feats.append({"type": "Feature", "geometry": mapping(g), "properties": {"z": z}})
    feats.sort(key=lambda f: f["properties"]["z"])
    (BUILD / "contours_ll.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))


def cone_dilate(crest, drop_per_px):
    z = crest.copy()
    fp = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
    for _ in range(int(z.max() / drop_per_px) + 1):
        grown = ndimage.grey_dilation(z, footprint=fp) - drop_per_px
        if not (grown > z).any():
            break
        np.maximum(z, grown, out=z)
    return z


def ridged(shape, seed=11):
    rng = np.random.default_rng(seed)
    total = np.zeros(shape, np.float32)
    for sigma, amp in ((40, 1.0), (16, 0.55), (6, 0.3), (2.5, 0.15)):
        n = ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), sigma)
        n /= np.abs(n).max()
        total += (1 - np.abs(n)) * amp
    return total / total.max()


def sculpt(dem):
    ds = gdal.Open(str(dem))
    write_contours_ll()
    crest = crest_raster(ds)
    z = cone_dilate(crest, 55.0)
    z = ndimage.gaussian_filter(z, 5.0)
    mount = np.clip(z / 1500, 0, 1)
    rid = ridged(z.shape)
    z = z * (0.45 + 0.75 * rid * mount + 0.55 * (1 - mount))
    hills = ndimage.gaussian_filter(rasterize_like(ds, WEB / "data" / "hills.geojson"), 3.0)
    z += hills * 260 * (0.6 + 0.4 * rid)
    z += fractal_noise(z.shape) * 35 + 40
    rivers = ndimage.gaussian_filter(rasterize_like(ds, WEB / "data" / "rivers.geojson"), 1.5)
    z -= np.clip(rivers, 0, 1) * np.clip(z * 0.12, 0, 120)
    land = rasterize_like(ds, WEB / "data" / "land.geojson") > 0
    coast = ndimage.distance_transform_edt(land)
    z *= np.clip(coast / 6, 0, 1)
    z = np.clip(z, 0, None)
    out = BUILD / "dem_sculpt.tif"
    o = gdal.GetDriverByName("GTiff").Create(str(out), z.shape[1], z.shape[0], 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE", "TILED=YES"])
    o.SetGeoTransform(ds.GetGeoTransform())
    o.SetProjection(ds.GetProjection())
    o.GetRasterBand(1).WriteArray(z)
    o.FlushCache()
    return out


def relief(dem):
    return relief_from(sculpt(dem))


def relief_from(dem):
    shade_path = BUILD / "shade.tif"
    gdal.DEMProcessing(str(shade_path), str(dem), "hillshade", multiDirectional=True, zFactor=5.0,
                       scale=M_PER_DEG, computeEdges=True)
    sds = gdal.Open(str(shade_path))
    shade = sds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    ds = gdal.Open(str(dem))
    z = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    mask = land_mask(dem)
    flat = np.median(shade[mask])
    dark = np.clip((flat - shade) / flat, 0, 1)
    light = np.clip((shade - flat) / (255 - flat), 0, 1)
    tint = np.clip((z - 300) / 2200, 0, 1)
    rgba = np.zeros(z.shape + (4,), np.float32)
    base = np.array([255, 255, 255], np.float32)
    high = np.array([214, 204, 186], np.float32)
    shadow = np.array([70, 74, 92], np.float32)
    col = base * (1 - tint[..., None]) + high * tint[..., None]
    snow = np.clip((z - 3600) / 900, 0, 1)[..., None]
    col = col * (1 - snow) + np.array([250, 250, 252], np.float32) * snow
    a_dark = np.clip(dark * 2.2, 0, 1) * 0.6
    rgb = col * (1 - a_dark[..., None]) + shadow * a_dark[..., None]
    alpha = np.clip(a_dark + tint * 0.7 + light * 0.35, 0, 0.95)
    alpha[~mask] = 0
    rgba[..., :3] = rgb
    rgba[..., 3] = alpha * 255
    out = BUILD / "relief.tif"
    h, w = z.shape
    o = gdal.GetDriverByName("GTiff").Create(str(out), w, h, 4, gdal.GDT_Byte, ["COMPRESS=DEFLATE", "TILED=YES"])
    o.SetGeoTransform(ds.GetGeoTransform())
    o.SetProjection(ds.GetProjection())
    for i in range(4):
        o.GetRasterBand(i + 1).WriteArray(rgba[..., i].astype(np.uint8))
    o.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
    o.FlushCache()
    elev = BUILD / "elev_stats.json"
    elev.write_text(json.dumps({"max_m": float(z.max()), "land_mean_m": float(z[mask].mean())}))
    return out


def tiles(relief_tif):
    dest = WEB / "tiles" / "relief"
    subprocess.run(["gdal2tiles.py", "--xyz", "-z", "4-10", "-r", "bilinear", "-w", "none", "--processes=8",
                    "-q", str(relief_tif), str(dest)], check=True)
    fill_gaps(dest)


def fill_gaps(dest):
    blank = BUILD / "blank.png"
    gdal.GetDriverByName("PNG").CreateCopy(str(blank), gdal.GetDriverByName("MEM").Create("", 256, 256, 4))
    blank_png = blank.read_bytes()
    for zoom in (d for d in dest.iterdir() if d.is_dir()):
        columns = [int(d.name) for d in zoom.iterdir() if d.is_dir()]
        rows = [int(p.stem) for p in zoom.glob("*/*.png")]
        for x in range(min(columns), max(columns) + 1):
            (zoom / str(x)).mkdir(exist_ok=True)
            for y in range(min(rows), max(rows) + 1):
                tile = zoom / str(x) / f"{y}.png"
                if not tile.exists():
                    tile.write_bytes(blank_png)


def main():
    BUILD.mkdir(exist_ok=True)
    stage = sys.argv[2] if len(sys.argv) > 2 else "all"
    if stage in ("all", "dem"):
        dem = to_lonlat_raster(grid(write_contour_points()))
    dem = BUILD / "dem.tif"
    if stage in ("all", "relief", "dem"):
        relief(dem)
    if stage == "reshade":
        relief_from(BUILD / "dem_sculpt.tif")
    if stage in ("all", "tiles", "relief", "dem", "reshade"):
        tiles(BUILD / "relief.tif")


if __name__ == "__main__":
    main()
