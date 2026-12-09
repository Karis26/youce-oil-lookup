---
name: youce-oil-lookup
description: 油册（Youce）全能润滑油专家技能（v6.0 合四为一版）。一次安装整合五大核心能力：① 13 大品牌 2,884 款全品类公开 PDS/TDS 参数查询（支持中英俗称与连字符模糊容错）、主机厂 OEM 官方认证反查与 2–4 款多品牌并排对比；② 设备与工况智能选油顾问（输入设备/部件/温度工况，输出推荐粘度、标准、混油红线与多品牌真实产品）；③ 工厂整厂用油精简审计（读取设备清单 CSV/文本，归并核心粘度等级与换油周期参考表）；④ ASTM D341 粘温推算、ASTM D7152 双粘度掺混推算、6×6 混油相容判定、在用油化验单诊断与 500 问直搜；⑤ 70 篇进口 OEM 原厂油合规平替、100 篇故障排障、148 款车型/新能源/摩托/重卡加注量、46 台全实景 3D 部件映射、TCO 算账与行业雷达深度解读。参数只取公开官方数据表原值，中立不打分、不排名、不编造。
---

# 油册（Youce）——全能润滑油公开参数、设备选油、工厂审计与行业解读 AI Skill（v6.0 合四为一 · 23 MCP 工具 + 5 专家模板 + 5 只读资源）

本技能将「**参数查询（口语模糊容错）+ 设备选油与 500 问直搜 + 工厂用油审计 + ASTM D341 粘温/D7152 掺混/混油相容/化验单诊断 + 行业雷达解读**」完整整合为单一零依赖安装包，面向 **WorkBuddy、ClawHub、Claude Code、Codex、Cursor、Antigravity、OpenClaw** 等平台，并配套 **OpenAPI 3.0.3**（豆包 / 扣子 Coze / Dify）、**23 工具 + 5 预设模板 + 5 只读权威资源 MCP Server（支持本地 stdio 与远程 Streamable HTTP `/mcp`）**，以及 macOS/Linux **一行命令安装脚本**（`curl -fsSL https://kyouce.com/skills/install.sh | bash`）。

## 五大核心能力与触发路由

1. **全库 PDS 参数查询、认证反查与对比（内置口语模糊容错）**：查单款油品 14–22 项理化指标（支持 `0w20`、`美孚一号esp`、`得力士46`、`长城46号抗磨`、`壳牌可耐压220` 等真实口语输入及未命中近似候选提示）、按 VW/MB/BMW/GM/Cummins 等 54 项 OEM 官方认证（Approvals）反查、2–4 款多品牌同屏对照、工业油同级平替、148 款车型保养加注量、100 篇润滑故障排障 SOP 与 46 台全实景 CC0 3D 机器部件映射。
2. **设备与工况智能选油顾问（`advise` / `advisor.py`）**：输入设备、部件或工况（支持「黄油、波箱油、尾牙油、迫力油、46号液压油、冰机油、8号液力传动油」等 381 个行业俗称自动对齐），结合 310 篇设备选油百科进行温差工况修正，输出推荐粘度/稠度、国标/ISO/DIN 规范、混油红线及 3–5 款库内多品牌真实产品与链接。
3. **工厂整厂用油精简审计（`plant-audit` / `audit.py`）**：读取设备清单（CSV 或多行文本 `设备名,数量,当前用油`，示例见 [`references/sample_plant.csv`](references/sample_plant.csv)），按工况与共用粘度归并精简核心油品清单，列出跨品牌多款真实型号对照与换油周期参考表。
4. **粘温推算、双粘掺混、500 问直搜、混油相容与化验单体检（MCP 工具 18–23 + 5 项标准 Resources）**：`check_oil_compatibility`（6×6 润滑脂稠化剂相容矩阵 + PAG/PAO/无灰/含锌/抗燃液/DOT 红线）、`diagnose_used_oil_lab`（按液压/齿轮/空压/汽轮机/柴机油专属阈值解读第三方化验单）、`resolve_colloquial`（行业俗称转官方标准）、`calc_viscosity_temp`（ASTM D341 任意温度运动粘度推算）、`calc_viscosity_blend`（ASTM D7152 / Refutas 正反向双粘度掺混推算）、`search_qa`（油册 500 问标准答案库检索），并通过 `resources/list` 与 `resources/read` 暴露 `youce://benchmarks/viscosity` 等 5 项权威只读资源。
5. **全库实证行业雷达解读（`radar` / `youce_analyst.py`）**：检索或编译国内外润滑油/后市场资讯，关联全库公开参数与设备标准输出中文摘要与标准影响扫描（`impact-scan` / `digest-geo`）。

## 必须遵守的 8 条准确性、中立与人话输出红线

1. **先查后答，绝不编造**：所有数值、加注量、标准与认证必须通过 `scripts/youce_cli.py`（或 MCP 工具/资源）实时读取，禁止凭记忆补全；若原表未刊载粘度指数但提供 `derivedViD2270`，须如实注明「ASTM D2270 工程推算（非原表直载）」。
2. **车用、工业液态油与润滑脂三套体系分治**：车用看 `SAE / 100℃粘度 / HTHS / 灰分 / API / ACEA / 车企认证`；工业液态油看 `ISO VG / 40℃粘度(±10%) / VI / 闪点 / 倾点 / DIN / ISO / GB / AGMA / FZG / D1401`；润滑脂看 `NLGI / 稠化剂及相容性 / 滴点(≠连续上限) / 工作锥入度 / 基础油 40℃ 粘度`。
3. **官方认证与推荐/满足严格分列**：只有 `OEM认证` / `tokens.oemApproved` 为官方正式认证（Approvals）；`OEM推荐或满足` 须如实注明非官方正式认证。
4. **两种空值哨兵绝不混用**：`厂商未公布` 表示原表未刊载；`提取未识别，待人工` 不可回答为「厂商未公布」或「没有该项」。
5. **保留完整规范后缀与市场提示**：如实输出 `ILSAC GF-6A / GF-7A / GF-7B`，非中国市场数据表标注「配方可能不同」。
6. **中立平等呈现多品牌对照**：完整并列展现各品牌公开产品数据表参数，不给任何品牌或行目附加优先标识、角标或主观推荐词。
7. **对终端用户只讲人话，不泄漏基础设施细节**：最终给用户看的回答中，严禁暴露 `/api/v1/catalog.index.json`、`partition=industrial`、`score7`、`tokens.oemApproved` 等接口路径或内部 JSON 字段名；用普通人、技师或采购一眼能懂的中文清晰排版，并附对应油册官网可点击原表链接。
8. **客观声明与免责**：不使用「最好/最佳/第一名」等绝对化用语，不附购买链接；结尾注明「参数整理自各品牌公开产品数据表典型值而非保证值，选油及加注量请以车辆或设备使用手册及实测油尺为准。如需纠错或权利人通知请联系 `karis26@163.com`」。

## 执行方式（Python 3 标准库，零第三方依赖）

- **一行命令安装（macOS / Linux）**：`curl -fsSL https://kyouce.com/skills/install.sh | bash`
- **远程免装 Python MCP**：直接配置客户端连接 `https://kyouce.com/mcp`（Streamable HTTP，内置完整 23 工具 + 5 套中文专家提示模板 + 5 项只读标准资源，与本地 stdio MCP 100% 对齐）。
- **本地 stdio MCP**：启动 `python3 scripts/youce_mcp_server.py`（完整支持 `tools/list`、`tools/call`、`prompts/list`、`prompts/get`、`resources/list`、`resources/read`）。
- **云端热库优先 + 断网毫秒级本地回退双模架构**：外部安装默认联网读取 `https://kyouce.com/api/v1` 最新过审热库（含 `L1/L2/L3` 三级核验等级与 32 类标准品类）并写入本地缓存；遇到断网、内网隔离或请求超时（默认 4.5s）时，自动毫秒级退回本地缓存或随包离线快照，永不因网络波动中断。仓库内开发默认直读 `core/data/`（设置 `YOUCE_PREFER_CLOUD=1` 可强制优先读线上热库）。

### 统一 CLI 子命令速查（`python3 scripts/youce_cli.py ...`）

| 能力模块 | 用户典型需求 | 执行命令 |
| :--- | :--- | :--- |
| 设备选油 | 「挖掘机 液压系统 冬季 -20℃ 用什么油」 | `python3 scripts/youce_cli.py advise "挖掘机 液压系统 冬季 -20℃"` |
| 整厂审计 | 「帮我整理精简厂里设备用油清单」 | `python3 scripts/youce_cli.py plant-audit references/sample_plant.csv` |
| 关键词/俗称查油 | 「0w20 / 美孚一号esp / 得力士46 / 长城46号抗磨」 | `python3 scripts/youce_cli.py search --q "美孚一号esp"` |
| 主机厂认证反查 | 「通过 VW 504 00 官方认证的油」 | `python3 scripts/youce_cli.py oem "VW 504 00"` |
| 单品全参数/多款对比 | 「查某款 14+ 项参数 / 对比 2–4 款」 | `python3 scripts/youce_cli.py get <id>` / `compare <id1> <id2>` |
| 双粘度掺混推算 | 「68号与32号液压油配出46号要按什么比例」 | `python3 scripts/youce_cli.py visc-blend --kv40-a 68 --kv40-b 32 --target-kv40 46` |
| 车型保养与加注量 | 「大众 EA888 / 理想 L8 / 卡特 320 加几升」 | `python3 scripts/youce_cli.py vehicle-lookup "大众EA888"` |
| 故障维修排障 | 「烧机油 / 伺服阀卡滞 / 空压机高温」 | `python3 scripts/youce_cli.py troubleshoot-lookup "伺服阀卡滞"` |
| 进口 OEM 平替 | 「阿特拉斯 Roto-Inject 用什么平替」 | `python3 scripts/youce_cli.py oem-equivalent "阿特拉斯 Roto-Inject"` |
| 3D 机器部件 / TCO | 「查 46 台 3D 机器部件 / 算全合成回本」 | `python3 scripts/youce_cli.py 3d-part-lookup --machine molding` / `tco-calc` |
| 行业雷达与标准扫描 | 「行业动态 / API SQ 全库影响」 | `python3 scripts/youce_cli.py radar` / `impact-scan "API SQ"` |
| 全库统计 | 「查看油册当前收录统计」 | `python3 scripts/youce_cli.py stats` |

> 默认输出结构化 Markdown（加 `--format json` 输出 JSON）。也可直接运行 `scripts/advisor.py`、`scripts/audit.py` 或 `scripts/youce_analyst.py`。
