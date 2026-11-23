# -*- coding: utf-8 -*-
"""冒烟测试：不走 MCP 协议，直接调 server 的渲染核心。"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QGIS_MCP_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))

import server

# 1. info
DATA = r"D:\资料\SINUS-旧账号备份\GIS_Data"
info = json.loads(server.qgis_info(os.path.join(DATA, "hengzhou.shp")))
print("=== qgis_info ===")
print(json.dumps(info, ensure_ascii=False, indent=1)[:800])

# 2. render: 边界 + 河流 + 灾害点
out = os.path.join(os.environ["QGIS_MCP_OUT"], "smoke_render.png")
r = json.loads(server.qgis_render(
    data_paths=[
        os.path.join(DATA, "hengzhou.shp"),
        os.path.join(DATA, "river.shp"),
        os.path.join(DATA, "disaster_points.shp"),
    ],
    out_path=out,
    title="横州灾害点分布（冒烟测试）",
    width=1400, height=1000,
))
print("=== qgis_render ===")
print(json.dumps(r, ensure_ascii=False, indent=1))
print("PNG 存在:", os.path.exists(out), os.path.getsize(out), "bytes")
