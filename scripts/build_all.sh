#!/bin/zsh
set -euo pipefail
ROOT=${0:A:h:h}
PY=${PYTHON:-/opt/homebrew/bin/python3.14}
SRC=${MEGIS_SRC:-/tmp/megis-src}
GJ=${MEGIS_GEOJSON:-/tmp/megis-geojson}
if [[ ! -d $SRC/.git ]]; then
  git clone -q --depth 1 https://github.com/andrewheiss/ME-GIS.git $SRC
fi
mkdir -p $GJ
for f in $SRC/*.shp; do
  n=${f:t:r}
  [[ -f $GJ/$n.geojson ]] || SHAPE_ENCODING=CP1252 ogr2ogr -f GeoJSON -lco COORDINATE_PRECISION=1 $GJ/$n.geojson $f
done
cd $ROOT
$PY scripts/build_base.py $GJ
$PY scripts/fix_anduin.py
mkdir -p web/tiles
$PY scripts/build_dem.py $GJ all
$PY scripts/build_terrain.py
$PY scripts/build_minas_tirith.py
$PY scripts/build_ruins.py
$PY scripts/build_towns.py
$PY scripts/validate_gazetteer.py
$PY scripts/build_index.py
