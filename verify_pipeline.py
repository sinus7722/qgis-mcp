# -*- coding: utf-8 -*-
"""qgis-mcp 管线自检：数据完整性 -> 冒烟渲染 -> 黄金基线像素回归。

用法（hermes venv 或任何装了 numpy/matplotlib 的 python）：
    python verify_pipeline.py
退出码：0=全部通过；1=有失败。输出紧凑摘要，供 cron 看门狗静默/告警。

基线策略：首跑生成 data/golden_compose.png 作为基准；此后每次重渲染同一场景
（osm_water_final + hengzhou_boundary + towns，fixed bbox/样式）与基线像素对比。
渲染确定性依赖同机同版本 QGIS；QGIS 升级后首次运行若报像素回归，先删基线重建。
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\dsh-space\qgis-mcp")
DATA = ROOT / "data"
OUT = ROOT / "out"
QGIS_BAT = ROOT / "qgis_env.bat"
GOLDEN = DATA / "golden_compose.png"
RENDER = OUT / "_verify_render.png"

ESSENTIAL = [
    "hengzhou_boundary.geojson",   # 市界（自包含，源已从旧账号备份迁入）
    "towns.geojson",               # 18 镇点
    "vills.geojson",               # 村点（备用）
    "osm_water_final.geojson",     # OSM 真实水域
    "osm_rivers.geojson",          # OSM 河流线
    "terrain_bg.png",              # 地形晕渲底图
    "dem_z12_full.png",            # DEM 源（重调色用）
]


def check_data():
    fails = []
    for name in ESSENTIAL:
        p = DATA / name
        if not p.exists() or p.stat().st_size == 0:
            fails.append(f"缺失/空文件: {name}")
            continue
        if name.endswith(".geojson"):
            try:
                j = json.loads(p.read_text(encoding="utf-8"))
                if not j.get("features"):
                    fails.append(f"零要素: {name}")
            except Exception as e:
                fails.append(f"解析失败: {name}: {e}")
    return fails


def render_scene():
    """固定场景冒烟渲染。返回 (ok, err_tail)。"""
    scene = OUT / "_verify_scene.py"
    scene.write_text(
        "# -*- coding: utf-8 -*-\n"
        'import sys\n'
        'sys.path.insert(0, "D:/dsh-space/qgis-mcp")\n'
        "import server\n"
        "r = server.qgis_compose(\n"
        '    data_paths=[\n'
        '        "D:/dsh-space/qgis-mcp/data/osm_water_final.geojson",\n'
        '        "D:/dsh-space/qgis-mcp/data/hengzhou_boundary.geojson",\n'
        '        "D:/dsh-space/qgis-mcp/data/towns.geojson",\n'
        "    ],\n"
        '    out_path="D:/dsh-space/qgis-mcp/out/_verify_render.png",\n'
        '    title="pipeline-verify",\n'
        '    preset="general",\n'
        '    label_fields=["", "", "tn"],\n'
        ")\n"
        'print("OK")\n',
        encoding="utf-8",
    )
    try:
        r = subprocess.run(
            ["cmd", "/c", str(QGIS_BAT), str(scene)],
            capture_output=True, timeout=300,
            creationflags=subprocess.CREATE_NO_WINDOW, cwd=str(ROOT),
        )
    except subprocess.TimeoutExpired:
        return False, "渲染超时 >300s"
    # Windows 控制台输出是 GBK，utf-8 强解会炸
    tail = (r.stderr or b"").decode("gbk", errors="replace")[-300:]
    ok = r.returncode == 0 and RENDER.exists() and RENDER.stat().st_size > 10_000
    return ok, "" if ok else f"rc={r.returncode} {tail}"


def pixel_diff():
    """与黄金基线比 RGB。返回 (ok, detail, mean_diff, changed_pct)。"""
    import numpy as np
    import matplotlib.image as mpimg

    a = mpimg.imread(GOLDEN)
    b = mpimg.imread(RENDER)
    if a.shape != b.shape:
        return False, f"尺寸漂移: golden{a.shape} vs now{b.shape}", -1, -1
    a8 = (np.asarray(a)[..., :3] * 255).astype("int16")
    b8 = (np.asarray(b)[..., :3] * 255).astype("int16")
    d = np.abs(a8 - b8)
    mean = float(d.mean())
    changed = float((d.max(axis=2) > 8).mean())  # 任一通道差>8 视为变动像素
    # 渲染同机同版本下像素级确定（实测两遍 mean=0.0000），阈值必须近零：
    # 1% 级宽松阈值会让"水面消失"级事故被 200 万总像素稀释后蒙混过关（阴性测试实证）
    ok = mean < 0.1 and changed < 0.001
    return ok, "" if ok else "渲染漂移超容差", mean, changed


def main():
    # [1/3] 数据完整性
    fails = check_data()
    print(f"[1/3] 数据完整性: {'通过' if not fails else '失败'} ({len(ESSENTIAL)} 文件)")
    for f in fails:
        print("   -", f)
    if fails:
        sys.exit(1)

    # [2/3] 冒烟渲染
    ok, err = render_scene()
    kb = RENDER.stat().st_size // 1024 if RENDER.exists() else 0
    print(f"[2/3] 冒烟渲染: {'通过' if ok else '失败'} ({kb}KB)")
    if not ok:
        print("   -", err)
        sys.exit(1)

    # [3/3] 黄金基线像素回归
    if not GOLDEN.exists():
        RENDER.replace(GOLDEN)
        print(f"[3/3] 黄金基线: 首次运行，基线已建立 ({GOLDEN.stat().st_size // 1024}KB)")
        sys.exit(0)
    ok, detail, mean, changed = pixel_diff()
    if ok:
        print(f"[3/3] 像素回归: 通过 (mean_diff={mean:.4f}, 变动像素={changed * 100:.3f}%)")
        sys.exit(0)
    print(f"[3/3] 像素回归: 失败 {detail} (mean_diff={mean:.4f}, 变动像素={changed * 100:.3f}%)")
    print("   QGIS/字体升级导致的合法漂移: 删除 data/golden_compose.png 重建基线")
    sys.exit(1)


if __name__ == "__main__":
    main()
