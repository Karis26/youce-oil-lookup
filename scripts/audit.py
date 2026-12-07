#!/usr/bin/env python3
"""youce-plant-audit CLI (v6.0) — 工厂设备清单 → 油品精简整合建议 + 换油周期参考表。

Usage:
  python3 scripts/audit.py sample_plant.csv
  python3 scripts/audit.py sample_plant.csv --json
  python3 scripts/audit.py --text "注塑机,6,46号液压油
  螺杆空压机,3,空压机油46"
  cat list.txt | python3 scripts/audit.py -

Input columns: 设备名,数量,当前用油 (header optional; comma / Chinese comma / tab all accepted).
Zero third-party dependencies. Parameters are copied from the Youce catalog only.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from youce_engine import (  # noqa: E402
    CONTACT_EMAIL,
    DEFAULT_PUBLIC_API_BASE,
    ENGINE_VERSION,
    INTERVAL_GUIDE,
    INTERVAL_NOTE,
    MOBIL,
    TYPE_LABELS,
    YouceData,
    advise,
    classify_text,
    grade_from_free_text,
    is_food_grade,
    normalize_grade,
    product_card,
    select_products,
)

HEADER_WORDS = ("设备", "名称", "equipment", "name")


def parse_rows(raw: str) -> list[dict[str, Any]]:
    text = raw.replace("\ufeff", "").replace("，", ",").replace("\t", ",")
    rows: list[dict[str, Any]] = []
    for rec in csv.reader(io.StringIO(text)):
        cells = [c.strip() for c in rec if c is not None]
        if not cells or not any(cells):
            continue
        if cells[0].startswith("#"):
            continue
        name = cells[0]
        if not rows and any(w in name.lower() for w in HEADER_WORDS) and (len(cells) < 2 or not re.search(r"\d", cells[1])):
            continue
        qty = 1
        oil = ""
        if len(cells) >= 2:
            m = re.search(r"\d+", cells[1])
            if m:
                qty = int(m.group(0))
                oil = ",".join(cells[2:]).strip()
            else:
                oil = ",".join(cells[1:]).strip()
        rows.append({"equipment": name, "qty": qty, "currentOil": oil})
    return rows


def _norm_oil(s: str) -> str:
    return re.sub(r"[\s号#\-（）()]", "", (s or "").lower())


def _greedy_cover(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Pick the fewest grades so every row's acceptable set contains one chosen grade."""
    uncovered = list(items)
    chosen: dict[str, list[dict[str, Any]]] = {}
    while uncovered:
        tally: dict[str, float] = {}
        for it in uncovered:
            for g in it["acceptable"]:
                w = it["qty"] + (0.5 if g == it["currentGrade"] else 0.0) + (0.25 if g == it["acceptable"][0] else 0.0)
                tally[g] = tally.get(g, 0.0) + 1000 + w  # coverage count dominates, quantity breaks ties
        if not tally:
            break
        best = max(tally.items(), key=lambda kv: kv[1])[0]
        covered = [it for it in uncovered if best in it["acceptable"]]
        chosen[best] = covered
        uncovered = [it for it in uncovered if it not in covered]
    return chosen


def audit(data: YouceData, rows: list[dict[str, Any]]) -> dict[str, Any]:
    analysed: list[dict[str, Any]] = []
    for row in rows:
        res = advise(data, row["equipment"])
        typ = res.get("productTypeKey") or "" if res.get("matched") else ""
        if not typ and row["currentOil"]:
            res2 = advise(data, f"{row['equipment']} {row['currentOil']}")
            if res2.get("matched") and res2.get("productTypeKey"):
                res, typ = res2, res2["productTypeKey"]
        if not typ:
            typ = classify_text(f"{row['equipment']} {row['currentOil']}")
        acceptable = [g for g in (res.get("recommendedGrades") or []) if normalize_grade(g) == g]
        cur_grade = grade_from_free_text(row["currentOil"], typ)
        note = ""
        if cur_grade and acceptable and cur_grade not in acceptable:
            note = f"当前用油 {cur_grade} 不在指南推荐范围（{' / '.join(acceptable)}）内，建议核对设备手册"
        if cur_grade and not acceptable:
            acceptable = [cur_grade]
        food = is_food_grade(f"{row['equipment']} {row['currentOil']}")
        analysed.append({
            **row,
            "type": typ,
            "typeLabel": TYPE_LABELS.get(typ, "待人工确认"),
            "food": food,
            "currentGrade": cur_grade,
            "acceptable": acceptable,
            "guideTitle": (res.get("guide") or {}).get("title", ""),
            "guideUrl": (res.get("guide") or {}).get("url", ""),
            "standards": res.get("standards") or [],
            "note": note,
        })

    groups: dict[tuple[str, bool], list[dict[str, Any]]] = {}
    unresolved: list[dict[str, Any]] = []
    for it in analysed:
        if not it["type"] or not it["acceptable"]:
            unresolved.append(it)
            continue
        groups.setdefault((it["type"], it["food"]), []).append(it)

    consolidated: list[dict[str, Any]] = []
    for (typ, food), items in groups.items():
        for grade, members in _greedy_cover(items).items():
            picks = select_products(data, typ=typ, grades=[grade], food=food, limit=4)
            cards = [product_card(data, r) for r in picks]
            stds: list[str] = []
            for m in members:
                for s in m["standards"]:
                    if s not in stds:
                        stds.append(s)
            consolidated.append({
                "type": typ,
                "typeLabel": TYPE_LABELS.get(typ, typ) + ("（食品级 NSF H1）" if food else ""),
                "grade": grade,
                "equipment": [f"{m['equipment']}×{m['qty']}" for m in members],
                "totalUnits": sum(m["qty"] for m in members),
                "replaces": sorted({m["currentOil"] for m in members if m["currentOil"]}),
                "standards": stds[:5],
                "mobilFirst": cards[0] if cards and cards[0]["brand"] == MOBIL else None,
                "products": cards,
                "interval": INTERVAL_GUIDE.get(typ, "按设备手册执行，并结合油液检测"),
            })
    order = list(TYPE_LABELS.keys())
    consolidated.sort(key=lambda c: (order.index(c["type"]) if c["type"] in order else 99, -c["totalUnits"]))

    before = len({_norm_oil(it["currentOil"]) for it in analysed if it["currentOil"]})
    return {
        "engineVersion": ENGINE_VERSION,
        "equipmentRows": len(analysed),
        "totalUnits": sum(it["qty"] for it in analysed),
        "oilsBefore": before,
        "oilsAfter": len(consolidated),
        "rows": analysed,
        "consolidated": consolidated,
        "unresolved": unresolved,
        "intervalNote": INTERVAL_NOTE,
        "contact": CONTACT_EMAIL,
        "disclaimer": "产品参数为各品牌公开产品数据表典型值，非保证值；整合与换油建议需结合设备手册、油液检测与现场工况确认后实施。",
    }


def render_text(rep: dict[str, Any]) -> str:
    L: list[str] = []
    L.append(f"# 油册工厂用油精简整合建议（{rep['engineVersion']}）")
    L.append("")
    L.append(
        f"共 {rep['equipmentRows']} 类设备、{rep['totalUnits']} 台；当前清单中约 {rep['oilsBefore']} 种在用油品，"
        f"按工况归并后建议收敛为 {rep['oilsAfter']} 个核心油品（粘度等级/品类）。"
    )
    L.append("")
    L.append("## 一、设备清单解析")
    L.append("")
    L.append("| 设备 | 数量 | 当前用油 | 识别类别 | 指南推荐等级 | 备注 |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for it in rep["rows"]:
        L.append(
            f"| {it['equipment']} | {it['qty']} | {it['currentOil'] or '—'} | {it['typeLabel']} | "
            f"{' / '.join(it['acceptable']) or '—'} | {it['note'] or ''} |"
        )
    L.append("")
    L.append("## 二、整合后的核心油品")
    L.append("")
    for i, c in enumerate(rep["consolidated"], 1):
        L.append(f"### {i}. {c['typeLabel']} · {c['grade']}")
        L.append(f"- 覆盖设备：{'、'.join(c['equipment'])}（合计 {c['totalUnits']} 台）")
        if c["replaces"]:
            L.append(f"- 可替代的现用油：{'；'.join(c['replaces'])}")
        if c["standards"]:
            L.append(f"- 应满足标准：{'；'.join(c['standards'])}")
        if c["products"]:
            L.append("- 产品对照（多品牌公开参数对照）：")
            for p in c["products"]:
                pr = p["params"]
                L.append(
                    f"  - [{p['brand']}] {p['name']} — 40℃粘度 {pr['kv40']}，粘度指数 {pr['vi']}，"
                    f"闪点 {pr['flash']}，倾点 {pr['pour']}{('；' + p['marketNote']) if p['marketNote'] else ''}  {p['url']}"
                )
        else:
            L.append("- 油册当前未收录该类别同级产品，请按标准向供应商索取数据表。")
        L.append("")
    if rep["unresolved"]:
        L.append("### 需人工确认")
        for it in rep["unresolved"]:
            L.append(f"- {it['equipment']}（{it['currentOil'] or '未填写用油'}）：未能可靠识别工况，请补充设备型号或润滑部位。")
        L.append("")
    L.append("## 三、换油周期参考表")
    L.append("")
    L.append("| 核心油品 | 参考换油/补加周期 |")
    L.append("| --- | --- |")
    seen: set[str] = set()
    for c in rep["consolidated"]:
        k = f"{c['typeLabel']} · {c['grade']}"
        if k in seen:
            continue
        seen.add(k)
        L.append(f"| {k} | {c['interval']} |")
    L.append("")
    L.append(f"> {rep['intervalNote']}")
    L.append("")
    L.append("## 四、实施提示")
    L.append("")
    L.append("- 整合前先核对每台设备手册规定的粘度与标准；有主机厂指定油品或在保设备，以主机厂要求为准。")
    L.append("- 换型时注意基础油与添加剂相容性（如 PAG 与矿物油、不同稠化剂润滑脂），必要时冲洗后再加注。")
    L.append("- 建立油品色标与加注点标识，避免整合后误加；对关键设备建立定期油液检测。")
    L.append("")
    L.append(f"说明：{rep['disclaimer']} 表中“—”表示该项未在公开数据表中列出或待人工核对。")
    L.append("")
    L.append(f"企业润滑管理与用油整合咨询：{rep['contact']}")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="油册工厂用油审计：设备清单 → 油品精简整合 + 换油周期参考")
    ap.add_argument("file", nargs="?", help="CSV / 文本文件路径（设备名,数量,当前用油），'-' 表示从标准输入读取")
    ap.add_argument("--text", default="", help="直接传入多行文本清单")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--api-base", default=DEFAULT_PUBLIC_API_BASE, help="线上静态 API v1 地址（或设置 YOUCE_API_BASE）")
    ap.add_argument("--site-base", default="", help="油册站点根地址（或设置 YOUCE_SITE_BASE）")
    args = ap.parse_args(argv)
    if args.text:
        raw = args.text
    elif args.file == "-":
        raw = sys.stdin.read()
    elif args.file:
        raw = Path(args.file).read_text(encoding="utf-8-sig")
    else:
        ap.error("请提供设备清单文件，或使用 --text 传入清单")
        return 2
    rows = parse_rows(raw)
    if not rows:
        print("未解析到设备行。格式：设备名,数量,当前用油（每行一台/一类设备）")
        return 1
    data = YouceData(api_base=args.api_base, site_base=args.site_base)
    rep = audit(data, rows)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render_text(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
