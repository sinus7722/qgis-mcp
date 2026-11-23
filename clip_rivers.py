# -*- coding: utf-8 -*-
"""裁剪南宁水系到横州边界，另存为横州河流 shp（替换 2026-07-08 的假 river.shp）。"""
import os
from qgis.core import (
    QgsApplication, QgsVectorLayer, QgsFeature, QgsCoordinateReferenceSystem,
    QgsVectorFileWriter, QgsCoordinateTransformContext, QgsProject,
)

QgsApplication.setPrefixPath(r"C:\Program Files\QGIS 3.44.12\apps\qgis-ltr", True)
app = QgsApplication([], False)
app.initQgis()

SRC = r"C:\Users\Augustus Sinus II\Desktop\Codex_QGIS_Agent\data\nanning_traffic\nanning_water.geojson"
BOUNDARY = r"D:\资料\SINUS-旧账号备份\GIS_Data\hengzhou.shp"
OUT = r"D:\资料\SINUS-旧账号备份\GIS_Data\hengzhou_rivers.shp"

boundary = QgsVectorLayer(BOUNDARY, "hengzhou", "ogr")
rivers = QgsVectorLayer(SRC, "water", "ogr")
assert boundary.isValid() and rivers.isValid(), "layer invalid"
bpoly = next(boundary.getFeatures()).geometry()
print("boundary valid:", bpoly.isGeosValid(), "area deg2:", round(bpoly.area(), 3))

# 1) 裁剪 -> 内存层
mem_uri = f"MultiLineString?crs=EPSG:4490&field=" + "&".join(
    f"{f.name()}:string" for f in rivers.fields()
)
mem = QgsVectorLayer(mem_uri, "clipped", "memory")
prov = mem.dataProvider()
kept = 0
for ft in rivers.getFeatures():
    geom = ft.geometry()
    if geom.intersects(bpoly):
        clipped = geom.intersection(bpoly)
        if not clipped.isEmpty() and clipped.length() > 0.0005:
            nf = QgsFeature(mem.fields())
            nf.setGeometry(clipped)
            nf.setAttributes(ft.attributes())
            prov.addFeature(nf)
            kept += 1
mem.updateExtents()
print("kept features:", kept)

# 2) 内存层 -> shp
options = QgsVectorFileWriter.SaveVectorOptions()
options.driverName = "ESRI Shapefile"
options.fileEncoding = "UTF-8"
err = QgsVectorFileWriter.writeAsVectorFormatV3(
    mem, OUT, QgsCoordinateTransformContext(), options
)
print("write error:", err)

# 3) 统计
clipped_layer = QgsVectorLayer(OUT, "rivers", "ogr")
from collections import Counter
names = Counter()
total_pts = 0
for ft in clipped_layer.getFeatures():
    name = ft["name"] or "(无名)"
    names[name] += 1
    g = ft.geometry()
    parts = g.asMultiPolyline() or [g.asPolyline()]
    total_pts += sum(len(p) for p in parts)
print("features:", clipped_layer.featureCount(), "| distinct names:", len(names), "| total vertices:", total_pts)
for n, c in names.most_common(10):
    print("  ", n, c)
app.exitQgis()
print("DONE")
