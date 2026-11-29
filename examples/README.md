# examples — 广州越秀区样例（OSM 抓取）

clone 后 `data/` 是空的（测试数据不入库），这里给一组**随仓库走的小样例**，
让你不改一行代码就能验证渲染链路。

## 内容

| 文件 | 要素数 | 说明 |
|------|--------|------|
| `gz_yuexiu_hospital.geojson` | 39 | 医院（Point） |
| `gz_yuexiu_school.geojson` | 197 | 学校（Point） |
| `gz_yuexiu_park.geojson` | 93 | 公园（Polygon） |
| `expected_render.png` | — | 三层叠加上机渲染的预期效果 |

- 来源：`qgis_fetch_osm`，bbox `[23.10, 113.25, 23.16, 113.33]`（广州越秀）
- 数据源 Overpass（mail.ru 镜像），WGS84 (EPSG:4326)
- 数据版权：© OpenStreetMap contributors, ODbL 1.0

## 快速验证

```
qgis_render(data_paths=[examples/gz_yuexiu_park.geojson,
                        examples/gz_yuexiu_school.geojson,
                        examples/gz_yuexiu_hospital.geojson],
            out_path="out/examples_check.png",
            title="广州越秀 OSM 样例")
```

顺序注意：面（公园）在下、点在上，先传的画在底层。

## 自己抓一份

```json
{"tool": "qgis_fetch_osm",
 "args": {"bbox": [南, 西, 北, 东], "kinds": ["hospital", "school"], "out_path": ".../out/x.geojson"}}
```
