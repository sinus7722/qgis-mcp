# -*- coding: utf-8 -*-
"""amap poi -> GeoJSON -> qgis_render 闭环（需 OSGeo 环境，走 qgis_env.bat 跑）。

真实 API 1 次 + QGIS 渲染 1 次。run: qgis_env.bat test_amap_render.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server
import amap_api

OUT = os.environ["QGIS_MCP_OUT"]

# 1) 真实 poi 落 GeoJSON（横州市 政府机关，1 页 5 条）
gj_path = os.path.join(OUT, "amap_poi_test.geojson")
r = amap_api.poi_save("政府机关", gj_path, city="450181", page_size=5)
print("[1] poi_save:", r["count"], "条 ->", r["path"])
assert r["ok"] and r["count"] > 0
meta = json.load(open(gj_path, encoding="utf-8")).get("_meta") or {}
assert "GCJ-02" in meta.get("crs_note", "")
print("[1] _meta.crs_note 落位")

# 2) QGIS 渲染（点图层 + 标注 name）
png = os.path.join(OUT, "amap_poi_test.png")
c = json.loads(server.qgis_render(
    data_paths=[gj_path], out_path=png, title="高德POI渲染闭环测试",
    label_field="name", width=1200, height=900,
))
assert c.get("ok"), c.get("error")
size = os.path.getsize(png)
print("[2] render ok:", png, size, "bytes")
assert size > 20000, "渲染结果过小，疑似空图"
print("=== ALL PASS ===")
