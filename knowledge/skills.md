# 油册（Youce）AI Skills & MCP 开放工具手册（v6.0 · 23 工具 + 5 专家模板 + 5 只读资源）

> 在线试玩与各平台安装教程：https://kyouce.com/skills/index.html ｜ OpenAPI 3.0.3：https://kyouce.com/api/v1/openapi.json ｜ MCP 发现端点：https://kyouce.com/.well-known/mcp.json

## 接入方式
- **Claude Code / Cursor / Antigravity / Codex（本地零依赖 Python stdio MCP）**：下载 `https://kyouce.com/skills/downloads/youce-oil-lookup-skill.zip`，运行 `python3 scripts/youce_mcp_server.py`，设置 `YOUCE_API_BASE=https://kyouce.com/api/v1`。
- **扣子（Coze）/ Dify / 豆包工作**：直接通过 URL 导入 OpenAPI `https://kyouce.com/api/v1/openapi.json`（鉴权选“无”）。
- **远程只读 Streamable HTTP MCP**：`POST https://kyouce.com/mcp`（JSON-RPC 2.0，同时支持 `tools/list`、`prompts/list`、`resources/list`）。

## 核心 23 项只读工具（内置中英口语/连字符模糊容错）
- 油品检索与核对：`search_oils`、`lookup_oem`、`get_oil`、`compare_oils`、`get_sae_benchmark`、`get_brands`
- 设备与 3D 选油：`advise_equipment_oil`、`lookup_equipment_lubricant`、`lookup_3d_machine_part`、`lookup_vehicle_maintenance`、`resolve_colloquial`、`search_qa`
- 工业与企业 B2B：`match_industrial_oil`、`lookup_oem_equivalent`、`audit_plant_lubricants`、`calc_tco_roi`、`check_oil_compatibility`、`diagnose_used_oil_lab`、`calc_viscosity_temp`、`calc_viscosity_blend`
- 排障与行业雷达：`diagnose_lubricant_fault`、`get_industry_radar`、`get_radar_article`

## 标准 MCP 只读权威资源（Resources）
- `youce://benchmarks/viscosity`（跨品牌 SAE / ISO VG 粘度实测中位数基准）
- `youce://dictionary/colloquial-cn`（中国汽修与工厂润滑油俗称→标准映射词典）
- `youce://compatibility/matrix-6x6`（6×6 润滑脂稠化剂 + 基础油混油相容矩阵）
- `youce://catalog/brands-overview`（13 大品牌 2884 款收录与原表核验总览）
- `youce://standards/industrial-vs-automotive`（车用与工业独立参数体系与红线速查）
