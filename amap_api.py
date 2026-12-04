# -*- coding: utf-8 -*-
"""高德开放平台 Web服务 API 封装 — 给 qgis-mcp 供国内地址/POI 数据。

设计（对齐 osm_fetch.py 的定位）:
- 纯 stdlib（urllib），无第三方依赖
- 输出 GeoJSON (WGS84 字段坐标系声明见下) 供 qgis_render/qgis_compose 直接吃
- Key 两级来源: 环境变量 QGIS_MCP_AMAP_KEY > server 同级 .env.amap.local.json
- 错误处理: 业务错误(status=0)抛 RuntimeError 带 infocode，方便上层提示

坐标系统说明（重要）:
- 高德返回的是 GCJ-02（国测局火星坐标），不是 WGS84！
- 与 OSM/天然地理坐标叠加使用时会有 ~100-600m 偏移。
- 本模块不做坐标转换（转换算法本身是灰色地带），只在 _meta.crs_note 里
  明确声明坐标系，由使用者决定是否叠加/如何转换。
- 若与 OSM 数据同图渲染，建议用高德行政区划边界（有偏移风险）或
  仅做标注参考层，不要当精确底图。

配额（个人认证，2026-12 实测）:
- 基础LBS: 15万次/月 (地理编码/逆编码/行政区划/坐标转换等)
- 搜索服务: 5000次/月 (关键字/周边/输入提示)
- 天气: 并入基础配额
"""
import json
import os
import urllib.request
import urllib.parse

SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_CONFIG = os.path.join(SERVER_DIR, ".env.amap.local.json")

BASE = "https://restapi.amap.com"
ATTRIBUTION = "© 高德地图 Amap"
# 个人开发者未购买技术服务许可的合规边界（控制台原文提示）：
# 仅限短期、少量测试用途，不得向第三方/公众提供规模化服务。
LICENSE_NOTE = "高德开放平台个人认证额度；仅限测试用途，禁止商用/对外提供。"

CRS_NOTE = "坐标为 GCJ-02（国测局火星坐标），非 WGS84；与 OSM/WGS84 数据叠加存在数百米偏移"


def get_key() -> str:
    """Key 两级来源: 环境变量 > 本地配置文件。都没有则 ValueError。"""
    k = os.environ.get("QGIS_MCP_AMAP_KEY", "").strip()
    if k:
        return k
    if os.path.exists(LOCAL_CONFIG):
        cfg = json.load(open(LOCAL_CONFIG, encoding="utf-8"))
        k = (cfg.get("key") or "").strip()
        if k:
            return k
    raise ValueError(
        "未找到高德 Key。请设置环境变量 QGIS_MCP_AMAP_KEY，"
        f"或在 {LOCAL_CONFIG} 填入 {{\"key\": \"...\"}}。"
    )


def _http_get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "qgis-mcp/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def rest(path: str, params: dict, timeout: int = 15) -> dict:
    """调用 REST 接口。status=0 抛 RuntimeError('info (infocode)')。"""
    params = dict(params)
    params["key"] = get_key()
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    raw = _http_get(url, timeout)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise RuntimeError(f"高德返回非 JSON: {raw[:120]!r}") from e
    if str(data.get("status")) != "1":
        raise RuntimeError(
            f"高德 API 错误: {data.get('info')} (infocode={data.get('infocode')})"
        )
    return data


# ---------------- 具体接口 ----------------

def geocode(address: str, city: str = "") -> dict | None:
    """地理编码。返回 {adcode, province, city, district, level, lonlat:(lon,lat)}；无结果 None。"""
    p = {"address": address}
    if city:
        p["city"] = city
    d = rest("/v3/geocode/geo", p)
    gs = d.get("geocodes") or []
    if not gs:
        return None
    g = gs[0]
    lon, lat = (float(x) for x in g["location"].split(","))
    return {
        "adcode": g.get("adcode", ""),
        "province": g.get("province", ""),
        "city": g.get("city", "") if isinstance(g.get("city"), str) else "",
        "district": g.get("district", "") if isinstance(g.get("district"), str) else "",
        "level": g.get("level", ""),
        "lonlat": (lon, lat),
    }


def regeo(lon: float, lat: float, extensions: str = "base") -> dict:
    """逆地理编码。返回 {formatted_address, province, city, district, adcode, ...}。"""
    d = rest("/v3/geocode/regeo", {"location": f"{lon:.6f},{lat:.6f}", "extensions": extensions})
    r = d["regeocode"]
    ac = r.get("addressComponent") or {}
    city = ac.get("city")
    return {
        "formatted_address": r.get("formatted_address", ""),
        "province": ac.get("province", "") if isinstance(ac.get("province"), str) else "",
        "city": city if isinstance(city, str) else "",
        "district": ac.get("district", "") if isinstance(ac.get("district"), str) else "",
        "adcode": ac.get("adcode", ""),
    }


def poi(keywords: str, city: str = "", page: int = 1, page_size: int = 20,
        types: str = "") -> list[dict]:
    """关键字搜索。返回 [{name,type,address,adcode,lonlat:(lon,lat),...}]。"""
    p = {"keywords": keywords, "page": page, "offset": page_size}
    if city:
        p["city"] = city
    if types:
        p["types"] = types
    d = rest("/v3/place/text", p)
    out = []
    for x in d.get("pois") or []:
        try:
            lon, lat = (float(v) for v in x["location"].split(","))
        except Exception:
            continue
        out.append({
            "id": x.get("id", ""),
            "name": x.get("name", ""),
            "type": x.get("type", ""),
            "address": x.get("address", "") if isinstance(x.get("address"), str) else "",
            "adcode": x.get("adcode", ""),
            "lonlat": (lon, lat),
        })
    return out


def poi_save(keywords: str, out_path: str, city: str = "", page: int = 1,
             page_size: int = 20, types: str = "") -> dict:
    """poi() 结果存 GeoJSON (Point)。_meta 声明 GCJ-02 坐标系 + 署名。"""
    pois = poi(keywords, city=city, page=page, page_size=page_size, types=types)
    feats = [{
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [p["lonlat"][0], p["lonlat"][1]]},
        "properties": {"name": p["name"], "type": p["type"],
                       "address": p["address"], "adcode": p["adcode"]},
    } for p in pois]
    gj = {
        "type": "FeatureCollection",
        "features": feats,
        "_meta": {
            "source": "amap",
            "attribution": ATTRIBUTION,
            "crs_note": "坐标为 GCJ-02（国测局火星坐标），非 WGS84；与 OSM/WGS84 数据叠加存在数百米偏移",
            "keywords": keywords, "city": city,
            "license_note": LICENSE_NOTE,
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(gj, f, ensure_ascii=False, indent=1)
    return {"ok": True, "count": len(feats), "path": out_path,
            "attribution": ATTRIBUTION, "crs": "GCJ-02"}


def district(keywords: str = "", adcode: str = "", subdistrict: int = 0) -> dict | None:
    """行政区划查询。subdistrict>0 返回下级列表 children。"""
    p = {"subdistrict": subdistrict, "extensions": "base"}
    if adcode:
        p["adcode"] = adcode
    elif keywords:
        p["keywords"] = keywords
    else:
        p["keywords"] = "中国"
    d = rest("/v3/config/district", p)
    ds = d.get("districts") or []
    if not ds:
        return None
    d0 = ds[0]
    out = {
        "adcode": d0.get("adcode", ""),
        "name": d0.get("name", ""),
        "level": d0.get("level", ""),
        "center_lonlat": None,
    }
    if d0.get("center"):
        lon, lat = (float(x) for x in d0["center"].split(","))
        out["center_lonlat"] = (lon, lat)
    if subdistrict > 0:
        out["children"] = [{
            "adcode": c.get("adcode", ""), "name": c.get("name", ""), "level": c.get("level", ""),
        } for c in d0.get("districts") or []]
    return out


def weather(adcode: str, extensions: str = "all") -> dict:
    """天气查询。实况 lives[0] + extensions=all 时含预报 forecast。"""
    d = rest("/v3/weather/weatherInfo", {"city": adcode, "extensions": extensions})
    lives = d.get("lives") or [{}]
    out = dict(lives[0])
    if extensions == "all" and d.get("forecasts"):
        fc = d["forecasts"][0]
        out["forecast"] = fc.get("casts") or []
        out["city"] = fc.get("city", "")
    return out


if __name__ == "__main__":
    # 快速自测: python amap_api.py 地点名
    import sys
    if len(sys.argv) > 1:
        print(json.dumps(geocode(sys.argv[1]), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
