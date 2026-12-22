import sys
import numpy as np
from osgeo import gdal
gdal.UseExceptions()

def burn(path, size, bbox, all_touched=False):
    ds = gdal.Rasterize("", path, format="MEM", outputType=gdal.GDT_Byte, width=size, height=size,
                        outputBounds=bbox, burnValues=[1], allTouched=all_touched)
    return ds.GetRasterBand(1).ReadAsArray().astype(bool)

def main(out, size=1400, bbox=(-9, -9, 9, 9)):
    d = "web/data/"
    img = np.zeros((size, size, 3), np.uint8)
    img[:] = (170, 218, 255)
    img[burn(d + "land.geojson", size, bbox)] = (245, 243, 238)
    img[burn(d + "forests.geojson", size, bbox)] = (200, 230, 201)
    img[burn(d + "lakes.geojson", size, bbox)] = (170, 218, 255)
    img[burn(d + "rivers.geojson", size, bbox, True)] = (120, 180, 240)
    img[burn(d + "roads.geojson", size, bbox, True)] = (230, 160, 40)
    drv = gdal.GetDriverByName("MEM").Create("", size, size, 3, gdal.GDT_Byte)
    for i in range(3):
        drv.GetRasterBand(i + 1).WriteArray(img[:, :, i])
    gdal.GetDriverByName("PNG").CreateCopy(out, drv)

if __name__ == "__main__":
    bbox = tuple(map(float, sys.argv[2].split(","))) if len(sys.argv) > 2 else (-9, -9, 9, 9)
    main(sys.argv[1], 1400, bbox)
