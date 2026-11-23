# qgis-mcp

无头 QGIS 制图 MCP server，给 DSH 用。QGIS 3.44.12 LTR 自带 Python 3.12 + PyQGIS，全程不开 GUI。

## 文件

- `server.py` — FastMCP server，3 个工具（info / render / batch_render），stdio 传输
- `qgis_env.bat` — 启动器：复刻 OSGeo4W 环境变量 → offscreen → 拉起 server.py
- `smoke.py` / `test_mcp_client.py` — 两级测试（渲染核心 / MCP 协议）
- `out\` — 输出根目录（路径白名单，越界写盘会被拒）

## 已验证（2026-11-21）

用 `D:\资料\SINUS-旧账号备份\GIS_Data` 真实数据：
- hengzhou.shp（横州市边界，EPSG:4490）+ river + disaster_points 叠加渲染 → PNG 正确
- 中文标题用 PIL 光栅化（offscreen 下 QPainter 画字会 0xC0000005 崩）
- MCP stdio 全握手：list_tools → call info → call render → PNG 落盘 ✅

## 接进 DSH

已写入 cordis.patch.yml（mcp-cad 之后），条目 id: `mcp-qgis`。**重启 DSH 生效**。
回滚 = 删那段 + 重启。

## 坑（改之前必读）

1. `qgis_env.bat` 必须**纯 ASCII**——cmd 按 GBK 解析，UTF-8 中文注释会把脚本撕碎（`'thon' 不是内部或外部命令`）
2. bat 里 `set PYTHONPATH=...` 不带 `%PYTHONPATH%` 追加——继承的 hermes venv（cp311 pydantic_core）会让 QGIS py312 当场崩
3. 不要 call `python-qgis-ltr.bat`（最后一行是 `python %*`，REPL 死锁）；只 call `o4w_env.bat`，其余手工复刻
4. offscreen 平台 QPainter/QFontDatabase 会崩，文字一律 PIL（QGIS 自带 Pillow 12.x）
5. QGIS 升级换路径后要改 `qgis_env.bat` 第 5 行的根路径
