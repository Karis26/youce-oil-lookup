#!/usr/bin/env python3
"""Zero-dependency read-only stdio MCP Server for Youce (油册) lubricant database.

Speaks JSON-RPC 2.0 over stdio (newline-delimited JSON, compatible with MCP clients
such as Claude Desktop, Cursor, WorkBuddy MCP, Antigravity, etc.).

Usage:
  YOUCE_API_BASE=https://kyouce.com/api/v1 python3 scripts/youce_mcp_server.py
  # Or run directly inside the local Youce repository without env vars.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Ensure sibling youce_cli.py is importable regardless of working directory
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import youce_cli as cli  # noqa: E402

SERVER_INFO = {"name": "youce-oil-lookup", "version": "6.0.0"}
PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_oils",
        "description": "按关键词、品类（汽机油/商用车/变速箱/摩托/工业油）、工业油细分场景标签、品牌、SAE/ISO VG 粘度与行业规格检索油册（Youce）公开 PDS 油品库。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "关键词，如 '美孚 ESP 5W-30'"},
                "partition": {"type": "string", "enum": ["all", "gasoline", "commercial", "transmission", "motorcycle", "industrial"], "default": "all"},
                "brand": {"type": "string", "description": "品牌名，如 美孚 / 壳牌 / 嘉实多 / 力魔"},
                "sae": {"type": "string", "description": "粘度等级，如 0W-20 / 5W-30 / ISO VG 46"},
                "usage": {"type": "string", "description": "场景或工业油细分标签，如 抗磨液压油 / 工业闭式齿轮油 / 国六GPF低灰"},
                "api": {"type": "string", "description": "API 规格，如 API SQ / API SP"},
                "acea": {"type": "string", "description": "ACEA 规格，如 ACEA C3 / ACEA C5"},
                "limit": {"type": "integer", "default": 12, "minimum": 1, "maximum": 50},
            },
        },
    },
    {
        "name": "lookup_oem",
        "description": "按主机厂官方认证号反查机油（严格只查官方正式认证 Approvals，不含厂商宣称满足 Meets），如 'VW 504 00'、'MB-Approval 229.52'、'BMW LL-17FE+'。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert": {"type": "string", "description": "主机厂认证号或简称"},
                "sae": {"type": "string", "description": "可选粘度筛选，如 0W-20 / 5W-30"},
                "brand": {"type": "string", "description": "可选品牌筛选"},
                "limit": {"type": "integer", "default": 15, "minimum": 1, "maximum": 50},
            },
            "required": ["cert"],
        },
    },
    {
        "name": "get_oil",
        "description": "按油品 ID 获取完整 14 项公开 PDS 理化参数（含 40℃/100℃粘度、VI、闪点、倾点、TBN、HTHS、灰分、CCS、MRV、Noack、磷含量、色度）与试验方法。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "油品唯一 ID（可先通过 search_oils 或 lookup_oem 获取）"}},
            "required": ["id"],
        },
    },
    {
        "name": "compare_oils",
        "description": "将 2 至 4 款不同或同品牌油品并排对照全部 14 项原厂 PDS 理化参数与 OEM 官方认证差异（客观展示，不打分不排名）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "maxItems": 4,
                    "description": "2-4 个油品 ID 列表",
                }
            },
            "required": ["ids"],
        },
    },
    {
        "name": "get_sae_benchmark",
        "description": "查看主流 SAE / ISO VG 粘度等级（0W-8 至 ISO VG 68）的跨品牌 100℃ 粘度与 HTHS 工程中位数和分布区间。",
        "inputSchema": {
            "type": "object",
            "properties": {"sae": {"type": "string", "description": "可选指定粘度，如 0W-20、5W-30；留空返回全部主流粘度"}},
        },
    },
    {
        "name": "get_brands",
        "description": "查看油册收录的所有润滑油品牌全景统计（SKU 总量、百款原表核验数、含 OEM 认证数与品类分布）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_industry_radar",
        "description": "查询油册近半年车用与工业润滑油行业雷达中文详报列表（每 6 小时自动刷新，支持按 domain=automotive|industrial 分类）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "enum": ["", "automotive", "industrial"], "default": ""},
                "topic": {"type": "string", "enum": ["", "standards", "brands", "aftermarket", "nev_hybrid", "industrial"], "default": ""},
                "q": {"type": "string", "description": "关键词过滤"},
                "limit": {"type": "integer", "default": 8, "minimum": 1, "maximum": 30},
            },
        },
    },
    {
        "name": "get_radar_article",
        "description": "按雷达事件 ID 获取油册站内独立中文深度详报（核心导读 + 3 条事实要点 + 对门店/工厂采购的业务影响 + 原文媒体出处）。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "雷达事件 ID（可先通过 get_industry_radar 获取）"}},
            "required": ["id"],
        },
    },
    {
        "name": "match_industrial_oil",
        "description": "工业润滑油跨品牌同级参数对标（如输入 'Tellus S2 MX 46'、'Omala 220'、'长城 L-HM 46'），按同设备工况 + 同 ISO VG / 40℃ 粘度 ±12% + DIN/ISO/国标规范列出客观候选并提示 PAG/无灰混油红线。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "工业油型号关键词"},
                "limit": {"type": "integer", "default": 8, "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "lookup_equipment_lubricant",
        "description": "按机器设备、机型品牌或机械部件（如'挖掘机液压杆'、'海天注塑机'、'SEW减速机'、'发那科电主轴'、'岸桥齿轮箱'、'采煤机摇臂'、'压砖机'、'储能液冷'、'汽车刹车油'）检索油册全行业权威设备选油百科，返回国标/ISO/DIN规范、混油红线与油册实测库多品牌真实匹配油品。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "设备名、机型品牌、部位或润滑故障关键词"},
                "category": {"type": "string", "description": "可选行业分类：automotive / construction / hydraulic-molding / gearbox-heavy / cnc-metalworking / textile-paper / compressor-turbine / grease-bearing / food-pharma-clean / diagnostics-sop / agri-forestry / marine-port / petrochem-energy / building-print-pack"},
                "limit": {"type": "integer", "default": 4, "minimum": 1, "maximum": 12},
            },
            "required": ["query"],
        },
    },
    {
        "name": "lookup_3d_machine_part",
        "description": "查询油册 3D 整机解剖选油工作台（46 台跨行业设备，涵盖车用/重卡/新能源/矿山/智能工厂/风电储能/石化煤化工/建材印刷/食品冷链/农林港口船舶）核心部件的推荐油品、红线与真实多品牌 SKU 及 3D 页面直达链接。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "machine": {"type": "string", "description": "可选机器 ID，如 car / excavator / cnc / wind-turbine / port-gantry-crane / coal-shearer / bess-substation / ceramic-tile-press / cold-chain-reefer", "default": ""},
                "part": {"type": "string", "description": "可选部件关键词，如 hydraulic / engine / spindle / slideway / chain / brake / mold / air_end"},
            },
        },
    },
    {
        "name": "lookup_vehicle_maintenance",
        "description": "查询油册热门乘用车、新能源混动、重卡牵引车与挖掘机的原厂保养用油手册：推荐粘度、参考加注升数、主机厂认证号、换油周期及多品牌匹配真油对照。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "车型、发动机代号、重卡或挖机型号，如 '大众EA888'、'丰田混动'、'重汽MC11'、'卡特320'"},
                "category": {"type": "string", "description": "可选分类过滤"},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "diagnose_lubricant_fault",
        "description": "检索油册 100 篇车用与工厂/工程机械润滑故障维修排障指南（如烧机油、乳化、GPF 堵塞、湿式双离合顿挫、伺服阀卡滞、空压机高温结焦、减速机温升点蚀），返回根本机理、HowTo 排查步骤、安全红线与匹配油品。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "故障现象或关键词"},
                "category": {"type": "string", "enum": ["", "automotive", "industrial"], "default": ""},
                "limit": {"type": "integer", "default": 4, "minimum": 1, "maximum": 12},
            },
            "required": ["query"],
        },
    },
    {
        "name": "lookup_oem_equivalent",
        "description": "面向工厂设备科与 B2B 采购：反查 70 款进口设备 OEM 原厂天价专用油（如阿特拉斯 Roto-Inject、力士乐、SEW、弗兰德、克鲁勃、卡特、小松）的合规跨品牌平替油品、基础油相容性与换油冲洗 SOP。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "原厂油型号、主机厂品牌或设备名"},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "calc_tco_roi",
        "description": "企业工厂/车队「矿物油升级全合成润滑油」年度 TCO 总拥有成本与投资回本周期确定性计算器（涵盖油品采购差额、减少停机换油/危废处置与保守节电估算）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "liters": {"type": "number", "default": 1200, "description": "年基准矿油用量（升）"},
                "price_mineral": {"type": "number", "default": 26, "description": "矿油采购单价（元/升）"},
                "price_synthetic": {"type": "number", "default": 58, "description": "合成油采购单价（元/升）"},
                "drain_mult": {"type": "number", "default": 2.5, "description": "合成油换油期延长倍数"},
                "power_kw": {"type": "number", "default": 110, "description": "设备主电机功率（kW）"},
                "run_hours": {"type": "number", "default": 6000, "description": "年运行时长（小时）"},
                "elec_price": {"type": "number", "default": 0.75, "description": "工业电价（元/kWh）"},
                "energy_save_pct": {"type": "number", "default": 2.2, "description": "保守节电百分比（%）"},
                "downtime_cost": {"type": "number", "default": 6000, "description": "单次停机换油+危废处置成本（元）"},
            },
        },
    },
    {
        "name": "advise_equipment_oil",
        "description": "设备与工况智能选油顾问：输入设备、部件或工况（如 '挖掘机 液压系统 冬季 -20℃'、'螺杆空压机'、'CNC 导轨'），自动修正温差工况，返回推荐粘度、应满足标准、混油红线与多品牌真实产品对照。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "设备、部件或工况描述"},
                "limit": {"type": "integer", "default": 5, "minimum": 3, "maximum": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "audit_plant_lubricants",
        "description": "工厂整厂用油精简审计：输入设备清单多行文本（每行 '设备名,数量,当前用油'），将分散油品科学归并为核心粘度/品类，输出多品牌对照与保守换油周期参考表。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "equipment_text": {"type": "string", "description": "设备清单文本，每行格式：设备名,数量,当前用油"},
            },
            "required": ["equipment_text"],
        },
    },
    {
        "name": "check_oil_compatibility",
        "description": "判定两种润滑脂稠化剂（6×6 工程矩阵：锂基/复合锂/磺酸钙/聚脲/复合铝/膨润土）或两种液态润滑油基础油/添加剂（矿物/PAO/PAG聚醚/酯类/含锌/无灰/抗燃液/DOT制动液）是否相容及切换冲洗红线。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_a": {"type": "string", "description": "油品或稠化剂 A，如 '聚脲脂' 或 'PAG聚醚齿轮油'"},
                "item_b": {"type": "string", "description": "油品或稠化剂 B，如 '复合锂基脂' 或 'PAO合成齿轮油'"},
                "kind": {"type": "string", "enum": ["auto", "grease", "liquid"], "default": "auto"},
            },
            "required": ["item_a", "item_b"],
        },
    },
    {
        "name": "diagnose_used_oil_lab",
        "description": "按油种专属警戒阈值解读第三方在用油化验单（支持抗磨液压油、工业齿轮油、螺杆空压机油、汽轮机油、国六重卡柴机油），覆盖粘度变化率、水分 ppm、TAN 增幅或 TBN 残余、铁磨损 Fe 与 NAS 清洁度。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "oil_type": {"type": "string", "enum": ["hydraulic", "gear", "compressor", "turbine", "diesel"], "default": "hydraulic"},
                "kv_delta_pct": {"type": "number", "description": "运动粘度相对新油变化率（%，如 +12 或 -14）", "default": 0},
                "water_ppm": {"type": "number", "description": "水分含量（ppm，1000ppm=0.1%）", "default": 0},
                "acid_val": {"type": "number", "description": "工业油填 TAN 相对新油增幅，柴机油填 TBN 残余值（mgKOH/g）", "default": 0},
                "fe_ppm": {"type": "number", "description": "铁磨损元素 Fe（ppm）", "default": 0},
                "nas_grade": {"type": "integer", "description": "可选颗粒清洁度 NAS 1638 等级（如 7/8/9/10/11）", "default": 0},
            },
            "required": ["oil_type"],
        },
    },
    {
        "name": "resolve_colloquial",
        "description": "将中国车主、汽修与工厂常用行业俗称（如波箱油、尾牙油、迫力油、46号液压油、黄油、斗销黄油、冰机油、8号液力传动油、蓝黄油）转译为官方 PDS 标准名称、执行规范与避坑要点。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "口语或俗称关键词，如 '波箱油'、'46号液压油'、'斗销黄油'"},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "calc_viscosity_temp",
        "description": "依据 ASTM D341 Walther 双对数粘温方程，由 40℃ 与 100℃ 实测运动粘度推算任意运行温度（-20°C 至 150°C）下的运动粘度曲线，并自动判定 ISO VG、SAE J300 区间及冷启动抽空/高温低粘风险。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kv40": {"type": "number", "description": "40℃ 运动粘度（mm²/s），如 46.0"},
                "kv100": {"type": "number", "description": "100℃ 运动粘度（mm²/s），如 6.8"},
                "target_temp": {"type": "number", "default": 60, "description": "目标工况油温（°C，范围 -20 到 150）"},
            },
            "required": ["kv40", "kv100"],
        },
    },
    {
        "name": "search_qa",
        "description": "直接检索油册 500 问用油常见问题权威答案库（涵盖车主、汽修门店、重卡车队、工程机械农机、工厂设备科与企业采购），返回结论置顶答案与原文链接。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "问题或场景关键词，如 '挖掘机液压油 46 还是 68'、'国六 GPF 灰分'、'空压机积碳'"},
                "category": {"type": "string", "enum": ["", "owner", "workshop", "fleet", "machinery", "factory", "procurement"], "default": ""},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "calc_viscosity_blend",
        "description": "依据 ASTM D7152 / Refutas 粘度掺混指数（VBI），推算同体系两种不同运动粘度油品的混合粘度（正向）或达到目标粘度所需的掺混比例（反向），并核查基础油/添加剂混油红线。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kv40_a": {"type": "number", "description": "油品 A 的 40℃ 运动粘度（mm²/s），如 68.0"},
                "kv40_b": {"type": "number", "description": "油品 B 的 40℃ 运动粘度（mm²/s），如 32.0"},
                "ratio_a_pct": {"type": "number", "description": "正向模式：油品 A 占比百分比（1–99），留空并填写 target_kv40 则进入反向求比例模式"},
                "target_kv40": {"type": "number", "description": "反向模式：期望达到的混合 40℃ 运动粘度（mm²/s），如 46.0"},
                "kv100_a": {"type": "number", "description": "可选：油品 A 的 100℃ 运动粘度（mm²/s）"},
                "kv100_b": {"type": "number", "description": "可选：油品 B 的 100℃ 运动粘度（mm²/s）"},
                "chem_a": {"type": "string", "description": "可选：油品 A 化学体系（如 PAG聚醚 / PAO合成烃 / 含锌液压）", "default": ""},
                "chem_b": {"type": "string", "description": "可选：油品 B 化学体系", "default": ""},
            },
            "required": ["kv40_a", "kv40_b"],
        },
    },
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "youce://benchmarks/viscosity",
        "name": "跨品牌 SAE / ISO VG 粘度实测中位数基准表",
        "description": "汇总油册收录的全部主流车用 SAE J300 与工业 ISO 3448 粘度等级实测 40℃/100℃ 粘度、VI 与 HTHS 统计区间。",
        "mimeType": "application/json",
    },
    {
        "uri": "youce://dictionary/colloquial-cn",
        "name": "中国车用与工业润滑油高频行业俗称对照词典",
        "description": "覆盖金美孚、得力士、波箱油、尾牙油、迫力油、46号液压油、蓝黄油、冰机油等俗称与官方标准规范映射。",
        "mimeType": "application/json",
    },
    {
        "uri": "youce://compatibility/matrix-6x6",
        "name": "6×6 润滑脂稠化剂与液态基础油混油相容矩阵",
        "description": "工业 6 大稠化剂（锂基/复合锂/复合磺酸钙/聚脲/复合铝/膨润土）相容矩阵及 PAG/PAO/无灰/含锌/抗燃液/DOT 红线。",
        "mimeType": "application/json",
    },
    {
        "uri": "youce://catalog/brands-overview",
        "name": "13 大润滑油品牌收录规模与原表核验标杆总览",
        "description": "各品牌在乘用车、商用车、变速箱、摩托车与工业油/润滑脂五大分区的收录款数与 OEM 正式认证统计。",
        "mimeType": "application/json",
    },
    {
        "uri": "youce://standards/industrial-vs-automotive",
        "name": "工业润滑油 vs 车用机油独立参数与认证体系白皮书",
        "description": "详解 SAE J300 车用机油、ISO 3448 工业液态油与 NLGI 工业润滑脂三套截然不同的定标温度、台架标准与禁混红线。",
        "mimeType": "text/markdown",
    },
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "car-oil-check",
        "description": "车用机油选型与主机厂官方认证核验模板",
        "arguments": [
            {"name": "vehicle", "description": "车型、年份或发动机代号（如：大众 EA888 2.0T 国六）", "required": True},
        ],
    },
    {
        "name": "factory-bom-audit",
        "description": "工厂全厂在用油清单（BOM）精简归并与合规平替审计模板",
        "arguments": [
            {"name": "equipment_list", "description": "厂内设备与当前用油多行清单", "required": True},
        ],
    },
    {
        "name": "oem-oil-swap",
        "description": "进口设备天价原厂油合规平替与冲洗 SOP 核查模板",
        "arguments": [
            {"name": "oem_oil", "description": "原厂油或设备品牌型号（如：阿特拉斯 Roto-Inject Fluid）", "required": True},
        ],
    },
    {
        "name": "lab-oil-report",
        "description": "第三方在用油化验单按油种工程体检模板",
        "arguments": [
            {"name": "oil_type", "description": "油品类型（液压油/齿轮油/空压机油/汽轮机油/柴机油）", "required": True},
            {"name": "readings", "description": "化验单指标读数（粘度变化、水分、TAN/TBN、Fe、NAS）", "required": True},
        ],
    },
    {
        "name": "viscosity-engineering",
        "description": "高寒/高温极端油温工况粘温曲线核验与选油模板",
        "arguments": [
            {"name": "equipment", "description": "设备名称与所在地区/油温范围（如：东北冬季 -25℃ 液压挖掘机）", "required": True},
        ],
    },
]


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _safe_str(val: Any, max_len: int = 300) -> str:
    return str(val or "").strip()[:max_len]


def _sanitize_error(exc: Exception) -> str:
    msg = str(exc)
    # Strip any local absolute filesystem path from public MCP error responses
    import re as _re

    msg = _re.sub(r"/(?:Users|home|opt|var|tmp|etc)/[^\s'\",:]+", "[redacted-path]", msg)
    return msg[:240]


def _call_tool(client: cli.DataClient, name: str, args: dict[str, Any]) -> str:
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "search_oils":
        items = client.index_items(_safe_str(args.get("partition"), 32) or "all")
        res = cli.filter_items(
            items,
            q=_safe_str(args.get("q"), 160),
            brand=_safe_str(args.get("brand"), 64),
            sae=_safe_str(args.get("sae"), 32),
            usage=_safe_str(args.get("usage"), 64),
            api=_safe_str(args.get("api"), 32),
            acea=_safe_str(args.get("acea"), 32),
        )
        limit = _clamp_int(args.get("limit"), 12, 1, 50)
        q_raw = _safe_str(args.get("q"), 160)
        lines = [f"共找到 **{len(res)}** 款（展示前 {min(len(res), limit)} 款）：", ""]
        if not res and (q_raw or args.get("sae")):
            sugs = cli.suggest_near_misses(items, q_raw or _safe_str(args.get("sae"), 32), limit=5)
            if sugs:
                lines.append("未精确命中输入条件，以下是最接近的公开 PDS 候选参考：")
                for s in sugs:
                    lines.append(f"- `{s['id']}`｜{s.get('brandShort', '')} {s['name']}（{s.get('sae') or '—'}）")
                lines.append(f"\n> {cli.DISCLAIMER}")
                return "\n".join(lines)
        lines.append("| ID | 品牌 | 产品名称 | 粘度 | 场景/细分 | 100℃粘度 | OEM 认证数 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for r in res[:limit]:
            oem_cnt = len((r.get("tokens") or {}).get("oemApproved") or [])
            tags = " / ".join((r.get("usageTags") or [])[:2]) or (r.get("partitionLabel") or "—")
            lines.append(
                f"| `{r['id']}` | {r.get('brandShort', '')} | {r['name']} | {r.get('sae') or '—'} | "
                f"{tags} | {cli.format_field(r, '100℃运动粘度')} | {oem_cnt} |"
            )
        lines.append(f"\n> {cli.DISCLAIMER}")
        return "\n".join(lines)

    if name == "lookup_oem":
        cert = str(args.get("cert") or "").strip()
        matched = cli.resolve_oem_tokens(client, cert)
        res = cli.filter_items(
            client.index_items("all"),
            brand=args.get("brand") or "",
            sae=args.get("sae") or "",
            oem_tokens=set(matched),
            oem_raw=cert,
        )
        limit = int(args.get("limit") or 15)
        lines = [
            f"### OEM 官方认证反查：`{cert}`（共命中 {len(res)} 款，不含推荐/满足）",
            f"- 匹配认证项：{', '.join(matched) if matched else '无精确匹配'}",
            "",
            "| ID | 品牌 | 产品名称 | 粘度 | 100℃粘度 | HTHS | 官方认证摘录 |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for r in res[:limit]:
            oems = "、".join(((r.get("tokens") or {}).get("oemApproved") or [])[:4])
            lines.append(
                f"| `{r['id']}` | {r.get('brandShort', '')} | {r['name']} | {r.get('sae') or '—'} | "
                f"{cli.format_field(r, '100℃运动粘度')} | {cli.format_field(r, 'HTHS')} | {oems} |"
            )
        lines.append(f"\n> {cli.DISCLAIMER}")
        return "\n".join(lines)

    if name == "get_oil":
        oid = _safe_str(args.get("id"), 160)
        oil = client.get_oil(oid)
        if oil:
            return cli.render_oil_markdown(oil, client)
        sugs = cli.suggest_near_misses(client.index_items("all"), oid, limit=5)
        sug_txt = (
            "\n\n近似油品 ID 参考：\n" + "\n".join(f"- `{s['id']}`（{s.get('brandShort','')} {s['name']}）" for s in sugs)
            if sugs
            else ""
        )
        return f"未找到 ID 为 `{oid}` 的油品。{sug_txt}"

    if name == "compare_oils":
        ids = args.get("ids") or []
        oils = [o for oid in ids[:4] if (o := client.get_oil(str(oid))) is not None]
        return cli.render_compare_markdown(oils, client)

    if name == "get_sae_benchmark":
        return cli.render_sae_benchmark_markdown(client.sae_index(), str(args.get("sae") or ""))

    if name == "get_brands":
        return cli.render_brands_markdown(client.brands_index())

    if name == "get_industry_radar":
        rad = client.radar()
        evs = rad.get("events") or []
        domain = str(args.get("domain") or "").strip().lower()
        topic = str(args.get("topic") or "").strip().lower()
        q = str(args.get("q") or "").strip().lower()
        if domain:
            evs = [e for e in evs if (e.get("domain") or ("industrial" if e.get("topic") == "industrial" else "automotive")).lower() == domain]
        if topic:
            evs = [e for e in evs if (e.get("topic") or "").lower() == topic]
        if q:
            evs = [
                e for e in evs
                if q in f"{e.get('title', '')} {e.get('titleOriginal', '')} {e.get('summary', '')} {e.get('primarySource', '')}".lower()
            ]
        return cli.render_radar_markdown(rad, evs, int(args.get("limit") or 8))

    if name == "get_radar_article":
        ev = client.radar_article(str(args.get("id") or ""))
        return cli.render_radar_article_markdown(ev, client) if ev else f"未找到 ID 为 `{args.get('id')}` 的雷达详报。"

    if name == "match_industrial_oil":
        res = cli.match_industrial_equivalents(client.industrial_index(), str(args.get("query") or ""), int(args.get("limit") or 8))
        return cli.render_industrial_match_markdown(res, client)

    if name == "lookup_equipment_lubricant":
        q = str(args.get("query") or "")
        items = cli.search_equipment_guides(client.equipment_index(), q, str(args.get("category") or ""), int(args.get("limit") or 4))
        return cli.render_equipment_markdown(items, q)

    if name == "lookup_3d_machine_part":
        res = cli.lookup_3d_machines(client.machines_3d(), str(args.get("machine") or ""), str(args.get("part") or ""))
        return cli.render_3d_markdown(res)

    if name == "lookup_vehicle_maintenance":
        q = str(args.get("query") or "")
        items = cli.search_vehicles(client.vehicles_index(), q, str(args.get("category") or ""), int(args.get("limit") or 5))
        return cli.render_vehicles_markdown(items, q)

    if name == "diagnose_lubricant_fault":
        q = str(args.get("query") or "")
        items = cli.search_troubleshoot(client.troubleshoot_index(), q, str(args.get("category") or ""), int(args.get("limit") or 4))
        return cli.render_troubleshoot_markdown(items, q)

    if name == "lookup_oem_equivalent":
        q = str(args.get("query") or "")
        items = cli.search_oem_equivalents(client.oem_equivalents(), q, int(args.get("limit") or 5))
        return cli.render_oem_equivalents_markdown(items, q)

    if name == "calc_tco_roi":
        res = cli.calc_tco_roi(
            liters=float(args.get("liters", 1200)),
            price_mineral=float(args.get("price_mineral", 26)),
            price_synthetic=float(args.get("price_synthetic", 58)),
            drain_mult=float(args.get("drain_mult", 2.5)),
            power_kw=float(args.get("power_kw", 110)),
            run_hours=float(args.get("run_hours", 6000)),
            elec_price=float(args.get("elec_price", 0.75)),
            energy_save_pct=float(args.get("energy_save_pct", 2.2)),
            downtime_cost=float(args.get("downtime_cost", 6000)),
        )
        return cli.render_tco_markdown(res)

    if name == "advise_equipment_oil":
        import advisor as adv_mod  # noqa: E402
        from youce_engine import YouceData, advise  # noqa: E402

        eng_data = YouceData(api_base=client.api_base, site_base=client.site_base)
        res = advise(eng_data, str(args.get("query") or ""), limit=max(3, min(5, int(args.get("limit") or 5))))
        return adv_mod.render_text(res)

    if name == "audit_plant_lubricants":
        import audit as aud_mod  # noqa: E402
        from youce_engine import YouceData  # noqa: E402

        raw_eq = str(args.get("equipment_text") or "")[:24000]
        rows = aud_mod.parse_rows(raw_eq)[:200]
        if not rows:
            return "未解析到有效设备行。请按“设备名,数量,当前用油”每行一条提供清单。"
        eng_data = YouceData(api_base=client.api_base, site_base=client.site_base)
        rep = aud_mod.audit(eng_data, rows)
        return aud_mod.render_text(rep)

    if name == "check_oil_compatibility":
        res = cli.check_oil_compatibility(
            str(args.get("item_a") or ""),
            str(args.get("item_b") or ""),
            str(args.get("kind") or "auto"),
        )
        return cli.render_compatibility_markdown(res)

    if name == "diagnose_used_oil_lab":
        res = cli.diagnose_used_oil_lab(
            oil_type=str(args.get("oil_type") or "hydraulic"),
            kv_delta_pct=float(args.get("kv_delta_pct", 0.0)),
            water_ppm=float(args.get("water_ppm", 0.0)),
            acid_val=float(args.get("acid_val", 0.0)),
            fe_ppm=float(args.get("fe_ppm", 0.0)),
            nas_grade=int(args.get("nas_grade", 0) or 0),
        )
        return cli.render_lab_diag_markdown(res)

    if name == "resolve_colloquial":
        q = _safe_str(args.get("query"), 160)
        hits = cli.lookup_colloquial_aliases(client.colloquial_aliases(), q, _clamp_int(args.get("limit"), 5, 1, 15))
        return cli.render_colloquial_markdown(hits, q, client.site_base)

    if name == "calc_viscosity_temp":
        res = cli.calc_viscosity_temp(
            kv40=float(args.get("kv40")),
            kv100=float(args.get("kv100")),
            target_temp=float(args.get("target_temp", 60.0)),
        )
        return cli.render_viscosity_temp_markdown(res)

    if name == "search_qa":
        q = _safe_str(args.get("query"), 160)
        cat = _safe_str(args.get("category"), 32)
        lim = _clamp_int(args.get("limit"), 5, 1, 15)
        hits = cli.search_qa_items(client.qa_index(), q, cat, lim)
        return cli.render_qa_markdown(hits, q, client.site_base)

    if name == "calc_viscosity_blend":
        res = cli.calc_viscosity_blend(
            kv40_a=float(args.get("kv40_a")),
            kv40_b=float(args.get("kv40_b")),
            ratio_a_pct=(float(args["ratio_a_pct"]) if args.get("ratio_a_pct") is not None else None),
            target_kv40=(float(args["target_kv40"]) if args.get("target_kv40") is not None else None),
            kv100_a=(float(args["kv100_a"]) if args.get("kv100_a") is not None else None),
            kv100_b=(float(args["kv100_b"]) if args.get("kv100_b") is not None else None),
            chem_a=_safe_str(args.get("chem_a"), 64),
            chem_b=_safe_str(args.get("chem_b"), 64),
        )
        return cli.render_viscosity_blend_markdown(res)

    raise ValueError(f"Unknown tool: {name}")


def _get_prompt_messages(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "car-oil-check":
        veh = str(args.get("vehicle") or "常见乘用车").strip()
        return {
            "description": "车用机油选型与主机厂官方认证核验",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"请使用油册工具查询「{veh}」的保养机油粘度、加注量参考与必须满足的 API/ACEA/主机厂官方认证，给出 3–5 款多品牌真实 PDS 达标油品对照（严格区分官方认证 Approvals 与推荐满足 Meets，用普通人能看懂的中文输出，不暴露内部接口字段，结尾附油册原表链接）。",
                    },
                }
            ],
        }
    if name == "factory-bom-audit":
        eq = str(args.get("equipment_list") or "").strip()
        return {
            "description": "工厂油品清单精简审计",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"请调用 audit_plant_lubricants 与 check_oil_compatibility 审计以下工厂设备用油清单，按同工况同粘度精简归并重复库存，严守 PAG/无灰/稠化剂混油红线，并给出多品牌真实 PDS 达标参考：\n{eq}",
                    },
                }
            ],
        }
    if name == "oem-oil-swap":
        oem = str(args.get("oem_oil") or "").strip()
        return {
            "description": "进口原厂油合规平替核查",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"请调用 lookup_oem_equivalent 与 check_oil_compatibility 核查「{oem}」的合规平替方案，输出基础油体系、ISO VG 与执行标准、换油冲洗 SOP、混油禁忌以及跨品牌真实 PDS 候选清单。",
                    },
                }
            ],
        }
    if name == "lab-oil-report":
        ot = str(args.get("oil_type") or "hydraulic").strip()
        rd = str(args.get("readings") or "").strip()
        return {
            "description": "第三方在用油化验单诊断",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"请调用 diagnose_used_oil_lab 按「{ot}」专属阈值解读以下在用油化验单读数，并结合 troubleshoot 知识给出排查与处理建议：\n{rd}",
                    },
                }
            ],
        }
    if name == "viscosity-engineering":
        eq = str(args.get("equipment") or "户外工程机械液压系统").strip()
        return {
            "description": "极端油温粘温工程校核与选油",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"请针对「{eq}」调用 advise_equipment_oil 筛选候选用油，再调用 calc_viscosity_temp 校核低温冷启动与高温连续运行油膜粘度，并提醒混油红线（严守不编造原厂数值红线）。",
                    },
                }
            ],
        }
    raise ValueError(f"Unknown prompt: {name}")


def _read_resource(client: cli.DataClient, uri: str) -> dict[str, Any]:
    uri = (uri or "").strip()
    if uri == "youce://benchmarks/viscosity":
        payload = {"uri": uri, "items": client.sae_index(), "disclaimer": cli.DISCLAIMER}
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if uri == "youce://dictionary/colloquial-cn":
        payload = {
            "uri": uri,
            "colloquialGroups": client.colloquial_aliases(),
            "querySynonyms": {k: list(v) for k, v in cli.FUZZY_SYNONYM_OR_GROUPS.items()},
        }
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if uri == "youce://compatibility/matrix-6x6":
        payload = {
            "uri": uri,
            "greaseMatrix6x6": cli._GREASE_MATRIX,
            "liquidRedlines": [
                "PAG 聚醚（Glygoyle / Sullube / Ultra Coolant）严禁与矿物油或 PAO 合成烃混用",
                "无灰（Ashless）液压油严禁与含锌（ZDDP）液压油混用，防絮状沉淀卡死伺服阀",
                "水-乙二醇（HFC）或磷酸酯（HFDR）抗燃液压液严禁与矿物油/PAO 混用",
                "硅基 DOT 5 制动液严禁与醇醚基 DOT 3 / DOT 4 / DOT 5.1 混用",
                "膨润土高温脂与所有皂基润滑脂（锂基/复合锂/磺酸钙/聚脲）严禁混打",
            ],
        }
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if uri == "youce://catalog/brands-overview":
        payload = {"uri": uri, "manifest": client.manifest(), "brands": client.brands_index()}
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if uri == "youce://standards/industrial-vs-automotive":
        md_text = "\n".join([
            "# 油册（Youce）工业润滑油 vs 车用机油 vs 工业润滑脂三套独立标准速查",
            "",
            "| 维度 | 车用发动机机油 | 工业液态润滑油 | 工业润滑脂 |",
            "| --- | --- | --- | --- |",
            "| 粘度/稠度标准 | SAE J300 (0W-20 / 5W-30 / 15W-40) | ISO 3448 (ISO VG 10–680) | NLGI 000–6 (常用 00/0/1/2/3) |",
            "| 核心定标基准 | 100℃ 运动粘度 + 150℃ HTHS + CCS/MRV | 40℃ 运动粘度中心值 ±10% | ASTM D217 工作锥入度 + 基础油 40℃ 粘度 |",
            "| 关键规范认证 | API SQ/SP/CK-4、ACEA C3/C5、VW/MB/BMW Approvals | DIN 51524/51517/51506、ISO 11158/12925、Denison HF-0、Flender、NSF H1 | DIN 51825、ISO 6743-9、ISO 21469 |",
            "| 严禁踩坑红线 | 国六 GPF 禁高灰 A3/B4；区分官方认证与宣称满足 | 严禁车用油代用液压/空压油；PAG 禁混矿油/PAO；无灰禁混含锌 | 滴点≠连续耐温上限；膨润土禁混皂基脂；聚脲慎混锂基 |",
            "",
            f"> {cli.DISCLAIMER}",
        ])
        return {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": md_text}]}
    raise ValueError(f"Unknown resource URI: {uri}")


def _write_msg(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle_request(client: cli.DataClient, req: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP request and return the response dict (or None for notifications)."""
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {},
                    "prompts": {},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": RESOURCES}}
    if method == "resources/templates/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
    if method == "resources/read":
        r_uri = str(params.get("uri") or "")
        try:
            return {"jsonrpc": "2.0", "id": req_id, "result": _read_resource(client, r_uri)}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": _sanitize_error(exc)}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        p_name = str(params.get("name") or "")
        p_args = params.get("arguments") or {}
        try:
            return {"jsonrpc": "2.0", "id": req_id, "result": _get_prompt_messages(p_name, p_args)}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        try:
            text = _call_tool(client, tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": text}], "isError": False},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": f"调用失败：{_sanitize_error(exc)}"}], "isError": True},
            }

    if req_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return None


def main() -> None:
    api_base = os.environ.get("YOUCE_API_BASE", cli.DEFAULT_PUBLIC_API_BASE).strip()
    client = cli.DataClient(api_base=api_base, use_cache=True)

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_request(client, req)
        if resp is not None:
            _write_msg(resp)


if __name__ == "__main__":
    main()
