# 更新日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。
正式版本号从 v0.1.0 起，此前提交历史（2026-11 初始提交起）在下方回溯归纳。

## [0.2.0] - 2026-12-06

### Added
- 官方 MCP Registry 收录：`io.github.sinus7722/qgis-mcp`（OCI 包 `ghcr.io/sinus7722/qgis-mcp:0.2.0`，stdio），`server.json` + tag 触发的发布 workflow（GitHub OIDC 免凭据）
- GHCR 公开镜像 `ghcr.io/sinus7722/qgis-mcp`（`:latest` + 版本 tag），Dockerfile 加 `io.modelcontextprotocol.server.name` 归属注解
- `glama.json`（Glama 认领所有权）、GitHub topics、README MCP Registry 徽章

## [0.1.0] - 2026-12-01

### Added
- `qgis_fetch_osm`：Overpass 抓取 POI/要素（免 key），三镜像自动降级，15 类预设，多 kind 自动拆分文件（QGIS 混合几何限制）
- ODbL 署名链路：GeoJSON `_meta.attribution`、抓取返回摘要、`qgis_compose` 自动署名页脚（`attribution: "none"` 可关闭），README 数据许可说明
- 语义符号层：政务五角星 / 医疗红十字 cross_fill / 学校三角 / 双线铁路 / 危险区斜晕线（关键词自动触发）
- `qgis_compose` 标准版式：图名/元信息副标/国标双图廓/公里格网/比例尺定标/指北针/图例
- 双语 README（`README.en.md`）+ 渐进渲染演示 GIF（`examples/demo.gif`，`make_demo_gif.py` 生成）
- `doctor.py` 安装体检：OSGeo4W 位置/版本、PyQGIS/SDK 可导入、out 目录可写、Overpass 镜像连通性，逐项给修复提示（--no-net 离线模式）
- `map_qa.py` 出图质检（像素回归）；`verify_pipeline.py` 三步自检；`examples/` 广州越秀样例包
- `tests/fixtures/` 夹具数据（test_landuse / test_roads 两个 shp）

### Fixed
- Overpass bbox 顺序校验前置：传错顺序时直接报错并给出正确写法（此前镜像端静默 400）
- `verify_pipeline.py` 硬编码绝对路径改为从 `__file__` 推导
- 清理孤儿残留 `test_roads.shp.gpkg`；测试夹具归位 `tests/fixtures/`

### Known limitations
- OSM 国内县乡级 POI 覆盖稀疏（实测横州市医院 0/学校 2），公共服务类出图建议等高德 adapter 或自备数据
- 渲染需 QGIS 3.34+（本机 3.44.12 OSGeo4W），offscreen 模式无 GUI
