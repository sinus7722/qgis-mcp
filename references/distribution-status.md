# qgis-mcp 分发/注册状态

更新：2026-12-07（维护人：Hermes，例行跟进见每日对账）

| 渠道 | 状态 | 入口 / 备注 |
|---|---|---|
| GitHub 仓库 | ✅ public | https://github.com/sinus7722/qgis-mcp（MIT） |
| GitHub Releases | ✅ v0.2.0 | https://github.com/sinus7722/qgis-mcp/releases/tag/v0.2.0 |
| 官方 MCP Registry | ✅ active | `io.github.sinus7722/qgis-mcp` v0.2.0，OCI 包，tag push v* 自动发布（publish-mcp.yml，OIDC） |
| GHCR 镜像 | ✅ 匿名可拉 | `ghcr.io/sinus7722/qgis-mcp:latest` / `:0.2.0`（master push 发 latest；tag push 发版本） |
| Agensi | ✅ Live (Free) | https://www.agensi.io/skills/qgis-mcp；creator 页 slug=`qgis-lab`（30 天锁定） |
| Glama | ✅ 已收录 | https://glama.ai/mcp/servers/sinus7722/qgis-mcp 已上线（12-07 实测 200，12-08 复核，profile 完整：README 中英、MIT、4 tools、integrations、maintainer 数据） |
| awesome-mcp-servers | ⏳ PR open | punkpeye/awesome-mcp-servers#21445；12-08 已评论告知 Glama+官方 Registry 上线，申请摘 `missing-glama` 标签，等维护者 |
| mcprush.com | ✅ 已自动收录（未 claim） | 12-08 邮件：对方抓 GHCR 镜像自动上架 https://mcprush.com/sinus7722/qgis-mcp-headless-qgis-cartography 。可选：免费 claim 获得管理/分析工具；托管与变现报价与"弃云端托管+开源免费"决策冲突，暂不 claim，观望流量真实性 |

## 复跑注册表发布

1. 改 `server.json`（description ≤100 字符；repository 必填 `url` + `source`，建议带 GitHub 数字 `id`）
2. `git tag -d vX.Y.Z && git push origin :refs/tags/vX.Y.Z`，重新打 tag 并 push
3. tag 挪动会把 GitHub release 变 Draft，需 `gh release edit vX.Y.Z --draft=false`
4. 验证：`curl "https://registry.modelcontextprotocol.io/v0/servers?search=qgis"`（注意 API 前缀是 `/v0/servers`，不是 `/v0/search`）
