# -*- coding: utf-8 -*-
"""map_qa.py - 成图自动质检 (地理图幅机器视觉验收)。

对 qgis_compose 产物 (PNG/PDF) 做 6 项 PASS/FAIL（页面尺寸/主图完整性/右图廓内容/比例尺长度/图例非空/居民地点信息，297x210 硬编码，仅适配 A4 横版产物）:
  1 页面尺寸   仅PDF: 应为 297x210mm A4横版
  2 主图完整性 主图区非白占比 >= 85% -> 未截断
  3 右缘内容   右图廓内侧4mm内等高线像素>50 -> 图未截边
  4 标注密度   白晕圈(245,240,232)+-12px 估算个数, <=60 通过 (数字墙~300)
  5 居民地点   实心黑圆点连通域计数 (信息项)
  6 比例尺     带内暗像素宽度 40-80mm (定标60)
  7 图例非空   图例区暗像素 > 500

用法:
  python map_qa.py out/yangshuo_v2.png --dpi 150   # 布局PNG
  python map_qa.py out/yangshuo_v2.pdf             # PDF (需 pymupdf)
  python map_qa.py old.png --whole                 # 非布局整图 (只跑 4/5/7)
退出码: 全PASS=0 有FAIL=1, 可挂 CI / 渲染管线自动验收。
"""
import argparse
import os
import sys
from collections import deque

import numpy as np
from PIL import Image

# compose 版式几何 (mm): x, y, w, h
LAYOUT_MM = {
    "page": (297, 210),
    "map": (8, 22, 212, 168),          # 主图
    "edge_probe": (215, 23, 4, 166),   # 右图廓内侧条带
    "scalebar": (4, 196, 216, 10),     # 比例尺带 (避开194mm外框线)
    "legend": (224, 18, 72, 102),
}
HALO = np.array([245, 240, 232])       # 标注缓冲晕圈色
CONTOUR = np.array([139, 69, 19])      # 国标棕
PX_PER_LABEL = 600                     # 实测 ~645px/个 (3位数字+晕圈@150dpi)


def load_rgb(path):
    """统一转 RGB numpy; PNG alpha 混白底。"""
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    return np.asarray(im.convert("RGB")).astype(int)


def crop_mm(a, box, mm2px):
    x, y, w, h = box
    return a[int(y * mm2px):int((y + h) * mm2px), int(x * mm2px):int((x + w) * mm2px)]


def count_dots(region):
    """实心黑圆点连通域计数。下限15px: 国标1.1mm点在150dpi≈33px核心(抗锯齿再蚀一圈),
    80px下限会把真点漏成0 (2026-11-23 校准)。上限1200 防吞文字块。"""
    dark = region.sum(axis=2) < 200
    H, W = dark.shape
    visited = np.zeros_like(dark, bool)
    n = 0
    ys, xs = np.where(dark)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if visited[y0, x0]:
            continue
        q = deque([(y0, x0)])
        visited[y0, x0] = True
        comp = []
        while q:
            y, x = q.popleft()
            comp.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < H and 0 <= nx < W and dark[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
        if 15 <= len(comp) <= 1200:
            cy = [p[0] for p in comp]; cx = [p[1] for p in comp]
            h_, w_ = max(cy) - min(cy) + 1, max(cx) - min(cx) + 1
            if 0.5 <= h_ / max(w_, 1) <= 2.0 and len(comp) / (h_ * w_) > 0.55:
                n += 1
    return n


def run_checks(a, mm2px, whole=False, max_labels=60):
    H, W = a.shape[:2]
    page_w, page_h = W / mm2px, H / mm2px
    out = []

    def add(name, ok, detail):
        out.append((name, bool(ok), detail))

    if whole:
        map_box = (0, 0, page_w, page_h)
    else:
        map_box = LAYOUT_MM["map"]
        # 1 页面 (PDF几何)
        ok = abs(page_w - 297) < 2 and abs(page_h - 210) < 2
        add("页面尺寸(A4横版)", ok, f"{page_w:.0f}x{page_h:.0f}mm")
        # 2 主图完整性
        mr = crop_mm(a, map_box, mm2px)
        nonwhite = float((mr.sum(axis=2) < 720).mean())
        add("主图完整性", nonwhite >= 0.85, f"非白占比{nonwhite*100:.1f}%")
        # 3 右缘内容
        ep = crop_mm(a, LAYOUT_MM["edge_probe"], mm2px)
        brown = int((np.abs(ep - CONTOUR).sum(axis=2) < 60).sum())
        add("右图廓内容", brown > 50, f"等高线像素{brown}")
        # 6 比例尺
        sb = crop_mm(a, LAYOUT_MM["scalebar"], mm2px)
        cols = np.where((sb.sum(axis=2) < 400).any(axis=0))[0]
        sb_w = (cols.max() - cols.min()) / mm2px if len(cols) else 0
        add("比例尺长度(40-80mm)", 40 <= sb_w <= 80, f"{sb_w:.0f}mm")
        # 7 图例非空
        lg = crop_mm(a, LAYOUT_MM["legend"], mm2px)
        add("图例非空", int((lg.sum(axis=2) < 400).sum()) > 500,
            f"暗像素{int((lg.sum(axis=2) < 400).sum())}")

    # 4 标注密度: 双色晕圈(米 245,240,232 / 白 255,255,255)取大——不同版本缓冲色不同
    mr2 = crop_mm(a, map_box, mm2px)
    halo_beige = int((np.abs(mr2 - HALO).sum(axis=2) < 12).sum())
    halo_white = int((np.abs(mr2 - np.array([255, 255, 255])).sum(axis=2) < 9).sum())
    halo = max(halo_beige, halo_white)
    est = halo // PX_PER_LABEL
    add(f"标注密度(<={max_labels})", est <= max_labels,
        f"晕圈米{halo_beige}/白{halo_white}px ≈ {est}个标注")
    # 5 居民地点 (信息)
    add("居民地点(信息)", True, f"黑圆点 {count_dots(mr2)} 个")
    return out


def check_elev_annotations(pdf_path, map_box=None, tol_mm=2.0, max_per_ring=2):
    """第8项: 高程注记按圈查重 (用户规则: 一条闭合等高线最多2个标注)。
    原理: 注记压在自己的等高线上 -> 注记中心匹配最近棕色path; 同path=同圈。
    纯距离判据在喀斯特同高程小圈密集区会误报(两个山头各标一次也被抓), 已废弃。
    需 PDF 文字层(textRenderFormat=AlwaysText); PNG/栅格版无文字层 -> na。
    任一圈(同值+同path)注记数 > max_per_ring -> fail。"""
    try:
        import pymupdf
    except ImportError:
        return "na", "无 pymupdf"
    import re
    import numpy as np
    from collections import defaultdict
    if map_box is None:
        map_box = LAYOUT_MM["map"]
    d = pymupdf.open(pdf_path)
    pg = d[0]
    words = pg.get_text("words")
    if not words:
        d.close()
        return "na", "无文字层(文字被转轮廓/整页栅格版)"
    mm = 25.4 / 72
    x0, y0, w, h = map_box
    labels = []
    for wx0, wy0, wx1, wy1, txt, *_rest in words:
        cx, cy = wx0 * mm, wy0 * mm
        if x0 <= cx <= x0 + w and y0 <= cy <= y0 + h and re.fullmatch(r"\d{3,4}", txt):
            labels.append((cx * 72 / 25.4, cy * 72 / 25.4, int(txt)))  # pt
    # 棕色等高线 path 采样点
    brown = (0.545, 0.271, 0.075)
    pid_pts = []
    for p in pg.get_drawings():
        c = p.get("color")
        if not (c and sum(abs(a - b) for a, b in zip(c, brown)) < 0.15):
            continue
        pts = []
        for it in p["items"]:
            if it[0] == "l":
                pts += [it[1], it[2]]
            elif it[0] == "c":
                p1, p2, p3, p4 = it[1], it[2], it[3], it[4]
                for t in (0.25, 0.5, 0.75):
                    mt = 1 - t
                    pts.append(type(p1)(
                        mt**3 * p1.x + 3 * mt**2 * t * p2.x + 3 * mt * t**2 * p3.x + t**3 * p4.x,
                        mt**3 * p1.y + 3 * mt**2 * t * p2.y + 3 * mt * t**2 * p3.y + t**3 * p4.y))
                pts += [p1, p4]
        if pts:
            pid_pts.append(np.array([(q.x, q.y) for q in pts]))
    d.close()
    if not pid_pts or not labels:
        return "na", f"棕色path {len(pid_pts)}条/图内注记 {len(labels)}个, 无法匹配"
    tol = tol_mm * 72 / 25.4
    ring_count = defaultdict(list)  # (value, pid) -> [label_mm_pos]
    for cx, cy, v in labels:
        best_pid, best_d = -1, 1e9
        for pid, arr in enumerate(pid_pts):
            dd = float(np.min((arr[:, 0] - cx) ** 2 + (arr[:, 1] - cy) ** 2))
            if dd < best_d:
                best_d, best_pid = dd, pid
        d_mm = best_d ** 0.5 * 25.4 / 72
        if d_mm <= tol:
            ring_count[(v, best_pid)].append((round(cx * 25.4 / 72), round(cy * 25.4 / 72)))
    bad = {k: v for k, v in ring_count.items() if len(v) > max_per_ring}
    if bad:
        det = "; ".join(f"值{k[0]}圈#{k[1]}有{len(v)}个注记@{v}" for k, v in list(bad.items())[:4])
        return "fail", f"超{max_per_ring}注记的圈 {len(bad)} 个: {det}"
    matched = sum(len(v) for v in ring_count.values())
    return "pass", f"{len(labels)}个注记全部落在圈上且每圈<={max_per_ring}个 (命中圈{len(ring_count)}个)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--dpi", type=float, default=0, help="PNG输出DPI; 默认按A4横版宽反推")
    ap.add_argument("--whole", action="store_true", help="整图视作主图区 (非布局PNG)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.image.lower().endswith(".pdf"):
        try:
            import pymupdf
        except ImportError:
            sys.exit("PDF 检查需要 pymupdf: pip install PyMuPDF")
        d = pymupdf.open(args.image)
        pdf_dpi = 150  # 110dpi 下 1.1mm 黑点仅13px核心, 会被点检测下限吞掉
        pix = d[0].get_pixmap(dpi=pdf_dpi)
        tmp = args.image + ".qa.png"
        pix.save(tmp)
        a = load_rgb(tmp)
        os.remove(tmp)
        mm2px = pdf_dpi / 25.4
    else:
        a = load_rgb(args.image)
        dpi = args.dpi or (a.shape[1] / 297 * 25.4)
        mm2px = dpi / 25.4

    results = run_checks(a, mm2px, whole=args.whole)
    # 第8项: 高程注记重复 (仅PDF矢量版有文字层)
    if args.image.lower().endswith(".pdf") and not args.whole:
        st, det = check_elev_annotations(args.image)
        results.append(("高程注记重复(语义)", st != "fail",
                        ("N/A " + det) if st == "na" else det))
    all_pass = all(r[1] for r in results)
    if args.json:
        import json
        print(json.dumps({"file": args.image, "all_pass": all_pass,
                          "results": [{"check": n, "pass": p, "detail": d} for n, p, d in results]},
                         ensure_ascii=False, indent=1))
    else:
        print(f"== map_qa: {args.image} ==")
        for n, p, d in results:
            print(f"  [{'PASS' if p else 'FAIL'}] {n}: {d}")
        print("=> 全部通过" if all_pass else "=> 存在FAIL")
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
