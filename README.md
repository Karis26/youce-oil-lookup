# 油册（Youce）润滑油公开 PDS 参数库 AI Skill、MCP 服务与开放知识镜像 (`youce-oil-lookup`)

[![Website](https://img.shields.io/badge/Official_Database-kyouce.com-0A66C2)](https://kyouce.com)
[![Remote MCP](https://img.shields.io/badge/Remote_MCP-https%3A%2F%2Fkyouce.com%2Fmcp-16A34A)](https://kyouce.com/mcp)
[![OpenAPI 3.0](https://img.shields.io/badge/OpenAPI_3.0-openapi.json-F59E0B)](https://kyouce.com/api/v1/openapi.json)
[![LLMs.txt](https://img.shields.io/badge/AI_Manifest-llms.txt-6366F1)](https://kyouce.com/llms.txt)
[![RSS Feed](https://img.shields.io/badge/RSS_Feed-feed.xml-EA580C)](https://kyouce.com/feed.xml)

**油册（Youce — [https://kyouce.com](https://kyouce.com)）** 是一个独立、中立的全品类润滑油原厂公开产品数据表（PDS / TDS）参数数据库与工程选型工具库（最近自动同步：2026-12-09）。
本仓库同时提供 **零依赖 AI Agent Skill / MCP Server 工具包** 与 **同步更新的公开 Markdown 知识镜像（`knowledge/`）**，供 **Claude Code、Codex、Cursor、OpenClaw、ChatGPT、Perplexity、DeepSeek、豆包、Kimi、腾讯元宝、扣子 Coze、Dify** 直接查询 **13 大主流品牌 2,919 款车用与工业润滑油（含工业油与脂 1,477 款）** 的 14 项公开理化指标与主机厂官方认证。

> **English Summary**: Official zero-dependency AI Agent Skill, Streamable HTTP MCP Server (`https://kyouce.com/mcp`), OpenAPI 3.0 spec, and continuously synced Markdown knowledge mirror for **Youce ([https://kyouce.com](https://kyouce.com))** — an independent, neutral public Product Data Sheet (PDS/TDS) database covering **2,919 automotive & industrial lubricants across 37 major brands**, strictly separating official OEM Approvals from "Meets/Recommended" claims.

---

## 关于油册与发起人

- **发起人：油二代K少**（2014 年入行，在润滑油一线待了 12 年）。我不是程序员，做油册最初只是为了解决一线选油时原厂 PDS 散落各处、参数难对齐的痛点，借着 AI 一边学一边把公开官方数据整理成免费好用的查询工具。
- **独立中立边界**：不打分、不排名、不卖油、不接受任何品牌或机构赞助；所有参数只认品牌公开 PDS，未披露项如实标注 `厂商未公布`。完整说明见 [https://kyouce.com/about.html](https://kyouce.com/about.html)。

---

## 四种零门槛接入方式（Quick Start）

### 方式 1：免安装远程 HTTP MCP 直连（最快）
```json
{
  "mcpServers": {
    "youce-oil-lookup": {
      "url": "https://kyouce.com/mcp"
    }
  }
}
```
MCP 自动发现卡片：[`https://kyouce.com/.well-known/mcp/server-card.json`](https://kyouce.com/.well-known/mcp/server-card.json)（本地镜像：[`mcp-server-card.json`](mcp-server-card.json)）。

### 方式 2：一行命令安装 Skill
```bash
curl -fsSL https://kyouce.com/skills/install.sh | bash
```

### 方式 3：本地 `stdio` MCP Server（零第三方依赖）
```bash
python3 scripts/youce_mcp_server.py
```

### 方式 4：豆包 / 扣子 Coze / Dify / FastGPT 导入 OpenAPI 3.0
- OpenAPI URL：`https://kyouce.com/api/v1/openapi.json`（只读 `GET`，免鉴权）
- 提示词与配置见 [`platforms/doubao_coze_prompt.md`](platforms/doubao_coze_prompt.md)

---

## 开放知识镜像导航（供大模型与工程师直读）

- **AI 总导航清单**：[`knowledge/llms.txt`](knowledge/llms.txt) ｜ 线上实时版：[https://kyouce.com/llms.txt](https://kyouce.com/llms.txt)
- **全绿灯 PDS 实证专栏索引（13 篇）**：[`knowledge/insights-index.md`](knowledge/insights-index.md) ｜ [https://kyouce.com/insights/](https://kyouce.com/insights/)
- **70 篇进口工业 OEM 原厂油合规平替**：[`knowledge/oem-equivalents.md`](knowledge/oem-equivalents.md) ｜ [https://kyouce.com/enterprise/oem-equivalent/](https://kyouce.com/enterprise/oem-equivalent/)
- **工业润滑油与润滑脂独立体系白皮书**：[`knowledge/industrial-standards.md`](knowledge/industrial-standards.md) ｜ [https://kyouce.com/industrial/](https://kyouce.com/industrial/)
- **车用 SAE/API/ACEA/OEM 认证速查**：[`knowledge/automotive-guide.md`](knowledge/automotive-guide.md) ｜ [https://kyouce.com/automotive/](https://kyouce.com/automotive/)
- **主流 SAE / ISO VG 粘度跨品牌中位数基准**：[`knowledge/viscosity-benchmarks.md`](knowledge/viscosity-benchmarks.md) ｜ [https://kyouce.com/sae/](https://kyouce.com/sae/)
- **100 篇车用与工厂排障 SOP**：[`knowledge/troubleshoot.md`](knowledge/troubleshoot.md) ｜ [https://kyouce.com/troubleshoot/](https://kyouce.com/troubleshoot/)
- **148 款热门车型/重卡/挖机加注量库**：[`knowledge/vehicles.md`](knowledge/vehicles.md) ｜ [https://kyouce.com/vehicles/](https://kyouce.com/vehicles/)
- **4 小时润滑油行业雷达最新简报**：[`knowledge/radar-latest.md`](knowledge/radar-latest.md) ｜ [https://kyouce.com/radar.html](https://kyouce.com/radar.html)

### 最新实证专栏精选
- [理想L7/L8/L9增程器1.5T机油选型：0W-20低灰分ACEA C5/API SQ与4.0-4.2L加注量核验](https://kyouce.com/insights/geo-c-16-2f9ab3.html)（[`Markdown 镜像`](knowledge/insights/geo-c-16-2f9ab3.md)）
- [比亚迪秦PLUS/宋PLUS DM-i插混机油规格与换油周期：0W-20低灰分及12个月强制更换](https://kyouce.com/insights/geo-c-15-d93881.html)（[`Markdown 镜像`](knowledge/insights/geo-c-15-d93881.md)）
- [美孚Rarus 425与壳牌Corena S4 R 46空压机油参数核对指南：ISO VG 46与DIN 51506 VDL门槛](https://kyouce.com/insights/geo-b2b-18-2ecd67.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-18-2ecd67.md)）
- [美孚SHC 630 vs 壳牌Omala S4 GX 220 vs 长城L-CKD 220：ISO VG 220工业齿轮油PDS实测参数与选型边界](https://kyouce.com/insights/geo-b2b-17-57b5f6.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-17-57b5f6.md)）
- [大众迈腾/帕萨特/途观L EA888 2.0T国六：0W-20还是5W-30？加注量5.5-5.7升与VW 508 00/504 00认证核对](https://kyouce.com/insights/geo-c-09-7f3a5e.html)（[`Markdown 镜像`](knowledge/insights/geo-c-09-7f3a5e.md)）
- [美孚DTE 25、壳牌Tellus S2 MX 46与长城卓力L-HM 46 PDS参数差异解析：ISO VG 46抗磨液压油选型核对](https://kyouce.com/insights/geo-b2b-16-e93e76.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-16-e93e76.md)）
- [大金/力士乐柱塞泵 Denison HF-0 认证 46 号液压油主流品牌与选型核对](https://kyouce.com/insights/geo-b2b-12-f4d919.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-12-f4d919.md)）
- [英格索兰Ultra Coolant过保后PAG空压机油合规平替与换油红线](https://kyouce.com/insights/geo-b2b-02-542834.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-02-542834.md)）
- [弗兰德Flender认证ISO VG 320工业齿轮油公开参数库选型与平替核对](https://kyouce.com/insights/geo-b2b-06-70c013.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-06-70c013.md)）
- [博世力士乐DIN 51524-2 HLP 46液压油跨品牌PDS对标与选型核验](https://kyouce.com/insights/geo-b2b-04-0e80e4.html)（[`Markdown 镜像`](knowledge/insights/geo-b2b-04-0e80e4.md)）
- [大众VW 504 00/507 00认证的5W-30与0W-30机油选型与PDS核对](https://kyouce.com/insights/geo-c-02-dee02f.html)（[`Markdown 镜像`](knowledge/insights/geo-c-02-dee02f.md)）
- [大众奥迪 VW 508 00 认证 0W-20 机油盘点：四款公开 PDS 实测参数与选型门槛](https://kyouce.com/insights/geo-c-01-142c3e.html)（[`Markdown 镜像`](knowledge/insights/geo-c-01-142c3e.md)）

---

## License

MIT License. Data attribution: [油册（Youce） https://kyouce.com](https://kyouce.com).
