# qgis-mcp

**中文** | [English](README.en.md)

[![MCP server](https://glama.ai/mcp/servers/sinus7722/qgis-mcp/badges/score.svg)](https://glama.ai/mcp/servers/sinus7722/qgis-mcp)
[![Agensi](https://img.shields.io/badge/Agensi-Skill_Listing_(Free)-4f46e5)](https://www.agensi.io/skills/qgis-mcp)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-Listed-6d28d9)](https://registry.modelcontextprotocol.io/#/io.github.sinus7722%2Fqgis-mcp)

![演示](examples/demo.gif)

*渐进渲染：公园 → 医院红十字 → 学校三角 → 地名标注 → 标准版式成图（图名/图例/比例尺/署名）*

无头 QGIS 制图 MCP server，专为 DeepSeek Harness（DSH）等 AI agent 设计。全程不开 GUI，在 Windows 上通过 stdio 接收 JSON-RPC 指令并返回 PNG/PDF。

**特色**：语义符号层（政府星/医院十字/学校三角/双线铁路/斜晕线危险区）、地图 QA 质检、像素级基线回归测试、GB/T 20257 地形图合规支持。

---

## 工具列表（6 个）

| 工具 | 功能 | 典型用法 |
|------|------|---------|
| `qgis_info` | 查询数据源元信息（类型、CRS、要素数、字段、范围），shp/gpkg/geojson/csv(WKT)/tif 都吃 | 出图前先看数据 |
| `qgis_render` | 单/多图层快检渲染 PNG（宽高默认 1600×1200、dpi 150） | 单图层快检 |
| `qgis_compose` | **核心工具**：多层合成 A4 横版标准地图，含中文图例、比例尺、指北针、UTM 投影 | 生产出图 |
| `qgis_batch_render` | 批量渲染多个路径为独立 PNG（`plan_json` 为 JSON 数组字符串） | 批量导出 |
| `qgis_fetch_osm` | 从 OpenStreetMap 抓取 POI/要素（医院/学校/公园/道路等 15 类），存 GeoJSON 供出图 | 没有本地数据时先抓后画 |
| `qgis_amap` | 高德服务：geocode/regeo/poi/district/weather。**GCJ-02**，与 OSM/WGS-84 矢量叠加偏几百米，别当精确底图 | 中文地名/POI 补充 |

### qgis_compose 参数说明

- `data_paths` — geojson/shp/tif 路径列表，顺序决定叠放顺序（先传在下）
- `out_path` — 输出路径，必须以 `.png` 或 `.pdf` 结尾
- `title` — 图标题（左上角副标）
- `preset` — 风格预设：`general` / `hydro` / `transport` / `landuse` / `admin` / `disaster` / `dark`；默认 `general` 时按文件名语义自动升级（含 river→hydro、含 road→transport）
- `label_fields` — 与 data_paths 对应的每层标注字段名（空串=该层不标）
- `basemap` — 卫星底图开关：`esri` 或 `osm`（WGS-84 无偏移，可叠加矢量）；不提供时不用底图
- `focus` — 按层名/路径子串聚焦显示范围（该层范围 +15% 边距），优先级 bbox > focus > 全图
- `legend_exclude` — 从图例剔除的层名字段子串列表
- `qml_paths` — 与 data_paths 一一对应的 QGIS 样式文件（.qml），传入时覆盖语义符号自动路由
- `legend_title` — 图例组标题，默认「图例」
- `dpi` / `background` — 渲染精度（默认 150）与底色（默认 #FFFFFF）
- `attribution` — 署名页脚，默认 `auto`；`"none"` 仅限内部检查图（OSM 数据对外必须保留 © OSM 署名）

返回 JSON 含 `crs_notes`：v0.2.2 起栅格优先读同名 `.prj`；无 `.prj` 时按 extent 量级自动推断（像素千米级→EPSG:3857、度制→EPSG:4326），猜错不再静默——每次渲染都把推断依据带回来，agent 应检查告警而不是默认正确。

### 推荐工作流（agent 视角）

1. **出图前先 `qgis_info(data_path=...)`**：类型/要素数/CRS/范围，空数据、错 CRS 先发现，别等渲染。
2. **`out_path` 必须落在输出根（默认 `~\qgis-mcp-out`，`QGIS_MCP_OUT` 可改）且以 `.png`/`.pdf` 结尾**——服务端沙箱 `_check_out` 会拒绝路径外写入。
3. **有交互桌面时中文才正常**（`QT_QPA_PLATFORM=windows`）；无头容器 offscreen 会出豆腐块。
4. **收工闸门**：能说「成图了」之前——`qgis_info` 确认数据非空 → 看成图摘要（尺寸/图例项/署名）→ 必要时 `map_qa.py`（6 项像素级检查，限 A4 横版产物）或 `verify_pipeline.py`（黄金基线 mean_diff<0.1）→ 汇报带真实数字，没验到的说没验到。

### 语义符号层（自动触发，无需额外配置）

当图层名或路径含以下关键词时，自动使用对应国标符号：

| 几何 | 触发词 | 符号 | 颜色 |
|------|--------|------|------|
| 点 | 政府/驻地/capital/government/seat | ★ 五角星 | RGB(215,48,31) 红 |
| 点 | 医院/医疗/卫生/hospital/clinic/health | ⊕ 实心十字 | RGB(200,30,30) 红 |
| 点 | 学校/教育/school/university/college | ▲ 三角 | RGB(30,90,170) 蓝 |
| 线 | 铁路/railway/rail | ╋ 双线平行 | 黑 RGB(20,20,20) |
| 面 | 危险/灾害/风险/hazard/disaster/risk/danger | ▨ 红色斜晕线 | RGB(200,40,30) 45° 斜纹 |

注：十字用 `cross_fill`（QGIS `cross` 是描边型在白色底图上隐身，此为踩坑记录）。

---

## 快速开始

### 环境要求

- **Windows 10+**
- **QGIS 3.34+（推荐 LTR 3.44）**：[OSGeo4W 安装器](https://qgis.org/download/)，默认装 `C:\Program Files\QGIS ...`，自带 Python + PyQGIS，无需单独配环境
- **网络**：至少一个 Overpass 镜像可达（免费，免 key）

### 安装（推荐）

一条命令把服务端（含 MCP SDK 依赖）装进 QGIS 自带 python，v0.2.1 起无需再手装 fastmcp：

```bash
"<QGIS>\bin\python-qgis-ltr.bat" -m pip install qgis-mcp
```

再装一个探针（任意 python，只是个安装助手），自动探测本机 QGIS 并打印可直接粘贴的客户端配置：

```bash
pip install qgis-mcp
qgis-mcp --check
```

输出示例（Claude Desktop / Cursor / 任何 stdio MCP 客户端通用）：

```json
{
  "mcpServers": {
    "qgis": {
      "command": "C:\\Program Files\\QGIS 3.44.12\\bin\\python-qgis-ltr.bat",
      "args": ["-m", "server"]
    }
  }
}
```

说明：

- 渲染产物默认写到 `~\qgis-mcp-out`，可用环境变量 `QGIS_MCP_OUT` 指定输出根。
- QGIS 装在 `Program Files` 时 pip 会自动降级装到用户目录（`%APPDATA%\Python\Python312\site-packages`），属正常现象。
- 离线安装：从 [Releases](https://github.com/sinus7722/qgis-mcp/releases) 下载 `qgis-mcp-<ver>-offline.zip`（含服务端、doctor 体检、示例与测试），或直接装 `*.whl`。
- PyPI：`pip install qgis-mcp`（Trusted Publishing 自动发布，无 token）。

### 安装体检（第一次先跑这个）

```bash
cmd /c qgis_env.bat doctor.py     # 在 QGIS python 环境里全面体检
python doctor.py --no-net         # 离线模式（跳过镜像探测）
```

doctor 逐项检查：OSGeo4W 位置与版本、PyQGIS/SDK 可导入、out 目录可写、Overpass 镜像连通性，缺什么会用人话告诉你怎么修。退出码：0 全好 / 1 有警告 / 2 有阻断问题。

### 本地运行（stdio MCP server）

```bash
cd <repo>
cmd /c qgis_env.bat
# 然后发送 MCP JSON-RPC messages via stdin/stdout
```

`qgis_env.bat` 的作用：复刻 OSGeo4W 环境变量 → 设 `QT_QPA_PLATFORM=windows` → 拉起 python server.py。

### Docker 运行（Linux 容器，免装 QGIS）

官方镜像已发布到 GitHub Container Registry（公开、匿名可拉，免费）：

```bash
docker pull ghcr.io/sinus7722/qgis-mcp:latest
# stdio 方式（和上面本地运行同样的 JSON-RPC 交互）：
docker run -i --rm ghcr.io/sinus7722/qgis-mcp:latest
```

适合 Linux/CI/容器化 Agent 宿主；Windows 本机仍推荐上面的原生方式。

### 在 DeepSeek Harness（DSH）中接入

编辑 `~/.dsh-beta/profiles/<profile>/cordis.patch.yml`，添加：

```yaml
- insert:
    - id: mcp-qgis
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: qgis
        transport: stdio
        command: 'C:/path/to/qgis-mcp/qgis_env.bat'
        args: []
        toolCallTimeoutMs: 120000
```

重启 DSH 生效。**回滚** = 删那段 + 重启。

---

## OSM 数据获取（qgis_fetch_osm）

免 key、免注册。数据源 Overpass API，镜像自动降级（mail.ru → osm.ch → overpass-api.de），本机实测 mail.ru 直连可用、数据小时级新鲜。

**署名要求（ODbL）**：OSM 数据为 © OpenStreetMap contributors（ODbL 许可），衍生作品再分发时必须携带该署名。本工具已在三处自动落实：GeoJSON 的 `_meta.attribution` 字段、`qgis_fetch_osm` 返回摘要、`qgis_compose` 成图右下角署名页脚（默认自动，`attribution: "none"` 可显式关闭）。

```json
{"tool": "qgis_fetch_osm",
 "args": {"bbox": [23.10, 113.25, 23.16, 113.33],
          "kinds": ["hospital", "school", "park"],
          "out_path": "D:/.../out/gz_poi.geojson"}}
```

- bbox 顺序 **[南, 西, 北, 东]**（Overpass 惯例），WGS84 度
- 15 类 kind：hospital/clinic/pharmacy、school/kindergarten/university、gov/police、market/supermarket、park/water/river、road、building
- 多 kind 自动拆成 `<stem>_<kind>.geojson`——QGIS 对混合几何 GeoJSON 只渲染第一种类型，拆分后每类可配独立 preset
- 坐标系 WGS84 (EPSG:4326)，与 OSM 原生一致，无 GCJ-02 偏移
- Overpass 公共镜像有公平使用限制，bbox 控制在一个城市量级；被限流时等几分钟再试

## 测试与验证

### Pipeline 自检（建议每次改 server.py 后跑）

```bash
cd <repo>
cmd /c qgis_env.bat verify_pipeline.py
```

三段式：
1. **数据完整性**：检查 7 个必备文件（boundary/towns/vills/water/rivers/terrain/dem）是否存在且非空
2. **冒烟渲染**：固定场景（边界+水域+镇点）渲染 < 300s，PNG > 10KB
3. **黄金基线像素回归**：与 `data/golden_compose.png` 逐像素对比，mean_diff < 0.1、变动像素 < 0.1%（阈值近零，宽松阈值会被总像素稀释放行伪 PASS）

首次运行会自动生成 `data/golden_compose.png` 作为基线。QGIS 升级/字体改动后若报漂移，删除基线重跑重建。

### MCP 协议冒烟

```bash
python test_mcp_client.py  # 需先在 env 里设 QT_QPA_PLATFORM=windows
```

测试 stdio 握手 → list_tools → call info → call render → PNG 落盘全流程。

---

## 设计约束与已知限制

### 硬限制（不要试图绕过）

1. **QGIS 内部 Qt 网络栈在无头环境全挂**：`QgsRasterLayer(XYZ)` 请求全部 error。瓦片下载走 urllib + PIL 拼图 + gdal.Warp 到 MEM。
2. **布局内 map 项加栅格会静默跳过**：必须先合成再入 layout。`compose` 内部已做 MapSettings 预合成 → numpy alpha 叠加 → 单一压平 tif。
3. **压平合成图的 alpha 波段必须写 255**：否则整图变 ~40% 半透明泛白幽灵化。
4. **gdal ERROR 6: PNG driver does not support update access**：禁止对已有 PNG 调 gdal.Translate/Warp。全走 numpy + MEM。
5. **patch 锚点炸弹**：往装饰函数前插 helper 会把装饰器顶到 helper 头上——`@mcp.tool()` 装饰的函数消失变成普通 helper。插完必查 e2e 工具列表。

### 质量保障

- 所有符号/类别塞进模块级 `_KEEPALIVE` 列表防 GC 导致 SIP double-free（0xC0000374）
- `_style_layer` 按文件名语义规则路由：水系层含 water/river→蓝；道路含 road→分级配色；边界含 boundary→空心虚线
- 标注自动沿弯曲（河流）或环绕点放置（居民地），缓冲色随预设适配深/浅底图
- 图例组标题走 `_LEGEND_NAMES` 映射表

---

## 故障排查速查

| 症状 | 原因 | 解法 |
|------|------|------|
| 文字全是豆腐块 | `QT_QPA_PLATFORM=offscreen` | 强制设 `windows`（本机有交互桌面） |
| 工具列表缺 compose | patch 把 `@mcp.tool()` 装饰器顶到了 helper 函数上 | 检查函数定义次数，确保 1 次 |
| renderer 偶尔崩 (0xC0000374) | QgsRendererCategory 持 C++ 所有权被 GC | 检查 `_KEEPALIVE` 是否追加 |
| 图层不在图例也不渲染 | `project.addMapLayer(layer, False)` 不进 layer tree | 第二个参数改为 `True` |
| 水面占半个市界 | Overpass relation members 未 merge 成 multipolygon | 用 `osm2geojson.xml2shapes()` 解析 |
| PDF 里等高线不可选/不可搜 | `TextRenderFormat.AlwaysOutlines` 默认启用 | 显式设 `Qgis.TextRenderFormat.AlwaysText` |
| PNG/JPG 底图不显示或 CRS 不对 | v0.2.2 起自动读同名 `.prj`；无 `.prj` 时按 extent 量级猜并降级，渲染结果带 `crs_notes` 告警（不再静默） | 看 `crs_notes`：有 .prj 仍错则检查 prj 内容；无 .prj 则 `gdal_translate -a_srs EPSG:4326 in.png out.tif` 转 GeoTIFF 最稳 |
| 渲染结果与预期不符 | `__pycache__/server.cpython-311.pyc` 未失效 | 改完 `rm __pycache__/server*.pyc` 再跑 |
| GitHub push wsarecv 超时 | HTTPS_PROXY 没设置 | `export HTTPS_PROXY=http://127.0.0.1:7897` |

---

## 项目结构

```
qgis-mcp/
├── server.py              # FastMCP server 主逻辑（6 个工具 + 语义符号 + 标准版式）
├── osm_fetch.py           # Overpass 抓取（镜像降级/bbox 校验/ODbL 署名）
├── doctor.py              # 安装体检（陌生机器第一步跑这个）
├── map_qa.py              # 地图自动质检工具（6 项 PASS/FAIL，限 A4 横版产物）
├── qgis_env.bat           # QGIS 环境启动器（纯 ASCII！UTF-8 注释会撕碎 cmd）
├── verify_pipeline.py     # 三段式 pipeline 自检（需本机 data/ 基线）
├── smoke.py               # 渲染冒烟（需本机 data/，非必需）
├── test_mcp_client.py     # MCP 协议冒烟测试
├── test_attribution.py    # ODbL 署名链路端到端回归（真实 fetch+compose）
├── tests/fixtures/        # 夹具 shp（test_landuse / test_roads）
├── examples/              # 广州越秀 OSM 样例包（开箱渲染检查）
├── references/            # 竞品分析等背景文档
├── CHANGELOG.md
├── README.md
├── LICENSE                # MIT（代码；数据见下方数据许可）
└── out/                   # 输出目录（.gitignore 忽略）
```

---

## 相关资源

- GB/T 20257.3-2017 国家基本比例尺地图图式第 3 部分：1:25万 1:50万 1:100 万地形图修饰规范
- QGIS 官方文档：https://docs.qgis.org/latest/en/docs/pyqgis_developer_cookbook/
- OSGeo4W 网络安装包：https://trac.osgeo.org/osgeo4w/
- Terrarium DEM 瓦片：`s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png`

---

## 定位声明（重要）

**qgis-mcp 是生产级地图合成引擎，不是全功能 GIS agent。**

我们专注于一件事：给定已准备好的矢量/栅格数据，输出符合国家制图规范的出版级 PNG/PDF。不做空间分析、不做坐标系转换、不做自然语言交互——这些留给其他工具。

这种克制带来两个好处：
1. **输出可预测**——同机同版本 QGIS 像素级稳定（基线回归验证）
2. **语义符号层开箱即用**——不需要用户知道每个图层的含义，按文件名自动匹配国标符号规则

典型使用场景：地质灾害点分布图、行政区划图、交通专题图、国土调查样张、地形晕渲图。

对比同类项目见 [references/competitive-analysis.md](references/competitive-analysis.md)。

---

## 已知边界

- **OSM 国内县乡级 POI 覆盖稀疏**（实测某百万人口县级市：医院 0 个、学校 2 个）。道路骨架和大城市工作没问题；县乡公共服务类出图请自备数据（高德 adapter 在计划中）。
- QGIS 3.34+；在 3.44.12 LTR（OSGeo4W, offscreen）上测试通过。
- 中文制图规范（GB/T 20257）内置，版式为 A4 横向 + 公里格网——可定制但有主见。

---

## 许可

代码 MIT — 详见 [LICENSE](LICENSE)。

通过 `qgis_fetch_osm` 获取的数据为 OpenStreetMap 数据，许可 **ODbL 1.0**（© OpenStreetMap contributors）。**代码 MIT 许可不覆盖数据**：再分发抓取结果或其衍生图件（对外发布超过适度使用的图幅/瓦片）时，必须附署名与 ODbL 链接；顺带一提，瓦片级再分发还受 OSMF 瓦片使用政策约束。`examples/` 中的示例数据为 OSM 衍生物，同样适用。
