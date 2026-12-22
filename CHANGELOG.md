# 更新日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。
正式版本号从 v0.1.0 起，此前提交历史（2026-11 初始提交起）在下方回溯归纳。

## [0.2.2] - 2026-12-22

### Fixed
- **栅格 CRS 不再静默猜错**（#2）：PNG/JPG 底图此前完全靠 extent 量级猜坐标系，阿寒复现——带 `.prj` 的 terrain 背景图被猜成 Web Mercator 后在压平时静默消失，成图只剩白色。现改为：同名 `.prj` 优先读取；无 `.prj` 才降级推断，且推断依据以 `crs_notes` 字段随 `qgis_render`/`qgis_compose` 返回，agent 可见可查，不再默默吞掉

## [0.2.1] - 2026-12-15

- 已发布到 PyPI（Trusted Publishing，OIDC 无 token）：`pip install qgis-mcp`；后续版本打 release 即自动发布

### Added
- pip 直装包（wheel + sdist）：`"<QGIS>\bin\python-qgis-ltr.bat" -m pip install qgis-mcp` 一步装好服务端与 MCP SDK 依赖，不再要求先往 QGIS python 里手装 fastmcp
- `qgis-mcp` 控制台助手（任意 python 可装）：自动探测本机 QGIS/OSGeo4W，`--check` 打印可直接粘贴的 stdio MCP 客户端配置（Claude Desktop / Cursor / DSH），`--install` 把包注入 QGIS python
- Release Assets 离线包 `qgis-mcp-<ver>-offline.zip`（服务端 + doctor 体检 + 示例 + 测试），给无外网/受限环境

### Changed
- `server.py` 输出根兜底逻辑：仓库 checkout 仍用仓库 `out\`；pip 装进 site-packages 的副本改写 `~\qgis-mcp-out`（site-packages 不可写）
- README 快速开始改为 PyPI 安装路径（中英同步）；保留源码/Docker 两条路径
- 修复合盘（C/D 盘合并）后脚本中的 `D:\` 硬编码路径（clip_rivers / render_real / smoke / doctor / tests）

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
