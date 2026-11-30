# -*- coding: utf-8 -*-
"""OSM POI/要素抓取 — Overpass 镜像降级链，输出 GeoJSON (WGS84, EPSG:4326)。

镜像实测（2026-11-28，本机网络）：
- maps.mail.ru      直连可用，数据新鲜（timestamp 正常）→ 首选
- overpass.osm.ch   直连可用（瑞士镜像）→ 次选
- overpass-api.de   nginx WAF 406，换 UA/代理均无效 → 仅末位保留
- overpass.kumi.systems  本机直连超时 → 移出列表

产出可直接喂 qgis_render / qgis_compose（GeoJSON 原生支持）。
坐标系说明：OSM 原生 WGS84，无 GCJ-02 偏移问题；渲染国标图幅如需 CGCS2000
属高斯投影变换，由 QGIS 侧处理，本模块不做坐标转换。
"""
import json
import os
import time
import urllib.request
import urllib.parse

# ODbL 署名：衍生数据再分发时必须携带（README「数据许可」节）。
# 写入每个 GeoJSON 的 _meta 和 save() 返回值，qgis_compose 自动收集入图。
ATTRIBUTION = "\u00a9 OpenStreetMap contributors"

# kind → (overpass 过滤器, 几何模式)。center=取代表点，geom=保留完整几何
PRESETS = {
    "hospital":     ('["amenity"="hospital"]', "center"),
    "clinic":       ('["amenity"="clinic"]', "center"),
    "pharmacy":     ('["amenity"="pharmacy"]', "center"),
    "school":       ('["amenity"="school"]', "center"),
    "kindergarten": ('["amenity"="kindergarten"]', "center"),
    "university":   ('["amenity"="university"]', "center"),
    "gov":          ('["office"="government"]', "center"),
    "police":       ('["amenity"="police"]', "center"),
    "market":       ('["amenity"="marketplace"]', "center"),
    "supermarket":  ('["shop"="supermarket"]', "center"),
    "park":         ('["leisure"="park"]', "geom"),
    "water":        ('["natural"="water"]', "geom"),
    "river":        ('["waterway"="riverbank"]', "geom"),
    "road":         ('["highway"~"primary|secondary|trunk"]', "geom"),
    "building":     ('["building"]', "geom"),
}

MIRRORS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]


def build_query(bbox: list[float], kinds: list[str], timeout: int = 25) -> str:
    """bbox=[s,w,n,e]（Overpass 顺序），kinds 是 PRESETS 的键。

    校验失败抛 ValueError，且能识别最常见的错误——按 GeoJSON 惯例传了
    [minLon,minLat,maxLon,maxLat]，报错里直接给出纠正后的顺序。
    """
    s, w, n, e = bbox
    bad = None
    if not (-90 <= s <= 90 and -90 <= n <= 90):
        # 纬度位出现 |值|>90：极可能是 GeoJSON 顺序（lon 在前）
        if -90 <= w <= 90 and -90 <= e <= 90:
            bad = (f"bbox 数值超出纬度范围（s={s}, n={e} 疑似经度）。"
                   f"本接口要求 Overpass 顺序 [南,西,北,东]=[lat_min,lon_min,lat_max,lon_max]；"
                   f"你若按 GeoJSON 惯例 [minLon,minLat,maxLon,maxLat]，应改为 "
                   f"[{w},{s},{e},{n}]。")
        else:
            bad = f"bbox 非法：纬度 s={s}, n={n} 超出 ±90。"
    elif not (s < n and w < e):
        bad = (f"bbox 需满足 南<北 且 西<东，收到 [s={s},w={w},n={n},e={e}]。"
               f"顺序为 [南,西,北,东]（WGS84 度）。")
    elif not (-180 <= w <= 180 and -180 <= e <= 180):
        bad = f"bbox 经度越界：w={w}, e={e}。"
    if bad:
        raise ValueError(bad)
    b = f"({s},{w},{n},{e})"
    parts = []
    for k in kinds:
        if k not in PRESETS:
            raise ValueError(f"未知 kind: {k}（可选: {', '.join(PRESETS)}）")
        flt, mode = PRESETS[k]
        tail = "out geom" if mode == "geom" else "out center"
        parts.append(f'node{flt}{b};way{flt}{b};{tail};')
    return f"[out:json][timeout:{timeout}];" + "".join(parts)


def _post(url: str, ql: str, http_timeout: float = 45) -> dict:
    data = urllib.parse.urlencode({"data": ql}).encode()
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": "qgis-mcp/1.1 (OSM fetch; contact: local user)",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=http_timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _match_kind(tags: dict, kinds: list[str]) -> str:
    """按 preset 过滤器的键值判断该要素属于哪个 kind；都不匹配给空串。"""
    for k in kinds:
        flt = PRESETS[k][0]
        import re as _re
        m = _re.match(r'\["([^"]+)"="([^"]+)"\]$', flt)
        if m and tags.get(m.group(1)) == m.group(2):
            return k
        m2 = _re.match(r'\["([^"]+)"~"([^"]+)"\]$', flt)
        if m2 and _re.fullmatch(m2.group(2), tags.get(m2.group(1), "")):
            return k
    return kinds[0] if kinds else ""


def _way_geometry(el: dict):
    """way 的 geom 数组 → LineString / Polygon（闭合时）。"""
    g = el.get("geometry") or []
    pts = [[p["lon"], p["lat"]] for p in g if p.get("lon") is not None]
    if len(pts) < 2:
        return None
    if el.get("type") == "way" and len(pts) >= 4 and pts[0] == pts[-1]:
        return {"type": "Polygon", "coordinates": [pts]}
    return {"type": "LineString", "coordinates": pts}


def fetch_geojson(bbox: list[float], kinds: list[str], timeout: int = 25,
                  http_timeout: float = 45) -> tuple[dict, str]:
    """返回 (FeatureCollection, 实际使用的镜像)。逐镜像降级，全挂抛 RuntimeError。"""
    ql = build_query(bbox, kinds, timeout)
    errors = []
    for url in MIRRORS:
        try:
            t0 = time.time()
            raw = _post(url, ql, http_timeout)
            dt = time.time() - t0
            feats = []
            for el in raw.get("elements", []):
                tags = el.get("tags", {}) or {}
                props = dict(tags)
                props["_osm_type"] = el.get("type")
                props["_osm_id"] = el.get("id")
                props["_kind"] = _match_kind(tags, kinds)
                if el.get("lat") is not None:
                    geom = {"type": "Point", "coordinates": [el["lat"] and el["lon"], el["lat"]]}
                    geom["coordinates"] = [el["lon"], el["lat"]]
                elif el.get("center"):
                    c = el["center"]
                    geom = {"type": "Point", "coordinates": [c["lon"], c["lat"]]}
                else:
                    geom = _way_geometry(el)
                    if geom is None:
                        continue
                feats.append({"type": "Feature", "properties": props, "geometry": geom})
            fc = {"type": "FeatureCollection", "features": feats,
                  "_meta": {"source": url, "bbox": bbox, "kinds": kinds,
                            "elapsed_s": round(dt, 1),
                            "osm_timestamp": raw.get("osm3s", {}).get("timestamp_osm_base", ""),
                            "attribution": ATTRIBUTION}}
            return fc, url
        except Exception as e:  # 网络/解析失败 → 下一个镜像
            errors.append(f"{url}: {type(e).__name__} {str(e)[:120]}")
            continue
    raise RuntimeError("全部镜像失败:\n" + "\n".join(errors))


def save(bbox: list[float], kinds: list[str], out_path: str,
         timeout: int = 25) -> dict:
    """抓取并写盘。多 kind 时按 kind 拆成多个文件（混合几何 GeoJSON 在 QGIS
    OGR provider 下只渲第一种几何类型——拆开才都能画，且每类可配独立样式）。

    out_path 作为基准：单 kind 原名保存；多 kind 写成 <stem>_<kind>.geojson。
    返回摘要 dict（供 MCP 工具直接 json.dumps）。
    """
    fc, mirror = fetch_geojson(bbox, kinds, timeout)
    stem, ext = os.path.splitext(out_path)
    by_kind: dict[str, list] = {}
    for ft in fc["features"]:
        by_kind.setdefault(ft["properties"].get("_kind") or "other", []).append(ft)

    files = []
    multi = len(by_kind) > 1
    for kind, feats in by_kind.items():
        fp = out_path if not multi else f"{stem}_{kind}{ext or '.geojson'}"
        sub = {"type": "FeatureCollection", "features": feats,
               "_meta": {**fc["_meta"], "kind": kind}}
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(sub, f, ensure_ascii=False)
        files.append({"path": fp, "count": len(feats),
                      "named": sum(1 for x in feats if x["properties"].get("name"))})

    return {
        "ok": True,
        "files": files,
        "path": files[0]["path"] if len(files) == 1 else [f["path"] for f in files],
        "count": len(fc["features"]),
        "mirror": mirror,
        "osm_timestamp": fc["_meta"]["osm_timestamp"],
        "attribution": ATTRIBUTION,
        "hint": "多 kind 已拆分（QGIS 混合几何只渲一种类型）；"
                "用 qgis_render/qgis_compose 直接加载（WGS84），每文件可配独立 preset",
    }
