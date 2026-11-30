# -*- coding: utf-8 -*-
"""attribution 链路端到端验证：真实 fetch -> _meta/返回值 -> compose 页脚 -> 像素检查。"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server
from osm_fetch import save, ATTRIBUTION

OUT = os.environ["QGIS_MCP_OUT"]

# 1) 真实抓取（越秀区 小 bbox，快）：hospital+park -> 自动拆 2 文件
r = save([23.126, 113.258, 23.148, 113.292], ["hospital", "park"],
         os.path.join(OUT, "attr_test.geojson"))
print("[1] save() attribution:", r.get("attribution"))
assert r.get("attribution") == ATTRIBUTION, "save() 返回缺署名"
for f in r["files"]:
    meta = json.load(open(f["path"], encoding="utf-8")).get("_meta") or {}
    assert meta.get("attribution") == ATTRIBUTION, f"{f['path']} _meta 缺署名"
print("[1] PASS:", len(r["files"]), "文件 _meta.attribution 全部落位")

# 2) compose 真实成图（auto 署名）
png = os.path.join(OUT, "attr_test.png")
c = json.loads(server.qgis_compose(
    data_paths=[f["path"] for f in r["files"]],
    out_path=png, title="attribution 链路验证",
    preset="general", dpi=96,
))
assert c.get("ok"), c.get("error")
print("[2] compose ok:", png, os.path.getsize(png), "bytes")

# 3) 像素检查：署名起于 x=160mm(53.9%)，裁剪窗 50% 起、y 92% 起
#    （曾用 62% 起裁掉半行文字误报 fail；窗口勿放进地图区）
from PIL import Image
im = Image.open(png).convert("L")
w, h = im.size
crop = im.crop((int(w*0.50), int(h*0.92), w, h))
dark = sum(1 for v in crop.getdata() if v < 150)
print("[3] 右下角暗像素:", dark)
assert dark > 100, "右下角未检出署名文字"
print("=== ALL PASS ===")
