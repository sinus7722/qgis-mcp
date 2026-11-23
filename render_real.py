# -*- coding: utf-8 -*-
"""真实郁江水系版渲染：边界 + 裁剪水系 + 灾害点（分级水系版式）。"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QGIS_MCP_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))

import server

DATA = r"D:\资料\SINUS-旧账号备份\GIS_Data"
out = os.path.join(os.environ["QGIS_MCP_OUT"], "hengzhou_real_rivers.png")
r = json.loads(server.qgis_render(
    data_paths=[
        os.path.join(DATA, "hengzhou.shp"),
        os.path.join(DATA, "hengzhou_rivers.shp"),
        os.path.join(DATA, "disaster_points.shp"),
    ],
    out_path=out,
    title="横州市水系与灾害点（真实郁江数据）",
    width=1400, height=1000,
))
print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)
print("PNG 存在:", os.path.exists(out), os.path.getsize(out), "bytes", flush=True)
sys.stdout.flush()
os._exit(0)
