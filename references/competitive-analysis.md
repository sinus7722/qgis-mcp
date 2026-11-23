# qgis-mcp 竞品分析报告（2026-11-23）

目标：评估 Agensi 上架前需要补足的差异化卖点与定价策略。

---

## 一、直接竞品（QGIS + MCP / Agent）

### 1. jjsantos01/qgis_mcp ⭐ 1158 | 190 fork | 最后更新 2025-11

**架构：** QGIS 插件（socket server）+ 独立 MCP Server（Python）双组件
**工具集：** 项目创建/加载/保存、图层增删、Processing Toolbox 算法执行、任意 Python 代码执行
**定位：** "让 Claude AI 直接控制 QGIS Desktop"
**弱点：**
- 无语义符号层 / 无地图合成 / 无出版质量制图
- 代码执行能力危险但无安全边界（自己的 README 警告"Very powerful, but also be very cautious"）
- 仅测试到 QGIS 3.22，未跟进 3.44 LTR
- 社区活跃度低：13 commits，最后一年无大版本迭代
- 无 license 文件

**对我们的机会：** 他是"QGIS 的 Claude 操控层"，我们是"出图的流水线"——定位完全不同，不是替代关系而是互补。

---

### 2. Aaa2122/QGIS-MCP ⭐ 15 | 1 fork | 最后更新 2026-11-06

**架构：** QGIS 插件安装 → 一键连接多个 AI agent（OpenCode/Codex/Claude Code/Cursor 等）
**特色功能：**
- 100+ specialist tools（project/vector/raster/processing/database/cartography）
- 低上下文成本：默认只加载 7 个核心发现类工具，按需组装
- Task-aware plugin advisor：检查本地 QGIS 和已装插件后推荐上三角工具
- Safe autonomy：revision guards、幂等操作、checkpoints、atomic workflows
- Visual review：agent 可查看渲染图并做 bounded correction
- 一次点击配置所有主流 agent

**弱点：**
- 仍是"通用 QGIS 操作层"思路——能画但不擅长制图
- 无国标符号语义规则
- 无地形晕渲 / DEM 处理管线
- 无 QA 质检 / 像素基线回归
- 仓库体积大（~12MB），包含大量 assets

**对我们的机会：** 他强在 agent 连接和安全性设计；我们强在专业制图质量和标准合规。两者可以并存甚至互相引用。

---

### 3. mengzhuoer/browser-qgis（Agensi 上架中，Free）⭐ 1 vote

**定位：** "通过 MCP 驱动本地 QGIS 进行空间分析、面积计算、地图渲染"
**工具集：** gis_list_datasets / gis_query_point / gis_layer_area / gis_run_algorithm(440+) / gis_render_map
**特色：** 支持 GeoPackage/Shapefile/GeoTIFF/GeoJSON；交易式编辑（start-commit-rollback）
**弱点：** Windows only；不取公共瓦片；数据集需预组织
**评分：** 刚上架，0 reviews，免费

**对我们的竞争关系：** 他在 Agensi 已经有先行者优势，但我们定位更垂直（生产级制图 vs 通用 GIS 操作），不直接冲突。

---

### 4. TerraLabAI/QGIS_AI-Agent ⭐ 8 | 1 fork | 最后更新 2026-11-10

**定位：** "用自然语言描述任务，自动找数据、跑分析、出图"
**规模：** 89 个开放数据连接器（OSM/Copernicus/NASA/USGS/IGN/Overture）、227 个 Processing 工具、样式化+布局全套
**商业模式：** Free tier + Pro subscription（有免费额度无需信用卡，Pro 起 7 天试用）
**权威性：** 引用 GeoKTools / GeoExpertQueries / GeoBenchX 基准测试结果
**弱点：** 依赖外部 AI 服务（非完全本地）、商业产品不是开源 MCP server

**定位差异：** 他是全功能 AI-GIS 助手（偏分析），我们是纯制图引擎（偏出版）。

---

### 5. iamtekson/GeoAgent ⭐ 48 | 10 fork | 最后更新 2026-10-31

**定位：** "QGIS 插件，用自然语言做地理空间分析和数据处理"
**特色：** Ollama 本地推理或 OpenAI/Gemini/Claude 云端；每个步骤记录参数消耗 token
**弱点：** 只做处理流程，不做出版级地图

---

## 二、间接竞品（类似思路，不同领域）

| 项目 | Stars | 类比 | 借鉴点 |
|------|-------|------|--------|
| BlenderMCP | — | 同架构源头（jjsantos01 明确致谢） | 双组件插件+server 模式 |
| cad-mcp | 本机已有 | CAD 自动化同类思路 | 我们可以对齐 API 风格 |
| FME MCP ULTRA（Agensi 上架） | Free | ETL 管线 MCP 化 | 证明这类工具在 Agensi 有市场 |

---

## 三、qgis-mcp 独特卖点（USP）总结

| 维度 | 我们的优势 | 其他项目状态 |
|------|----------|------------|
| **出版级地图合成** | compose 工具内置完整 A4 横版规范（中文图例、UTM、比例尺、指北针） | 均无，只有"渲染单层快照" |
| **语义符号层** | 政府星/医院十字/学校三角/双线铁路/斜晕线危险区，国标自动识别 | 无 |
| **QA 自动质检** | map_qa.py 七项 PASS/FAIL（页面尺寸/完整性/标注密度/居民地点/比例尺/图例/闭合线注记重复） | 无 |
| **像素级基线回归** | verify_pipeline.py 三段式自检，mean_diff<0.1、变动像素<0.1% | 无 |
| **DEM 地形晕渲底图** | terrarium 瓦片 + numpy 高程设色 + 山体阴影 | 均无 |
| **等高线自动分级** | rule-based labeling 计曲线/首曲线分离，GB/T 20257 合规 | 无 |
| **License** | MIT，明确可商业化 | jjsantos01 无 license |
| **DSH 集成** | cordis.patch.yml 已验证可用，120s 超时配置完整 | 其他项目未适配 DSH |

---

## 四、明显短板（需要诚实标注）

1. **无数据处理能力** —— 不能 buffer/clip/reproject，只负责"输入什么输出什么"
2. **无自然语言交互** —— 用户必须提供 path/name/field 等结构化信息
3. **无坐标系转换工具** —— 只能读 epsg 4326/3857，不做 transform
4. **无多代理并发** —— 单进程单调用
5. **无 Web 发布能力** —— 不生成 WMS/WFS，不托管 tiles

**应对策略：** 在 README "定位声明"段明确说"本工具专注于生产级地图输出，不覆盖空间分析"——扬长避短，避免被拿来和全功能 GIS agent 比。

---

## 五、Agensi 上架策略建议

### 定价
- **$7 一次性**：处于免费（browser-qgis）和 $29（SuperMap Bridge Operator）之间空白带
- 先免费上架 30 天积累第一批评价和真实使用场景反馈
- 之后改付费，保留免费旧版作为"community edition"

### 上架标签
- Category: `Data & Databases` 或 `Technical Documentation`（制图属专业文档产出）
- Tags: `qgis`, `mcp`, `gis`, `cartography`, `map-making`, `pyqgis`, `geospatial`, `headless`

### 上架描述要点（区别于竞品的话术）
1. "不是又一个小众实验品——已经用于横州市域尺度生产图，经 26 张 PNG 基线回归验收"
2. "符合 GB/T 20257.3 国标，政府驻地五角星/医院红十字/铁路双线等符号自动识别"
3. "自带 QA 质检，拒绝'看起来还行但其实要素丢失'的黑盒输出"
4. "专为 DeepSeek Harness / Hermes 设计，plug-and-play，不需要装任何 QGIS 插件"

---

## 六、竞品监控清单

以下项目的后续动态值得关注（每月 grep 一次 issue/pr/release）：
- [ ] Aaa2122/QGIS-MCP（最可能升级制图能力的选手）
- [ ] jjsantos01/qgis_mcp（star 最高，若转向制图方向会形成压力）
- [ ] mengzhuoer/browser-qgis（已在 Agensi 先发，看评分增长）
- [ ] TerraLabAI/QGIS_AI-Agent（若有 MCP 版本推出）
