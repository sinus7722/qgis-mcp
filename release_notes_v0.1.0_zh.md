qgis-mcp 第一个正式版本：把 QGIS 变成 AI 能直接用的无头制图后端。

## 4 个 MCP 工具
- `qgis_info` — 图层/文件体检：CRS、要素数、范围、字段
- `qgis_render` — 快速出图 PNG（叠加图层快照）
- `qgis_compose` — 标准版式成图：图名、图例、自动校准比例尺、指北针、公里格网、**自动数据署名脚注**
- `qgis_fetch_osm` — Overpass API 拉 OSM 数据（免 key）：15 类预设（医院/学校/公园/道路/建筑…）、镜像自动回退、按要素类型自动分文件

## 核心差异
- **真无头**：`QT_QPA_PLATFORM=offscreen` 驱动 PyQGIS，不需要打开 QGIS 界面，可跑在服务器
- **ODbL 合规链**：fetch 时记录数据来源与抓取时间 → compose 自动在图廓外落 `© OpenStreetMap contributors` 署名
- **语义制图符号**：政府五角星 / 医院红十字 / 学校三角 / 双线铁路 / 危险区斜晕线，从文件名或字段自动触发
- **GB/T 20257 风格**图面规范内置

## 随包装配
- `doctor.py` 安装环境体检（QGIS 路径 / Python 环境 / Overpass 镜像连通）
- 双语 README（中/英）+ 渐进渲染演示 GIF
- 开箱示例包 `examples/`（广州越秀真实 OSM 样本）

## 已知边界
- OSM 县乡级 POI 覆盖不足（实测横州市医院=0），此类场景需接国内 POI 源（高德 adapter 在路线图上）
- Windows 优先；Linux 理论可行但未完整验证

First tagged release. Full changelog: CHANGELOG.md
