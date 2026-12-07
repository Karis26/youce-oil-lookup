#!/usr/bin/env python3
"""youce-equipment-advisor CLI (v6.0) — 按设备 / 部件 / 工况给出选油建议。

Usage:
  python3 scripts/advisor.py "挖掘机 液压系统 冬季 -20℃"
  python3 scripts/advisor.py "螺杆空压机" --json
  YOUCE_API_BASE=https://kyouce.com/api/v1 python3 scripts/advisor.py "CNC 导轨"

Zero third-party dependencies. Reads local `core/data/*.json` inside the Youce repository,
or the public static API when `YOUCE_API_BASE` / `--api-base` is set.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from youce_engine import CONTACT_EMAIL, DEFAULT_PUBLIC_API_BASE, ENGINE_VERSION, YouceData, advise  # noqa: E402


def render_text(res: dict) -> str:
    if not res.get("matched"):
        return f"【油册设备选油顾问 {ENGINE_VERSION}】\n{res.get('message')}\n"
    g = res["guide"]
    lines = [
        f"【油册设备选油顾问 {ENGINE_VERSION}】查询：{res['query']}",
        "",
        f"■ 匹配指南：{g['title']}",
        f"  设备/部件：{g['equipment']} / {g['component']}",
    ]
    if g.get("operatingCondition"):
        lines.append(f"  典型工况：{g['operatingCondition']}")
    lines += [
        "",
        f"■ 油品类别：{res.get('productType') or '见指南'}",
        f"■ 推荐粘度/稠度等级：{' / '.join(res['recommendedGrades']) or '见指南'}",
    ]
    if res.get("conditionNote"):
        lines.append(f"  工况修正：{res['conditionNote']}")
    if res.get("standards"):
        lines.append(f"■ 应满足标准：{'；'.join(res['standards'])}")
    if res.get("baseOil"):
        lines.append(f"■ 基础油体系：{res['baseOil']}")
    lines.append("■ 混油与选型红线：")
    for r in res.get("redLines") or []:
        lines.append(f"  - {r}")
    lines.append("")
    prods = res.get("products") or []
    if prods:
        lines.append(f"■ 油册库内同级真实产品（{len(prods)} 款，多品牌公开参数对照）：")
        for i, p in enumerate(prods, 1):
            pr = p["params"]
            grade_tag = "" if (not p["grade"] or p["grade"] in p["name"]) else f"（{p['grade']}）"
            lines.append(f"  {i}. [{p['brand']}] {p['name']}{grade_tag}")
            lines.append(
                f"     40℃粘度 {pr['kv40']} | 100℃粘度 {pr['kv100']} | 粘度指数 {pr['vi']} | 闪点 {pr['flash']} | 倾点 {pr['pour']}"
            )
            if p.get("standards"):
                lines.append(f"     公开标准：{'、'.join(p['standards'])}")
            if p.get("marketNote"):
                lines.append(f"     提示：{p['marketNote']}")
            lines.append(f"     详情：{p['url']}")
        if len(prods) < 3:
            lines.append("  （油册当前收录的同类同级产品较少，以上为库内全部可匹配项。）")
    else:
        lines.append("■ 油册当前未收录与该工况直接对应的产品，请查看指南页的选型要点。")
    lines += ["", f"■ 油册指南页：{g['url']}"]
    if res.get("relatedGuides"):
        lines.append("■ 相关指南：")
        for rg in res["relatedGuides"]:
            lines.append(f"  - {rg['title']}  {rg['url']}")
    lines += [
        "",
        f"说明：{res['disclaimer']} 表中“—”表示该项未在公开数据表中列出或待人工核对，详见产品页标注。",
        f"企业批量选型与润滑管理咨询：{CONTACT_EMAIL}",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="油册设备选油顾问：输入设备/部件/工况，输出粘度、标准、红线与同级真实产品")
    ap.add_argument("query", nargs="+", help='设备/部件/工况描述，如 "挖掘机 液压系统 冬季 -20℃"')
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--limit", type=int, default=5, help="产品数量上限（3–5，默认 5）")
    ap.add_argument("--api-base", default=DEFAULT_PUBLIC_API_BASE, help="线上静态 API v1 地址（或设置 YOUCE_API_BASE）")
    ap.add_argument("--site-base", default="", help="油册站点根地址，用于生成页面链接（或设置 YOUCE_SITE_BASE）")
    args = ap.parse_args(argv)
    query = " ".join(args.query).strip()
    data = YouceData(api_base=args.api_base, site_base=args.site_base)
    res = advise(data, query, limit=max(3, min(5, args.limit)))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render_text(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
