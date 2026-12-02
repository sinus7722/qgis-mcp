# -*- coding: utf-8 -*-
"""Render progressive demo frames for README GIF.

Stages (all real QGIS renders, examples/ data):
  1 parks -> 2 +hospitals -> 3 +schools -> 4 +labels -> 5 final compose crop
Then PIL stitches out/demo.gif. Run inside qgis env:
  cmd /c qgis_env.bat make_demo_gif.py
"""
import os, sys, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "examples")
OUTD = os.path.join(HERE, "out", "gif_frames")
os.makedirs(OUTD, exist_ok=True)

park = os.path.join(EX, "gz_yuexiu_park.geojson")
hosp = os.path.join(EX, "gz_yuexiu_hospital.geojson")
sch = os.path.join(EX, "gz_yuexiu_school.geojson")
assert all(os.path.isfile(p) for p in (park, hosp, sch)), "examples missing"

STAGES = [
    ("f1", [park]),
    ("f2", [park, hosp]),
    ("f3", [park, hosp, sch]),
    ("f4", [park, hosp, sch]),
]
LABELS = {"f4": {"park": "", "hospital": "name", "school": "name"}}

rendered = []
for name, paths in STAGES:
    png = os.path.join(OUTD, name + ".png")
    lf = LABELS.get(name)
    label_fields = [lf.get(os.path.splitext(os.path.basename(p))[0].replace("gz_yuexiu_", ""), "") for p in paths] if lf else None
    r = json.loads(server.qgis_render(
        data_paths=paths, out_path=png, preset="general", dpi=72,
        label_fields=label_fields))
    assert r.get("ok"), (name, r.get("error"))
    rendered.append(png)
    print("rendered", name, os.path.getsize(png), "bytes")

# final frame: full compose page (title/legend/scale bar/attribution visible),
# letterboxed into base frame size (no aspect distortion)
from PIL import Image
base0 = Image.open(rendered[0])
comp = Image.open(os.path.join(HERE, "out", "attr_test.png")).convert("RGB")
scale = min(base0.width / comp.width, base0.height / comp.height)
comp2 = comp.resize((int(comp.width * scale), int(comp.height * scale)))
canvas = Image.new("RGB", base0.size, "#FFFFFF")
canvas.paste(comp2, ((base0.width - comp2.width) // 2, (base0.height - comp2.height) // 2))
f5 = os.path.join(OUTD, "f5.png")
canvas.save(f5)
rendered.append(f5)
print("compose full-page ->", f5, canvas.size)

# stitch: normalize size to first frame, downscale, loop
base = Image.open(rendered[0])
target_w = 640
frames = []
for p in rendered:
    im = Image.open(p).convert("RGB")
    if im.size != base.size:
        im = im.resize(base.size)
    ratio = target_w / im.width
    frames.append(im.resize((target_w, int(im.height * ratio))))
frames[0].save(os.path.join(HERE, "examples", "demo.gif"), save_all=True,
               append_images=frames[1:], duration=1400, loop=0, optimize=True)
sz = os.path.getsize(os.path.join(HERE, "examples", "demo.gif"))
print("GIF OK:", sz, "bytes,", len(frames), "frames")
assert sz < 3_000_000, "GIF too heavy for repo"
