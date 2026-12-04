# -*- coding: utf-8 -*-
"""amap_api 单元测试（mock HTTP，不耗配额）+ 可选 --live 真实冒烟。

run: python test_amap_api.py [--live]
"""
import sys, os, json, io
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amap_api

PASS = 0
def ok(name):
    global PASS; PASS += 1
    print(f"[{PASS}] PASS: {name}")

# ---------- 1) key 加载：env 优先，其次 .env.amap.local.json，无则报错 ----------
def test_key_loading():
    with mock.patch.dict(os.environ, {"QGIS_MCP_AMAP_KEY": "env_key_123"}):
        assert amap_api.get_key() == "env_key_123"
    ok("key 优先读环境变量")

    env_bak = os.environ.pop("QGIS_MCP_AMAP_KEY", None)
    try:
        # 真实配置文件存在（已落地），能读到
        k = amap_api.get_key()
        assert k and len(k) == 32, f"配置文件 key 异常: {k!r}"
        ok("key 回退读 .env.amap.local.json（32位）")
        # 两个来源都没有 → 报错且信息明确
        with mock.patch("amap_api.LOCAL_CONFIG", "Z:/nonexistent.json"):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("QGIS_MCP_AMAP_KEY", None)
                try:
                    amap_api.get_key(); assert False, "应抛错"
                except ValueError as e:
                    assert "QGIS_MCP_AMAP_KEY" in str(e)
                ok("双来源皆无时报错并提示变量名")
    finally:
        if env_bak: os.environ["QGIS_MCP_AMAP_KEY"] = env_bak

# ---------- 2) rest()：mock 返回，status/infocode 处理 ----------
def test_rest():
    fake_ok = json.dumps({"status": "1", "info": "OK", "infocode": "10000", "foo": 1}).encode()
    with mock.patch("amap_api._http_get", return_value=fake_ok):
        r = amap_api.rest("/v3/geocode/geo", {"address": "北京"})
        assert r["status"] == "1"
    ok("rest() 正常返回")

    fake_err = json.dumps({"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"}).encode()
    with mock.patch("amap_api._http_get", return_value=fake_err):
        try:
            amap_api.rest("/v3/geocode/geo", {"address": "北京"}); assert False
        except RuntimeError as e:
            assert "10001" in str(e) and "INVALID_USER_KEY" in str(e)
    ok("rest() 业务错误抛 RuntimeError 含 infocode")

    # URL 组装校验：key 与 params 都进 query string
    with mock.patch("amap_api._http_get", return_value=fake_ok) as m:
        amap_api.rest("/v3/place/text", {"keywords": "医院"})
        url = m.call_args[0][0]
        assert "key=" in url and "keywords=%E5%8C%BB%E9%99%A2" in url
    ok("rest() URL 组装含 key 且中文 URL 编码")

# ---------- 3) geocode / regeo 结构 ----------
def test_geocode():
    fake = json.dumps({"status": "1", "info": "OK", "infocode": "10000", "count": "1",
        "geocodes": [{"formatted_address": "广西壮族自治区南宁市横州市某镇",
                      "country": "中国", "province": "广西壮族自治区", "city": "南宁市",
                      "district": "横州市", "adcode": "450127", "level": "区县",
                      "location": "109.266,22.684"}]}).encode()
    with mock.patch("amap_api._http_get", return_value=fake):
        r = amap_api.geocode("横州市")
        assert r["adcode"] == "450127" and r["lonlat"] == (109.266, 22.684)
    ok("geocode() 返回 adcode + (lon,lat) 元组")

    fake0 = json.dumps({"status": "1", "info": "OK", "infocode": "10000", "count": "0",
                        "geocodes": []}).encode()
    with mock.patch("amap_api._http_get", return_value=fake0):
        assert amap_api.geocode("不存在的地方xyz") is None
    ok("geocode() 无结果返回 None 不抛错")

# ---------- 4) poi → GeoJSON ----------
def test_poi_geojson():
    fake = json.dumps({"status": "1", "info": "OK", "infocode": "10000", "count": "2", "pois": [
        {"id": "B001", "name": "横州人民医院", "type": "医疗保健服务;医院",
         "address": "XX路1号", "location": "109.270,22.690", "adcode": "450127"},
        {"id": "B002", "name": "横州中学", "type": "科教文化服务;学校",
         "address": "XX路2号", "location": "109.261,22.679", "adcode": "450127"},
    ]}).encode()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_test_amap_pois.geojson")
    with mock.patch("amap_api._http_get", return_value=fake):
        r = amap_api.poi_save("医院", out)
    g = json.load(open(out, encoding="utf-8"))
    os.remove(out)
    assert g["type"] == "FeatureCollection" and len(g["features"]) == 2
    f0 = g["features"][0]
    assert f0["geometry"]["type"] == "Point"
    assert abs(f0["geometry"]["coordinates"][0] - 109.270) < 1e-6
    assert f0["properties"]["name"] == "横州人民医院"
    assert g["_meta"]["attribution"].startswith("© 高德") or "Amap" in g["_meta"]["attribution"]
    assert "GCJ-02" in g["_meta"].get("crs_note", "")
    ok("poi_save() GeoJSON 结构 + 点坐标 + 署名 + GCJ-02 声明")

# ---------- 5) weather 需要 adcode ----------
def test_weather():
    fake = json.dumps({"status": "1", "info": "OK", "infocode": "10000",
        "lives": [{"weather": "晴", "temperature": "24", "winddirection": "南",
                   "windpower": "≤3", "humidity": "60", "reporttime": "2026-12-04 10:00:00"}]}).encode()
    with mock.patch("amap_api._http_get", return_value=fake):
        w = amap_api.weather("450127")
        assert w["weather"] == "晴" and w["temperature"] == "24"
    ok("weather(adcode) 返回实况")

# ---------- 6) district 补全 adcode 用 ----------
def test_district():
    fake = json.dumps({"status": "1", "info": "OK", "infocode": "10000", "districts": [
        {"adcode": "450127", "name": "横州市", "level": "district",
         "center": "109.266478,22.684250"}]}).encode()
    with mock.patch("amap_api._http_get", return_value=fake):
        d = amap_api.district("横州市")
        assert d["adcode"] == "450127" and d["center_lonlat"] == (109.266478, 22.684250)
    ok("district() 返回 adcode + center")

# ---------- live 冒烟（真实 API，各 1 次，耗约 2 次配额） ----------
def test_live():
    # geocode 一次
    r = amap_api.geocode("北京市朝阳区")
    assert r and r["adcode"] == "110105", f"geocode live 异常: {r}"
    print(f"    live geocode: {r['adcode']} @ {r['lonlat']}")
    # poi 一次（北京朝阳区 医院，1页）
    pois = amap_api.poi("医院", city="110105", page_size=3)
    assert pois and len(pois) <= 3
    print(f"    live poi: {[p['name'] for p in pois]}")
    ok("live 冒烟: geocode + poi 真实返回")

if __name__ == "__main__":
    test_key_loading()
    test_rest()
    test_geocode()
    test_poi_geojson()
    test_weather()
    test_district()
    if "--live" in sys.argv:
        test_live()
    print(f"=== ALL PASS ({PASS}) ===")
