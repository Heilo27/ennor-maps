import sys
import numpy as np
from osgeo import gdal
gdal.UseExceptions()
src, out = sys.argv[1], sys.argv[2]
win = [float(v) for v in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
ds = gdal.Translate("", src, format="MEM", width=1400, height=1400, projWin=win) if win else gdal.Translate("", src, format="MEM", width=1400, height=1400)
a = ds.ReadAsArray().astype(float)
al = a[3] / 255
bg = np.array([245, 243, 238])[:, None, None]
o = (a[:3] * al + bg * (1 - al)).astype(np.uint8)
m = gdal.GetDriverByName("MEM").Create("", o.shape[2], o.shape[1], 3, gdal.GDT_Byte)
for i in range(3):
    m.GetRasterBand(i + 1).WriteArray(o[i])
gdal.GetDriverByName("PNG").CreateCopy(out, m)
