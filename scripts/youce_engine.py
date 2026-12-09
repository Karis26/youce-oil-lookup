#!/usr/bin/env python3
"""Youce (油册) shared equipment-matching engine — zero third-party dependencies (Python 3.8+).

Used by:
- skills/youce-oil-lookup/scripts/advisor.py
- skills/youce-oil-lookup/scripts/audit.py
- skills/youce-oil-lookup/scripts/youce_cli.py

Data sources (auto-detected, identical output):
1. Remote static API: env `YOUCE_API_BASE` or `--api-base https://<domain>/api/v1`
   -> `equipment.index.json` + `catalog.index.json`
2. Local repository: `core/data/equipment_guides.json` + `core/data/oils.catalog.json`

Hard rules baked in:
- Product parameters are copied verbatim from the catalog; nothing is invented or back-filled.
- Within the same product type / viscosity group, Mobil (美孚) records are listed first,
  followed by other brands in the catalog's neutral default order.
- No subjective scores, no superlative claims.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import urllib.request
from pathlib import Path
from typing import Any

ENGINE_VERSION = "v6.0"
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent.parent
LOCAL_DATA_DIR = REPO_ROOT / "core" / "data"
DEFAULT_PUBLIC_API_BASE = os.environ.get("YOUCE_API_BASE", "https://kyouce.com/api/v1").strip()
DEFAULT_SITE_BASE = "https://kyouce.com"
MOBIL = "美孚"
CONTACT_EMAIL = "karis26@163.com"
MISSING = "—"

# ---------------------------------------------------------------------------
# Product-type taxonomy (shared by guides, catalog records and free-text queries)
# ---------------------------------------------------------------------------
TYPE_LABELS: dict[str, str] = {
    "engine-gasoline": "乘用车汽油发动机油",
    "engine-diesel": "柴油发动机油（商用车/工程机械）",
    "engine-gas": "燃气发动机油",
    "motorcycle": "摩托车机油",
    "atf": "自动变速箱油（ATF/CVT/DCT）",
    "gear-auto": "车辆齿轮油（车桥/手动变速箱）",
    "tractor-fluid": "工程机械传动与湿式制动油",
    "hydraulic": "抗磨液压油",
    "gear": "工业闭式齿轮油",
    "compressor": "空气压缩机油",
    "refrigeration": "冷冻机油",
    "vacuum": "真空泵油",
    "turbine": "涡轮机油与循环油",
    "spindle": "主轴油/锭子油",
    "slideway": "导轨油",
    "grease": "润滑脂",
    "heat-transfer": "导热油",
    "metalworking": "金属加工液",
    "chain": "链条油",
    "marine": "船用油",
    "fire-resistant": "抗燃/难燃液压液",
    "brake": "制动液",
}

_HOME_CATEGORY: dict[str, str] = {
    "hydraulic": "hydraulic-molding",
    "fire-resistant": "hydraulic-molding",
    "gear": "gearbox-heavy",
    "compressor": "compressor-turbine",
    "turbine": "compressor-turbine",
    "refrigeration": "compressor-turbine",
    "vacuum": "compressor-turbine",
    "grease": "grease-bearing",
    "spindle": "cnc-metalworking",
    "slideway": "cnc-metalworking",
    "metalworking": "cnc-metalworking",
    "engine-gasoline": "automotive",
    "gear-auto": "automotive",
    "atf": "automotive",
    "brake": "automotive",
    "engine-diesel": "construction",
    "tractor-fluid": "construction",
}

# Ordered (first match wins). Used for catalog records of the industrial partition.
_INDUSTRIAL_RULES: tuple[tuple[str, str], ...] = (
    ("brake", r"制动液|刹车油|brake\s*fluid|\bdot\s*[345]"),
    ("fire-resistant", r"抗燃|难燃|水\s*-?\s*乙二醇|磷酸酯|pyrotec|nyvac|hydransafe|\bhf[abdu]{1,2}\b|hfd|water[\s-]*glycol|fire[\s-]*resistant"),
    ("grease", r"润滑脂|油脂|grease|mobilith|polyrex|gadus|unirex|centaur|mobilgrease|锂基|聚脲|磺酸钙|\bnlgi\b|\bfm\s*\d{3}\b"),
    ("refrigeration", r"冷冻|制冷|refrigerat|gargoyle|clavus|planetelf|reflo|\bpoe\b|eal\s*arctic|r717|氨"),
    ("vacuum", r"真空泵|vacuum\s*pump"),
    ("compressor", r"空压|压缩机|compressor|rarus|corena|l-da[bgh]|vdl|dab"),
    ("heat-transfer", r"导热|传热|热传|mobiltherm|thermia|heat\s*transfer|l-qb|l-qc|l-qd"),
    ("metalworking", r"切削|磨削|cutting|mobilcut|mobilmet|淬火|quench|防锈|mobilarma|rust|电火花|edm|vacmul|拉拔|冲压|乳化液|微乳"),
    ("slideway", r"导轨|vactra|way\s*oil|slideway|tonna|l-g\b|deorlube"),
    ("spindle", r"主轴|锭子|velocite|spindle|l-fd"),
    ("turbine", r"涡轮机油|汽轮机|透平|turbine|l-tsa|l-tga|dte\s*7\d{2}|dte\s*8\d{2}|dte\s*832|循环油|circulating|vacuoline|dte\s*(?:oil\s*)?(?:heavy|extra|bb|aa)"),
    ("chain", r"链条|chain"),
    ("gear", r"齿轮|gear|l-ck[bcdes]|clp|蜗轮|蜗杆|glygoyle|omala|mobilgear|carter|减速"),
    ("hydraulic", r"液压|hydraulic|l-h[mvgs]|hlp|hvlp|tellus|nuto|univis|dte\s*1\d\b|dte\s*1\d\s*(?:excel|m)|dte\s*2\d|dte\s*10|azolla|rando|抗燃|pyrotec|nyvac"),
    ("marine", r"船用|mobilgard|marine|cylinder\s*oil|气缸油"),
    ("engine-gas", r"燃气发动机|pegasus|gas\s*engine"),
    ("engine-diesel", r"柴油机油|ck-4|ci-4|ch-4|cf-4|delvac|黑霸王|rimula"),
)

# Used for guides and free-text queries (equipment/component vocabulary).
_EQUIPMENT_RULES: tuple[tuple[str, str], ...] = (
    ("brake", r"制动液|刹车油|刹车液|\bdot\s*[345]"),
    ("fire-resistant", r"抗燃|难燃|水\s*-?\s*乙二醇|磷酸酯|hfd"),
    ("grease", r"润滑脂|黄油|油脂|轴承脂|grease|nlgi|集中供脂|销轴|回转支承|滚动轴承|调心滚子轴承|辊道轴承"),
    ("refrigeration", r"冷冻|制冷|冷库|冷水机|冷媒|r717|r134a|氨机|chiller"),
    ("vacuum", r"真空泵"),
    ("compressor", r"空压机|空气压缩机|压缩机|压缩缸|compressor|螺杆机"),
    ("heat-transfer", r"导热油|传热油|热媒|导热|定型机加热"),
    ("metalworking", r"切削液|磨削液|切削油|淬火|防锈油|电火花|乳化液|拉丝|冲压|攻丝|冷镦|拉伸成型|深拉"),
    ("slideway", r"导轨|滑轨|滑台|丝杠|直线滑块|way\s*oil"),
    ("spindle", r"主轴|锭子|纺锭|spindle"),
    ("turbine", r"汽轮机|透平|涡轮机油|水轮机|燃气轮机|循环油|烘缸|turbine"),
    ("chain", r"链条|输送链"),
    ("gear-auto", r"差速器|车桥|驱动桥|手动变速|后桥|分动箱|gl-5|gl-4|75w|80w|85w"),
    ("atf", r"自动变速|\batf\b|\bcvt\b|\bdct\b|双离合|无级变速"),
    ("tractor-fluid", r"湿式制动|湿刹|uttf|拖拉机传动|终传动|行星终传|液力变矩器|动力换挡|to-4"),
    ("gear", r"减速机|齿轮箱|减速器|齿轮油|蜗轮|蜗杆|齿轮|gearbox|立磨|球磨|轧机齿轮|风电主齿轮"),
    ("hydraulic", r"液压|油缸|注塑|压铸|伺服阀|柱塞泵|叶片泵|液压站|hydraulic|升降|折弯|冲床|油压"),
    ("engine-gas", r"燃气发动机|燃气机|沼气发动机|cng|lng"),
    ("motorcycle", r"摩托|踏板车|机车|jaso\s*ma"),
    ("engine-diesel", r"柴油|柴机|重卡|卡车|发电机组|ck-4|ci-4|叉车发动机|挖掘机发动机|装载机发动机|国六柴油|dpf"),
    ("engine-gasoline", r"汽油|乘用车|轿车|发动机|机油|tgdi|涡轮增压|gpf|国六|混动|\bsp\b|\bsq\b|\d{1,2}w-?\d{2}"),
)

QUERY_SYNONYMS: tuple[tuple[str, str], ...] = (
    ("挖机", "挖掘机"),
    ("勾机", "挖掘机"),
    ("空压机", "空压机 空气压缩机 压缩机"),
    ("螺杆机", "螺杆 空压机 压缩机"),
    ("减速箱", "减速机 齿轮箱"),
    ("加工中心", "CNC 数控 机床"),
    ("数控", "CNC 数控 机床"),
    ("车床", "CNC 机床"),
    ("机床", "CNC 机床"),
    ("黄油", "润滑脂 轴承 NLGI"),
    ("牛油", "润滑脂 轴承 NLGI"),
    ("蓝黄油", "XHP 222 复合锂 润滑脂"),
    ("红黄油", "Mobilith SHC 220 合成 润滑脂"),
    ("电机脂", "Polyrex EM 聚脲 电机 轴承 润滑脂"),
    ("斗销黄油", "挖掘机 销轴 二硫化钼 润滑脂"),
    ("黑黄油", "二硫化钼 MoS2 润滑脂"),
    ("00号黄油", "NLGI 00 半流体 集中供脂 润滑脂"),
    ("波箱油", "自动变速箱 ATF CVT DCT"),
    ("牙箱油", "变速箱 ATF 齿轮油"),
    ("手波油", "手动变速箱 MTF GL-4"),
    ("尾牙油", "驱动桥 差速器 齿轮油 GL-5"),
    ("牙包油", "差速器 后桥 齿轮油 GL-5"),
    ("后桥油", "驱动桥 差速器 GL-5 齿轮油"),
    ("迫力油", "制动液 刹车油 DOT 4"),
    ("方向机油", "动力转向 助力油 ATF"),
    ("46号油", "ISO VG 46 液压油"),
    ("46#液压油", "ISO VG 46 液压油"),
    ("32#液压油", "ISO VG 32 液压油"),
    ("68#液压油", "ISO VG 68 液压油"),
    ("钩机", "挖掘机 工程机械 液压"),
    ("8号油", "8号液力传动油 装载机 变速箱 TO-4"),
    ("8号液力传动油", "装载机 液力变速箱 TO-4 传动油"),
    ("铲车", "装载机 工程机械 液压 传动"),
    ("螺杆油", "喷油螺杆 空压机 压缩机 ISO VG 46"),
    ("打气泵", "空压机 空气压缩机"),
    ("冰机油", "冷冻机油 制冷压缩机 冷库"),
    ("冷冻油", "冷冻机油 制冷压缩机"),
    ("透平油", "汽轮机油 涡轮机油 L-TSA"),
    ("热媒油", "导热油 有机热载体"),
    ("火花机油", "电火花 EDM 放电加工"),
    ("威达2号", "Vactra 导轨油 ISO VG 68"),
    ("乳化液", "水溶性 切削液 金属加工"),
    ("大众508", "VW 508 00 0W-20"),
    ("大众蓝油", "VW 508 00 0W-20"),
    ("大众504", "VW 504 00 5W-30"),
    ("电机", "电机 轴承 润滑脂"),
    ("国六", "国六 GPF 低灰分"),
    ("冷库", "冷冻 制冷"),
    ("叉车", "叉车"),
    ("油泵", "液压 泵"),
    ("注塑", "注塑机 液压"),
    ("泵车", "泵车 混凝土 液压"),
    ("重卡", "重卡 柴油 发动机"),
    ("风电", "风电 齿轮箱"),
)

# Conservative, industry-generic change interval guidance (never product specific).
INTERVAL_GUIDE: dict[str, str] = {
    "hydraulic": "矿物型约 4000–6000 h；合成/长寿命型可适当延长。建议每 1000–2000 h（或每季度）取样检测粘度、酸值、水分与清洁度",
    "gear": "矿物型约 2500–5000 h（新设备首次换油可提前至磨合期后）；合成型约 5000–8000 h。建议每半年取样检测",
    "compressor": "矿物型约 2000–4000 h；合成型约 4000–8000 h。高温高湿工况应缩短，并按空压机厂规定同步更换油滤/油分",
    "refrigeration": "按压缩机厂规定执行，通常结合年度酸值、水分检测决定；系统开启维修后须同步处理",
    "vacuum": "按泵厂规定，常见 500–2000 h；抽吸介质含水或腐蚀性气体时应明显缩短",
    "turbine": "无固定周期，按油液监测结果决定；建议每 3–6 个月检测酸值、抗乳化、氧化安定性与清洁度",
    "spindle": "循环系统约 2000–4000 h 或按检测；油雾/油气润滑为消耗型，按液位补加",
    "slideway": "全损耗型润滑，按液位持续补加，无固定换油周期；注意防止导轨油混入切削液",
    "grease": "按轴承转速、温度与工况计算补脂间隔，常见 1–6 个月补脂一次；高温高水工况应缩短",
    "heat-transfer": "建议每年检测残炭、酸值、粘度与闪点，按检测结果决定部分或整体更换",
    "metalworking": "日常监测浓度与 pH，按腐败、杂油与杂质情况整体更换，同时清洗槽体",
    "chain": "按运行速度与温度定期滴注/喷涂补加，属消耗型润滑",
    "engine-diesel": "按主机厂手册与机油等级执行（工程机械常见 250–500 h，商用车按公里数）；油液检测可辅助判断",
    "engine-gas": "按燃气发动机厂规定，并结合油液检测（碱值、氧化、硝化）决定",
    "engine-gasoline": "常见 5000–10000 km 或 6–12 个月（以先到者为准），严苛工况应缩短",
    "motorcycle": "常见 3000–6000 km，按车辆手册执行",
    "atf": "按变速箱厂手册执行，常见 4–8 万公里；部分“终身免维护”设计也建议严苛工况下检查",
    "gear-auto": "按车桥/变速箱厂手册执行，常见 4–10 万公里；重载工况应缩短",
    "tractor-fluid": "按主机厂手册执行，工程机械常见 1000–2000 h",
    "marine": "按船机厂规定，并结合定期油液检测",
    "fire-resistant": "按液压系统厂规定，定期检测含水量（水乙二醇）或酸值（磷酸酯），按检测结果补加或更换",
    "brake": "常见 2 年或 4 万公里（以先到者为准），按车辆手册执行",
}
INTERVAL_NOTE = "以上为行业通用的保守参考区间，实际换油周期以设备手册与油液检测为准。"

GENERIC_REDLINES: dict[str, str] = {
    "hydraulic": "含锌与无锌（灰分型/无灰型）抗磨液压油不宜混用；矿物型与水乙二醇、磷酸酯等难燃液压液严禁混用。",
    "gear": "PAG（聚醚）合成齿轮油与矿物油、PAO 不相容，严禁混加；换型前须彻底冲洗。",
    "compressor": "不同基础油体系（矿物、PAO、PAG、酯类）的空压机油不得直接混用，换型须按空压机厂规程冲洗。",
    "refrigeration": "冷冻机油须与制冷剂匹配（如 R717 用矿物/PAO，HFC 制冷剂多用 POE），不同体系严禁混用。",
    "grease": "不同稠化剂（锂基、复合锂、聚脲、复合磺酸钙、膨润土等）可能不相容，换脂前应尽量清除旧脂。",
    "turbine": "涡轮机油对抗乳化与空气释放敏感，不得混入其它类型油品或含锌液压油。",
    "spindle": "高速主轴对粘度极敏感，不得以较高粘度液压油或导轨油替代。",
    "slideway": "导轨油含粘附与抗爬行添加剂，不宜用普通液压油替代。",
    "engine-gasoline": "带 GPF/DPF 车型不应加注高灰分（如 ACEA A3/B4）机油；不同等级机油不宜长期混用。",
    "engine-diesel": "带 DPF 后处理的国六柴油机应使用低灰分机油（如 API CK-4 / ACEA E6/E11 一类），不宜混用高灰分产品。",
    "atf": "不同规格的 ATF/CVT/DCT 油不得互相替代，须严格按变速箱厂规格加注。",
    "gear-auto": "GL-5 极压齿轮油可能腐蚀部分手动变速箱铜质同步器，GL-4 与 GL-5 不得随意替换。",
    "heat-transfer": "矿物型与合成型导热油不宜混用，补加前须确认相容性。",
    "metalworking": "水溶性切削液与纯油切削油严禁混用，杂油混入会加速腐败。",
    "fire-resistant": "水乙二醇、磷酸酯与矿物型液压油互不相容，切换时须按液压件厂规程彻底冲洗并核对密封材质。",
    "brake": "DOT 3/4/5.1（醇醚型）与 DOT 5（硅油型）严禁混用。",
}

# (context pattern in guide/query, product pattern) -> soft preference inside the same type/grade pool.
_SUBTYPE_HINTS: tuple[tuple[str, str, int], ...] = (
    (r"水\s*-?\s*乙二醇", r"nyvac|水\s*-?\s*乙二醇|hfc\s*\d|water[\s-]*glycol", 5),
    (r"磷酸酯|hfd", r"pyrotec|磷酸酯|hfd|phosphate", 5),
    (r"\bpoe\b|多元醇酯|r134a|r410|r404|hfc\s*制冷|hfc\s*冷媒|氢氟烃", r"\bpoe\b|多元醇酯|eal\s*arctic|ester|酯类", 5),
    (r"\bpag\b|聚醚|蜗轮|蜗杆", r"glygoyle|\bpag\b|聚醚|polyglycol", 5),
    (r"无锌|无灰|ashless|伺服|比例阀", r"无锌|无灰|ashless|zinc[- ]?free|dte\s*10\s*excel|dte\s*2[4-7]|zf", 3),
    (r"\bhv\b|高粘指|低温|寒|冬季|零下", r"\bhv\b|l-hv|高粘指|univis|dte\s*10\s*excel|hvlp|低温", 3),
    (r"聚脲|polyurea", r"polyrex|宝力达|聚脲|polyurea", 3),
    (r"复合磺酸钙|磺酸钙", r"磺酸钙|sulfonate|centaur", 3),
    (r"合成|pao|长寿命", r"\bshc\b|合成|synthetic|pao", 1),
)

_ISO_VG_STEPS = (2, 3, 5, 7, 10, 15, 22, 32, 46, 68, 100, 150, 220, 320, 460, 680, 1000, 1500)


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def _txt(*parts: Any) -> str:
    return " ".join(str(p) for p in parts if p).strip()


def classify_text(text: str, rules: tuple[tuple[str, str], ...] = _EQUIPMENT_RULES) -> str:
    low = (text or "").lower()
    for typ, pat in rules:
        if re.search(pat, low, re.I):
            return typ
    return ""


def classify_record(rec: dict[str, Any]) -> str:
    """Return product-type key for a catalog record (local or remote index schema)."""
    part = rec.get("partition") or ""
    blob = _txt(rec.get("name"), rec.get("nameEn"), rec.get("category"), " ".join(rec.get("usageTags") or []),
                " ".join((rec.get("tokens") or {}).get("industrialStandards") or []))
    low = blob.lower()
    sae = (rec.get("sae") or "").upper()
    if part == "gasoline":
        return "engine-gasoline"
    if part == "motorcycle":
        return "motorcycle"
    if re.search(r"制动液|刹车油|brake\s*fluid|\bdot\s*[345]\b", low, re.I):
        return "brake"
    if part == "transmission":
        if re.search(r"\batf\b|cvt|dct|dsg|自动|双离合|无级", low, re.I):
            return "atf"
        if re.search(r"湿式|湿刹|tractor|uttf|to-4|传动与湿刹|424", low, re.I):
            return "tractor-fluid"
        return "gear-auto"
    if part == "commercial":
        if re.search(r"齿轮|gear|gl-5|gl-4", low, re.I) or re.match(r"^(75|80|85)W", sae):
            return "gear-auto"
        if re.search(r"\batf\b|自动变速", low, re.I):
            return "atf"
        if re.search(r"液压|hydraulic", low, re.I):
            return "hydraulic"
        if re.search(r"燃气|pegasus|gas engine", low, re.I):
            return "engine-gas"
        return "engine-diesel"
    # industrial (and anything else)
    if sae.startswith("NLGI"):
        return "grease"
    typ = classify_text(blob, _INDUSTRIAL_RULES)
    if typ:
        return typ
    if re.match(r"^\d{1,2}W-\d{2}$", sae):
        return "engine-diesel"
    return ""


def is_food_grade(rec_or_text: Any) -> bool:
    if isinstance(rec_or_text, dict):
        blob = _txt(rec_or_text.get("name"), rec_or_text.get("nameEn"), " ".join(rec_or_text.get("usageTags") or []),
                    " ".join((rec_or_text.get("tokens") or {}).get("industrialStandards") or []))
    else:
        blob = str(rec_or_text or "")
    blob = blob.replace("合成与食品级工业油", "").replace("合成工业油与食品级", "")
    return bool(re.search(r"\bH1\b|食品级|food\s*grade|nsf\s*h1|cibus|\bFM\s*\d{3}\b|nevastane|食品", blob, re.I))


def normalize_grade(raw: str) -> str:
    s = (raw or "").upper().replace("－", "-").replace("—", "-").strip()
    m = re.search(r"ISO\s*VG\s*(\d+)", s)
    if m:
        return f"ISO VG {int(m.group(1))}"
    m = re.search(r"NLGI\s*(\d+(?:\.\d)?)", s)
    if m:
        return f"NLGI {m.group(1)}"
    m = re.search(r"(\d{1,2})W\s*-?\s*(\d{2,3})", s)
    if m:
        return f"{int(m.group(1))}W-{m.group(2)}"
    m = re.search(r"(?<![\d.])(\d{1,2})W(?![\-\d])", s)
    if m:
        return f"{int(m.group(1))}W"
    m = re.search(r"SAE\s*(\d{2,3})\b", s)
    if m:
        return f"SAE {m.group(1)}"
    return ""


def expand_guide_grades(viscosities: list[str]) -> list[str]:
    """`['ISO VG 46 / 68 (无锌液压)', 'NLGI 2']` -> `['ISO VG 46', 'ISO VG 68', 'NLGI 2']` (order kept)."""
    out: list[str] = []
    for raw in viscosities or []:
        s = str(raw).upper().replace("－", "-")
        found: list[str] = []
        for m in re.finditer(r"ISO\s*VG\s*([\d\s/、,]+)", s):
            for n in re.findall(r"\d+", m.group(1)):
                found.append(f"ISO VG {int(n)}")
        for m in re.finditer(r"NLGI\s*([\d.\s/、,]+)", s):
            for n in re.findall(r"\d+(?:\.\d)?", m.group(1)):
                found.append(f"NLGI {n}")
        for m in re.finditer(r"(\d{1,2})W\s*-\s*(\d{2,3})", s):
            found.append(f"{int(m.group(1))}W-{m.group(2)}")
        for m in re.finditer(r"SAE\s*(\d{2,3})\b", s):
            found.append(f"SAE {m.group(1)}")
        for m in re.finditer(r"SAE\s*(\d{1,2})W(?![\-\d])", s):
            found.append(f"{int(m.group(1))}W")
        for g in found:
            if g not in out:
                out.append(g)
    return out


def grade_from_free_text(text: str, typ: str = "") -> str:
    """Extract a grade from user wording such as `46号抗磨液压油`, `L-CKD 220`, `VG68`, `2号锂基脂`, `15W40`."""
    s = (text or "").upper().replace("－", "-")
    g = normalize_grade(s)
    if g:
        return g
    m = re.search(r"VG\s*(\d+)", s)
    if m:
        return f"ISO VG {int(m.group(1))}"
    if typ == "grease" or re.search(r"脂", s):
        m = re.search(r"(\d(?:\.\d)?)\s*号", s)
        if m:
            return f"NLGI {m.group(1)}"
        return ""
    m = re.search(r"(?<![\d.])(\d{1,4})\s*(?:号|#|CST|MM2)", s)
    if not m:
        m = re.search(r"(?:L-[A-Z]{2,4}|CKD|CKC|HM|HV|DAB|DAH|TSA|G)\s*-?\s*(\d{2,4})\b", s)
    if not m:
        m = re.search(r"(?<![\dWw.\-])(\d{2,4})(?![\dW])", s)
    if m:
        n = int(m.group(1))
        if n in _ISO_VG_STEPS:
            return f"ISO VG {n}"
    return ""


def parse_temperature(text: str) -> tuple[int | None, str]:
    """Return (temperature_c or None, mode 'cold'/'hot'/'')."""
    s = text or ""
    temp = None
    m = re.search(r"(零下|负|-|−)\s*(\d{1,2})\s*(?:℃|°C|度|c\b)", s, re.I)
    if m:
        temp = -int(m.group(2))
    else:
        m = re.search(r"(\d{2,3})\s*(?:℃|°C|度)", s)
        if m:
            temp = int(m.group(1))
    mode = ""
    if (temp is not None and temp <= 0) or re.search(r"冬季|冬天|寒区|严寒|低温|北方|东北|高原|冷启动", s):
        mode = "cold"
    elif (temp is not None and temp >= 40) or re.search(r"高温|夏季|夏天|炎热|重载|热带|南方", s):
        mode = "hot"
    return temp, mode


def _grade_sort_value(g: str) -> float:
    m = re.match(r"ISO VG (\d+)", g)
    if m:
        return float(m.group(1))
    m = re.match(r"NLGI (\d+(?:\.\d)?)", g)
    if m:
        return float(m.group(1))
    m = re.match(r"(\d+)W-(\d+)", g)
    if m:
        return int(m.group(1)) * 100 + int(m.group(2))
    m = re.match(r"SAE (\d+)", g)
    if m:
        return float(m.group(1)) * 100
    return 0.0


def _tokens(text: str) -> list[str]:
    s = (text or "").lower()
    toks: list[str] = []
    for seg in re.split(r"[\s,，、;；/|·:：()（）\[\]【】\"'“”]+", s):
        if not seg:
            continue
        for asc in re.findall(r"[a-z0-9][a-z0-9\-\.]*", seg):
            if len(asc) >= 2 and asc not in toks:
                toks.append(asc)
        for zh in re.findall(r"[\u4e00-\u9fff]+", seg):
            if len(zh) == 1:
                continue
            if zh not in toks:
                toks.append(zh)
            for i in range(len(zh) - 1):
                bg = zh[i : i + 2]
                if bg not in toks:
                    toks.append(bg)
    return toks


# Distinctive modifiers: a guide carrying one the user did not mention is a narrower special case.
_GUIDE_MODIFIERS = ("离心", "无油", "食品", "柴油", "活塞", "往复", "船用", "移动式", "风电", "核电", "氨", "高原", "矿山", "抗燃", "难燃", "水乙二醇", "磷酸酯", "生物降解", "极寒", "冬季", "pag", "pao", "合成型", "锂电", "半导体", "医药", "水轮", "蜗轮", "蜗杆", "开式", "增速", "环保", "水道", "降解", "纺织", "织机", "水利", "闸门", "生态", "船", "港口", "龙门吊", "锻压", "电炉", "热轧", "氟利昂", "co₂", "co2", "汽车空调")

_STOP_BIGRAMS = {"用什", "什么", "么油", "选型", "指南", "推荐", "系统", "设备", "工况", "润滑", "用油", "油品", "选油", "哪种", "怎么", "多少"}


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------
class YouceData:
    def __init__(self, api_base: str = "", site_base: str = "") -> None:
        has_local = (LOCAL_DATA_DIR / "oils.catalog.json").exists()
        prefer_cloud = os.environ.get("YOUCE_PREFER_CLOUD", "").strip() in ("1", "true", "yes")
        eff_base = (api_base or DEFAULT_PUBLIC_API_BASE or "").strip()
        if not eff_base and (prefer_cloud or not has_local):
            eff_base = "https://kyouce.com/api/v1"
        self.api_base = eff_base.rstrip("/")
        self.has_local = has_local
        self.is_remote = bool(self.api_base)
        env_site = os.environ.get("YOUCE_SITE_BASE", "").strip().rstrip("/")
        if site_base:
            self.site_base = site_base.rstrip("/")
        elif env_site:
            self.site_base = env_site
        elif self.is_remote and self.api_base.endswith("/api/v1"):
            self.site_base = self.api_base[: -len("/api/v1")]
        else:
            self.site_base = DEFAULT_SITE_BASE
        if not self.is_remote and not self.has_local:
            raise SystemExit(
                "未检测到本地数据且无法初始化云端接口。请设置 YOUCE_API_BASE=https://kyouce.com/api/v1。"
            )
        self._guides: list[dict[str, Any]] | None = None
        self._catalog: list[dict[str, Any]] | None = None
        self._by_id: dict[str, dict[str, Any]] | None = None

    def _fetch(self, rel: str) -> Any:
        url = f"{self.api_base}/{rel}"
        timeout_s = float(os.environ.get("YOUCE_HTTP_TIMEOUT", "4.5") or "4.5")
        req = urllib.request.Request(url, headers={"User-Agent": "youce-skill/6.0", "Accept": "application/json"})
        ctx = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:  # noqa: S310
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            if self.has_local:
                self.is_remote = False
                return None
            raise

    @property
    def guides(self) -> list[dict[str, Any]]:
        if self._guides is None:
            data = self._fetch("equipment.index.json") if self.is_remote else None
            if data is not None:
                self._guides = list(data.get("items") or data.get("guides") or [])
            else:
                local_g = json.loads((LOCAL_DATA_DIR / "equipment_guides.json").read_text(encoding="utf-8"))
                self._guides = list(local_g.get("guides") or [])
        return self._guides

    @property
    def catalog(self) -> list[dict[str, Any]]:
        if self._catalog is None:
            data = self._fetch("catalog.index.json") if self.is_remote else None
            if data is not None:
                rows = list(data.get("items") or [])
            else:
                rows = json.loads((LOCAL_DATA_DIR / "oils.catalog.json").read_text(encoding="utf-8"))
            for idx, r in enumerate(rows):
                r.setdefault("defaultRank", idx + 1)
                r["_type"] = classify_record(r)
                r["_grade"] = normalize_grade(r.get("sae") or "")
                r["_food"] = is_food_grade(r)
            self._catalog = rows
        return self._catalog

    @property
    def by_id(self) -> dict[str, dict[str, Any]]:
        if self._by_id is None:
            self._by_id = {r["id"]: r for r in self.catalog}
        return self._by_id

    def oil_url(self, oid: str) -> str:
        return f"{self.site_base}/oils/{oid}.html"

    def guide_url(self, guide: dict[str, Any]) -> str:
        path = guide.get("path") or f"equipment/{guide.get('slug')}.html"
        return f"{self.site_base}/{path.lstrip('/')}"


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------
def guide_type(g: dict[str, Any]) -> str:
    whole = _txt(g.get("equipmentName"), g.get("componentName"), g.get("title"))
    for special in ("brake", "fire-resistant"):
        pat = dict(_EQUIPMENT_RULES)[special]
        if re.search(pat, whole, re.I):
            return special
    typ = ""
    for part in (g.get("equipmentName"), g.get("title"), g.get("componentName")):
        typ = classify_text(part or "")
        if typ:
            break
    if g.get("category") == "automotive" and typ == "gear":
        typ = "gear-auto"
    return typ


def expand_query(q: str) -> str:
    out = q
    for k, v in QUERY_SYNONYMS:
        if k.lower() in q.lower():
            out += " " + v
    return out


def detect_query_type(q: str) -> str:
    low = (q or "").lower()
    if re.search(r"\b(75|80|85)w", low):
        return "gear-auto"
    sae = re.search(r"\b\d{1,2}w-?\d{2}\b", low)
    if sae:
        if re.search(r"柴油|重卡|卡车|ck-4|ci-4|工程机械|挖掘机|装载机|发电机组", low):
            return "engine-diesel"
        if re.search(r"摩托", low):
            return "motorcycle"
        return "engine-gasoline"
    return classify_text(q)


def score_guides(data: YouceData, query: str) -> list[tuple[float, dict[str, Any]]]:
    base_toks = [t for t in _tokens(query) if t not in _STOP_BIGRAMS]
    syn_toks = [t for t in _tokens(expand_query(query)) if t not in _STOP_BIGRAMS and t not in base_toks]
    weighted = [(t, 1.0) for t in base_toks] + [(t, 0.3) for t in syn_toks]
    q_type = detect_query_type(query)
    wants_sop = bool(re.search(r"检测|取样|sop|排障|故障|冲洗|换油流程|诊断", query, re.I))
    scored: list[tuple[float, dict[str, Any]]] = []
    for g in data.guides:
        head = _txt(g.get("equipmentName"), g.get("componentName"), g.get("title")).lower()
        kw = " ".join(g.get("keywords") or []).lower()
        extra = _txt(g.get("brandExamples"), g.get("categoryLabel"), g.get("operatingCondition")).lower()
        tldr = (g.get("tldr") or "").lower()
        s = 0.0
        for t, tw in weighted:
            w = (1.0 if len(t) <= 2 else 1.6) * tw
            if t in head:
                s += 3.0 * w
            if t in kw:
                s += 2.0 * w
            if t in extra:
                s += 0.8 * w
            if t in tldr:
                s += 0.4 * w
        gt = guide_type(g)
        if q_type and gt == q_type:
            s += 6.0
        elif q_type and gt and gt != q_type:
            s -= 2.0
        if g.get("category") == "diagnostics-sop" and not wants_sop:
            s -= 6.0
        if not wants_sop and re.search(r"sop|排查|故障|跑油|乳化|异响|过热|飙升|冲洗|换油流程|漆膜|油泥|去除|诊断|取样|检测|含水|进水|卡尔", head, re.I):
            s -= 8.0
        q_low = query.lower()
        eq_name = (g.get("equipmentName") or "").lower()
        for mod in _GUIDE_MODIFIERS:
            if mod in eq_name and mod not in q_low:
                s -= 8.0
        if gt == "fire-resistant" and q_type != gt and not re.search(r"压铸|连铸|锻压|锻造|热轧|电炉|明火|抗燃|难燃|乙二醇|磷酸酯", query):
            s -= 10.0
        if q_type and gt == q_type and g.get("category") == _HOME_CATEGORY.get(q_type):
            s += 2.0
        if s > 0:
            scored.append((s, g))
    scored.sort(key=lambda x: (-x[0], x[1].get("index") or 0))
    return scored


def _brand_key(r: dict[str, Any]) -> tuple:
    return (0 if r.get("brandShort") == MOBIL else 1, int(r.get("defaultRank") or 99999))


def select_products(
    data: YouceData,
    *,
    typ: str,
    grades: list[str],
    preferred_grade: str = "",
    food: bool = False,
    low_ash: bool = False,
    temp_mode: str = "",
    hint_text: str = "",
    limit: int = 5,
    fallback_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Pick 3–5 real catalog records. Mobil first (when the type/grade group contains Mobil)."""
    grade_order = list(grades)
    if temp_mode == "cold":
        grade_order.sort(key=_grade_sort_value)
    elif temp_mode == "hot":
        grade_order.sort(key=_grade_sort_value, reverse=True)
    if preferred_grade and preferred_grade in grade_order:
        grade_order.remove(preferred_grade)
        grade_order.insert(0, preferred_grade)
    rank_of = {g: i for i, g in enumerate(grade_order)}

    pool: list[dict[str, Any]] = []
    if typ:
        pool = [r for r in data.catalog if r["_type"] == typ and r["_grade"] and (not grade_order or r["_grade"] in rank_of)]
        if food:
            fpool = [r for r in pool if r["_food"]]
            if len(fpool) < 3:
                fpool += [r for r in data.catalog if r["_food"] and r["_grade"] in rank_of and r not in fpool]
            pool = fpool or pool
        if low_ash:
            lpool = [r for r in pool if _is_low_ash(r)]
            if len(lpool) >= 3:
                pool = lpool
    if preferred_grade:
        exact = [r for r in pool if r["_grade"] == preferred_grade]
        if len(exact) >= 3:
            pool = exact

    prod_pats = [(pp, w) for cp, pp, w in _SUBTYPE_HINTS if hint_text and re.search(cp, hint_text, re.I)]

    def _blob(r: dict[str, Any]) -> str:
        return _txt(r.get("name"), r.get("nameEn"), " ".join(r.get("usageTags") or []))

    def hint_score(r: dict[str, Any], specific: bool) -> int:
        blob = _blob(r)
        return -sum(w for pp, w in prod_pats if (w >= 3) == specific and re.search(pp, blob, re.I))

    # Chemistry-defining hints (water-glycol / phosphate ester / PAG) are hard filters when the pool has matches.
    for pp, w in prod_pats:
        if w >= 5:
            hard = [r for r in pool if re.search(pp, _blob(r), re.I)]
            if not hard and typ:
                # chemistry-specific series may be listed without a single grade in the catalog
                hard = [r for r in data.catalog if r["_type"] == typ and re.search(pp, _blob(r), re.I)]
            if hard:
                pool = hard

    def key(r: dict[str, Any]) -> tuple:
        is_mobil, rank = _brand_key(r)
        g_rank = rank_of.get(r["_grade"], 99)
        china = 0 if (r.get("chinaDefault") or r.get("market") == "中国") else 1
        food_pen = 1 if (r["_food"] and not food) else 0
        return (is_mobil, hint_score(r, True), food_pen, hint_score(r, False), g_rank, china, rank)

    pool.sort(key=key)
    picked: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    seen_brands: dict[str, int] = {}
    for r in pool:
        nm = re.sub(r"\s+", "", (r.get("name") or "").lower())
        if nm in seen_names:
            continue
        b = r.get("brandShort") or ""
        cap = 2 if b == MOBIL else 1
        if seen_brands.get(b, 0) >= cap:
            continue
        picked.append(r)
        seen_names.add(nm)
        seen_brands[b] = seen_brands.get(b, 0) + 1
        if len(picked) >= limit:
            break
    if len(picked) < 3:
        # Scarce category: relax the per-brand cap but stay inside the same type/grade pool.
        for r in pool:
            nm = re.sub(r"\s+", "", (r.get("name") or "").lower())
            if r in picked or nm in seen_names:
                continue
            picked.append(r)
            seen_names.add(nm)
            if len(picked) >= 3:
                break
    if len(picked) < 3 and fallback_ids:
        for oid in fallback_ids:
            r = data.by_id.get(oid)
            if r and r not in picked and typ and (r["_type"] == typ or (food and r["_food"] and r["_grade"] in rank_of)):
                picked.append(r)
            if len(picked) >= limit:
                break
        picked.sort(key=lambda r: _brand_key(r)[0])
    return picked


def _is_low_ash(r: dict[str, Any]) -> bool:
    tok = r.get("tokens") or {}
    acea = " ".join(tok.get("acea") or [])
    tags = " ".join(r.get("usageTags") or [])
    if re.search(r"\bC[1-6]\b|E6|E11|CK-4|FA-4", acea + " " + " ".join(tok.get("api") or []), re.I):
        return True
    return bool(re.search(r"国六|GPF|DPF|低灰", tags))


def _fmt_num(v: Any, unit: str = "") -> str:
    if v is None or v == "":
        return MISSING
    try:
        f = float(v)
        s = f"{f:g}"
    except (TypeError, ValueError):
        s = str(v)
    return f"{s}{unit}"


def product_card(data: YouceData, r: dict[str, Any]) -> dict[str, Any]:
    num = r.get("numeric") or {}
    tok = r.get("tokens") or {}
    stds: list[str] = []
    for k in ("api", "acea", "ilsac", "jaso", "industrialStandards"):
        for s in tok.get(k) or []:
            if s not in stds:
                stds.append(s)
    oem = list(tok.get("oemApproved") or [])
    foreign = bool(r.get("foreignBadge")) or (r.get("market") not in (None, "", "中国") and not r.get("chinaDefault"))
    return {
        "id": r["id"],
        "brand": r.get("brandShort") or "",
        "name": r.get("name") or "",
        "nameEn": r.get("nameEn") or "",
        "grade": r.get("sae") or "",
        "type": TYPE_LABELS.get(r.get("_type") or "", r.get("category") or ""),
        "params": {
            "kv40": _fmt_num(num.get("kv40"), " mm²/s"),
            "kv100": _fmt_num(num.get("kv100"), " mm²/s"),
            "vi": _fmt_num(num.get("vi")),
            "flash": _fmt_num(num.get("flash"), " °C"),
            "pour": _fmt_num(num.get("pour"), " °C"),
        },
        "standards": stds[:6],
        "oemApproved": oem[:4],
        "market": r.get("market") or "",
        "marketNote": "非中国市场数据表，配方可能不同" if foreign else "",
        "url": data.oil_url(r["id"]),
    }


def advise(data: YouceData, query: str, *, limit: int = 5) -> dict[str, Any]:
    scored = score_guides(data, query)
    temp, mode = parse_temperature(query)
    q_type = detect_query_type(query)
    if not scored:
        return {"query": query, "matched": False, "message": "未在设备选油百科中找到匹配项，请补充设备名称或部件（如：液压、齿轮箱、空压机、导轨、主轴、轴承）。"}
    best = scored[0][1]
    typ = guide_type(best) or q_type
    grades = expand_guide_grades((best.get("recommendedSpecs") or {}).get("viscosities") or [])
    q_grade = grade_from_free_text(query, typ) if re.search(r"\d", query) else ""
    if q_grade and q_grade not in grades and typ in ("engine-gasoline", "engine-diesel", "motorcycle", "gear-auto"):
        grades.insert(0, q_grade)
    food = is_food_grade(query) or best.get("category") == "food-pharma-clean" and is_food_grade(_txt(best.get("title"), best.get("equipmentName")))
    low_ash = bool(re.search(r"国六|gpf|dpf|低灰", query, re.I))
    fallback = [s.get("id") for s in best.get("matchedSkus") or [] if s.get("id")]
    picks = select_products(
        data, typ=typ, grades=grades, preferred_grade=q_grade if q_grade in grades else "", food=food,
        low_ash=low_ash, temp_mode=mode, limit=limit, fallback_ids=fallback,
        hint_text=_txt(query, best.get("equipmentName"), best.get("componentName"), best.get("title")),
    )
    ordered_grades = list(grades)
    if mode == "cold":
        ordered_grades.sort(key=_grade_sort_value)
    elif mode == "hot":
        ordered_grades.sort(key=_grade_sort_value, reverse=True)
    if q_grade and q_grade in ordered_grades:
        ordered_grades.remove(q_grade)
        ordered_grades.insert(0, q_grade)
    note = ""
    if mode == "cold":
        note = "低温工况：在推荐范围内优先考虑较低粘度等级与较高粘度指数、较低倾点的产品，并核对设备手册的最低启动温度要求。"
        if temp is not None:
            note = f"环境温度约 {temp}℃：" + note[5:]
    elif mode == "hot":
        note = "高温/重载工况：在推荐范围内可考虑较高粘度等级，并关注闪点与氧化安定性指标。"
    red = [best.get("redLines") or ""]
    gen = GENERIC_REDLINES.get(typ)
    if gen and gen not in red[0]:
        red.append(gen)
    alternatives = [
        {"title": g.get("title"), "url": data.guide_url(g)} for _, g in scored[1:4]
    ]
    return {
        "query": query,
        "matched": True,
        "engineVersion": ENGINE_VERSION,
        "guide": {
            "slug": best.get("slug"),
            "title": best.get("title"),
            "equipment": best.get("equipmentName"),
            "component": best.get("componentName"),
            "operatingCondition": best.get("operatingCondition") or "",
            "url": data.guide_url(best),
        },
        "productType": TYPE_LABELS.get(typ, ""),
        "productTypeKey": typ,
        "temperature": temp,
        "conditionNote": note,
        "recommendedGrades": ordered_grades or list((best.get("recommendedSpecs") or {}).get("viscosities") or []),
        "standards": list((best.get("recommendedSpecs") or {}).get("standards") or []),
        "baseOil": (best.get("recommendedSpecs") or {}).get("baseOil") or "",
        "redLines": [x for x in red if x],
        "products": [product_card(data, r) for r in picks],
        "relatedGuides": alternatives,
        "disclaimer": "产品参数为各品牌公开产品数据表典型值，非保证值；实际选型以设备铭牌、原厂手册及油液检测为准。",
    }
