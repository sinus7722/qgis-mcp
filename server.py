# -*- coding: utf-8 -*-
"""QGIS MCP server — 无头 PyQGIS 渲染，给 DSH/Hermes 当制图工具。

设计原则（吸取 cad-mcp 教训）:
- 工具少而精（6 个），避免工具列表吃 token
- stdio 传输，由 qgis_env.bat 提供 OSGeo4W 环境后拉起
- 输出只允许写到 QGIS_MCP_OUT 指定的根（默认 server 同级 out\）
- 不碰 GUI：QT_QPA_PLATFORM=offscreen
"""
import os
import sys
import json
import math
import random
import tempfile

# --- MCP ---
from mcp.server.fastmcp import FastMCP

SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
# repo checkout (has qgis_env.bat) keeps out\ beside the repo; a pip-installed
# copy lands in site-packages, where writing is not allowed -> user home.
_OUT_DEFAULT = (os.path.join(SERVER_DIR, "out")
                if os.path.isfile(os.path.join(SERVER_DIR, "qgis_env.bat"))
                else os.path.join(os.path.expanduser("~"), "qgis-mcp-out"))
OUT_ROOT = os.environ.get("QGIS_MCP_OUT", _OUT_DEFAULT)
os.makedirs(OUT_ROOT, exist_ok=True)

mcp = FastMCP("qgis")

# 图例显示名：常见文件名 → 中文（未命中时保留原名）
_DISPLAY_NAMES = {
    "hengzhou": "横州市", "hengzhou_rivers": "水系", "hengzhou_river": "水系",
    "rivers": "水系", "river": "水系",
    "hengzhou_rivers": "水系", "hengzhou_river": "水系",
    "osm_rivers": "水系(OSM)", "osm_waterpoly": "水面(OSM)",
    "disaster_points": "灾害点", "disaster_area": "灾害区",
    "terrain_bg": "地形", "towns": "乡镇", "vills": "村庄",
    "hengzhou_boundary": "市界",
    "catchment": "流域范围", "flow_arrow": "流向", "boundary": "边界",
    "yangshuo_towns": "乡镇", "yangshuo_bg": "地形晕渲", "yangshuo_contour": "等高线",
}


def _display_name(path: str) -> str:
    return _DISPLAY_NAMES.get(os.path.splitext(os.path.basename(path))[0],
                              os.path.splitext(os.path.basename(path))[0])

# SIP 所有权坑：QgsRendererCategory/Renderer 持有符号的 C++ 所有权，
# 但 Python 包装若被 GC 会 double-free (0xC0000374)。所有创建的符号/类别都塞这里防回收。
_KEEPALIVE: list = []

# --- PyQGIS 延迟初始化（首次用图时才起 QgsApplication，起一次常驻） ---
_qgs = {"app": None}


def _pick_qt_platform() -> str:
    """windows 平台需要交互桌面会话，Qt 字体引擎才完整（图例/比例尺/标注中文可读）；
    offscreen 文字全是豆腐块。探测用 user32 API——SESSIONNAME 在 daemon spawn 的
    进程里会缺失，但桌面会话实际可用。QGIS_MCP_QT_PLATFORM 可强制覆盖。"""
    forced = os.environ.get("QGIS_MCP_QT_PLATFORM")
    if forced:
        return forced
    if os.name != "nt":
        return "offscreen"
    try:
        import ctypes
        u32 = ctypes.windll.user32
        if u32.GetShellWindow() and u32.OpenInputDesktop(0, False, 0x0100):
            return "windows"
    except Exception:
        pass
    return "offscreen"


def _init_qgis():
    if _qgs["app"] is not None:
        return _qgs["app"]
    # 强设而非 setdefault：宿主进程（如 Hermes）可能自带 QT_QPA_PLATFORM=offscreen，
    # 会盖掉本机桌面探测。显式覆盖走 QGIS_MCP_QT_PLATFORM。
    os.environ["QT_QPA_PLATFORM"] = _pick_qt_platform()
    from qgis.core import QgsApplication, Qgis
    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
    app = QgsApplication([], False)  # 无 GUI
    app.initQgis()
    _qgs["app"] = app
    return app


def _check_out(path: str) -> str:
    """输出路径必须落在 OUT_ROOT 下，防止乱写盘。"""
    path = os.path.abspath(path)
    root = os.path.abspath(OUT_ROOT)
    if not path.lower().startswith(root.lower()):
        raise ValueError(f"输出必须位于 {root} 下（QGIS_MCP_OUT）")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def _load_layer(path: str, name: str):
    """加载图层。返回 (layer, crs_note)：crs_note 非 None 表示 CRS 是推断出来的
    （有真源时为 None），调用方应把 note 放进返回 JSON，禁止静默（issue #2）。"""
    from qgis.core import QgsVectorLayer, QgsRasterLayer
    low = path.lower()
    if low.endswith((".tif", ".tiff", ".img", ".asc", ".grd", ".png", ".jpg", ".jp2", ".nc")):
        lyr = QgsRasterLayer(path, name, "gdal")
    else:
        lyr = QgsVectorLayer(path, name, "ogr")
    if not lyr.isValid():
        raise ValueError(f"图层无效: {path}")
    # PNG/JPG 等 world-file 栅格常无内嵌 CRS（gdal PNG 驱动不读 .prj，issue #2 实测）。
    # 1) 同名 .prj 有真 WKT —— 直接读，量级猜测仅作 fallback：
    #    2026-11-22 坑：阳朔 bg pgw 为米制(19.1m/px)但 extent<0.5 被当 4326，飞出图外；
    #    2026-12-18 坑：横州 terrain_bg pgw 为度制(0.00034°/px)但 extent≈0.97°>0.5 被
    #    猜成 3857，静默飞出图外且图例照列 —— 两个方向的量级误判都真实发生过。
    crs_note = None
    if hasattr(lyr, "crs") and not lyr.crs().isValid():
        from qgis.core import QgsCoordinateReferenceSystem
        inferred = None
        _prj = os.path.splitext(path)[0] + ".prj"
        if os.path.isfile(_prj):
            try:
                from osgeo import osr as _osr
                sr = _osr.SpatialReference()
                with open(_prj, encoding="utf-8", errors="replace") as _f:
                    if sr.ImportFromWkt(_f.read()) == 0:
                        inferred = sr.ExportToWkt()
            except Exception:
                inferred = None
        if inferred:
            lyr.setCrs(QgsCoordinateReferenceSystem(inferred))
            crs_note = f"CRS 从 {os.path.basename(_prj)} 读取: {lyr.crs().authid()}"
        else:
            try:
                gt = lyr.extent()
                w = gt.width() if gt else 0
                # fallback 量级猜测：图宽"数值">0.5 视为米制瓦片(Web Mercator)
                guess = "EPSG:3857" if w > 0.5 else "EPSG:4326"
            except Exception:
                guess = "EPSG:4326"
            lyr.setCrs(QgsCoordinateReferenceSystem(guess))
            crs_note = (f"无 .prj 且栅格无内嵌 CRS，按 extent 量级猜为 {guess}；"
                        f"若不符请转 GeoTIFF 或补同名 .prj")
    return lyr, crs_note


def _style_layer(lyr, style_path: str | None, preset_name: str = "general"):
    """有 QML 用 QML；否则按 preset 给基础符号。栅格层跳过矢量符号化。"""
    if hasattr(lyr, "providerType") and lyr.providerType() in ("gdal", "wms", "xyz"):
        return  # 栅格：不做矢量符号化（QML 样式仍可加载，见下方逻辑——栅格暂不支持 QML）
    from qgis.core import (
        QgsSingleSymbolRenderer, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol,
        QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsWkbTypes, QgsFeatureRequest,
    )
    if style_path:
        ok, err = lyr.loadNamedStyle(style_path)
        if not ok:
            raise ValueError(f"QML 加载失败: {err}")
        return

    if not hasattr(lyr, "renderer"):  # 栅格不管
        return
    pr = _PRESETS.get(preset_name, _PRESETS["general"])
    _boost = pr.get("line_width_boost", 1.0)
    geom = lyr.geometryType()
    if geom == QgsWkbTypes.PolygonGeometry:
        pm = pr.get("poly_mode", "solid")
        # 找面分类字段：name / cuname / district / type / kind
        fidx = -1
        if pm in ("landuse", "admin"):
            for cand in ("name", "cuname", "district", "type", "kind", "class"):
                fidx = lyr.fields().lookupField(cand)
                if fidx >= 0:
                    break
        if pm == "landuse" and fidx >= 0:
            # 国土调查分类配色：值包含关键词取国标色，未匹配给中性灰
            import re as _re2
            cats = []
            seen = set()
            for ft in lyr.getFeatures(QgsFeatureRequest().setSubsetOfAttributes([fidx])):
                v = ft[fidx]
                if not v or v in seen:
                    continue
                seen.add(v)
                color = "200,200,196"
                for kw, c in _LANDUSE_COLORS:
                    if kw in str(v):
                        color = c
                        break
                fsym = QgsFillSymbol.createSimple({"color": color, "outline_color": pr["poly_outline"], "outline_width": "0.4"})
                _KEEPALIVE.append(fsym)
                cats.append(QgsRendererCategory(v, fsym, str(v)))
            _KEEPALIVE.extend(cats)
            lyr.setRenderer(QgsCategorizedSymbolRenderer(lyr.fields()[fidx].name(), cats))
        elif pm == "admin" and fidx >= 0:
            # 行政区划：色轮循环，相邻单元天然不同色
            cats = []
            for i, ft in enumerate(lyr.getFeatures(QgsFeatureRequest().setSubsetOfAttributes([fidx]))):
                v = ft[fidx]
                if not v:
                    continue
                fsym = QgsFillSymbol.createSimple({"color": _ADMIN_PALETTE[len(cats) % len(_ADMIN_PALETTE)],
                                                   "outline_color": pr["poly_outline"], "outline_width": "0.8"})
                _KEEPALIVE.append(fsym)
                cats.append(QgsRendererCategory(v, fsym, str(v)))
            _KEEPALIVE.extend(cats)
            if cats:
                lyr.setRenderer(QgsCategorizedSymbolRenderer(lyr.fields()[fidx].name(), cats))
            else:
                sym = QgsFillSymbol.createSimple({"color": pr["poly_fill"], "outline_color": pr["poly_outline"], "outline_width": "0.5"})
                _KEEPALIVE.append(sym)
                lyr.setRenderer(QgsSingleSymbolRenderer(sym))
        else:
            # 面层当背景板，配色随预设（general 暖灰 / hydro 浅蓝 / transport 暖沙）
            _nm_lower = (lyr.name() or "").lower() + (lyr.source() or "").lower()
            if any(k in _nm_lower for k in ("危险", "灾害", "风险", "hazard", "disaster", "risk", "danger")):
                # 危险区语义：无填充+红色斜晕线边框（GB/T 20257 灾害区表达），不遮底图
                from qgis.core import QgsLinePatternFillSymbolLayer, QgsSimpleLineSymbolLayer
                from qgis.PyQt.QtGui import QColor as _QC
                line_fill = QgsLinePatternFillSymbolLayer()
                line_fill.setColor(_QC(200, 40, 30, 220))
                line_fill.setLineWidth(0.35)
                line_fill.setAngle(45.0)
                fsym = QgsFillSymbol([line_fill])  # 填充层=红斜晕线（构造即设层）
                outline = QgsSimpleLineSymbolLayer()
                outline.setColor(_QC(200, 40, 30, 255))
                outline.setWidth(0.7)
                fsym.appendSymbolLayer(outline)  # 追加实线边框
                sym = fsym
            elif any(k in _nm_lower for k in ("waterpoly", "水面", "湖", "库", "water")):
                # 水面语义: 半透明柔蓝, 嵌地形不抢戏
                sym = QgsFillSymbol.createSimple({"color": "140,175,210,150",
                                                  "outline_color": "70,110,160,255", "outline_width": "0.4"})
            elif any(k in _nm_lower for k in ("boundary", "市界", "县界", "区界", "镇界")):
                # 边界语义：空心+边线，任何预设下都不遮底图
                sym = QgsFillSymbol.createSimple({"color": "0,0,0,0", "style": "no",
                                                  "outline_color": pr["poly_outline"], "outline_width": "0.9",
                                                  "outline_style": "dash"})
            else:
                sym = QgsFillSymbol.createSimple({"color": pr["poly_fill"], "outline_color": pr["poly_outline"], "outline_width": "0.5"})
            _KEEPALIVE.append(sym)
            lyr.setRenderer(QgsSingleSymbolRenderer(sym))
    elif geom == QgsWkbTypes.LineGeometry:
        # 等高线语义规则：文件名含 contour/等高线 → 国标棕色，ELEV%100==0 计曲线加粗
        _lname = (lyr.name() or "").lower()
        eidx = lyr.fields().lookupField("ELEV") if hasattr(lyr, "fields") else -1
        _nm_line = _lname + (lyr.source() or "").lower()
        if any(k in _nm_line for k in ("铁路", "railway", "rail")) and not any(k in _nm_line for k in ("station", "站")):
            # 双线平行近似国标铁路（QGIS CustomDashLine 在 dpi150 下不可靠）
            # 国标铁路符号：双线平行黑线(宽度0.5，间隔0.8mm)——比花线在低dpi下更可靠
            # 若需真正的黑白虚线花线，需改 QGIS API 调用；当前版本用双线近似
            from qgis.core import QgsSimpleLineSymbolLayer, QgsLineSymbol as _LS
            from qgis.PyQt.QtGui import QColor as _QC
            rail_line1 = QgsSimpleLineSymbolLayer()
            rail_line1.setColor(_QC(20, 20, 20, 255))
            rail_line1.setWidth(0.5)
            rail_line1.setOffset(-0.4)
            rail_line2 = QgsSimpleLineSymbolLayer()
            rail_line2.setColor(_QC(20, 20, 20, 255))
            rail_line2.setWidth(0.5)
            rail_line2.setOffset(0.4)
            rsym = _LS()
            rsym.appendSymbolLayer(rail_line1)
            rsym.appendSymbolLayer(rail_line2)
            _KEEPALIVE.append(rsym)
            lyr.setRenderer(QgsSingleSymbolRenderer(rsym))
            return
        if ("contour" in _lname or "等高线" in _lname) and eidx >= 0:
            from qgis.core import QgsRuleBasedRenderer
            major = QgsLineSymbol.createSimple({"color": "139,69,19,255", "width": "0.55", "capstyle": "flat"})
            minor = QgsLineSymbol.createSimple({"color": "170,105,65,170", "width": "0.16", "capstyle": "flat"})
            _KEEPALIVE.extend([major, minor])
            root = QgsRuleBasedRenderer.Rule(None)
            r_maj = QgsRuleBasedRenderer.Rule(major, 0, 0, '"ELEV" % 250 = 0', "计曲线(250m)")
            r_min = QgsRuleBasedRenderer.Rule(minor, 1, 0, "", "首曲线(50m)")
            root.appendChild(r_maj); root.appendChild(r_min)
            lyr.setRenderer(QgsRuleBasedRenderer(root))
            # 国标 GB/T 20257.3：计曲线须注高程。沿线重复放置，只标计曲线，棕色小字细缓冲
            from qgis.core import (QgsPalLayerSettings, QgsTextFormat, QgsTextBufferSettings,
                                   QgsVectorLayerSimpleLabeling, QgsUnitTypes)
            from qgis.PyQt.QtGui import QColor, QFont
            pal = QgsPalLayerSettings()
            pal.fieldName = "ELEV"
            # 密度终档（用户定调：闭合线最多2个数字）：只标500m整倍 且 长度>6km（纸面>37mm，环形必是大火山圈，
            # 294个小闭合环中位周长394m根本放不下字，PAL硬塞是"数字墙"主因）
            # 坑：simple labeling 的 pal.filterExpression 在 3.44 被静默忽略（bisect 实证 53080→53080），
            # 过滤条件必须写进 QgsRuleBasedLabeling 的规则 filter（同条件 53080→288px 实证生效）
            pal.placement = QgsPalLayerSettings.Line
            pal.repeatDistance = 240  # 纸面240mm≈44km地面：最长环(87.9km)也只标2次，其余全长线各1次
            pal.repeatDistanceUnit = QgsUnitTypes.RenderMillimeters
            pal.allowDegradedPlacement = False
            pal.maxObstacleAngle = 60
            fmt = QgsTextFormat()
            fmt.setFont(QFont("Arial", 7))
            fmt.setSize(7)
            fmt.setSizeUnit(QgsUnitTypes.RenderPoints)
            fmt.setColor(QColor(120, 60, 20))  # 深棕，与等高线同族
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(0.8)
            buf.setColor(QColor(245, 240, 232, 200))  # 底图同族浅缓冲
            fmt.setBuffer(buf)
            pal.setFormat(fmt)
            from qgis.core import QgsRuleBasedLabeling
            rl = QgsRuleBasedLabeling.Rule(pal)
            rl.setFilterExpression('"ELEV" % 250 = 0 AND $length > 6000')
            _lroot = QgsRuleBasedLabeling.Rule(None)
            _lroot.appendChild(rl)
            lyr.setLabeling(QgsRuleBasedLabeling(_lroot))
            lyr.setLabelsEnabled(True)
            return
        nidx = lyr.fields().lookupField("name") if hasattr(lyr, "fields") else -1
        if nidx >= 0 and pr.get("line_mode") == "transport":
            # 道路分级：class/type/level 字段优先，否则按长度排主干；主干红/次干橙/支线灰
            cidx = -1
            for cand in ("class", "type", "level", "kind"):
                cidx = lyr.fields().lookupField(cand)
                if cidx >= 0:
                    break
            req = QgsFeatureRequest().setSubsetOfAttributes([nidx] if cidx < 0 else [nidx, cidx])
            if cidx < 0:
                tot: dict = {}
                for f in lyr.getFeatures(req):
                    v = f[nidx]
                    if v and f.geometry():
                        tot[v] = tot.get(v, 0.0) + f.geometry().length()
                vals = sorted(tot, key=lambda k: -tot[k])
                top2 = set(vals[:2]) if len(vals) > 1 else set()
            else:
                top2 = None  # 按字段值分主干/次干
            major = QgsLineSymbol.createSimple({"color": "215,48,31,255", "width": f"{1.3*_boost:.2f}", "capstyle": "round"})
            minor = QgsLineSymbol.createSimple({"color": "252,141,89,255", "width": f"{0.85*_boost:.2f}", "capstyle": "round"})
            trail = QgsLineSymbol.createSimple({"color": "150,150,150,180", "width": f"{0.5*_boost:.2f}", "capstyle": "round"})
            cats = []
            val_cls: dict = {}
            for ft in lyr.getFeatures(req):
                v = ft[nidx]
                if v:
                    val_cls[v] = str(ft[cidx]).lower() if cidx >= 0 else None
            for f_val in sorted(val_cls):
                cls = val_cls[f_val]
                if cidx < 0:
                    sym_v = major if f_val in top2 else minor
                elif cls in ("motorway", "trunk", "primary", "高速", "国道", "主干", "main", "1"):
                    sym_v = major
                elif cls in ("secondary", "tertiary", "省道", "县道", "次干", "2", "3"):
                    sym_v = minor
                else:
                    sym_v = trail
                cats.append(QgsRendererCategory(f_val, sym_v, f_val))
            cats.append(QgsRendererCategory("", trail, "其他道路"))
            _KEEPALIVE.extend([major, minor, trail, *cats])
            rend = QgsCategorizedSymbolRenderer(lyr.fields()[nidx].name(), cats)
            null_sym = trail.clone()
            _KEEPALIVE.append(null_sym)
            cn = [QgsRendererCategory(None, null_sym, "")]
            _KEEPALIVE.extend(cn)
            for c in cn:
                rend.addCategory(c)
            lyr.setRenderer(rend)
        elif nidx >= 0:
            # 分级水系：按总长度自动排干流（最长者最粗最深），无名 = 支流级淡化
            # 图例单条"支流"：空串类负责图例条目，setDefaultSymbol 兜住 NULL（NULL 不匹配空串类）
            from qgis.core import QgsFeatureRequest
            req = QgsFeatureRequest().setSubsetOfAttributes([nidx])
            tot: dict = {}
            for f in lyr.getFeatures(req):
                v = f[nidx]
                if v and f.geometry():
                    tot[v] = tot.get(v, 0.0) + f.geometry().length()
            vals = sorted(tot, key=lambda k: -tot[k])
            stem = vals[0] if len(vals) > 1 else None
            main = QgsLineSymbol.createSimple({"color": "30,80,170,255", "width": f"{1.4*_boost:.2f}", "capstyle": "round"})
            mid = QgsLineSymbol.createSimple({"color": "42,99,196,255", "width": f"{0.8*_boost:.2f}", "capstyle": "round"})
            unnamed = QgsLineSymbol.createSimple({"color": "127,168,224,160", "width": f"{0.45*_boost:.2f}", "capstyle": "round"})
            cats = [QgsRendererCategory(v, main if v == stem else mid, v) for v in vals]
            cats.append(QgsRendererCategory("", unnamed, "支流"))
            _KEEPALIVE.extend([main, mid, unnamed, *cats])
            rend = QgsCategorizedSymbolRenderer(lyr.fields()[nidx].name(), cats)
            # NULL 不匹配空串类 → 追加 None 类兜底，图例标签留空避免出现两条"支流"
            null_sym = unnamed.clone()
            _KEEPALIVE.append(null_sym)
            cats_null = [QgsRendererCategory(None, null_sym, "")]
            _KEEPALIVE.extend(cats_null)
            for c in cats_null:
                rend.addCategory(c)
            lyr.setRenderer(rend)
        else:
            sym = QgsLineSymbol.createSimple({"color": "127,168,224,255", "width": "0.8", "capstyle": "round"})
            lyr.setRenderer(QgsSingleSymbolRenderer(sym))
    else:
        # 居民地层（乡镇/村庄）用 GB/T 20257 标准符号：实心黑圆点(约1.1mm)+细白描边(晕渲底图上可辨)；
        # 其他点层=主题要素保持预设色（general 红 / hydro 蓝 / transport 橙）
        # 语义点符号（GB/T 20257.3）：政府驻地五角星 / 医疗红十字 / 教育三角 —— 层名自动识别
            # 触发词：层名/路径含 "政府"/"驻地"/"capital"/"government"/"seat" → 五角星红(215,48,31)
            #         "医院"/"医疗"/"卫生"/"hospital"/"clinic"/"health" → 实心十字红(200,30,30) [用 cross_fill]
            #         "学校"/"教育"/"school"/"university" → 三角蓝(30,90,170)
            # 坑：cross 是描边型形状(fill 无效)，必须 cross_fill；QColor/QRect 等必须在函数内 local import
        _nm_pt = (lyr.name() or "").lower() + (lyr.source() or "").lower()
        if any(k in _nm_pt for k in ("政府", "驻地", "capital", "government", "seat")):
            sym = QgsMarkerSymbol.createSimple({"name": "star", "color": "215,48,31,255",
                                                "outline_color": "255,255,255,255",
                                                "outline_width": "0.2", "size": "3.2"})
        elif any(k in _nm_pt for k in ("医院", "医疗", "卫生", "hospital", "clinic", "health")):
            # 坑：cross 是描边型形状(fill 无效,白 outline 在白底隐身)——必须用 cross_fill 实心十字
            sym = QgsMarkerSymbol.createSimple({"name": "cross_fill", "color": "200,30,30,255",
                                                "outline_color": "255,255,255,255",
                                                "outline_width": "0.2", "size": "2.6"})
        elif any(k in _nm_pt for k in ("学校", "教育", "school", "university", "college")):
            sym = QgsMarkerSymbol.createSimple({"name": "triangle", "color": "30,90,170,255",
                                                "outline_color": "255,255,255,255",
                                                "outline_width": "0.2", "size": "2.6"})
        else:
            sym = None  # 走下方居民地/主题色逻辑
        _is_res = any(k in (lyr.name() or "") for k in ("乡镇", "村庄", "居民", "镇", "村", "town", "vill"))
        if sym is not None:
            pass  # 语义符号已定
        elif _is_res:
            sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": "20,20,20,255",
                                                "outline_color": "255,255,255,255",
                                                "outline_width": "0.15", "size": "1.1"})
        else:
            sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": pr["point_color"], "outline_color": "255,255,255,255", "outline_width": "0.6", "size": pr.get("point_size", "5.0")})
        _KEEPALIVE.append(sym)
        lyr.setRenderer(QgsSingleSymbolRenderer(sym))


def _apply_labeling(lyr, label_field: str, label_color: str = "20,20,20", buffer_color: str = "255,255,255"):
    """给矢量层加标注。线层（河流等）自动沿线弯曲放置；缓冲色随预设（dark 用深缓冲浅字）。"""
    if not label_field or not hasattr(lyr, "fields"):
        return
    fld_idx = lyr.fields().lookupField(label_field)
    if fld_idx < 0:
        return
    from qgis.core import (
        QgsPalLayerSettings, QgsTextFormat, QgsTextBufferSettings,
        QgsVectorLayerSimpleLabeling, QgsUnitTypes, QgsWkbTypes,
    )
    from qgis.PyQt.QtGui import QColor, QFont
    pal = QgsPalLayerSettings()
    pal.fieldName = label_field
    if lyr.geometryType() == QgsWkbTypes.LineGeometry:
        pal.placement = QgsPalLayerSettings.Line
    elif lyr.geometryType() == QgsWkbTypes.PointGeometry:
        # 点注记不得压图标：环绕点放置，距符号 1.2mm（用户要求 2026-11-22）
        pal.placement = QgsPalLayerSettings.OrderedPositionsAroundPoint
        pal.dist = 1.2
        pal.distUnit = QgsUnitTypes.RenderMillimeters
    fmt = QgsTextFormat()
    fmt.setSize(9)
    fmt.setSizeUnit(QgsUnitTypes.RenderPoints)
    # 国标注记分级（GB/T 20257）：水系=左斜宋体蓝；居民地=黑体；其他=雅黑默认
    _nm = (lyr.name() or "")
    if any(k in _nm for k in ("水系", "水面", "河流", "河", "湖", "水库", "river", "water")):
        _f = QFont("SimSun", 9)
        _f.setItalic(True)
        fmt.setFont(_f)
        fmt.setColor(QColor(45, 90, 160))
    elif any(k in _nm for k in ("乡镇", "村庄", "居民", "镇", "村", "town", "vill")):
        _f = QFont("SimHei", 9)
        _f.setBold(False)
        fmt.setFont(_f)
        lc0 = [int(x) for x in label_color.split(",")]
        fmt.setColor(QColor(*lc0[:3]) if len(lc0) >= 3 else QColor(lc0[0]))
    else:
        fmt.setFont(QFont("Microsoft YaHei", 9))
        # QColor("r,g,b") 字符串在 Qt 里是 invalid（静默变黑）—— 必须显式解析
        lc = [int(x) for x in label_color.split(",")]
        fmt.setColor(QColor(*lc[:3]) if len(lc) >= 3 else QColor(lc[0]))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(1.2)
    bc = [int(x) for x in buffer_color.split(",")]
    buf.setColor(QColor(*bc[:3], *bc[3:4]) if len(bc) >= 4 else QColor(*bc[:3]))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)


@mcp.tool()
def qgis_info(data_path: str) -> str:
    """查看一个 GIS 数据源的基本信息（图层类型/要素数/字段/范围/坐标系）。
    支持 shapefile、GeoPackage、GeoJSON、CSV(WKT)、GeoTIFF 等。

    Args:
        data_path: 数据文件绝对路径；GPKG 可用 "file.gpkg|layername=xxx" 指定子图层。
    """
    _init_qgis()
    lyr, crs_note = _load_layer(data_path, "info")
    from qgis.core import QgsWkbTypes
    info = {
        "path": data_path,
        "type": "raster" if not hasattr(lyr, "fields") else "vector",
        "crs": lyr.crs().authid() or lyr.crs().toWkt()[:60],
        "extent": [lyr.extent().xMinimum(), lyr.extent().yMinimum(),
                   lyr.extent().xMaximum(), lyr.extent().yMaximum()],
    }
    if hasattr(lyr, "fields"):
        info["feature_count"] = lyr.featureCount()
        info["geometry_type"] = QgsWkbTypes.geometryDisplayString(lyr.geometryType())
        info["fields"] = [{"name": f.name(), "type": f.typeName()} for f in lyr.fields()]
        fnames = [f.name() for f in lyr.fields()]
        info["sample"] = [ {fnames[i]: str(v)[:40] for i, v in enumerate(ft.attributes())}
                           for _, ft in zip(range(3), lyr.getFeatures()) ]
    else:
        info["raster_size"] = [lyr.width(), lyr.height()]
        info["bands"] = lyr.bandCount()
    if crs_note:
        info["crs_note"] = crs_note
    return json.dumps(info, ensure_ascii=False, indent=1)


@mcp.tool()
def qgis_render(
    data_paths: list[str],
    out_path: str,
    title: str = "",
    qml_paths: list[str] | None = None,
    bbox: list[float] | None = None,
    width: int = 1600,
    height: int = 1200,
    dpi: int = 150,
    background: str = "#FFFFFF",
    label_field: str = "",
    preset: str = "general",
    label_fields: list[str] | None = None,
) -> str:
    """核心出图工具：加载一个或多个图层，渲染成 PNG。

    Args:
        data_paths: 数据文件绝对路径列表（shp/gpkg/geojson/tif…，顺序=绘制顺序，先画的在下）。
        out_path: 输出 PNG 绝对路径，必须位于 out\\ 目录下。
        title: 图名（左上角黑字）。
        qml_paths: 可选，与 data_paths 一一对应的 QML 样式文件；不给则自动配色。
        bbox: 可选 [xmin,ymin,xmax,ymax]（数据坐标系）；不给则自动取全图范围。
        width/height: 输出像素尺寸。dpi: 输出 DPI 元数据。
        background: 背景色，如 "#FFFFFF"。
        label_field: 可选，矢量标注字段名（显示要素文字）。
        preset: 符号预设 general/hydro/transport/landuse/admin/disaster/dark；general 时按文件名语义自动判断。
        focus: 可选，聚焦图层——传图层名或路径子串（如 "disaster"），取该图层范围加 15% 边做显示范围。
            专题图焦点远小于整体数据时用（如灾害图），比例尺随焦点自动变小。
    """
    preset = _resolve_preset(preset, data_paths)
    _init_qgis()
    from qgis.core import (
        QgsProject, QgsMapSettings, QgsMapRendererParallelJob, QgsRectangle,
        QgsCoordinateReferenceSystem, QgsPalLayerSettings, QgsTextFormat,
        QgsVectorLayerSimpleLabeling, QgsUnitTypes,
    )
    from qgis.PyQt.QtGui import QColor, QFont
    from qgis.PyQt.QtCore import QSize, QEventLoop

    out_path = _check_out(out_path)
    project = QgsProject.instance()
    project.clear()

    layers = []
    crs_notes = []
    for i, p in enumerate(data_paths):
        lyr, _cn = _load_layer(p, _display_name(p))
        if _cn:
            crs_notes.append(f"{os.path.basename(p)}: {_cn}")
        qml = qml_paths[i] if qml_paths and i < len(qml_paths) else None
        _style_layer(lyr, qml, preset)
        _pr = _PRESETS.get(preset, _PRESETS["general"])
        _lf = (label_fields[i] if label_fields and i < len(label_fields) else "") or label_field
        _apply_labeling(lyr, _lf, _pr.get("label_color", "20,20,20"), _pr.get("buffer_color", "255,255,255"))
        project.addMapLayer(lyr)
        layers.append(lyr)

    # 范围：给 bbox 用 bbox，否则全图范围加 5% 边
    if bbox:
        rect = QgsRectangle(*bbox)
    else:
        rect = layers[0].extent()
        for l in layers[1:]:
            rect.combineExtentWith(l.extent())
        rect.grow(0.05 * max(rect.width(), rect.height()))

    ms = QgsMapSettings()
    # QGIS 的 setLayers: 列表开头画在最上!反转让 data_paths "先画的在下"语义成立
    ms.setLayers(list(reversed(layers)))
    ms.setBackgroundColor(QColor(background))
    ms.setOutputSize(QSize(width, height))
    ms.setOutputDpi(dpi)
    ms.setExtent(rect)
    ms.setFlag(ms.Flag.Antialiasing, True)
    if layers:
        ms.setDestinationCrs(layers[-1].crs() or QgsCoordinateReferenceSystem("EPSG:4326"))

    job = QgsMapRendererParallelJob(ms)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    job.start()
    loop.exec()
    job.waitForFinished()
    img = job.renderedImage()
    if img.isNull():
        raise RuntimeError("渲染失败：图像为空")
    if title:
        # offscreen 下 QPainter 画字会崩 (0xC0000005)，标题改用 PIL 光栅化（不依赖 QT 字体引擎）
        from qgis.PyQt.QtCore import QBuffer
        buf = QBuffer()
        buf.open(QBuffer.ReadWrite)
        img.save(buf, "PNG")
        import io
        from PIL import Image, ImageDraw, ImageFont
        pil_img = Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")
        draw = ImageDraw.Draw(pil_img)
        fs = max(18, width // 55)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", fs)
        except Exception:
            font = ImageFont.load_default()
        draw.text((16, 12), title, fill=(10, 10, 10, 255), font=font)
        pil_img.convert("RGB").save(out_path, "PNG")
    else:
        img.save(out_path, "PNG")

    r = {
        "ok": True, "out": out_path,
        "size_px": [img.width(), img.height()], "dpi": dpi,
        "layers": [l.name() for l in layers],
        "extent": [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()],
    }
    if crs_notes:
        r["crs_notes"] = crs_notes
    return json.dumps(r, ensure_ascii=False)


def _nice_step(x: float) -> float:
    """取 1/2/2.5/5 × 10^n 的整刻度，给比例尺分段用。"""
    if x <= 0:
        return 1.0
    exp = math.floor(math.log10(x))
    f = x / 10 ** exp
    for m in (1, 2, 2.5, 5, 10):
        if f <= m + 1e-9:
            return m * 10 ** exp
    return 10 ** exp


# ---- 预设（preset）：按地图主题调符号/底色语义。general=现状默认 ----
# 线层 name 分级逻辑: hydro=水系蓝系分级; transport=道路红橙灰分级(主干/次干/支线)
_PRESETS = {
    "general": {
        "bg": "#FFFFFF", "poly_fill": "232,231,228,255", "poly_outline": "90,90,90,255",
        "line_mode": "hydro", "point_color": "227,66,52,255", "label_color": "60,60,60",
    },
    "hydro": {
        "bg": "#F5F9FC", "poly_fill": "224,237,246,255", "poly_outline": "110,140,170,255",
        "line_mode": "hydro", "line_width_boost": 1.25, "point_color": "30,80,170,255",
        "label_color": "20,60,120",
    },
    "transport": {
        "bg": "#FFFFFF", "poly_fill": "242,239,234,255", "poly_outline": "120,110,100,255",
        "line_mode": "transport", "point_color": "227,120,30,255", "label_color": "70,55,40",
    },
    "landuse": {
        "bg": "#FFFFFF", "poly_mode": "landuse", "poly_outline": "110,110,110,255",
        "line_mode": "hydro", "point_color": "200,60,40,255", "label_color": "60,60,60",
    },
    "admin": {
        "bg": "#FFFFFF", "poly_mode": "admin", "poly_outline": "90,90,90,255",
        "line_mode": "hydro", "point_color": "227,66,52,255", "label_color": "50,50,50",
    },
    "disaster": {
        "bg": "#FFFFFF", "poly_fill": "250,235,232,255", "poly_outline": "170,90,80,255",
        "line_mode": "hydro", "point_color": "200,30,30,255", "point_size": "6.5",
        "label_color": "110,25,20",
    },
    "dark": {
        "bg": "#1E2430", "poly_fill": "42,50,66,255", "poly_outline": "120,135,160,255",
        "line_mode": "hydro", "point_color": "255,120,80,255",
        "label_color": "230,235,240", "buffer_color": "30,35,45", "dark": True,
    },
}


# 国土调查常用土地利用配色（值=名称包含关键词，按序匹配先专后泛）
_LANDUSE_COLORS = [
    ("水田", "175,214,222"), ("旱地", "240,222,141"), ("旱田", "240,222,141"), ("耕地", "240,222,141"),
    ("园地", "245,158,113"),
    ("乔木林地", "56,140,60"), ("灌木林地", "96,168,90"), ("林地", "56,168,0"),
    ("草地", "165,215,125"), ("湿地", "127,180,201"),
    ("工业", "156,106,152"), ("采矿", "156,106,152"), ("物流仓储", "186,146,178"),
    ("城镇住宅", "214,81,108"), ("农村宅基地", "226,124,145"), ("居住", "214,81,108"),
    ("公共管理", "226,158,94"), ("商业", "240,182,110"), ("科教文卫", "240,200,140"),
    ("道路", "130,130,130"), ("交通", "130,130,130"), ("轨道交通", "100,100,100"),
    ("河流水面", "105,168,226"), ("湖泊水面", "118,180,236"), ("水库", "90,158,216"),
    ("坑塘", "140,196,240"), ("沟渠", "150,200,238"), ("水域", "105,168,226"),
    ("特殊", "178,102,175"), ("设施农用地", "226,205,173"), ("留白", "255,255,255"),
    ("其他土地", "247,247,202"), ("未利用", "220,220,210"),
]
# 行政区划色轮（面分类循环取色，相邻区分度优先）
_ADMIN_PALETTE = ["228,196,138", "168,208,141", "141,180,226", "224,158,158",
                  "186,158,216", "141,208,204", "230,186,141", "168,186,224"]


_BASEMAPS = {
    # key: (xyz 模板, 图层名)。全部为 WGS-84/EPSG:3857 无偏移源；高德系 GCJ-02 会错位 300-500m，禁止用于定位叠加。
    "esri":      ("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                  "卫星影像 (ESRI World Imagery)"),
    "esri_topo": ("https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
                  "地形底图 (ESRI World Topo)"),
    "osm":       ("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                  "街道底图 (OpenStreetMap)"),
}


def _fetch_basemap(key: str, rect_wgs, zoom: int = 0):
    """自取瓦片拼 GeoTIFF 底图（EPSG:3857）。绕开 QGIS 内置 XYZ 的 Qt 网络栈
    （本机 Qt 网络不通而 urllib 可达），且同步加载、磁盘缓存，layout 不再有异步空白问题。

    Args:
        rect_wgs: WGS-84 QgsRectangle。
        zoom: 0=按 bbox 宽度自动（目标约 2000px，z 限 10-16）。
    Returns: GeoTIFF 路径；失败 raise RuntimeError（显式报错，不出空白底图）。
    """
    import math, time
    from urllib.request import Request, urlopen
    from qgis.PyQt.QtGui import QImage, QPainter
    from qgis.PyQt.QtCore import Qt, QRect
    from osgeo import gdal, osr
    if key not in _BASEMAPS:
        raise RuntimeError(f"未知底图: {key}（可选 {', '.join(_BASEMAPS)}）")
    url_t, _name = _BASEMAPS[key]

    x0, x1 = rect_wgs.xMinimum(), rect_wgs.xMaximum()
    y0, y1 = rect_wgs.yMinimum(), rect_wgs.yMaximum()
    if zoom <= 0:
        zoom = max(10, min(16, int(math.log2(2000 * 360.0 / max(1e-9, (x1 - x0)) / 256))))
    n = 2 ** zoom
    tx0 = int((x0 + 180) / 360 * n); tx1 = int((x1 + 180) / 360 * n)
    ty0 = int((1 - math.asinh(math.tan(math.radians(y1))) / math.pi) / 2 * n)
    ty1 = int((1 - math.asinh(math.tan(math.radians(y0))) / math.pi) / 2 * n)
    ntiles = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
    if ntiles > 80:
        raise RuntimeError(f"底图瓦片数过多({ntiles})，请缩小范围")

    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "basemap_cache")
    os.makedirs(cache_dir, exist_ok=True)
    zl = math.floor(x0 * 1000), math.floor(y0 * 1000), math.floor(x1 * 1000), math.floor(y1 * 1000)
    tif = os.path.join(cache_dir, f"{key}_z{zoom}_{zl[0]}_{zl[1]}_{zl[2]}_{zl[3]}.tif")
    if os.path.exists(tif) and os.path.getsize(tif) > 0:
        return tif

    tiles = {}
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            u = url_t.format(z=zoom, x=tx, y=ty)
            data = None
            for att in range(3):
                try:
                    req = Request(u, headers={"User-Agent": "Mozilla/5.0 qgis-mcp-basemap"})
                    with urlopen(req, timeout=15) as resp:
                        data = resp.read()
                    break
                except Exception:
                    if att == 2:
                        raise RuntimeError(f"底图瓦片下载失败: {u}")
                    time.sleep(0.6)
            img = QImage.fromData(data)
            if img.isNull():
                raise RuntimeError(f"底图瓦片解码失败: {u}")
            tiles[(tx, ty)] = img

    tw, th = 256, 256
    W, H = (tx1 - tx0 + 1) * tw, (ty1 - ty0 + 1) * th
    canvas = QImage(W, H, QImage.Format_RGB32)
    canvas.fill(Qt.white)
    pt = QPainter(canvas)
    for (tx, ty), img in tiles.items():
        pt.drawImage(QRect((tx - tx0) * tw, (ty - ty0) * th, tw, th), img)
    pt.end()
    png = tif + ".tmp.png"
    if not canvas.save(png, "PNG"):
        raise RuntimeError("底图临时 PNG 写入失败")

    # 地理定位：EPSG:3857 世界坐标
    import math as _m
    def tile2m(xt, yt):
        return (xt / n * 2 * 20037508.342789244 - 20037508.342789244,
                20037508.342789244 - yt / n * 2 * 20037508.342789244)
    ulx, uly = tile2m(tx0, ty0)
    lrx, lry = tile2m(tx1 + 1, ty1 + 1)
    ds = gdal.Translate(tif, png,
                        options=gdal.TranslateOptions(format="GTiff",
                                                      outputSRS="EPSG:3857",
                                                      outputBounds=[ulx, uly, lrx, lry]))
    if ds is None:
        raise RuntimeError("gdal.Translate 失败")
    ds = None
    try:
        os.remove(png)
    except OSError:
        pass
    return tif


def _load_basemap_layer(key: str, rect_wgs, target_crs=None):
    """按 key+范围取底图并包装为 QgsRasterLayer。

    target_crs: 目标显示 CRS（QgsCoordinateReferenceSystem）。给出时用 gdal.Warp 把
    瓦片图重投影过去——layout 跨 CRS 渲染栅格在本机 3.44 上静默空白（MapSettings 正常），
    预先 warp 到同 CRS 是实测可靠路径。
    """
    from qgis.core import QgsRasterLayer
    tif = _fetch_basemap(key, rect_wgs)
    if target_crs is not None and target_crs.authid() != "EPSG:3857":
        from osgeo import gdal
        auth = target_crs.authid().replace(":", "_")
        out_tif = tif.replace(".tif", f"_{auth}.tif")
        if not (os.path.exists(out_tif) and os.path.getsize(out_tif) > 0):
            warped = gdal.Warp(out_tif, tif, dstSRS=target_crs.authid(),
                               resampleAlg="bilinear", format="GTiff")
            if warped is None:
                raise RuntimeError(f"底图重投影失败: {tif} -> {target_crs.authid()}")
            warped = None
        tif = out_tif
    lyr = QgsRasterLayer(tif, _BASEMAPS[key][1])
    return lyr if lyr.isValid() else None


def _composite_basemap(bm_tif, vec_layers, rect, crs, px_w, px_h, project):
    """矢量+栅格混合时 layout 会静默跳过栅格（3.44 实测）。
    改为：矢量用 MapSettings（成功路径）渲染透明底 → 与底图 numpy 叠合为单张 GeoTIFF，
    layout 只放这一层。返回合成 tif 路径。"""
    import numpy as np
    from qgis.core import QgsMapSettings, QgsMapRendererParallelJob
    from qgis.PyQt.QtCore import QSize, QEventLoop
    from qgis.PyQt.QtGui import QColor, QImage
    from osgeo import gdal, osr

    # 1) 底图裁剪+重采样到 rect/尺寸（纯 GDAL，无 PNG 中转）
    mem = gdal.Warp("", bm_tif, format="MEM",
                    outputBounds=[rect.xMinimum(), rect.yMinimum(),
                                  rect.xMaximum(), rect.yMaximum()],
                    width=px_w, height=px_h, dstSRS=crs.authid(),
                    resampleAlg="bilinear", multithread=True)
    if mem is None:
        raise RuntimeError("底图裁剪失败")
    base_arr = mem.ReadAsArray()  # (3,H,W) uint8
    mem = None

    # 2) 矢量组透明底渲染（含标注）
    ms = QgsMapSettings()
    ms.setLayers(list(reversed(vec_layers)))
    ms.setOutputSize(QSize(px_w, px_h))
    ms.setDestinationCrs(crs)
    ms.setExtent(rect)
    ms.setBackgroundColor(QColor(0, 0, 0, 0))
    ms.setFlag(QgsMapSettings.Flag.Antialiasing, True)
    ms.setFlag(QgsMapSettings.Flag.DrawLabeling, True)
    job = QgsMapRendererParallelJob(ms)
    loop = QEventLoop(); job.finished.connect(loop.quit)
    job.start(); loop.exec()
    vec_img = job.renderedImage()
    if vec_img.isNull():
        raise RuntimeError("矢量组预渲染失败")
    vec_arr = np.asarray(_PILImage.open(vec_png).convert("RGBA"))  # H,W,4
    os.remove(vec_png)

    # 3) numpy alpha 叠合: comp = vec*alpha + base*(1-alpha)
    base_hw = np.dstack([base_arr[i] for i in range(3)])  # H,W,3
    va = vec_arr[:, :, 3:4].astype(np.float32) / 255.0
    comp = (vec_arr[:, :, :3].astype(np.float32) * va +
            base_hw.astype(np.float32) * (1.0 - va)).astype(np.uint8)

    # 4) 写 4-band GTiff（RGB+alpha，保留抗锯齿边缘）
    comp_tif = os.path.join(os.path.dirname(bm_tif),
                            os.path.splitext(os.path.basename(bm_tif))[0] + "_comp.tif")
    drv = gdal.GetDriverByName("GTiff")
    out = drv.Create(comp_tif, px_w, px_h, 4, gdal.GDT_Byte,
                     options=["COMPRESS=DEFLATE"])
    gt = (rect.xMinimum(), (rect.xMaximum() - rect.xMinimum()) / px_w, 0,
          rect.yMaximum(), 0, -(rect.yMaximum() - rect.yMinimum()) / px_h)
    out.SetGeoTransform(gt)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(int(crs.authid().split(":")[1]))
    out.SetProjection(srs.ExportToWkt())
    out.GetRasterBand(1).WriteArray(comp[:, :, 0])
    out.GetRasterBand(2).WriteArray(comp[:, :, 1])
    out.GetRasterBand(3).WriteArray(comp[:, :, 2])
    out.GetRasterBand(4).WriteArray(np.full(comp.shape[:2], 255, np.uint8))  # 压平图不透明；RGB 已含混合
    for b in range(4):
        out.GetRasterBand(b + 1).SetColorInterpretation(
            [gdal.GCI_RedBand, gdal.GCI_GreenBand, gdal.GCI_BlueBand, gdal.GCI_AlphaBand][b])
    out = None
    return comp_tif


def _resolve_preset(preset: str, paths: list[str]) -> str:
    """显式给 preset 用显式值；general 时按文件名语义自动升级 hydro/transport。"""
    if preset and preset != "general":
        return preset if preset in _PRESETS else "general"
    import re as _re
    for pth in paths or []:
        base = os.path.basename(str(pth)).lower()
        if _re.search(r"landuse|land_use|dltb|三调|地类|用地图", base):
            return "landuse"
        if _re.search(r"disaster|灾害|风险|滑坡|泥石流|flood", base):
            return "disaster"
        if _re.search(r"river|water|hydro|stream|水|河|江", base):
            return "hydro"
        if _re.search(r"road|rail|highway|street|路|道|铁", base):
            return "transport"
        if _re.search(r"admin|region|county|区划|行政区|县界|乡镇", base):
            return "admin"
    return "general"


def _north_arrow_png(px=360):
    """NorthArrow_02 预渲染为正方形 PNG（SVG <text>N 依赖字体，QgsSvgCache 渲染会掉字，
    直渲 QSvgRenderer 已验证不掉）。返回 PNG 路径，失败返回 None。"""
    try:
        from qgis.core import QgsApplication
        svg = os.path.join(QgsApplication.prefixPath(), "svg", "arrows", "NorthArrow_02.svg")
        if not os.path.exists(svg):
            return None
        from qgis.PyQt.QtSvg import QSvgRenderer
        from qgis.PyQt.QtGui import QImage, QPainter
        from qgis.PyQt.QtCore import QRectF
        img = QImage(px, px, QImage.Format_ARGB32)
        img.fill(0x00000000)  # 透明底
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        # viewBox 61x96.62 高瘦 → 等比居中放进正方形
        w = int(px * 61.0 / 96.62)
        QSvgRenderer(svg).render(p, QRectF((px - w) // 2, 0, w, px))
        p.end()
        out = os.path.join(os.environ.get("TEMP", "/tmp"), "qgis_mcp_north_arrow.png")
        img.save(out, "PNG")
        return out
    except Exception:
        return None


@mcp.tool()
def qgis_compose(
    data_paths: list[str],
    out_path: str,
    title: str = "",
    qml_paths: list[str] | None = None,
    bbox: list[float] | None = None,
    dpi: int = 150,
    background: str = "#FFFFFF",
    label_field: str = "",
    legend_title: str = "图例",
    preset: str = "general",
    focus: str = "",
    basemap: str = "",
    label_fields: list[str] | None = None,
    legend_exclude: list[str] | None = None,
    attribution: str = "auto",
) -> str:
    """标准版式成图（专题地图用）：地图 + 图名 + 图例 + 比例尺 + 指北针，A4 横版 PNG。

    与 qgis_render 的区别：render 是快照式无图例；compose 是标准地图版式。
    分级设色/分类符号等专题图必须用 compose（图例是专题图的硬依赖）。

    Args:
        data_paths: 数据绝对路径列表（shp/gpkg/geojson/tif…，顺序=绘制顺序，先画的在下）。
        out_path: 输出 PNG 绝对路径，必须位于 out\\ 目录下。
        title: 图名（图廓上方）。
        qml_paths: 可选，与 data_paths 一一对应的 QML 样式；不给则自动配色。
        bbox: 可选 [xmin,ymin,xmax,ymax]（数据坐标系）；不给则自动全图+5%边。
        dpi: 导出 DPI（150 屏显 / 300 印刷）。
        background: 背景色。
        label_field: 可选，标注字段（线层自动沿线弯曲标注）。
        label_fields: 可选，与 data_paths 一一对应的标注字段列表（空串=不标），优先于 label_field。
        legend_exclude: 可选，路径子串列表——命中的图层从图例中剔除（底图/地形栅格等不入图例）。
        legend_title: 图例标题，默认"图例"。
        preset: 符号预设 general/hydro/transport/landuse/admin/disaster/dark；general 时按文件名语义自动判断。
        focus: 可选，聚焦图层——传图层名或路径子串（如 "disaster"），取该图层范围加 15% 边做显示范围。
            专题图焦点远小于整体数据时用（如灾害图），比例尺随焦点自动变小。
        basemap: 可选，XYZ 瓦片底图垫底："esri"（卫星影像，推荐）/ "esri_topo" / "osm"。
            底图不进图例。高德系瓦片为 GCJ-02 偏移坐标，与 WGS-84 数据叠加错位 300-500m，故不提供。
    """
    preset = _resolve_preset(preset, data_paths)
    _init_qgis()
    from qgis.core import (
        QgsApplication, QgsProject, QgsPrintLayout, QgsLayoutItemMap,
        QgsLayoutItemLegend, QgsLayoutItemScaleBar, QgsLayoutItemPicture,
        QgsLayoutItemLabel, QgsLayoutPoint, QgsLayoutSize, QgsLayoutExporter,
        QgsUnitTypes, QgsRectangle, QgsCoordinateReferenceSystem,
        QgsCoordinateTransform, QgsLegendStyle,
    )
    from qgis.PyQt.QtGui import QColor, QFont

    out_path = _check_out(out_path)
    project = QgsProject.instance()
    project.clear()

    layers = []
    crs_notes = []
    for i, p in enumerate(data_paths):
        lyr, _cn = _load_layer(p, _display_name(p))
        if _cn:
            crs_notes.append(f"{os.path.basename(p)}: {_cn}")
        qml = qml_paths[i] if qml_paths and i < len(qml_paths) else None
        _style_layer(lyr, qml, preset)
        _pr = _PRESETS.get(preset, _PRESETS["general"])
        _lf = (label_fields[i] if label_fields and i < len(label_fields) else "") or label_field
        _apply_labeling(lyr, _lf, _pr.get("label_color", "20,20,20"), _pr.get("buffer_color", "255,255,255"))
        project.addMapLayer(lyr)
        layers.append(lyr)

    # 数据范围（数据坐标系）：显式 bbox > focus 聚焦 > 全图
    if bbox:
        rect = QgsRectangle(*bbox)
    elif focus:
        key = focus.lower()
        hit = [l for l in layers
               if key in (l.name() or "").lower() or key in (l.source() or "").lower()]
        if hit:
            rect = hit[0].extent()
            for l in hit[1:]:
                rect.combineExtentWith(l.extent())
            rect.grow(0.15 * max(rect.width(), rect.height()))
        else:
            rect = layers[0].extent()
            for l in layers[1:]:
                rect.combineExtentWith(l.extent())
            rect.grow(0.05 * max(rect.width(), rect.height()))  # focus 未命中退回全图
    else:
        rect = layers[0].extent()
        for l in layers[1:]:
            rect.combineExtentWith(l.extent())
        rect.grow(0.05 * max(rect.width(), rect.height()))

    # 比例尺要真实距离：度坐标系转 UTM；已是投影坐标系直接用
    src_crs = layers[-1].crs() if layers else QgsCoordinateReferenceSystem("EPSG:4326")
    crs = src_crs
    if crs.mapUnits() == QgsUnitTypes.DistanceDegrees:
        zone = int((rect.center().x() + 180) / 6) + 1
        crs = QgsCoordinateReferenceSystem(f"EPSG:{32600 + zone}")
        rect = QgsCoordinateTransform(src_crs, crs, project).transformBoundingBox(rect)
    project.setCrs(crs)  # 必须设置：layout 跨 CRS 渲染栅格依赖 project transform context，缺失则静默空白

    # 底图（可选）：先定 extent 再拉瓦片。矢量+栅格混合时 layout 渲染会静默跳过栅格
    # （3.44 实测），故走合成路径：矢量 MapSettings 预渲染透明底 → 与影像叠成单张 tif，
    # layout 只放合成层；矢量层留在 project 供图例。
    _map_layers = list(layers)
    bm = None
    if basemap:
        try:
            crs_wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
            rect_wgs = QgsCoordinateTransform(crs, crs_wgs84, project).transformBoundingBox(rect)
            bm = _load_basemap_layer(basemap, rect_wgs, target_crs=crs)
            if bm is not None:
                # 矢量面半透明：不透明面填充会把影像盖死。
                # 覆盖度分级：盖住整个显示范围的大面（市界/流域等"背景板"）→ 0.15 淡色调；
                # 局部面（影响区等专题要素）→ 0.5 半透明
                from qgis.core import QgsVectorLayer, QgsWkbTypes
                for _v in layers:
                    if not isinstance(_v, QgsVectorLayer) or _v.geometryType() != QgsWkbTypes.PolygonGeometry:
                        continue
                    _rnd = _v.renderer()
                    if _rnd is None:
                        continue
                    try:
                        _ext = _v.extent()
                        if _v.crs().authid() != crs.authid():
                            _ext = QgsCoordinateTransform(_v.crs(), crs, project).transformBoundingBox(_ext)
                        _inter = _ext.intersect(rect)
                        _cov = (_inter.width() * _inter.height() /
                                max(1e-9, rect.width() * rect.height())) if not _inter.isEmpty() else 0.0
                    except Exception:
                        _cov = 0.0
                    if _cov > 0.85:
                        # 全覆盖背景板（市界/流域）：卫星模式下只留边界线，填充全透，
                        # 两层 15% 叠加也会把影像洗成泛白
                        from qgis.PyQt.QtCore import Qt as _Qt
                        _is_water = any(k in (_v.name() + os.path.basename(_v.source())).lower()
                                        for k in ("water", "river", "湖", "库", "水"))
                        def _thicken(sym):
                            for _sl in sym.symbolLayers():
                                _sl.setBrushStyle(_Qt.BrushStyle.NoBrush)
                                if hasattr(_sl, "setStrokeColor"):
                                    # 面符号层：边线走 stroke API
                                    if _is_water:
                                        try:
                                            _sl.setStrokeColor(QColor(70, 130, 180))
                                        except Exception:
                                            pass
                                    try:
                                        _w = _sl.strokeWidth()
                                        _sl.setStrokeWidth(_w * (1.2 if _is_water else 2) + 0.2)
                                    except Exception:
                                        pass
                                elif hasattr(_sl, "setWidth"):
                                    try:
                                        _sl.setWidth(_sl.width() * (1.2 if _is_water else 2) + 0.2)
                                    except Exception:
                                        pass
                        try:
                            _s = _rnd.symbol()
                            if _s:
                                _thicken(_s)
                        except Exception:
                            pass
                        if hasattr(_rnd, "categories"):
                            for _c in _rnd.categories():
                                if _c.symbol():
                                    _thicken(_c.symbol())
                    else:
                        # 专题面（影响区等）：同样只留边界——半透明填充也会压住
                        # 底图纹理，区域感由影像+边线表达
                        try:
                            _s = _rnd.symbol()
                            if _s:
                                for _sl in _s.symbolLayers():
                                    _sl.setBrushStyle(_Qt.BrushStyle.NoBrush)
                        except Exception:
                            pass
                        if hasattr(_rnd, "categories"):
                            for _c in _rnd.categories():
                                if _c.symbol():
                                    for _sl in _c.symbol().symbolLayers():
                                        _sl.setBrushStyle(_Qt.BrushStyle.NoBrush)
                px_w = int(212 / 25.4 * dpi)
                px_h = int(168 / 25.4 * dpi)
                comp_tif = _composite_basemap(bm.source(), layers, rect, crs, px_w, px_h, project)
                from qgis.core import QgsRasterLayer as _QRL
                comp = _QRL(comp_tif, "底图 (合成)")
                if not comp.isValid():
                    return json.dumps({"ok": False, "error": f"合成底图加载失败: {comp_tif}"}, ensure_ascii=False)
                project.addMapLayer(comp)
                _map_layers = [comp]
        except Exception as e:
            return json.dumps({"ok": False, "error": f"basemap 失败: {e}"}, ensure_ascii=False)

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("compose")
    # 显式 A4 横版：所有元素坐标按 297x210 设计，不依赖默认朝向
    from qgis.core import QgsLayoutItemPage
    layout.pageCollection().page(0).setPageSize("A4", QgsLayoutItemPage.Landscape)


    # 图名 + 元信息副标（坐标系/制图日期）
    if title:
        lab = QgsLayoutItemLabel(layout)
        lab.setText(title)
        lab.setFont(QFont("Microsoft YaHei", 16, QFont.Bold))
        lab.setFontColor(QColor(10, 10, 10))
        layout.addLayoutItem(lab)
        lab.attemptMove(QgsLayoutPoint(8, 3, QgsUnitTypes.LayoutMillimeters))
        lab.attemptResize(QgsLayoutSize(281, 11, QgsUnitTypes.LayoutMillimeters))
        import datetime as _dt
        sub = QgsLayoutItemLabel(layout)
        sub.setText(f"数据坐标系 {src_crs.authid()} · 显示投影 {crs.authid()} · 制图 {_dt.date.today().isoformat()}")
        sub.setFont(QFont("Microsoft YaHei", 8))
        sub.setFontColor(QColor(110, 110, 110))
        layout.addLayoutItem(sub)
        sub.attemptMove(QgsLayoutPoint(8, 14, QgsUnitTypes.LayoutMillimeters))
        sub.attemptResize(QgsLayoutSize(281, 6, QgsUnitTypes.LayoutMillimeters))

    # 数据署名页脚（右下角图外，y=196 与左下比例尺同行）：auto 模式自动收集
    # GeoJSON _meta.attribution（当前仅 OSM/ODbL），"none" 显式关闭。
    if attribution != "none":
        _attrs = []
        if attribution != "auto":
            _attrs.append(attribution)
        else:
            for _p in data_paths:
                try:
                    with open(_p, encoding="utf-8") as _f:
                        _a = (json.load(_f).get("_meta") or {}).get("attribution")
                    if _a and _a not in _attrs:
                        _attrs.append(_a)
                except Exception:
                    pass
        if _attrs:
            _foot = QgsLayoutItemLabel(layout)
            _foot.setText(" \u00b7 ".join(_attrs))
            _foot.setFont(QFont("Microsoft YaHei", 7))
            _foot.setFontColor(QColor(130, 130, 130))
            layout.addLayoutItem(_foot)
            _foot.attemptMove(QgsLayoutPoint(160, 196, QgsUnitTypes.LayoutMillimeters))
            _foot.attemptResize(QgsLayoutSize(129, 6, QgsUnitTypes.LayoutMillimeters))

    # 外图廓（国标双图廓外线）：必须在 map 之前 add
    from qgis.core import QgsLayoutItemShape, QgsLayoutMeasurement
    from qgis.PyQt.QtGui import QBrush
    outer = QgsLayoutItemShape(layout)
    outer.setShapeType(QgsLayoutItemShape.Rectangle)
    outer.setBrush(QBrush())  # 空心
    outer.setFrameEnabled(True)
    outer.setFrameStrokeColor(QColor(50, 50, 50))
    outer.setFrameStrokeWidth(QgsLayoutMeasurement(0.25, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(outer)
    outer.attemptMove(QgsLayoutPoint(4, 18, QgsUnitTypes.LayoutMillimeters))
    outer.attemptResize(QgsLayoutSize(220, 176, QgsUnitTypes.LayoutMillimeters))

    # 主图（左，212×168mm）
    m = QgsLayoutItemMap(layout)
    # 顺序坑(2026-11-22)：setRect 必须放在 addLayoutItem+attemptResize，否则尺寸被布局
    # 管理覆盖，map 竖向失控铺到页底(实测 22→210mm)，比例尺被压在图下
    layout.addLayoutItem(m)
    m.attemptMove(QgsLayoutPoint(8, 22, QgsUnitTypes.LayoutMillimeters))
    m.attemptResize(QgsLayoutSize(212, 168, QgsUnitTypes.LayoutMillimeters))
    # layout 图层顺序同 MapSettings：开头在最上
    m.setCrs(crs)          # 先定 CRS 再图层/范围（顺序敏感）
    m.setLayers(list(reversed(_map_layers)))
    m.setExtent(rect)
    # setExtent 会按 extent 纵横比自动改 rect（实测 212x168 被撑成 208x228 铺到页底），
    # 必须二次锁尺寸；extent 纵横比与 212:168 不符时 QGIS 用 zoomContent 居中补边
    m.attemptResize(QgsLayoutSize(212, 168, QgsUnitTypes.LayoutMillimeters))
    m.setBackgroundColor(QColor(background))
    m.setFrameEnabled(True)
    m.invalidateCache()    # setLayers 后文档要求 refresh；含栅格时缓存不失效会出空白
    m.refresh()

    # 图例（右栏）
    legend = QgsLayoutItemLegend(layout)
    legend.setTitle(legend_title)
    legend.setLinkedMap(m)
    legend.setAutoUpdateModel(True)
    _legend_excl = list(legend_exclude or [])
    if bm is not None:
        _legend_excl.append("comp.tif")
    if _legend_excl:
        # 图例剔除：冻结模型快照后删命中节点（底图/地形栅格等不入图例）
        legend.setAutoUpdateModel(False)
        _root = legend.model().rootGroup()
        for _lt in list(_root.findLayers()):
            _src = ((_lt.layer().source() if _lt.layer() else "") or "")
            _nm = (_lt.name() or "")
            if any(_k in _src or _k in _nm for _k in _legend_excl):
                _root.removeChildNode(_lt)
                continue
            # 语义化图例名（文件名 -> 制图名）
            _rename = (("contour", "等高线 (50 m)"), ("town", "乡镇 (居民点)"),
                       ("vill", "村庄"), ("river", "河流"), ("road", "道路"),
                       ("disaster_point", "灾害点"), ("disaster_area", "灾害区"))
            for _k, _v in _rename:
                if _k in _src or _k in _nm:
                    _lt.setName(_v)
                    break
    legend.setStyleFont(QgsLegendStyle.Title, QFont("Microsoft YaHei", 11, QFont.Bold))
    legend.setStyleFont(QgsLegendStyle.Subgroup, QFont("Microsoft YaHei", 9))
    legend.setStyleFont(QgsLegendStyle.SymbolLabel, QFont("Microsoft YaHei", 9))
    legend.setFrameEnabled(True)
    legend.setBackgroundEnabled(False)
    legend.setResizeToContents(True)
    layout.addLayoutItem(legend)
    legend.attemptMove(QgsLayoutPoint(230, 20, QgsUnitTypes.LayoutMillimeters))

    # 比例尺（图下方，km，整刻度自动分段）
    sb = QgsLayoutItemScaleBar(layout)
    sb.setStyle("Plain")  # 细线刻度款，比 Single Box 黑块低调不抢戏
    sb.setLinkedMap(m)
    sb.applyDefaultSize()
    # 总长定标 60mm：scale_denom 下反推 ups*segments，避免比例尺比主图还长（2026-11-22 事故：40km≈234mm）
    scale_denom = rect.width() / (212 / 1000.0)
    _target_units_m = 60.0 / 1000.0 * scale_denom  # 60mm 对应的地面米数
    _best = None
    for _nseg in (3, 4, 5, 6):
        for _ups in (0.5, 1, 2, 2.5, 5, 10, 20, 50):
            _u = _ups * 1000.0 * _nseg
            _err = abs(_u - _target_units_m) / _target_units_m
            if _best is None or _err < _best[0]:
                _best = (_err, _ups, _nseg)
    _err, ups, _nseg = _best
    sb.setUnits(QgsUnitTypes.DistanceKilometers)
    sb.setUnitLabel("km")
    sb.setUnitsPerSegment(ups)
    sb.setNumberOfSegments(_nseg)
    sb.setNumberOfSegmentsLeft(0)
    sb.setFont(QFont("Microsoft YaHei", 7))
    layout.addLayoutItem(sb)
    sb.attemptMove(QgsLayoutPoint(8, 196, QgsUnitTypes.LayoutMillimeters))

    # 指北针（图廓内右下角，SVG 内置）
    na = QgsLayoutItemPicture(layout)
    na_png = _north_arrow_png()
    na.setPicturePath(na_png or QgsApplication.prefixPath() + "/svg/arrows/NorthArrow_02.svg")
    na.setLinkedMap(m)
    layout.addLayoutItem(na)
    na.attemptMove(QgsLayoutPoint(200, 168, QgsUnitTypes.LayoutMillimeters))
    na.attemptResize(QgsLayoutSize(14, 14, QgsUnitTypes.LayoutMillimeters))

    # 公里格网（国标方里网）：UTM 坐标系下按图宽自适应整公里间隔，四边注记
    from qgis.PyQt.QtGui import QPen
    from qgis.core import QgsLayoutItemMapGrid
    grid = m.grid()
    grid.setCrs(crs)
    grid.setStyle(QgsLayoutItemMapGrid.Cross)
    grid.setIntervalX(_nice_step(rect.width() / 8.0))
    grid.setIntervalY(_nice_step(rect.height() / 8.0))
    grid.setAnnotationEnabled(True)
    grid.setAnnotationFormat(QgsLayoutItemMapGrid.CustomFormat)
    grid.setAnnotationExpression("round(@grid_number / 1000)")
    for _side in (QgsLayoutItemMapGrid.Left, QgsLayoutItemMapGrid.Right,
                  QgsLayoutItemMapGrid.Top, QgsLayoutItemMapGrid.Bottom):
        grid.setAnnotationPosition(QgsLayoutItemMapGrid.OutsideMapFrame, _side)
        grid.setAnnotationDirection(QgsLayoutItemMapGrid.Horizontal
                                    if _side in (QgsLayoutItemMapGrid.Top, QgsLayoutItemMapGrid.Bottom)
                                    else QgsLayoutItemMapGrid.VerticalDescending, _side)
    _gfont = QFont("Arial", 7)
    _gfont.setPointSizeF(6.5)
    grid.setAnnotationFont(_gfont)
    grid.setAnnotationFrameDistance(1.0)
    grid.setFrameStyle(QgsLayoutItemMapGrid.Zebra)  # 不用 Zebra 黑白框，改 InteriorTicks 更接近国标
    grid.setFrameStyle(QgsLayoutItemMapGrid.InteriorTicks)
    grid.setFrameWidth(2.0)
    grid.setFramePenColor(QColor(90, 90, 90))
    grid.setFrameFillColor1(QColor(90, 90, 90))
    grid.setFrameFillColor2(QColor(220, 220, 220))
    grid.setGridLineColor(QColor(160, 160, 160, 120))
    grid.setGridLineWidth(0.15)
    m.update()

    # 双图廓（国标 GB/T 20257）：内图廓=map frame 1.0mm 深灰；外图廓=外扩4mm 细0.25mm
    # 实测(2026-11-22)：空brush shape 无论先后add都不遮挡地图（旧probe污染结论作废）
    m.setFrameEnabled(True)
    m.setFrameStrokeColor(QColor(50, 50, 50))
    m.setFrameStrokeWidth(QgsLayoutMeasurement(1.0, QgsUnitTypes.LayoutMillimeters))

    exporter = QgsLayoutExporter(layout)
    if out_path.lower().endswith(".pdf"):
        from qgis.core import Qgis as _Qgis
        ps = QgsLayoutExporter.PdfExportSettings()
        ps.dpi = dpi
        # 文字保留为真实文本(可搜索/复制/文字层QA)；转轮廓会让5000+字形path撑爆PDF(22MB, 2026-11-23)
        ps.textRenderFormat = _Qgis.TextRenderFormat.AlwaysText
        # 文件名含 _raster 时整页栅格化：喀斯特等高线矢量内容流可达26MB(2026-11-23实测)，
        # 手机传阅用栅格版(2-4MB)，打印/编辑用矢量版
        ps.rasterizeWholeImage = "_raster" in os.path.basename(out_path).lower()
        result = exporter.exportToPdf(out_path, ps)
    else:
        iset = QgsLayoutExporter.ImageExportSettings()
        iset.dpi = dpi
        result = exporter.exportToImage(out_path, iset)
    if result != QgsLayoutExporter.ExportResult.Success or not os.path.exists(out_path):
        raise RuntimeError(f"布局导出失败: code={result}")

    scale_denom = rect.width() / (212 / 1000.0)
    r = {
        "ok": True, "out": out_path, "dpi": dpi, "preset": preset,
        "layers": [l.name() for l in layers],
        "display_crs": crs.authid(),
        "extent": [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()],
        "approx_scale": f"1:{scale_denom:,.0f}",
    }
    if crs_notes:
        r["crs_notes"] = crs_notes
    return json.dumps(r, ensure_ascii=False)


@mcp.tool()
def qgis_batch_render(plan_json: str) -> str:
    """批量出图：一次提交多张图的配置，逐张渲染（每张独立，失败不中断整体）。

    Args:
        plan_json: JSON 数组字符串，每项是 qgis_render 的参数对象
            （data_paths/out_path 必填，其余可选），如
            '[{"data_paths":["D:/x/a.shp"],"out_path":"out/a.png","title":"A"},
              {"data_paths":["D:/x/b.tif"],"out_path":"out/b.png"}]'
    """
    plans = json.loads(plan_json)
    if not isinstance(plans, list):
        raise ValueError("plan_json 必须是 JSON 数组")
    results = []
    for i, item in enumerate(plans):
        try:
            r = json.loads(qgis_render(**item))
        except Exception as e:
            results.append({"index": i, "ok": False, "error": str(e)[:200]})
            continue
        results.append({"index": i, **r})
    return json.dumps(results, ensure_ascii=False, indent=1)


@mcp.tool()
def qgis_amap(action: str, query: str = "", city: str = "", lon: float = 0.0,
              lat: float = 0.0, out_path: str = "", page_size: int = 20) -> str:
    """高德地图数据查询（国内地址/POI/天气），Key 已内置配置。

    坐标注意：高德返回 GCJ-02（火星坐标），与 OSM/WGS84 叠加有数百米偏移，
    返回值中的 crs_note 有声明。做标注参考层没问题，别当精确底图。

    Args:
        action: geocode(地址→坐标) / regeo(坐标→地址) / poi(关键字搜POI,
            存 GeoJSON 需给 out_path) / district(行政区划) / weather(天气,
            需 adcode，可先用 district 查)
        query: 地址/关键字/adcode（按 action 语义）
        city: 可选，限定城市名或 adcode
        lon/lat: regeo 用的坐标（GCJ-02）
        out_path: 仅 poi 用，GeoJSON 输出路径（须在 out 目录 下），不给则只返回列表
        page_size: poi 每页条数（默认 20，上限 25）
    """
    import amap_api
    if action == "geocode":
        r = amap_api.geocode(query, city=city)
        return json.dumps({"ok": r is not None, "result": r}, ensure_ascii=False)
    if action == "regeo":
        r = amap_api.regeo(lon, lat)
        return json.dumps({"ok": True, "result": r}, ensure_ascii=False)
    if action == "poi":
        if out_path:
            out_path = _check_out(out_path)
            r = amap_api.poi_save(query, out_path, city=city, page_size=min(page_size, 25))
            return json.dumps(r, ensure_ascii=False)
        pois = amap_api.poi(query, city=city, page_size=min(page_size, 25))
        return json.dumps({"ok": True, "count": len(pois),
                           "pois": pois, "attribution": amap_api.ATTRIBUTION,
                           "crs_note": amap_api.CRS_NOTE}, ensure_ascii=False)
    if action == "district":
        r = amap_api.district(keywords=query, adcode=city)
        return json.dumps({"ok": r is not None, "result": r}, ensure_ascii=False)
    if action == "weather":
        code = query
        if not code and city:  # 允许 city 传 adcode
            code = city
        r = amap_api.weather(code)
        return json.dumps({"ok": True, "result": r}, ensure_ascii=False)
    raise ValueError(f"未知 action: {action}（可用 geocode/regeo/poi/district/weather）")


@mcp.tool()
def qgis_fetch_osm(bbox: list[float], kinds: list[str], out_path: str) -> str:
    """从 OpenStreetMap 抓取 POI/要素，存为 GeoJSON (WGS84) 供出图。

    数据源：Overpass API（镜像自动降级：mail.ru → osm.ch → overpass-api.de）。
    免 key、免注册。多 kind 自动拆分成多个文件（QGIS 混合几何只渲一种类型）。

    Args:
        bbox: [南, 西, 北, 东] 经纬度范围（WGS84 度），如广州越秀 [23.10,113.25,23.16,113.33]。
        kinds: 要素类型列表，可选值：
            hospital/clinic/pharmacy（医疗）、school/kindergarten/university（教育）、
            gov/police（政务）、market/supermarket（商业）、park/water/river（绿地水系）、
            road（主干道）、building（建筑）。
        out_path: 输出 .geojson 绝对路径，必须位于 out\\ 目录下；
            多 kind 时自动写成 <stem>_<kind>.geojson。
    """
    from osm_fetch import save
    out_path = _check_out(out_path)
    r = save(bbox, kinds, out_path)
    return json.dumps(r, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    # stdio 传输；NO_PROXY 由启动 bat 注入（httpx 崩溃坑，见 cad-mcp）
    mcp.run(transport="stdio")
