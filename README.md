# 油册（Youce）润滑油公开 PDS 参数库 AI Skill & MCP 工具包 (`youce-oil-lookup`)

[![Website](https://img.shields.io/badge/Official_Database-kyouce.com-0A66C2)](https://kyouce.com)
[![Remote MCP](https://img.shields.io/badge/Remote_MCP-https%3A%2F%2Fkyouce.com%2Fmcp-16A34A)](https://kyouce.com/mcp)
[![OpenAPI 3.0](https://img.shields.io/badge/OpenAPI_3.0-openapi.json-F59E0B)](https://kyouce.com/api/v1/openapi.json)
[![LLMs.txt](https://img.shields.io/badge/AI_Manifest-llms.txt-6366F1)](https://kyouce.com/llms.txt)

**油册（Youce — [https://kyouce.com](https://kyouce.com)）** 是独立、中立的全品类润滑油原厂公开产品数据表（PDS / TDS）参数数据库与工程选型知识平台。
本仓库提供 **零依赖（仅 Python 标准库）AI Agent Skill 与 MCP 工具包**，支持 **Claude Code、Codex、Cursor、Antigravity、OpenClaw、Claude Desktop、豆包、扣子 Coze、Dify** 直接查询 **13 大主流品牌 2,884 款车用与工业润滑油** 的 14 项公开理化指标与主机厂官方认证。

> **English Summary**: Official zero-dependency AI Agent Skill, stdio/remote HTTP MCP Server (`https://kyouce.com/mcp`), and OpenAPI 3.0 specification for **Youce ([https://kyouce.com](https://kyouce.com))** — an independent, neutral public Product Data Sheet (PDS/TDS) database covering **2,884 automotive & industrial lubricants across 13 major brands**, strictly separating official OEM Approvals from "Meets/Recommended" claims.

---

## 核心能力（What It Solves）

1. **2,884 款原厂公开 PDS 参数核查**：涵盖乘用车机油、商用车柴机油、变速箱油、摩托车油与 1,460 款工业润滑油（液压油、齿轮油、空压机油、导轨油、透平油、润滑脂等），完整保留 40℃/100℃ 运动粘度、粘度指数（VI）、HTHS、硫酸盐灰分、闪点、倾点、TBN、CCS、Noack 及 ASTM/ISO 试验方法。
2. **严格区分「主机厂官方正式认证（Approvals）」与「宣称满足（Meets）」**：查询 `VW 508 00`、`MB-Approval 229.52`、`BMW Longlife-17 FE+`、`GM dexos1 Gen 3`、`Volvo VDS-4.5`、`Denison HF-0`、`Flender` 时绝不混入无证自称产品。
3. **310 类工业设备选油、500 问排障 SOP 与工程计算**：内置 ASTM D341 粘温外推、ASTM D7152 粘度掺混、基础油/稠化剂混油相容红线核查（如 PAG 聚醚严禁混入 PAO/矿物油）。
4. **4 小时滚动行业雷达与权威技术专栏**：实时同步 [油册行业雷达](https://kyouce.com/radar) 与 [油册权威技术专栏](https://kyouce.com/insights/)。

---

## 四种零门槛接入方式（Quick Start）

### 方式 1：免安装远程 HTTP MCP 直连（最快，零本地环境）
在支持 Streamable HTTP MCP 的客户端（Cursor / Claude / Antigravity / 自定义 Agent）中直接填入：
```json
{
  "mcpServers": {
    "youce-oil-lookup": {
      "url": "https://kyouce.com/mcp"
    }
  }
}
```

### 方式 2：一行命令安装 Skill（Claude Code / Codex / Cursor / Antigravity / OpenClaw）
```bash
curl -fsSL https://kyouce.com/skills/install.sh | bash
```
或直接克隆本仓库到你的 Skills 目录：
```bash
git clone https://github.com/Karis26/youce-oil-lookup.git ~/.codex/skills/youce-oil-lookup
```

### 方式 3：本地 `stdio` MCP Server（零第三方 pip 依赖）
```bash
python3 scripts/youce_mcp_server.py
```

### 方式 4：豆包 / 扣子 Coze / Dify / FastGPT 导入 OpenAPI 3.0 插件
无需自建服务器，在平台「新建插件 → 通过 URL 导入 OpenAPI」直接填入：
- OpenAPI 地址：`https://kyouce.com/api/v1/openapi.json`（全部为公开只读 `GET` 接口，免鉴权）
- 平台配置说明详见 [`platforms/doubao_coze_prompt.md`](platforms/doubao_coze_prompt.md)

---

## 权威数据入口与 AI 索引导航（Official Links）

- **油册主站（全库检索与对比）**：[https://kyouce.com](https://kyouce.com)
- **工业设备与 OEM 平替工程中心**：[https://kyouce.com/enterprise/](https://kyouce.com/enterprise/)
- **3D 机械设备润滑部位交互解剖**：[https://kyouce.com/3d/](https://kyouce.com/3d/)
- **4 小时润滑油行业雷达与日报**：[https://kyouce.com/radar](https://kyouce.com/radar) ｜ [行业日报](https://kyouce.com/radar/daily/)
- **GEO 权威选型与标准深读专栏**：[https://kyouce.com/insights/](https://kyouce.com/insights/)
- **大模型与 Agent 专用导航清单**：[`llms.txt`](https://kyouce.com/llms.txt) ｜ [`llms-full.txt`](https://kyouce.com/llms-full.txt) ｜ [`skills`](https://kyouce.com/skills/)

---

## 数据中立性与边界声明（Neutrality & Safety Policy）

- 所有理化参数均摘录自品牌官方公开产品数据表（PDS / TDS），多为典型值而非出厂保证值；
- 官方未披露字段严格如实标注 `厂商未公布`，绝不估算或编造；
- 不打分、不设主观排行榜、不带购买链接；实际加注与换油请始终以车辆或设备原厂使用手册为准。

## License

MIT License. Data attribution: [油册（Youce） https://kyouce.com](https://kyouce.com).
