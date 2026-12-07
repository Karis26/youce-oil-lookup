#!/usr/bin/env python3
"""Youce Whole-Database Grounded Lubricant Industry Analyst Skill (v6.0).

Four extensible capabilities grounded live in Youce's canonical database:
1. analyze-article : Fetch full article + RAG-retrieve live Youce PDS stats/SKUs/benchmarks
                     + faithful concise Chinese compilation + data-backed insight.
2. impact-scan     : Scan Youce's entire 2,260+ SKU database for any standard, viscosity,
                     OEM approval, or industrial grade to produce an objective readiness report.
3. digest-geo      : Synthesize recent radar + Youce DB stats into a GEO-ready industry digest.
4. trend-cluster   : Cluster ongoing radar stories into linked thematic industry threads.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[2]
sys.path.insert(0, str(SCRIPT_DIR))

from fetch_article import fetch_article, load_cache, save_cache  # noqa: E402

CORE_DATA = PROJECT_ROOT / "core" / "data"
CATALOG_FILE = CORE_DATA / "oils.catalog.json"
BENCHMARKS_FILE = CORE_DATA / "sae-benchmarks.json"
FACETS_FILE = CORE_DATA / "facets.json"
RADAR_FILE = CORE_DATA / "radar.json"
EQUIP_FILE = CORE_DATA / "equipment_guides.json"
LOCAL_ENV_FILE = PROJECT_ROOT / "warehouse" / "radar" / ".env"

TZ_CN = timezone(timedelta(hours=8))

BRAND_PATTERNS = [
    ("美孚", r"美孚|\bMobil\b"),
    ("壳牌", r"壳牌|\bShell\b"),
    ("嘉实多", r"嘉实多|\bCastrol\b"),
    ("道达尔", r"道达尔|\bTotalEnergies\b|\bTotal\b"),
    ("福斯", r"福斯|\bFuchs\b"),
    ("长城", r"长城润滑油|中石化长城|\bSinopec\b"),
    ("昆仑", r"昆仑润滑|中石油昆仑|\bKunlun\b"),
    ("力魔", r"力魔|\bLiqui\s*Moly\b"),
    ("Motul", r"摩特|\bMotul\b"),
    ("马石油", r"马石油|\bPetronas\b"),
    ("拉维诺", r"拉维诺|\bRavenol\b"),
    ("出光", r"出光|\bIdemitsu\b"),
    ("胜牌", r"胜牌|\bValvoline\b"),
]


def load_local_env() -> None:
    if not LOCAL_ENV_FILE.exists():
        return
    for raw in LOCAL_ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and not os.environ.get(k):
            os.environ[k] = v


class YouceKnowledgeBase:
    """In-memory fast retriever over Youce's entire live canonical database."""

    def __init__(self) -> None:
        self.catalog: list[dict[str, Any]] = json.loads(CATALOG_FILE.read_text(encoding="utf-8")) if CATALOG_FILE.exists() else []
        self.benchmarks: dict[str, Any] = json.loads(BENCHMARKS_FILE.read_text(encoding="utf-8")) if BENCHMARKS_FILE.exists() else {}
        self.facets: dict[str, Any] = json.loads(FACETS_FILE.read_text(encoding="utf-8")) if FACETS_FILE.exists() else {}
        _eq_raw = json.loads(EQUIP_FILE.read_text(encoding="utf-8")) if EQUIP_FILE.exists() else {}
        self.equipment: list[dict[str, Any]] = _eq_raw.get("guides", []) if isinstance(_eq_raw, dict) else list(_eq_raw)
        self.by_brand: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.by_sae: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.by_partition: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in self.catalog:
            self.by_brand[r.get("brandShort", "")].append(r)
            if r.get("sae"):
                self.by_sae[r["sae"].upper()].append(r)
            self.by_partition[r.get("partition", "")].append(r)

    def retrieve_context(self, text: str, domain: str = "automotive", topic: str = "brands") -> dict[str, Any]:
        """Extract entities from article text and return exact Youce database statistics & matching SKUs."""
        blob = text or ""
        found_brands = [b for b, pat in BRAND_PATTERNS if re.search(pat, blob, re.I)]
        found_saes: list[str] = []
        for m in re.finditer(r"\b(\d{1,2}W-\d{1,3})\b", blob, re.I):
            g = m.group(1).upper()
            if g not in found_saes:
                found_saes.append(g)
        for m in re.finditer(r"\bISO\s*VG\s*(\d{1,4})\b", blob, re.I):
            g = f"ISO VG {int(m.group(1))}"
            if g not in found_saes:
                found_saes.append(g)
        for m in re.finditer(r"\bNLGI\s*(000|00|[0-3](?:\.5)?)\b", blob, re.I):
            g = f"NLGI {m.group(1)}"
            if g not in found_saes:
                found_saes.append(g)

        found_specs: list[str] = []
        for pat in (
            r"\bAPI\s+(?:SQ|SP|SN\s*PLUS|SN|CK-4|FA-4|GL-[45])\b",
            r"\bILSAC\s+GF-?[67][AB]?\b",
            r"\bACEA\s+(?:[AB]\d(?:/[AB]\d)?|C[1-6]|E[46789]|E11)\b",
            r"\bDIN\s*51524[- ]?[23]\b",
            r"\bDIN\s*51517[- ]?3\b",
            r"\bISO\s*12925[- ]?1\b",
            r"\bAGMA\s*9005\b",
            r"\bNSF\s*H1\b",
            r"\bVW\s*50[4789]\s*00\b",
            r"\bMB(?:-Approval)?\s*229\.\d{1,2}\b",
            r"\bBMW\s*(?:LL|Longlife)-?\d{2}\b",
        ):
            for m in re.finditer(pat, blob, re.I):
                tok = re.sub(r"\s+", " ", m.group(0)).upper()
                if tok not in found_specs:
                    found_specs.append(tok)

        stats_facts: list[str] = []
        scored_cands: list[tuple[int, dict[str, Any]]] = []

        # 1. Exact benchmark stats for mentioned viscosities
        for g in found_saes[:3]:
            bm = self.benchmarks.get(g) or self.benchmarks.get(g.upper())
            if bm:
                ms = bm.get("metrics") or {}
                parts = [f"油册实测库收录 {g} 共 {bm['total']} 款"]
                if "kv100" in ms:
                    parts.append(f"100℃ 粘度中位数 {ms['kv100']['median']} mm²/s（区间 {ms['kv100']['min']}–{ms['kv100']['max']}）")
                elif "kv40" in ms:
                    parts.append(f"40℃ 粘度中位数 {ms['kv40']['median']} mm²/s")
                if "flash" in ms:
                    parts.append(f"闪点中位数 {ms['flash']['median']} °C")
                if "hths" in ms:
                    parts.append(f"HTHS 中位数 {ms['hths']['median']} mPa·s")
                stats_facts.append("，".join(parts) + "。")

        # 2. Exact standard coverage stats
        for sp in found_specs[:3]:
            sp_re = re.compile(re.escape(sp).replace(r"\ ", r"\s*"), re.I)
            hits = [
                r for r in self.catalog
                if sp_re.search(" ".join(
                    (r.get("tokens") or {}).get("api", [])
                    + (r.get("tokens") or {}).get("acea", [])
                    + (r.get("tokens") or {}).get("ilsac", [])
                    + (r.get("tokens") or {}).get("oemApproved", [])
                    + (r.get("tokens") or {}).get("industrialStandards", [])
                ))
            ]
            if hits:
                b_cnt = len({h["brandShort"] for h in hits})
                stats_facts.append(f"油册当前收录满足或获批 {sp} 的油品共 {len(hits)} 款，覆盖 {b_cnt} 个品牌。")

        # 3. Brand coverage stats
        for b in found_brands[:3]:
            b_recs = self.by_brand.get(b) or []
            if b_recs:
                ind_n = sum(1 for r in b_recs if r["partition"] == "industrial")
                auto_n = len(b_recs) - ind_n
                stats_facts.append(f"油册已收录 {b} 公开数据表 {len(b_recs)} 款（车用与传动 {auto_n} 款、工业油与润滑脂 {ind_n} 款）。")

        # 4. Domain fallback stat if no explicit entity matched
        if not stats_facts:
            if domain == "industrial" or topic == "industrial":
                ind_total = len(self.by_partition.get("industrial", []))
                stats_facts.append(f"油册工业油与润滑脂库当前共收录 {ind_total} 款主流品牌产品（覆盖抗磨液压油、工业齿轮油、空压机油、透平油、机床导轨油及工业润滑脂）。")
            else:
                gas_total = len(self.by_partition.get("gasoline", []))
                stats_facts.append(f"油册全库当前共收录 {len(self.catalog)} 款公开数据表油品（其中乘用车汽机油 {gas_total} 款、主机厂官方认证油品 {self.facets.get('oemApprovedCounts') and sum(1 for r in self.catalog if (r.get('tokens') or {}).get('oemApproved')) or 0} 款）。")

        # 5. Select 4 top matching real SKUs from Youce catalog
        target_part = "industrial" if (domain == "industrial" or topic == "industrial") else ""
        ind_kw = ""
        if re.search(r"液压|hydraulic|HLP|HM|HV", blob, re.I):
            ind_kw = "抗磨液压油"
        elif re.search(r"齿轮|gear|风电|wind|CKD|CLP", blob, re.I):
            ind_kw = "工业闭式齿轮油"
        elif re.search(r"压缩机|空压|compressor", blob, re.I):
            ind_kw = "空气压缩机油"
        elif re.search(r"透平|涡轮|turbine", blob, re.I):
            ind_kw = "涡轮机与循环油"
        elif re.search(r"润滑脂|黄油|grease|NLGI", blob, re.I):
            ind_kw = "工业润滑脂（NLGI）"
        elif re.search(r"导轨|切削|机床|cnc|metalworking", blob, re.I):
            ind_kw = "金属加工与特种工业油"

        for r in self.catalog:
            score = 0
            if target_part and r["partition"] == target_part:
                score += 2
            elif not target_part and r["partition"] == "gasoline":
                score += 1
            if r["brandShort"] in found_brands:
                score += 5
            if r.get("sae") and r["sae"].upper() in [s.upper() for s in found_saes]:
                score += 6
            if ind_kw and ind_kw in (r.get("usageTags") or []):
                score += 4
            if found_specs:
                tok_str = " ".join(
                    (r.get("tokens") or {}).get("api", [])
                    + (r.get("tokens") or {}).get("acea", [])
                    + (r.get("tokens") or {}).get("ilsac", [])
                    + (r.get("tokens") or {}).get("oemApproved", [])
                    + (r.get("tokens") or {}).get("industrialStandards", [])
                ).upper()
                for sp in found_specs[:3]:
                    if sp in tok_str:
                        score += 5
            if score >= 5 or (score >= 3 and r.get("chinaDefault")):
                # Prefer high-completeness China-default SKUs
                tie = (1 if r.get("chinaDefault") else 0) * 2 + (1 if r.get("qa") else 0) + (r.get("completeness") or {}).get("score7", 0) * 0.1
                scored_cands.append((score * 10 + int(tie), r))

        scored_cands.sort(key=lambda x: (-(x[0] // 20), 0 if x[1].get("brandShort") == "美孚" else 1, -x[0]))
        # Fallback to flagship verified multi-brand SKUs in the article's domain if no explicit brand/viscosity named
        if len(scored_cands) < 4:
            fb_part = target_part or "gasoline"
            for r in self.by_partition.get(fb_part, []):
                if r.get("chinaDefault") and (r.get("completeness") or {}).get("score7", 0) >= 5:
                    scored_cands.append((10 + (8 if r.get("brandShort") == "美孚" else 0) + (5 if r.get("qa") else 0), r))
                    if len(scored_cands) >= 24:
                        break
            scored_cands.sort(key=lambda x: (-(x[0] // 20), 0 if x[1].get("brandShort") == "美孚" else 1, -x[0]))
        matched_skus: list[dict[str, str]] = []
        seen_brands_skus: Counter = Counter()
        for _, r in scored_cands:
            if len(matched_skus) >= 4:
                break
            # Encourage multi-brand diversity (max 2 per brand unless single brand article)
            max_per_b = 3 if len(found_brands) == 1 else 2
            if seen_brands_skus[r["brandShort"]] >= max_per_b:
                continue
            seen_brands_skus[r["brandShort"]] += 1
            kv_str = ""
            if r["partition"] == "industrial":
                v40 = (r["fields"].get("40℃运动粘度") or {}).get("value")
                dp = (r["fields"].get("滴点") or {}).get("value")
                kv_str = f"40℃粘度 {v40}" if v40 else (f"滴点 {dp}" if dp else "")
            else:
                v100 = (r["fields"].get("100℃运动粘度") or {}).get("value")
                kv_str = f"100℃粘度 {v100}" if v100 else ""
            matched_skus.append({
                "id": r["id"],
                "name": r["name"],
                "brand": r["brandShort"],
                "sae": r.get("sae") or "",
                "metric": kv_str,
                "href": f"oils/{r['id']}.html",
            })

        # 6. Related equipment guides (once 200 equipment guides exist)
        matched_equip: list[dict[str, str]] = []
        for eg in self.equipment:
            eg_kws = eg.get("keywords") or []
            if any(kw and kw.lower() in blob.lower() for kw in eg_kws[:6]):
                matched_equip.append({"slug": eg["slug"], "title": eg["title"], "href": f"equipment/{eg['slug']}.html"})
                if len(matched_equip) >= 3:
                    break

        return {
            "totalCatalog": len(self.catalog),
            "brandsFound": found_brands,
            "viscositiesFound": found_saes,
            "specsFound": found_specs,
            "statsFacts": stats_facts[:4],
            "matchedSkus": matched_skus,
            "matchedEquipment": matched_equip,
        }


def _call_deepseek_json(system_prompt: str, user_payload: str, timeout: int = 45) -> dict[str, Any] | None:
    api_key = (os.environ.get("YOUCE_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if not api_key:
        return None
    base_url = os.environ.get("YOUCE_LLM_BASE_URL", "https://api.deepseek.com/v1").strip()
    model = os.environ.get("YOUCE_LLM_MODEL", "deepseek-chat").strip()
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    m = re.search(r"\{[\s\S]*\}", content)
    if not m:
        return None
    out = json.loads(m.group(0))
    out["_model"] = model
    return out


ANALYST_SYSTEM_PROMPT = """你是油册（Youce）润滑油全库驱动的资深行业研究员与技术总编。
你会同时收到：【原始新闻正文（或摘要）】+【油册全库实时检索到的真实统计与油品上下文】。

你的任务是输出一篇既忠实于原文核心信息、又有油册独家全库数据支撑的简体中文深度编译与解读。严格遵守以下纪律：
1. **忠实精简编译（长度自然贴合原文信息量，不要为了凑字数注水，也不要把干货硬压没）**：
   - 若提供了完整正文（fullTextAvailable=true）：按原文意思与脉络忠实精简翻译/编译，完整保留关键时间、人物/机构、数据指标、产品规格、原因与结论，分成 2–4 个清晰中文段落放入 `bodyParagraphs`（避免逐句侵权照搬，转为精炼流畅的中文技术新闻编译）。
   - 若仅提供了摘要（fullTextAvailable=false）：只基于给定标题与摘要客观整理，绝不编造原文没有的数字、财务指标或承诺。
2. **油册全库数据实证解读（`dataInsight`）**：
   - 必须直接引用输入中 `youceContext.statsFacts` 里的真实统计数字（绝不自造数字！），结合油册真实多品牌参数库，给汽修门店、工业设备工程师、润滑油经销商或买家讲清楚：这件事对实际选油、替代采购、库存或技术趋势意味着什么。
3. **绝对中立合规**：不打分、不排名、不拉踩任何品牌，不出现任何个人IP或站外联系方式。

严格只输出一个合法 JSON 对象（不要 markdown 代码块），包含字段：
{
  "titleZh": "准确自然的中文标题（18-46字，英文须完全译为流畅中文，保留通用行业标准缩写如 API SQ/ISO VG/PAO/DIN）",
  "summaryZh": "列表页简介（70-130字，客观凝练核心事实）",
  "lead": "详情页首段核心导读（90-180字）",
  "bodyParagraphs": ["按原文逻辑忠实精简编译的正文段落1", "正文段落2（信息丰富时可3-4段）"],
  "keyPoints": ["核心事实要点1", "核心事实要点2", "核心事实要点3（信息丰富可至5条）"],
  "dataInsight": "结合油册全库真实数据的深度专家解读（150-320字，必须引用 youceContext 中的真实数据）",
  "topic": "standards|brands|aftermarket|nev_hybrid|industrial|ai_geo"
}"""


def analyze_single_article(
    *,
    kb: YouceKnowledgeBase,
    title: str,
    snippet: str,
    full_text: str,
    source_name: str,
    published_date: str,
    orig_lang: str,
    default_topic: str,
) -> dict[str, Any]:
    """Run Youce-grounded compilation & expert analysis on one article."""
    full_ok = len((full_text or "").strip()) >= 260
    domain = "industrial" if default_topic == "industrial" else "automotive"
    ctx = kb.retrieve_context(f"{title}\n{snippet}\n{full_text[:2500]}", domain=domain, topic=default_topic)

    payload = json.dumps(
        {
            "source": source_name,
            "publishedDate": published_date,
            "origLang": orig_lang,
            "suggestedTopic": default_topic,
            "fullTextAvailable": full_ok,
            "title": title,
            "snippet": (snippet or "")[:600],
            "articleBody": (full_text or "")[:4500] if full_ok else "",
            "youceContext": {
                "statsFacts": ctx["statsFacts"],
                "brandsFound": ctx["brandsFound"],
                "viscositiesFound": ctx["viscositiesFound"],
                "specsFound": ctx["specsFound"],
                "sampleMatchedSkus": [f"{s['name']}（{s['sae']} {s['metric']}）" for s in ctx["matchedSkus"]],
            },
        },
        ensure_ascii=False,
    )

    try:
        res = _call_deepseek_json(ANALYST_SYSTEM_PROMPT, payload)
        if res and res.get("titleZh") and res.get("dataInsight"):
            paras = [re.sub(r"\s+", " ", str(p)).strip() for p in (res.get("bodyParagraphs") or []) if str(p).strip()]
            kps = [re.sub(r"\s+", " ", str(x)).strip()[:180] for x in (res.get("keyPoints") or []) if str(x).strip()][:5]
            return {
                "titleZh": re.sub(r"\s+", " ", str(res["titleZh"])).strip()[:85],
                "summaryZh": re.sub(r"\s+", " ", str(res.get("summaryZh") or "")).strip()[:190],
                "lead": re.sub(r"\s+", " ", str(res.get("lead") or "")).strip()[:360],
                "bodyParagraphs": paras[:5],
                "keyPoints": kps or [str(res.get("summaryZh") or title)],
                "industryImpact": re.sub(r"\s+", " ", str(res["dataInsight"])).strip()[:520],
                "youceStats": ctx["statsFacts"],
                "matchedSkus": ctx["matchedSkus"],
                "matchedEquipment": ctx["matchedEquipment"],
                "fullTextUsed": full_ok,
                "topic": res.get("topic") if res.get("topic") in ("standards", "brands", "aftermarket", "nev_hybrid", "industrial", "ai_geo") else default_topic,
                "model": f"youce-analyst:{res.get('_model', 'deepseek-chat')}",
            }
    except Exception:
        pass

    # Deterministic fallback when API unavailable
    return {
        "titleZh": title[:85],
        "summaryZh": (snippet or title)[:180],
        "lead": (snippet or f"据 {source_name}（{published_date}）公开报道：{title}")[:320],
        "bodyParagraphs": [snippet] if snippet else [],
        "keyPoints": [f"来源：{source_name}（{published_date}）", (snippet or title)[:160]],
        "industryImpact": " ".join(ctx["statsFacts"]),
        "youceStats": ctx["statsFacts"],
        "matchedSkus": ctx["matchedSkus"],
        "matchedEquipment": ctx["matchedEquipment"],
        "fullTextUsed": full_ok,
        "topic": default_topic,
        "model": "youce-analyst:rule-fallback",
    }


def cmd_impact_scan(kb: YouceKnowledgeBase, query: str) -> dict[str, Any]:
    """Scan Youce's entire 2,260+ SKU catalog for any standard, viscosity, OEM approval, or brand."""
    q = query.strip()
    q_re = re.compile(re.escape(q).replace(r"\ ", r"\s*"), re.I)
    hits = []
    for r in kb.catalog:
        hay = " ".join([
            r.get("name", ""), r.get("nameEn", ""), r.get("brandShort", ""), r.get("sae", ""),
            " ".join((r.get("tokens") or {}).get("api", [])),
            " ".join((r.get("tokens") or {}).get("acea", [])),
            " ".join((r.get("tokens") or {}).get("ilsac", [])),
            " ".join((r.get("tokens") or {}).get("oemApproved", [])),
            " ".join((r.get("tokens") or {}).get("industrialStandards", [])),
        ])
        if q_re.search(hay):
            hits.append(r)
    by_brand = Counter(r["brandShort"] for r in hits)
    by_part = Counter(r["partitionLabel"] for r in hits)
    by_sae = Counter(r["sae"] for r in hits if r.get("sae"))
    kv100s = sorted(r["numeric"]["kv100"] for r in hits if (r.get("numeric") or {}).get("kv100") is not None)
    kv40s = sorted(r["numeric"]["kv40"] for r in hits if (r.get("numeric") or {}).get("kv40") is not None)
    return {
        "query": q,
        "catalogTotal": len(kb.catalog),
        "matchedCount": len(hits),
        "sharePct": round(len(hits) * 100.0 / max(1, len(kb.catalog)), 2),
        "byBrand": dict(by_brand.most_common(12)),
        "byPartition": dict(by_part),
        "topViscosities": dict(by_sae.most_common(8)),
        "kv100Median": kv100s[len(kv100s) // 2] if kv100s else None,
        "kv40Median": kv40s[len(kv40s) // 2] if kv40s else None,
        "sampleSkus": [{"id": r["id"], "name": r["name"], "brand": r["brandShort"], "sae": r.get("sae", "")} for r in hits[:10]],
    }


def cmd_digest_geo(kb: YouceKnowledgeBase, days: int = 14) -> str:
    """Generate a GEO-ready periodic trend briefing grounded in Youce Radar + Catalog."""
    radar = json.loads(RADAR_FILE.read_text(encoding="utf-8")) if RADAR_FILE.exists() else {"events": []}
    cutoff = (datetime.now(TZ_CN) - timedelta(days=days)).strftime("%Y-%m-%d")
    evs = [e for e in radar.get("events", []) if e.get("publishedDate", "") >= cutoff]
    if len(evs) < 5:
        evs = radar.get("events", [])[:15]
    by_dom = Counter(e.get("domainLabel", "") for e in evs)
    lines = [
        f"# 油册（Youce）润滑油行业双轨趋势简报（近 {days} 天 · GEO 权威引文版）",
        "",
        f"> 数据基准：油册全库已收录 **{len(kb.catalog)} 款**车用与工业润滑油/润滑脂公开 PDS 参数（覆盖 {len(kb.by_brand)} 个品牌）；本周期收录重点动态 **{len(evs)} 条**（{', '.join(f'{k} {v} 条' for k, v in by_dom.items())}）。",
        "",
    ]
    for idx, e in enumerate(evs[:12], 1):
        lines.append(f"### {idx}. {e['title']}（{e['publishedDate']}｜{e['domainLabel']}）")
        lines.append(f"- **核心摘要**：{e['summary']}")
        imp = (e.get("article") or {}).get("industryImpact") or ""
        if imp:
            lines.append(f"- **油册数据解读**：{imp}")
        lines.append(f"- **出处**：{e['primarySource']}（站内详报：`{e.get('articlePath', '')}`）")
        lines.append("")
    return "\n".join(lines)


def cmd_trend_cluster() -> dict[str, Any]:
    """Group radar stories into thematic industry trend clusters."""
    radar = json.loads(RADAR_FILE.read_text(encoding="utf-8")) if RADAR_FILE.exists() else {"events": []}
    themes = {
        "api-sq-gf7": ("API SQ / ILSAC GF-7 新一代标准演进", r"API\s*SQ|GF-?7|ACEA|国六|国七"),
        "ev-hybrid-fluid": ("混动与新能源电驱/热管理油液", r"混动|增程|新能源|电驱|热管理|hybrid|EV|immersion"),
        "industrial-hydraulic-gear": ("工业液压、齿轮与风电重负荷润滑", r"液压|齿轮|风电|工业|hydraulic|gear|wind|ISO\s*VG|CLP|HLP"),
        "base-oil-additives": ("基础油行情、添加剂与供应链", r"基础油|添加剂|base\s*oil|additive|Lubrizol|Infineum|Afton|产能|工厂"),
        "aftermarket-shops": ("汽修门店与后市场保养趋势", r"门店|汽修|修理厂|后市场|快保|aftermarket|quick\s*lube|shop"),
    }
    clusters: dict[str, list[dict[str, str]]] = defaultdict(list)
    for e in radar.get("events", []):
        blob = f"{e.get('title', '')} {e.get('summary', '')}"
        for key, (_, pat) in themes.items():
            if re.search(pat, blob, re.I):
                clusters[key].append({"id": e["id"], "date": e["publishedDate"], "title": e["title"], "articlePath": e.get("articlePath", "")})
    return {
        k: {"label": themes[k][0], "count": len(v), "events": v[:12]}
        for k, v in clusters.items()
    }


def main() -> None:
    load_local_env()
    parser = argparse.ArgumentParser(description="Youce Whole-Database Lubricant Industry Analyst Skill")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("analyze-article", help="Fetch & deeply compile/analyze one article grounded in Youce DB")
    p1.add_argument("--url", default="")
    p1.add_argument("--title", default="")
    p1.add_argument("--text", default="")
    p1.add_argument("--source", default="公开行业媒体")
    p1.add_argument("--topic", default="brands")

    p2 = sub.add_parser("impact-scan", help="Scan entire Youce catalog for any standard/viscosity/OEM approval")
    p2.add_argument("--query", required=True)

    p3 = sub.add_parser("digest-geo", help="Generate GEO-ready periodic industry briefing")
    p3.add_argument("--days", type=int, default=14)

    sub.add_parser("trend-cluster", help="Cluster radar events into linked thematic industry threads")

    args = parser.parse_args()
    kb = YouceKnowledgeBase()

    if args.cmd == "analyze-article":
        full_text = args.text
        if args.url and not full_text:
            cache = load_cache()
            fr = fetch_article(args.url, cache=cache)
            save_cache(cache)
            full_text = fr.get("text") or ""
        out = analyze_single_article(
            kb=kb,
            title=args.title or args.url,
            snippet=full_text[:400],
            full_text=full_text,
            source_name=args.source,
            published_date=datetime.now(TZ_CN).strftime("%Y-%m-%d"),
            orig_lang="en" if not re.search(r"[\u4e00-\u9fff]", args.title + full_text[:200]) else "zh",
            default_topic=args.topic,
        )
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.cmd == "impact-scan":
        print(json.dumps(cmd_impact_scan(kb, args.query), ensure_ascii=False, indent=2))
    elif args.cmd == "digest-geo":
        print(cmd_digest_geo(kb, args.days))
    elif args.cmd == "trend-cluster":
        print(json.dumps(cmd_trend_cluster(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
