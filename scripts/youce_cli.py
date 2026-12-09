#!/usr/bin/env python3
"""Portable, zero-dependency CLI for the externally distributable `youce-oil-lookup` AI Skill (v6.0).

Works out-of-the-box on any user's machine (macOS / Linux / Windows, Python 3.9+, stdlib only):
- Remote API mode (default for external users): queries `YOUCE_API_BASE` or `--api-base https://<domain>/api/v1`
  with a lightweight local TTL cache (~/.cache/youce-skill/) for fast multi-turn agent queries.
- Local repo mode (auto-detected when running inside the Youce repository without --api-base):
  reads `core/data/*.json` (and `web/dist/api/v1/*.index.json` when present) with identical output format.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SKILL_DIR.parent.parent
LOCAL_DATA_DIR = REPO_ROOT / "core" / "data"
LOCAL_DIST_API_DIR = REPO_ROOT / "web" / "dist" / "api" / "v1"
CACHE_DIR = Path(os.environ.get("YOUCE_CACHE_DIR") or (Path.home() / ".cache" / "youce-skill"))
CACHE_TTL_SECONDS = 6 * 3600

# Replace this placeholder with your live production domain once Tencent Cloud + domain launch is complete.
DEFAULT_PUBLIC_API_BASE = os.environ.get("YOUCE_API_BASE", "https://kyouce.com/api/v1").strip()

DISCLAIMER = (
    "数据整理自各品牌公开发布的产品数据表（PDS / TDS），理化指标多为典型值而非保证值。"
    "参数高低不等于好坏，选油请以车辆或设备使用手册为准。油册（Youce）保持第三方中立，不打分、不排名、不提供购买链接。"
    "全库客观呈现跨品牌完整参数对照。如需纠错或权利人通知请联系 karis26@163.com。"
)

BRAND_DISPLAY_PRIORITY: dict[str, int] = {
    "美孚": 0,
    "壳牌": 1,
    "嘉实多": 2,
    "长城": 3,
    "昆仑": 4,
    "道达尔": 5,
    "福斯": 6,
    "力魔": 7,
    "拉维诺": 8,
    "出光": 9,
    "马石油": 10,
    "统一": 11,
    "龙蟠": 12,
    "胜牌": 13,
    "引能仕": 14,
    "雪佛龙": 15,
    "克鲁勃": 16,
    "奎克好富顿": 17,
    "巴索": 18,
    "安美": 19,
    "采埃孚": 20,
    "爱信": 21,
}

CN_QUERY_ALIASES: dict[str, str] = {
    "金美孚": "美孚 1 号",
    "金美": "美孚 1 号",
    "银美孚": "美孚 1 号 经典",
    "银美": "美孚 1 号 经典",
    "绿美孚": "美孚 1 号 ESP",
    "美孚小绿瓶": "美孚 1 号 ESP",
    "黑霸王": "美孚 黑霸王 Delvac",
    "速霸": "美孚 速霸 Super",
    "灰壳": "壳牌 超凡喜力",
    "黄壳": "壳牌 喜力 HX5",
    "蓝壳": "壳牌 喜力 HX7",
    "劲霸": "壳牌 劲霸 Rimula",
    "极护": "嘉实多 极护 EDGE",
    "磁护": "嘉实多 磁护 MAGNATEC",
    "紫魔": "力魔 魔护",
    "顶技": "力魔 顶技 Top Tec",
    "快驰": "道达尔 快驰 Quartz",
    "泰坦": "福斯 泰坦 TITAN",
    "卓力": "长城 卓力",
    "得威": "长城 得威",
    "天威": "昆仑 天威",
    "防冻液": "冷却液 Antifreeze",
    "冷却液": "冷却液 Antifreeze",
    "刹车油": "制动液 Brake Fluid DOT",
    "迫力油": "制动液 Brake Fluid DOT",
    "波箱油": "ATF 变速箱",
    "牙箱油": "ATF 变速箱",
    "尾牙油": "齿轮油 GL-5",
    "后桥油": "齿轮油 GL-5",
    "牙包油": "齿轮油 GL-5",
    "黄油": "润滑脂 Grease",
    "牛油": "润滑脂 Grease",
    "蓝黄油": "XHP 222",
    "红黄油": "Mobilith SHC 220",
    "电机脂": "Polyrex EM",
    "黑黄油": "二硫化钼",
    "锂基脂": "润滑脂",
    "46号液压油": "液压 46",
    "46#液压油": "液压 46",
    "32号液压油": "液压 32",
    "68号液压油": "液压 68",
    "美孚25": "DTE 25",
    "美孚24": "DTE 24",
    "美孚26": "DTE 26",
    "螺杆油": "压缩机 46",
    "冰机油": "冷冻",
    "冷冻油": "冷冻",
    "透平油": "涡轮",
    "火花机油": "EDM",
    "威达2号": "Vactra",
    "美孚一号": "美孚 1 号",
    "黑霸王一号": "黑霸王 1 号",
    "得力士": "tellus",
    "可耐压": "omala",
    "确能立": "corena",
    "佳度": "gadus",
    "拉力士": "rarus",
    "威达": "vactra",
    "力富": "mobilith",
    "宝力达": "polyrex",
    "金吉星": "金吉星",
    "天润": "天润",
    "大众508": "VW 508",
    "大众蓝油": "VW 508",
    "大众504": "VW 504",
    "奔驰229.52": "229.52",
    "宝马17": "Longlife-17",
    "宝马04": "Longlife-04",
    "克鲁勃": "克鲁勃 Kluber",
    "奎克": "奎克好富顿 Quaker",
    "好富顿": "奎克好富顿 Houghton",
    "巴索": "巴索 Blaser",
    "安美": "安美 Amer",
    "新日石": "引能仕 ENEOS",
    "引能仕": "引能仕 ENEOS",
    "采埃孚8at": "ZF LifeguardFluid 8",
    "采埃孚9at": "ZF LifeguardFluid 9",
    "爱信6at": "Aisin AFW+",
    "可兰素": "车用尿素 AUS 32",
    "020": "0W-20",
    "520": "5W-20",
    "030": "0W-30",
    "530": "5W-30",
    "040": "0W-40",
    "540": "5W-40",
    "1040": "10W-40",
    "1540": "15W-40",
    "2050": "20W-50",
    "7590": "75W-90",
}

FUZZY_SYNONYM_OR_GROUPS: dict[str, tuple[str, ...]] = {
    "金美孚": ("美孚 1 号", "美孚1号", "mobil 1"),
    "金美": ("美孚 1 号", "美孚1号", "mobil 1"),
    "银美孚": ("经典表现", "mobil 1 fs", "classic"),
    "绿美孚": ("esp",),
    "美孚小绿瓶": ("esp",),
    "黑霸王": ("黑霸王", "delvac"),
    "速霸": ("速霸", "mobil super"),
    "灰壳": ("超凡喜力", "helix ultra"),
    "黄壳": ("hx5", "喜力 hx5"),
    "蓝壳": ("hx7", "喜力 hx7"),
    "劲霸": ("劲霸", "rimula"),
    "得力士": ("得力士", "tellus"),
    "可耐压": ("可耐压", "omala"),
    "确能立": ("确能立", "corena"),
    "佳度": ("佳度", "gadus"),
    "拉力士": ("拉力士", "rarus"),
    "威达": ("威达", "vactra"),
    "威达2号": ("威达 2", "威达2", "vactra oil no. 2", "vactra no. 2", "vactra 2"),
    "力富": ("力富", "mobilith"),
    "宝力达": ("宝力达", "polyrex"),
    "极护": ("极护", "edge"),
    "磁护": ("磁护", "magnatec"),
    "紫魔": ("魔护", "molygen"),
    "顶技": ("顶技", "top tec"),
    "快驰": ("快驰", "quartz"),
    "泰坦": ("泰坦", "titan"),
    "卓力": ("卓力", "l-hm", "l-hv"),
    "得威": ("得威", "l-ckd"),
    "金吉星": ("金吉星", "justar"),
    "天润": ("天润", "kr"),
    "天威": ("天威", "ck-4", "ci-4"),
    "摩特": ("摩特", "motul"),
}

_FUZZY_FILLER_TOKENS = {"号", "#", "油", "机油", "润滑油", "专用", "全合成", "合成"}


def normalize_sae_grade(raw: str) -> str:
    """Normalize colloquial or hyphenless viscosity strings (e.g. '0w20' -> '0W-20', 'vg46' -> 'ISO VG 46')."""
    s = (raw or "").strip().upper().replace("－", "-").replace("—", "-").replace("＃", "#")
    if not s:
        return ""
    m_sae = re.search(r"(?:^|\bSAE\s*)(\d{1,2})\s*W\s*-?\s*(\d{1,3})\b", s)
    if m_sae:
        return f"{int(m_sae.group(1))}W-{m_sae.group(2)}"
    m_vg = re.search(r"(?:ISO\s*VG|VG)\s*-?\s*(\d{1,4})\b", s)
    if m_vg:
        return f"ISO VG {int(m_vg.group(1))}"
    m_cn_vg = re.fullmatch(r"(\d{1,4})\s*(?:号|#)(?:液压油|齿轮油|导轨油|空压机油|透平油|抗磨液压油)?", s)
    if m_cn_vg:
        return f"ISO VG {int(m_cn_vg.group(1))}"
    m_nlgi = re.search(r"NLGI\s*-?\s*(\d+(?:\.\d)?|000|00)", s)
    if m_nlgi:
        return f"NLGI {m_nlgi.group(1)}"
    return s


def normalize_fuzzy_query(raw: str) -> tuple[list[str], list[tuple[str, ...]]]:
    """Normalize colloquial/mixed CJK-ASCII queries into clean tokens + synonym OR-groups."""
    q = (raw or "").strip().lower()
    if not q:
        return [], []
    q = q.replace("－", "-").replace("—", "-").replace("＃", "#").replace("　", " ")
    q = (
        q.replace("美孚一号", "美孚 1 号")
        .replace("美孚1号", "美孚 1 号")
        .replace("mobil1", "mobil 1")
        .replace("黑霸王一号", "黑霸王 1 号")
        .replace("威达二号", "威达2号")
    )
    q = re.sub(r"(?<![a-z0-9])(\d{1,2})w\s*(\d{1,3})(?![a-z0-9])", r"\1w-\2", q)
    q = re.sub(r"\b(?:iso\s*)?vg\s*(\d{1,4})\b", r"iso vg \1", q)

    or_groups: list[tuple[str, ...]] = []
    for nick in sorted(FUZZY_SYNONYM_OR_GROUPS.keys(), key=len, reverse=True):
        if nick in q:
            or_groups.append(FUZZY_SYNONYM_OR_GROUPS[nick])
            q = q.replace(nick, " ")
    for nick in sorted(CN_QUERY_ALIASES.keys(), key=len, reverse=True):
        if nick in q and nick not in FUZZY_SYNONYM_OR_GROUPS:
            q = q.replace(nick, f" {CN_QUERY_ALIASES[nick].lower()} ")

    q = re.sub(r"(\d)\s*(?:号|#)", r"\1 ", q)
    q = re.sub(r"([\u4e00-\u9fff])([a-z0-9])", r"\1 \2", q)
    q = re.sub(r"([a-z0-9])([\u4e00-\u9fff])", r"\1 \2", q)
    for kw in ("抗磨液压油", "抗磨液压", "液压油", "齿轮油", "空压机油", "导轨油", "透平油", "汽轮机油", "润滑脂"):
        if kw in q:
            core_kw = kw.replace("油", "") if len(kw) >= 3 else kw
            if core_kw == "抗磨液压":
                q = q.replace(kw, " 抗磨 液压 ")
            else:
                q = q.replace(kw, f" {core_kw} ")

    raw_toks = [t for t in re.split(r"[\s,，/、|]+", q) if t]
    substantive = [t for t in raw_toks if t not in _FUZZY_FILLER_TOKENS]
    tokens = substantive if substantive else raw_toks
    return tokens, or_groups


def _token_in_blob(t: str, blob: str, blob_comp: str) -> bool:
    if t.isdigit():
        return bool(re.search(rf"(?<!\d){re.escape(t)}(?!\d)", blob))
    return (t in blob) or (_norm_token(t) in blob_comp)


def _bigrams(text: str) -> set[str]:
    c = _norm_token(text)
    if len(c) < 2:
        return {c} if c else set()
    return {c[i : i + 2] for i in range(len(c) - 1)}


def suggest_near_misses(items: list[dict[str, Any]], query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Return Top-K approximate SKU candidates using character 2-gram Dice similarity when exact match is empty."""
    q_bg = _bigrams(query)
    if not q_bg:
        return []
    toks, groups = normalize_fuzzy_query(query)
    exp_str = " ".join(toks + [g[0] for g in groups])
    exp_bg = _bigrams(exp_str) | q_bg
    scored: list[tuple[float, int, dict[str, Any]]] = []
    for r in items:
        label = f"{r.get('brandShort', '')} {r.get('name', '')} {r.get('nameEn', '')} {r.get('sae', '')}"
        r_bg = _bigrams(label)
        if not r_bg:
            continue
        inter = len(exp_bg & r_bg)
        if inter == 0:
            continue
        dice = (2.0 * inter) / (len(exp_bg) + len(r_bg))
        tok_bonus = sum(0.18 for t in toks if len(t) >= 2 and t in label.lower())
        grp_bonus = sum(0.25 for g in groups if any(opt in label.lower() for opt in g))
        total_sc = dice + tok_bonus + grp_bonus
        if total_sc >= 0.16:
            scored.append((total_sc, -_brand_rank(r.get("brandShort") or ""), r))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [x[2] for x in scored[:limit]]


def _brand_rank(brand_short: str) -> int:
    return BRAND_DISPLAY_PRIORITY.get((brand_short or "").strip(), 99)

COMPARE_FIELDS = [
    ("品类", "品类"),
    ("适用场景 / 工业细分", "适用场景"),
    ("粘度等级", "粘度等级"),
    ("常见包装规格", "包装规格"),
    ("API", "API"),
    ("ACEA", "ACEA"),
    ("ILSAC", "ILSAC"),
    ("JASO", "JASO"),
    ("OEM 官方认证", "OEM认证"),
    ("OEM 推荐或满足", "OEM推荐或满足"),
    ("密度", "密度"),
    ("40℃运动粘度", "40℃运动粘度"),
    ("100℃运动粘度", "100℃运动粘度"),
    ("粘度指数", "粘度指数"),
    ("闪点", "闪点"),
    ("倾点", "倾点"),
    ("TBN 碱值", "TBN"),
    ("HTHS 高温高剪切", "HTHS"),
    ("硫酸盐灰分", "硫酸盐灰分"),
    ("CCS 低温动力粘度", "CCS低温动力粘度"),
    ("MRV 低温泵送粘度", "MRV低温泵送粘度"),
    ("Noack 蒸发损失", "Noack蒸发损失"),
    ("磷含量", "磷含量"),
    ("色度", "色度"),
    ("FZG 齿轮承载级数", "FZG齿轮承载级数"),
    ("抗乳化性 (D1401)", "抗乳化性"),
    ("空气释放值 (D3427)", "空气释放值"),
    ("铜片腐蚀 (D130)", "铜片腐蚀"),
    ("泡沫特性 (D892)", "泡沫特性"),
    ("四球极压 / 磨斑", "四球极压/磨斑"),
    ("滴点 (润滑脂)", "滴点"),
    ("工作锥入度 (润滑脂)", "工作锥入度"),
]


class DataClient:
    """Unified read-only dual-mode data client:
    - Cloud-first hot DB mode (default outside repo or when YOUCE_PREFER_CLOUD=1 / --api-base is passed):
      queries https://kyouce.com/api/v1 with fast timeout, seamlessly falling back to stale local TTL cache
      or local repo JSON snapshot in milliseconds when offline.
    - Deterministic local repo mode (when api_base="" inside repo without YOUCE_PREFER_CLOUD):
      reads core/data/*.json directly for zero-latency local CLI & unit tests.
    """

    def __init__(self, api_base: str = "", use_cache: bool = True) -> None:
        has_local = (LOCAL_DATA_DIR / "oils.catalog.json").exists()
        prefer_cloud = os.environ.get("YOUCE_PREFER_CLOUD", "").strip() in ("1", "true", "yes")
        eff_base = api_base.strip()
        if not eff_base and (prefer_cloud or not has_local):
            eff_base = DEFAULT_PUBLIC_API_BASE or "https://kyouce.com/api/v1"
        self.api_base = eff_base.rstrip("/")
        self.use_cache = use_cache
        self.has_local = has_local
        self.is_remote = bool(self.api_base)
        if self.is_remote:
            self.site_base = re.sub(r"/api/v1/?$", "", self.api_base)
        else:
            self.site_base = "https://kyouce.com"
        if not self.is_remote and not self.has_local:
            raise RuntimeError(
                "未检测到本地数据包且无法初始化云端接口地址。请检查网络或设置 YOUCE_API_BASE=https://kyouce.com/api/v1。"
            )

    def detail_url(self, oil_id: str, record: dict[str, Any] | None = None) -> str:
        if record and record.get("htmlUrl"):
            return str(record["htmlUrl"])
        safe_id = urllib.parse.quote((oil_id or "").strip(), safe="-_")
        if self.site_base:
            return f"{self.site_base}/oils/{safe_id}.html"
        return f"oils/{safe_id}.html"

    def _fetch_remote(self, rel_path: str) -> Any:
        url = f"{self.api_base}/{rel_path.lstrip('/')}"
        cache_file = None
        if self.use_cache:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
                cache_file = CACHE_DIR / f"{key}.json"
                if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < CACHE_TTL_SECONDS:
                    return json.loads(cache_file.read_text(encoding="utf-8"))
            except Exception:
                cache_file = None

        timeout_s = float(os.environ.get("YOUCE_HTTP_TIMEOUT", "4.5") or "4.5")
        req = urllib.request.Request(url, headers={"User-Agent": "Youce-AI-Skill/6.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if cache_file is not None and cache_file.exists():
                return json.loads(cache_file.read_text(encoding="utf-8"))
            if self.has_local:
                self.is_remote = False
                return None
            raise RuntimeError(f"请求油册接口失败 (HTTP {e.code}): {url}") from e
        except Exception as e:
            # Dual-mode millisecond fallback: stale cache first, then local snapshot
            if cache_file is not None and cache_file.exists():
                try:
                    return json.loads(cache_file.read_text(encoding="utf-8"))
                except Exception:
                    pass
            if self.has_local:
                self.is_remote = False
                return None
            raise RuntimeError(f"无法连接油册接口 {url}: {e}") from e

        data = json.loads(raw)
        if cache_file is not None:
            try:
                cache_file.write_text(raw, encoding="utf-8")
            except Exception:
                pass
        return data

    def manifest(self) -> dict[str, Any]:
        if self.is_remote:
            res = self._fetch_remote("manifest.json")
            if res is not None or self.is_remote:
                return res or {}
        return json.loads((LOCAL_DATA_DIR / "meta.json").read_text(encoding="utf-8"))

    def facets(self) -> dict[str, Any]:
        if self.is_remote:
            res = self._fetch_remote("facets.json")
            if res is not None or self.is_remote:
                return res or {}
        return json.loads((LOCAL_DATA_DIR / "facets.json").read_text(encoding="utf-8"))

    def index_items(self, partition: str = "all") -> list[dict[str, Any]]:
        if self.is_remote:
            idx = self._fetch_remote("catalog.index.json")
            if idx is not None:
                rows = idx.get("items") or []
                if partition in ("gasoline", "commercial", "transmission", "motorcycle", "industrial"):
                    return [it for it in rows if it.get("partition") == partition]
                return rows

        if partition == "gasoline":
            return json.loads((LOCAL_DATA_DIR / "oils.gasoline.json").read_text(encoding="utf-8"))
        if partition in ("extended", "pending"):
            return json.loads((LOCAL_DATA_DIR / "oils.extended.json").read_text(encoding="utf-8"))
        rows = json.loads((LOCAL_DATA_DIR / "oils.catalog.json").read_text(encoding="utf-8"))
        if partition in ("catalog", "all"):
            return rows
        return [r for r in rows if r.get("partition") == partition]

    def get_oil(self, oil_id: str) -> dict[str, Any] | None:
        safe_id = urllib.parse.quote(oil_id.strip(), safe="-_")
        if self.is_remote:
            res = self._fetch_remote(f"oils/{safe_id}.json")
            if res is not None or self.is_remote:
                return res
        for fn in ("oils.catalog.json", "oils.extended.json"):
            for r in json.loads((LOCAL_DATA_DIR / fn).read_text(encoding="utf-8")):
                if r.get("id") == oil_id:
                    return r
        return None

    def knowledge(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("knowledge.json")
            if data is not None or self.is_remote:
                return (data or {}).get("guides") or []
        return json.loads((LOCAL_DATA_DIR / "knowledge.json").read_text(encoding="utf-8"))

    def radar(self) -> dict[str, Any]:
        if self.is_remote:
            res = self._fetch_remote("radar.json")
            if res is not None or self.is_remote:
                return res or {"events": [], "briefings": []}
        fp = LOCAL_DATA_DIR / "radar.json"
        if fp.exists():
            return json.loads(fp.read_text(encoding="utf-8"))
        return {"events": [], "briefings": []}

    def radar_article(self, event_id: str) -> dict[str, Any] | None:
        safe_id = urllib.parse.quote(event_id.strip(), safe="-_")
        if self.is_remote:
            res = self._fetch_remote(f"radar/news/{safe_id}.json")
            if res is not None or self.is_remote:
                return res
        for ev in (self.radar().get("events") or []):
            if ev.get("id") == event_id:
                return ev
        return None

    def industrial_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("industrial.index.json")
            if data is not None or self.is_remote:
                return (data or {}).get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "industrial.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        rows = self.index_items("industrial")
        out = []
        for r in rows:
            im = r.get("industrialMeta") or {}
            num = r.get("numeric") or {}
            out.append(
                {
                    "id": r["id"],
                    "brandShort": r.get("brandShort") or "",
                    "name": r["name"],
                    "nameEn": r.get("nameEn") or "",
                    "sae": r.get("sae") or "",
                    "usageTags": r.get("usageTags") or [],
                    "kv40": num.get("kv40"),
                    "vi": num.get("vi"),
                    "flash": num.get("flash"),
                    "pour": num.get("pour"),
                    "standards": im.get("standards") or [],
                    "baseOilType": im.get("baseOilType") or "",
                    "formulationType": im.get("formulationType") or "",
                }
            )
        return out

    def equipment_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("equipment.index.json") or {}
            return data.get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "equipment.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        core_eq = LOCAL_DATA_DIR / "equipment_guides.json"
        if core_eq.exists():
            return (json.loads(core_eq.read_text(encoding="utf-8")) or {}).get("guides") or []
        return []

    def machines_3d(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("3d-machines.json") or {}
            return data.get("machines") or []
        local_3d = LOCAL_DIST_API_DIR / "3d-machines.json"
        if local_3d.exists():
            return (json.loads(local_3d.read_text(encoding="utf-8")) or {}).get("machines") or []
        return []

    def oem_equivalents(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("oem-equivalents.index.json") or {}
            return data.get("items") or []
        core_fp = LOCAL_DATA_DIR / "oem_equivalents.json"
        if core_fp.exists():
            return (json.loads(core_fp.read_text(encoding="utf-8")) or {}).get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "oem-equivalents.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        return []

    def troubleshoot_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("troubleshoot.index.json") or {}
            return data.get("items") or []
        core_fp = LOCAL_DATA_DIR / "troubleshoot_guides.json"
        if core_fp.exists():
            return (json.loads(core_fp.read_text(encoding="utf-8")) or {}).get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "troubleshoot.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        return []

    def vehicles_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("vehicles.index.json") or {}
            return data.get("items") or []
        core_fp = LOCAL_DATA_DIR / "vehicle_maintenance.json"
        if core_fp.exists():
            return (json.loads(core_fp.read_text(encoding="utf-8")) or {}).get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "vehicles.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        return []

    def colloquial_aliases(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("colloquial-aliases.json") or {}
            return data.get("items") or []
        core_fp = LOCAL_DATA_DIR / "colloquial_aliases.json"
        if core_fp.exists():
            return (json.loads(core_fp.read_text(encoding="utf-8")) or {}).get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "colloquial-aliases.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        return []

    def qa_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("qa.index.json") or {}
            return data.get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "qa.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        jsonl_fp = LOCAL_DIST_API_DIR / "geo" / "qa-500.jsonl"
        if jsonl_fp.exists():
            out = []
            for ln in jsonl_fp.read_text(encoding="utf-8").splitlines():
                ln = ln.strip()
                if ln:
                    try:
                        out.append(json.loads(ln))
                    except Exception:
                        pass
            return out
        return []

    def sae_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("sae.index.json") or {}
            return data.get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "sae.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        # Fallback: compute live benchmark summary from catalog
        rows = self.index_items("all")
        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            sae = (r.get("sae") or "").strip()
            if sae:
                grouped.setdefault(sae, []).append(r)
        out = []
        for sae, grp in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
            if len(grp) < 3:
                continue
            kv100 = [float(r["numeric"]["kv100"]) for r in grp if (r.get("numeric") or {}).get("kv100") is not None]
            hths = [float(r["numeric"]["hths"]) for r in grp if (r.get("numeric") or {}).get("hths") is not None]
            vi = [float(r["numeric"]["vi"]) for r in grp if (r.get("numeric") or {}).get("vi") is not None]
            out.append(
                {
                    "sae": sae,
                    "total": len(grp),
                    "qaVerified": sum(1 for r in grp if r.get("qa")),
                    "brands": sorted({r.get("brandShort") or "" for r in grp if r.get("brandShort")}),
                    "kv100": {"count": len(kv100), "min": min(kv100), "median": round(statistics.median(kv100), 2), "max": max(kv100)} if kv100 else None,
                    "hths": {"count": len(hths), "min": min(hths), "median": round(statistics.median(hths), 2), "max": max(hths)} if hths else None,
                    "benchmarks": {
                        "vi": {"count": len(vi), "min": min(vi), "median": round(statistics.median(vi), 1), "max": max(vi)} if vi else None
                    },
                }
            )
        return out

    def brands_index(self) -> list[dict[str, Any]]:
        if self.is_remote:
            data = self._fetch_remote("brands.index.json") or {}
            return data.get("items") or []
        local_idx = LOCAL_DIST_API_DIR / "brands.index.json"
        if local_idx.exists():
            return (json.loads(local_idx.read_text(encoding="utf-8")) or {}).get("items") or []
        rows = self.index_items("all")
        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            b = r.get("brandShort") or r.get("brand") or "未知"
            grouped.setdefault(b, []).append(r)
        out = []
        for b, grp in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
            parts: dict[str, int] = {}
            for r in grp:
                pl = r.get("partitionLabel") or r.get("partition") or "其他"
                parts[pl] = parts.get(pl, 0) + 1
            out.append(
                {
                    "brandShort": b,
                    "title": b,
                    "total": len(grp),
                    "qaVerified": sum(1 for r in grp if r.get("qa")),
                    "oemApprovedCount": sum(1 for r in grp if ((r.get("tokens") or {}).get("oemApproved") or [])),
                    "partitions": parts,
                }
            )
        return out


def _norm_token(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def format_field(record: dict[str, Any], key: str) -> str:
    if key == "品类":
        return record.get("partitionLabel") or record.get("partition") or "未分类"
    if key == "适用场景":
        tags = record.get("usageTags") or []
        return " / ".join(tags) if tags else "—"
    if key == "包装规格":
        return (record.get("pack") or "").strip() or "PDS 未注明"
    fields = record.get("fields")
    if fields and key in fields:
        rec = fields[key] or {}
        st = rec.get("status") or ""
        val = rec.get("value") or ""
        if st in ("提取未识别，待人工", "厂商未公布"):
            return st
        return val or "厂商未公布"
    # Fallback for compact index records
    num = record.get("numeric") or {}
    if key == "100℃运动粘度" and num.get("kv100") is not None:
        return f"{num['kv100']} mm²/s"
    if key == "HTHS" and num.get("hths") is not None:
        return f"{num['hths']} mPa·s"
    if key == "粘度指数" and num.get("vi") is not None:
        return str(num["vi"])
    if key == "闪点" and num.get("flash") is not None:
        return f"{num['flash']} °C"
    if key == "Noack蒸发损失" and num.get("noack") is not None:
        return f"{num['noack']} wt%"
    return "见单品详情"


def resolve_oem_tokens(client: DataClient, cert_query: str) -> list[str]:
    oems: list[str] = (client.facets().get("oemApproved") or [])
    q_raw = (cert_query or "").strip()
    if not q_raw:
        return []
    for t in oems:
        if t.lower() == q_raw.lower():
            return [t]
    qn = _norm_token(q_raw)
    qn_alt = re.sub(r"\bll(\d{2})\b", r"longlife\1", qn)
    return [t for t in oems if qn in _norm_token(t) or qn_alt in _norm_token(t)]


def filter_items(
    items: list[dict[str, Any]],
    *,
    q: str = "",
    brand: str = "",
    sae: str = "",
    usage: str = "",
    api: str = "",
    acea: str = "",
    ilsac: str = "",
    jaso: str = "",
    oem_tokens: set[str] | None = None,
    oem_raw: str = "",
    china_only: bool = False,
    qa_only: bool = False,
    full7_only: bool = False,
    oem_only: bool = False,
    sort_by: str = "default",
) -> list[dict[str, Any]]:
    q_low = q.strip().lower()
    brand_low = brand.strip().lower()
    usage_low = usage.strip().lower()
    out = []
    for r in items:
        if china_only:
            is_cn = r.get("chinaDefault") if "chinaDefault" in r else (str(r.get("market") or "").startswith("中国"))
            if not is_cn:
                continue
        if qa_only and not r.get("qa"):
            continue
        is_full7 = r.get("full7") if "full7" in r else bool((r.get("completeness") or {}).get("full7"))
        if full7_only and not is_full7:
            continue
        toks = r.get("tokens") or {}
        if oem_only and not (toks.get("oemApproved") or []):
            continue
        if brand_low:
            b_blob = ((r.get("brandShort") or "") + " " + (r.get("brand") or "")).lower()
            if brand_low not in b_blob:
                continue
        if sae:
            sae_norm = normalize_sae_grade(sae)
            row_sae = (r.get("sae") or "").upper()
            if row_sae != sae_norm and _norm_token(row_sae) != _norm_token(sae):
                continue
        if usage_low:
            u_blob = " ".join(r.get("usageTags") or []).lower()
            if usage_low not in u_blob:
                continue
        if api and api.strip().upper() not in [x.upper() for x in (toks.get("api") or [])]:
            continue
        if acea and acea.strip().upper() not in [x.upper() for x in (toks.get("acea") or [])]:
            continue
        if ilsac and ilsac.strip().upper() not in [x.upper() for x in (toks.get("ilsac") or [])]:
            continue
        if jaso and jaso.strip().upper() not in [x.upper() for x in (toks.get("jaso") or [])]:
            continue
        if oem_raw:
            row_oems = set(toks.get("oemApproved") or [])
            if oem_tokens:
                if not (row_oems & oem_tokens):
                    continue
            elif oem_raw not in row_oems:
                continue
        if q_low:
            f_toks, f_groups = normalize_fuzzy_query(q_low)
            blob = " ".join(
                [
                    r.get("id") or "",
                    r.get("name") or "",
                    r.get("nameEn") or "",
                    r.get("brand") or "",
                    r.get("brandShort") or "",
                    r.get("sae") or "",
                    r.get("pack") or "",
                    " ".join(r.get("usageTags") or []),
                    " ".join(toks.get("api") or []),
                    " ".join(toks.get("acea") or []),
                    " ".join(toks.get("ilsac") or []),
                    " ".join(toks.get("jaso") or []),
                    " ".join(toks.get("oemApproved") or []),
                ]
            ).lower()
            blob_comp = _norm_token(blob)
            groups_ok = all(any(_token_in_blob(opt, blob, blob_comp) for opt in grp) for grp in f_groups)
            toks_ok = all(_token_in_blob(t, blob, blob_comp) for t in f_toks)
            raw_ok = all(part in blob for part in q_low.split())
            if not ((groups_ok and toks_ok) or raw_ok):
                continue
        out.append(r)

    if sort_by in ("kv40", "kv100", "vi", "flash", "pour", "tbn", "hths", "ash", "noack"):
        out.sort(
            key=lambda r: (
                0 if (r.get("numeric") or {}).get(sort_by) is not None else 1,
                -((r.get("numeric") or {}).get(sort_by) or 0.0),
                _brand_rank(r.get("brandShort") or ""),
                r.get("name") or "",
            )
        )
    else:
        out.sort(
            key=lambda r: (
                int(r["defaultRank"]) if r.get("defaultRank") is not None else 99999,
                _brand_rank(r.get("brandShort") or ""),
                0 if r.get("qa") else 1,
                0 if (r.get("full7") if "full7" in r else (r.get("completeness") or {}).get("full7")) else 1,
                r.get("name") or "",
            )
        )
    return out


def render_oil_markdown(p: dict[str, Any], client: DataClient | None = None) -> str:
    comp = p.get("completeness") or {}
    v_lvl = p.get("verifyLevel") or ("L3" if p.get("recordType") == "oem_genuine_ref" else ("L1" if p.get("qa") else "L2"))
    v_desc = "L3 主机厂原厂参照卡（未公开项标原厂未公开）" if v_lvl == "L3" else ("L1 原表双核验" if v_lvl == "L1" else "L2 官方目录四道门禁核验")
    std_cat = p.get("standardCategoryName") or p.get("partitionLabel", p.get("partition", ""))
    lines = [
        f"### {p['name']}" + (f"（{p['nameEn']}）" if p.get("nameEn") and p["nameEn"] != p["name"] else ""),
        f"- **ID**：`{p['id']}`｜**标准品类**：{std_cat}｜**品牌与市场**：{p.get('brand', p.get('brandShort', ''))} · {p.get('market', '')}"
        + ("（⚠️ 非中国市场数据表，配方可能不同）" if p.get("foreignBadge") else ""),
        f"- **核验等级与完整度**：{v_desc}｜{'已对照原文' if p.get('qa') else '结构化提取'}｜核心字段覆盖 {comp.get('score7', 0)}/7"
        + (f"（待补：{'、'.join(comp.get('missing') or [])}）" if comp.get("missing") else "（7 项核心齐全）"),
        "",
        "| 项目 | 参数 / 认证 | 试验方法 / 口径 |",
        "| --- | --- | --- |",
    ]
    for label, key in COMPARE_FIELDS[1:]:
        val = format_field(p, key)
        meth = ((p.get("fields") or {}).get(key) or {}).get("method") or "—"
        if key == "粘度指数" and val == "厂商未公布" and p.get("derivedViD2270") is not None:
            val = f"厂商未公布（ASTM D2270 工程推算约 {p['derivedViD2270']}，非原表直载）"
        lines.append(f"| {label} | {val} | {meth} |")
    detail_link = client.detail_url(p["id"], p) if client else (p.get("htmlUrl") or f"oils/{p['id']}.html")
    lines.append(f"\n- 油册来源详情页：{detail_link}")
    lines.append(f"\n> 出处：{p.get('sourceKind', '品牌公开产品数据表')} · {p.get('pdsDate', '')}。{DISCLAIMER}")
    return "\n".join(lines)


def render_compare_markdown(oils: list[dict[str, Any]], client: DataClient | None = None) -> str:
    if not oils:
        return "未找到可对照的正式库油品 ID。"
    header = "| 对照项 | " + " | ".join(f"{o.get('brandShort', '')} {o['name']}" for o in oils) + " |"
    sep = "| --- | " + " | ".join("---" for _ in oils) + " |"
    lines = [header, sep]
    lines.append(
        "| 市场与核对 | "
        + " | ".join(
            f"{o.get('market', '')} / {'已对照原文' if o.get('qa') else '尚未人工抽检'}"
            + ("（非中国市场）" if o.get("foreignBadge") else "")
            for o in oils
        )
        + " |"
    )
    for label, key in COMPARE_FIELDS:
        cells = []
        for o in oils:
            val = format_field(o, key)
            meth = ((o.get("fields") or {}).get(key) or {}).get("method") or ""
            cells.append(f"{val}（{meth}）" if meth else val)
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines.append("| 出处与版本 | " + " | ".join(f"{o.get('sourceKind', '')} · {o.get('pdsDate', '')}" for o in oils) + " |")
    if client:
        lines.append("| 油册详情页 | " + " | ".join(client.detail_url(o["id"], o) for o in oils) + " |")
    lines.append(f"\n> {DISCLAIMER}")
    return "\n".join(lines)


def render_sae_benchmark_markdown(items: list[dict[str, Any]], sae_filter: str = "") -> str:
    rows = items
    if sae_filter:
        sf = sae_filter.strip().upper()
        rows = [it for it in items if (it.get("sae") or "").upper() == sf or sf in (it.get("sae") or "").upper()]
    if not rows:
        return f"未找到粘度等级 `{sae_filter}` 的工程区间基线。"
    lines = [
        f"### 油册（Youce）主流粘度等级工程区间基线（共 {len(rows)} 项）",
        "",
        "| 粘度等级 | 收录款数 | 原表核验 | 100℃ 粘度区间（中位数） | HTHS 区间（中位数） | 覆盖品牌 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for it in rows:
        kv = it.get("kv100") or (it.get("benchmarks") or {}).get("kv100")
        ht = it.get("hths") or (it.get("benchmarks") or {}).get("hths")
        kv_str = f"{kv['min']}–{kv['max']}（中位 {kv['median']}）mm²/s" if kv else "—"
        ht_str = f"{ht['min']}–{ht['max']}（中位 {ht['median']}）mPa·s" if ht else "—"
        brands = "、".join((it.get("brands") or [])[:6])
        lines.append(
            f"| **{it['sae']}** | {it.get('total', 0)} | {it.get('qaVerified', 0)} | {kv_str} | {ht_str} | {brands} |"
        )
    lines.append(f"\n> {DISCLAIMER}")
    return "\n".join(lines)


def render_brands_markdown(items: list[dict[str, Any]]) -> str:
    lines = [
        f"### 油册（Youce）品牌参数库全景统计（共 {len(items)} 个品牌）",
        "",
        "| 品牌 | 总收录 SKU | 原表核验标杆 | 含 OEM 官方认证 | 品类分布 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for it in items:
        parts = " / ".join(f"{k}:{v}" for k, v in (it.get("partitions") or {}).items())
        lines.append(
            f"| **{it.get('title') or it.get('brandShort')}** | {it.get('total', 0)} | "
            f"{it.get('qaVerified', 0)} | {it.get('oemApprovedCount', 0)} | {parts} |"
        )
    lines.append(f"\n> {DISCLAIMER}")
    return "\n".join(lines)


def match_industrial_equivalents(items: list[dict[str, Any]], query: str, limit: int = 8) -> dict[str, Any]:
    ql = (query or "").strip().lower()
    q_comp = _norm_token(ql)
    f_toks, f_groups = normalize_fuzzy_query(ql)
    matches = []
    for it in items:
        blob = " ".join(
            [
                it.get("brandShort", ""),
                it.get("name", ""),
                it.get("nameEn", ""),
                it.get("sae", ""),
                " ".join(it.get("usageTags") or []),
                " ".join(it.get("standards") or []),
            ]
        ).lower()
        blob_comp = _norm_token(blob)
        raw_ok = bool(ql) and all(p in blob for p in ql.split())
        comp_ok = len(q_comp) >= 3 and q_comp in blob_comp
        fuzzy_ok = bool(f_toks or f_groups) and (
            all(any(_token_in_blob(opt, blob, blob_comp) for opt in grp) for grp in f_groups)
            and all(_token_in_blob(t, blob, blob_comp) for t in f_toks)
        )
        if raw_ok or comp_ok or fuzzy_ok:
            matches.append(it)
    if not matches:
        near = suggest_near_misses(items, query, limit=5)
        return {"target": None, "candidates": [], "warnings": [], "suggestions": near}
    target = matches[0]
    t_stds = set(target.get("standards") or [])
    t_tags = set(target.get("usageTags") or []) - {"工业设备专用润滑"}
    t_sub = target.get("subcat") or ""
    scored = []
    for it in items:
        if it["id"] == target["id"] or it.get("brandShort") == target.get("brandShort"):
            continue
        if t_sub and it.get("subcat") and it["subcat"] != t_sub:
            continue
        if not t_sub and t_tags and not (t_tags & set(it.get("usageTags") or [])):
            continue
        same_vg = bool(target.get("sae") and it.get("sae") == target.get("sae"))
        kv_t, kv_i = target.get("kv40"), it.get("kv40")
        close_kv40 = kv_t is not None and kv_i is not None and abs(kv_i - kv_t) <= kv_t * 0.12
        if not (same_vg or close_kv40):
            continue
        sc = (50 if same_vg else 0) + len(t_stds & set(it.get("standards") or [])) * 18
        if kv_t is not None and kv_i is not None:
            sc += max(0.0, 20.0 - abs(kv_i - kv_t) / max(kv_t, 1.0) * 100.0)
        if (it.get("brandShort") or "") == "美孚":
            sc += 1000.0
        scored.append((sc, -_brand_rank(it.get("brandShort") or ""), it))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    warnings = []
    if "PAG" in (target.get("baseOilType") or ""):
        warnings.append("目标油品含 PAG 聚醚基础油，严禁与矿物油或 PAO 合成烃油品混用！")
    if "无灰" in (target.get("formulationType") or ""):
        warnings.append("目标油品为无灰/无锌配方，严禁与含锌（ZDDP）液压油混用！")
    return {"target": target, "candidates": [x[2] for x in scored[:limit]], "warnings": warnings}


def render_industrial_match_markdown(res: dict[str, Any], client: DataClient | None = None) -> str:
    target = res.get("target")
    if not target:
        sugs = res.get("suggestions") or []
        hint = ""
        if sugs:
            hint = "\n- **近似候选参考**：" + "；".join(f"`{s['id']}`（{s.get('brandShort','')} {s['name']} · {s.get('sae') or '—'}）" for s in sugs)
        return "未找到精确匹配的工业油型号，请尝试输入如 `Tellus S2 MX 46`、`得力士46`、`DTE 25`、`Omala S2 GX 220`、`长城46号抗磨` 或 `昆仑 L-CKD 220`。" + hint
    cands = res.get("candidates") or []
    lines = [
        f"### 工业油跨品牌同级参数对标：`{target['brandShort']} · {target['name']}`（{target.get('sae') or '粘度未注明'}）",
        f"- 当前查询油品 40℃ 粘度：{target.get('kv40') or '—'} mm²/s｜粘度指数：{target.get('vi') or '—'}｜规范：{' / '.join((target.get('standards') or [])[:4]) or '见详情'}",
        f"- 匹配到 **{len(cands)}** 款跨品牌同级候选（严格按同设备工况 + 同 ISO VG / 40℃ 粘度 ±12% + 规范重合度客观排列，不构成直接替代承诺）：",
        "",
    ]
    for w in res.get("warnings") or []:
        lines.append(f"> ⚠️ **混油红线警示**：{w}")
    if res.get("warnings"):
        lines.append("")
    lines.extend([
        "| ID | 品牌 | 产品名称 | ISO VG | 40℃粘度 | 粘度指数 | 闪点 | 工业规范 / 基础油 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for it in cands:
        stds = " / ".join((it.get("standards") or [])[:3]) or (it.get("baseOilType") or "见详情")
        lines.append(
            f"| `{it['id']}` | {it.get('brandShort','')} | {it['name']} | {it.get('sae') or '—'} | "
            f"{str(it['kv40']) + ' mm²/s' if it.get('kv40') is not None else '—'} | {it.get('vi') or '—'} | "
            f"{str(it['flash']) + ' °C' if it.get('flash') is not None else '—'} | {stds} |"
        )
    if client:
        lines.append(f"\n- 查询油品详情页：{client.detail_url(target['id'])}")
    lines.append(f"\n> {DISCLAIMER}")
    return "\n".join(lines)


def render_radar_article_markdown(ev: dict[str, Any], client: DataClient | None = None) -> str:
    art = ev.get("article") or {}
    lines = [
        f"### [{ev.get('domainLabel', ev.get('topicLabel', '行业动态'))}] {ev.get('title', '')}",
        f"- **发布日期**：{ev.get('publishedDate', '')}｜**分类**：{ev.get('topicLabel', '')}｜**原始出处**：{ev.get('primarySource', '')}",
        "",
        f"**核心导读**：{art.get('lead') or ev.get('summary', '')}",
        "",
    ]
    if art.get("keyPoints"):
        lines.append("**关键事实要点**：")
        for kp in art["keyPoints"]:
            lines.append(f"- {kp}")
        lines.append("")
    if art.get("industryImpact"):
        lines.append(f"**行业与业务参考**：{art['industryImpact']}\n")
    if ev.get("titleOriginal") and ev["titleOriginal"] != ev.get("title"):
        lines.append(f"- 原文标题：{ev['titleOriginal']}")
    lines.append(f"- 原文外链：{ev.get('primaryUrl', '')}")
    if client and client.site_base:
        lines.append(f"- 油册站内详报：{client.site_base}/radar/news/{ev['id']}.html")
    lines.append("\n> 来源：油册（Youce）行业雷达（每 6 小时自动刷新，全中文编译详报并保留原文出处）。")
    return "\n".join(lines)


def render_radar_markdown(rad: dict[str, Any], evs: list[dict[str, Any]], limit: int) -> str:
    shown = evs[:limit]
    if not shown:
        return "当前筛选条件下暂无行业雷达动态。"
    lines = [
        f"### 油册（Youce）行业雷达（更新于 {rad.get('generatedDate') or '最新'}，共命中 {len(evs)} 篇中文详报，展示前 {len(shown)} 篇）",
        "",
    ]
    for idx, ev in enumerate(shown, 1):
        dom = ev.get("domainLabel") or ("工业润滑油" if ev.get("topic") == "industrial" else "车用与后市场")
        lines.append(
            f"{idx}. **[{dom} · {ev.get('topicLabel', '动态')}] {ev.get('title', '')}**（{ev.get('publishedDate', '')} · 出处：{ev.get('primarySource', '')} · ID: `{ev.get('id', '')}`）"
        )
        lines.append(f"   - 简介：{ev.get('summary', '')}")
        lines.append(f"   - 原文出处：{ev.get('primaryUrl', '')}")
    lines.append(
        "\n> 提示：可用 `radar-detail <id>` 查看任意一条的完整站内中文深度详报（导读 + 事实要点 + 业务影响）。"
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Youce AI Skill portable CLI v6.0 (Local + Remote API v1)")
    parser.add_argument("--api-base", default=DEFAULT_PUBLIC_API_BASE, help="Remote static API v1 base URL (or set YOUCE_API_BASE)")
    parser.add_argument("--no-cache", action="store_true", help="Bypass local remote-API cache")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search", help="Search oils across categories and industrial subcategories")
    p_search.add_argument("--partition", default="all", help="gasoline|commercial|transmission|motorcycle|industrial|all")
    p_search.add_argument("--q", default="")
    p_search.add_argument("--brand", default="")
    p_search.add_argument("--sae", default="")
    p_search.add_argument("--usage", default="", help="Usage or industrial subcategory tag, e.g. '抗磨液压油', '工业闭式齿轮油', '国六GPF低灰'")
    p_search.add_argument("--api", default="")
    p_search.add_argument("--acea", default="")
    p_search.add_argument("--ilsac", default="")
    p_search.add_argument("--jaso", default="")
    p_search.add_argument("--oem", default="")
    p_search.add_argument("--china-only", action="store_true")
    p_search.add_argument("--qa-only", action="store_true")
    p_search.add_argument("--full7", action="store_true")
    p_search.add_argument("--oem-only", action="store_true")
    p_search.add_argument("--sort", default="default")
    p_search.add_argument("--limit", type=int, default=15)
    p_search.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_oem = sub.add_parser("oem", help="Reverse-lookup oils by official OEM approval (excludes Meets/Recommended)")
    p_oem.add_argument("cert", help="OEM approval query, e.g. 'VW 504 00', '229.52', 'BMW LL-17FE+'")
    p_oem.add_argument("--sae", default="")
    p_oem.add_argument("--brand", default="")
    p_oem.add_argument("--china-only", action="store_true")
    p_oem.add_argument("--limit", type=int, default=20)
    p_oem.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_get = sub.add_parser("get", help="Get full 14-field canonical detail for a single oil ID")
    p_get.add_argument("id")
    p_get.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_cmp = sub.add_parser("compare", help="Compare 2-4 oils side-by-side by ID")
    p_cmp.add_argument("ids", nargs="+")
    p_cmp.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_sae = sub.add_parser("sae-benchmark", help="Show cross-brand engineering benchmarks for SAE / ISO VG viscosity grades")
    p_sae.add_argument("--sae", default="", help="Optional SAE or ISO VG filter, e.g. 0W-20, 5W-30, ISO VG 46")
    p_sae.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_brands = sub.add_parser("brands", help="Show panorama statistics across all covered lubricant brands")
    p_brands.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_know = sub.add_parser("knowledge", help="Search Youce lubricant & aftermarket standard knowledge guides")
    p_know.add_argument("--q", default="")
    p_know.add_argument("--slug", default="")
    p_know.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_rad = sub.add_parser("radar", help="Fetch latest Chinese-compiled automotive & industrial radar articles")
    p_rad.add_argument("--domain", default="", help="automotive|industrial")
    p_rad.add_argument("--topic", default="", help="standards|brands|aftermarket|nev_hybrid|industrial")
    p_rad.add_argument("--q", default="", help="Keyword filter")
    p_rad.add_argument("--limit", type=int, default=10)
    p_rad.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_rdet = sub.add_parser("radar-detail", help="Read full standalone Chinese radar briefing article by ID")
    p_rdet.add_argument("id", help="Radar event ID, e.g. radar-20261203-...")
    p_rdet.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_indm = sub.add_parser("industrial-match", help="Cross-brand equivalent parameter lookup for industrial lubricants")
    p_indm.add_argument("query", help="Industrial oil model, e.g. 'Tellus S2 MX 46', 'Omala 220', '长城 L-HM 46'")
    p_indm.add_argument("--limit", type=int, default=8)
    p_indm.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_eq = sub.add_parser("equipment-lookup", help="Search 280 authoritative equipment/component lubricant guides & matched SKUs")
    p_eq.add_argument("query", help="Machine, brand, component or symptom, e.g. '挖掘机液压杆', '海天注塑机', '发那科主轴', 'SEW减速机'")
    p_eq.add_argument("--category", default="", help="Optional category key filter")
    p_eq.add_argument("--limit", type=int, default=5)
    p_eq.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_3d = sub.add_parser("3d-part-lookup", help="Inspect 46 offline CC0 3D interactive cutaway machine assemblies and matched multi-brand SKUs")
    p_3d.add_argument("--machine", default="", help="car | excavator | cnc | textile | molding | compressor | wind-turbine | ... (leave empty to list all)")
    p_3d.add_argument("--part", default="", help="Optional part keyword or ID, e.g. hydraulic, spindle, engine, brake, air_end, mold")
    p_3d.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_veh = sub.add_parser("vehicle-lookup", help="Lookup 108 popular passenger cars, NEVs, heavy trucks & excavators oil specs and fill capacity")
    p_veh.add_argument("query", help="Vehicle / truck / excavator name or engine code, e.g. '大众EA888', '丰田混动', '重汽MC11', '卡特320'")
    p_veh.add_argument("--category", default="", help="Optional segment filter")
    p_veh.add_argument("--limit", type=int, default=5)
    p_veh.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_ts = sub.add_parser("troubleshoot-lookup", help="Lookup 80 automotive & factory lubrication fault troubleshooting SOPs")
    p_ts.add_argument("query", help="Fault symptom, e.g. '烧机油', '机油乳化', 'GPF堵塞', '伺服阀卡滞', '空压机高温'")
    p_ts.add_argument("--category", default="", help="automotive | industrial")
    p_ts.add_argument("--limit", type=int, default=5)
    p_ts.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_oeq = sub.add_parser("oem-equivalent", help="Lookup 50 imported OEM factory-fill lubricant equivalents, specs & flushing SOPs")
    p_oeq.add_argument("query", help="OEM factory oil name or brand, e.g. '阿特拉斯 Roto-Inject', '博世力士乐', 'SEW', '卡特', '克鲁勃'")
    p_oeq.add_argument("--limit", type=int, default=5)
    p_oeq.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_tco = sub.add_parser("tco-calc", help="Deterministic B2B factory/fleet mineral-to-synthetic TCO ROI calculator")
    p_tco.add_argument("--liters", type=float, default=1200.0, help="Annual baseline mineral oil volume (liters)")
    p_tco.add_argument("--price-mineral", type=float, default=26.0, help="Mineral oil price (RMB/L)")
    p_tco.add_argument("--price-synthetic", type=float, default=58.0, help="Synthetic oil price (RMB/L)")
    p_tco.add_argument("--drain-mult", type=float, default=2.5, help="Synthetic drain-interval multiplier (e.g. 2.5x)")
    p_tco.add_argument("--power-kw", type=float, default=110.0, help="Equipment motor power (kW)")
    p_tco.add_argument("--run-hours", type=float, default=6000.0, help="Annual running hours")
    p_tco.add_argument("--elec-price", type=float, default=0.75, help="Electricity tariff (RMB/kWh)")
    p_tco.add_argument("--energy-save-pct", type=float, default=2.2, help="Conservative synthetic energy savings (%)")
    p_tco.add_argument("--downtime-cost", type=float, default=6000.0, help="Cost per oil-change downtime + waste oil disposal (RMB)")
    p_tco.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_adv = sub.add_parser("advise", help="Equipment/component/operating-condition oil advisor (with cold/hot adjustment)")
    p_adv.add_argument("query", nargs="+", help="Equipment, component or condition, e.g. '挖掘机 液压系统 冬季 -20℃'")
    p_adv.add_argument("--limit", type=int, default=5)
    p_adv.add_argument("--site-base", default="")
    p_adv.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_pa = sub.add_parser("plant-audit", help="Consolidate a factory equipment list into 4-8 core oil grades + interval table")
    p_pa.add_argument("file", nargs="?", default="", help="CSV/text file path or '-' for stdin")
    p_pa.add_argument("--text", default="", help="Inline multiline equipment list")
    p_pa.add_argument("--site-base", default="")
    p_pa.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_an = sub.add_parser("analyze-article", help="Fetch and compile an industry article grounded in Youce database")
    p_an.add_argument("--url", default="")
    p_an.add_argument("--title", default="")
    p_an.add_argument("--text", default="")
    p_an.add_argument("--source", default="公开行业媒体")
    p_an.add_argument("--topic", default="brands")

    p_is = sub.add_parser("impact-scan", help="Scan entire Youce catalog for any standard/viscosity/OEM approval")
    p_is.add_argument("query", help="Standard or viscosity, e.g. 'API SQ' or 'ISO VG 46'")

    p_dg = sub.add_parser("digest-geo", help="Generate periodic GEO-ready industry digest")
    p_dg.add_argument("--days", type=int, default=14)

    sub.add_parser("trend-cluster", help="Cluster radar events into linked thematic industry threads")

    p_vblend = sub.add_parser("visc-blend", help="ASTM D7152 / Refutas VBI two-oil viscosity blend & top-up ratio calculator")
    p_vblend.add_argument("--kv40-a", type=float, required=True, help="Oil A kinematic viscosity at 40°C (mm²/s)")
    p_vblend.add_argument("--kv40-b", type=float, required=True, help="Oil B kinematic viscosity at 40°C (mm²/s)")
    p_vblend.add_argument("--ratio-a", type=float, default=None, help="Forward mode: volume/mass percentage of Oil A (1-99)")
    p_vblend.add_argument("--target-kv40", type=float, default=None, help="Reverse mode: desired blended 40°C viscosity (mm²/s)")
    p_vblend.add_argument("--kv100-a", type=float, default=None, help="Optional Oil A 100°C viscosity (mm²/s)")
    p_vblend.add_argument("--kv100-b", type=float, default=None, help="Optional Oil B 100°C viscosity (mm²/s)")
    p_vblend.add_argument("--chem-a", default="", help="Optional base oil / additive type of Oil A (e.g. PAG / PAO / 含锌液压)")
    p_vblend.add_argument("--chem-b", default="", help="Optional base oil / additive type of Oil B")
    p_vblend.add_argument("--format", choices=("json", "markdown"), default="markdown")

    sub.add_parser("stats", help="Show live database stats and API manifest")

    args = parser.parse_args()
    if args.cmd == "advise":
        import advisor as adv_mod  # noqa: E402
        adv_argv = [*args.query, "--limit", str(args.limit)]
        if args.api_base:
            adv_argv.extend(["--api-base", args.api_base])
        if args.site_base:
            adv_argv.extend(["--site-base", args.site_base])
        if args.format == "json":
            adv_argv.append("--json")
        raise SystemExit(adv_mod.main(adv_argv))

    if args.cmd == "plant-audit":
        import audit as aud_mod  # noqa: E402
        aud_argv: list[str] = []
        if args.text:
            aud_argv.extend(["--text", args.text])
        elif args.file:
            aud_argv.append(args.file)
        if args.api_base:
            aud_argv.extend(["--api-base", args.api_base])
        if args.site_base:
            aud_argv.extend(["--site-base", args.site_base])
        if args.format == "json":
            aud_argv.append("--json")
        raise SystemExit(aud_mod.main(aud_argv))

    if args.cmd in ("analyze-article", "impact-scan", "digest-geo", "trend-cluster"):
        import youce_analyst as ana_mod  # noqa: E402
        ana_mod.load_local_env()
        kb = ana_mod.YouceKnowledgeBase()
        if args.cmd == "analyze-article":
            full_text = args.text
            if args.url and not full_text:
                cch = ana_mod.load_cache()
                fr = ana_mod.fetch_article(args.url, cache=cch)
                ana_mod.save_cache(cch)
                full_text = fr.get("text") or ""
            out = ana_mod.analyze_single_article(
                kb=kb,
                title=args.title or args.url,
                snippet=full_text[:400],
                full_text=full_text,
                source_name=args.source,
                published_date=ana_mod.datetime.now(ana_mod.TZ_CN).strftime("%Y-%m-%d"),
                orig_lang="en" if not re.search(r"[\u4e00-\u9fff]", args.title + full_text[:200]) else "zh",
                default_topic=args.topic,
            )
            print(json.dumps(out, ensure_ascii=False, indent=2))
        elif args.cmd == "impact-scan":
            print(json.dumps(ana_mod.cmd_impact_scan(kb, args.query), ensure_ascii=False, indent=2))
        elif args.cmd == "digest-geo":
            print(ana_mod.cmd_digest_geo(kb, args.days))
        elif args.cmd == "trend-cluster":
            print(json.dumps(ana_mod.cmd_trend_cluster(), ensure_ascii=False, indent=2))
        return
    try:
        client = DataClient(api_base=args.api_base, use_cache=not args.no_cache)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    if args.cmd == "stats":
        print(json.dumps(client.manifest(), ensure_ascii=False, indent=2))
        return

    if args.cmd == "search":
        oem_toks = set(resolve_oem_tokens(client, args.oem)) if args.oem else None
        items = client.index_items(args.partition)
        res = filter_items(
            items,
            q=args.q,
            brand=args.brand,
            sae=args.sae,
            usage=args.usage,
            api=args.api,
            acea=args.acea,
            ilsac=args.ilsac,
            jaso=args.jaso,
            oem_tokens=oem_toks,
            oem_raw=args.oem,
            china_only=args.china_only,
            qa_only=args.qa_only,
            full7_only=args.full7,
            oem_only=args.oem_only,
            sort_by=args.sort,
        )
        near_sugs = suggest_near_misses(items, args.q or args.sae or args.oem, limit=5) if not res and (args.q or args.sae or args.oem) else []
        if args.format == "markdown":
            lines = [f"共找到 **{len(res)}** 款（展示前 {min(len(res), args.limit)} 款）：", ""]
            if not res and near_sugs:
                lines.append("未精确命中输入词，以下是最接近的公开 PDS 候选参考：")
                for s in near_sugs:
                    lines.append(f"- `{s['id']}`｜{s.get('brandShort', '')} {s['name']}（{s.get('sae') or '—'}）")
                lines.append("")
            else:
                lines.append("| ID | 品牌 | 产品名称 | 粘度 | 场景/细分 | 100℃粘度 | OEM 认证数 | 核对/完整度 |")
                lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
                for r in res[: args.limit]:
                    score7 = r.get("score7") if "score7" in r else (r.get("completeness") or {}).get("score7", 0)
                    oem_cnt = len((r.get("tokens") or {}).get("oemApproved") or [])
                    tags = " / ".join((r.get("usageTags") or [])[:2]) or (r.get("partitionLabel") or "—")
                    lines.append(
                        f"| `{r['id']}` | {r.get('brandShort', '')} | {r['name']} | {r.get('sae') or '—'} | "
                        f"{tags} | {format_field(r, '100℃运动粘度')} | {oem_cnt} | "
                        f"{'已对照' if r.get('qa') else '未抽检'} · {score7}/7 |"
                    )
            lines.append(f"\n> {DISCLAIMER}")
            print("\n".join(lines))
        else:
            print(
                json.dumps(
                    {
                        "total": len(res),
                        "items": res[: args.limit],
                        "suggestions": [{"id": s["id"], "brandShort": s.get("brandShort", ""), "name": s["name"], "sae": s.get("sae", "")} for s in near_sugs],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        return

    if args.cmd == "oem":
        matched_tokens = resolve_oem_tokens(client, args.cert)
        items = client.index_items("all")
        res = filter_items(
            items,
            brand=args.brand,
            sae=args.sae,
            oem_tokens=set(matched_tokens),
            oem_raw=args.cert,
            china_only=args.china_only,
        )
        if args.format == "markdown":
            lines = [
                f"### OEM 官方认证反查：`{args.cert}`",
                f"- 匹配到的官方认证标准项（不含推荐/满足）：{', '.join(matched_tokens) if matched_tokens else '无精确匹配'}",
                f"- 共命中 **{len(res)}** 款具备官方认证的油品（展示前 {min(len(res), args.limit)} 款）：",
                "",
                "| ID | 品牌 | 产品名称 | 粘度 | 市场 | 100℃粘度 | HTHS | 官方认证摘录 |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
            for r in res[: args.limit]:
                oems = "、".join(((r.get("tokens") or {}).get("oemApproved") or [])[:4])
                lines.append(
                    f"| `{r['id']}` | {r.get('brandShort', '')} | {r['name']} | {r.get('sae') or '—'} | "
                    f"{r.get('market', '')} | {format_field(r, '100℃运动粘度')} | {format_field(r, 'HTHS')} | {oems} |"
                )
            lines.append(f"\n> {DISCLAIMER}")
            print("\n".join(lines))
        else:
            print(json.dumps({"query": args.cert, "matchedTokens": matched_tokens, "total": len(res), "items": res[: args.limit]}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "get":
        oil = client.get_oil(args.id)
        if args.format == "markdown":
            print(render_oil_markdown(oil, client) if oil else f"未找到 ID 为 `{args.id}` 的油品。")
        else:
            print(json.dumps(oil, ensure_ascii=False, indent=2))
        return

    if args.cmd == "compare":
        oils = [o for oid in args.ids[:4] if (o := client.get_oil(oid)) is not None]
        if args.format == "markdown":
            print(render_compare_markdown(oils, client))
        else:
            print(json.dumps({"disclaimer": DISCLAIMER, "oils": oils}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "sae-benchmark":
        items = client.sae_index()
        if args.format == "markdown":
            print(render_sae_benchmark_markdown(items, args.sae))
        else:
            filtered = [it for it in items if not args.sae or args.sae.strip().upper() in (it.get("sae") or "").upper()]
            print(json.dumps({"total": len(filtered), "items": filtered}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "brands":
        items = client.brands_index()
        if args.format == "markdown":
            print(render_brands_markdown(items))
        else:
            print(json.dumps({"total": len(items), "items": items}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "knowledge":
        guides = client.knowledge()
        if args.slug:
            guides = [g for g in guides if g.get("slug") == args.slug]
        elif args.q:
            ql = args.q.strip().lower()
            guides = [g for g in guides if ql in json.dumps(g, ensure_ascii=False).lower()]
        if args.format == "markdown":
            parts = []
            for g in guides:
                parts.append(f"### {g['title']}（`{g['slug']}`）\n- 摘要：{g['summary']}")
                for fq in g.get("faqs") or []:
                    parts.append(f"  - **Q**: {fq['q']}\n    **A**: {fq['a']}")
            print("\n\n".join(parts) if parts else "未找到匹配的知识专题。")
        else:
            print(json.dumps({"total": len(guides), "guides": guides}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "radar":
        rad = client.radar()
        evs = rad.get("events") or []
        if args.domain:
            dl = args.domain.strip().lower()
            evs = [e for e in evs if (e.get("domain") or ("industrial" if e.get("topic") == "industrial" else "automotive")).lower() == dl]
        if args.topic:
            evs = [e for e in evs if (e.get("topic") or "").lower() == args.topic.strip().lower()]
        if args.q:
            ql = args.q.strip().lower()
            evs = [
                e
                for e in evs
                if ql in f"{e.get('title', '')} {e.get('titleOriginal', '')} {e.get('summary', '')} {e.get('topicLabel', '')} {e.get('primarySource', '')}".lower()
            ]
        if args.format == "markdown":
            print(render_radar_markdown(rad, evs, args.limit))
        else:
            print(json.dumps({"generatedDate": rad.get("generatedDate", ""), "total": len(evs), "events": evs[: args.limit]}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "radar-detail":
        ev = client.radar_article(args.id)
        if args.format == "markdown":
            print(render_radar_article_markdown(ev, client) if ev else f"未找到 ID 为 `{args.id}` 的雷达详报。")
        else:
            print(json.dumps(ev, ensure_ascii=False, indent=2))
        return

    if args.cmd == "industrial-match":
        res = match_industrial_equivalents(client.industrial_index(), args.query, args.limit)
        if args.format == "markdown":
            print(render_industrial_match_markdown(res, client))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "equipment-lookup":
        items = search_equipment_guides(client.equipment_index(), args.query, args.category, args.limit)
        if args.format == "markdown":
            print(render_equipment_markdown(items, args.query))
        else:
            print(json.dumps({"query": args.query, "total": len(items), "items": items}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "3d-part-lookup":
        res = lookup_3d_machines(client.machines_3d(), args.machine, args.part)
        if args.format == "markdown":
            print(render_3d_markdown(res))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "vehicle-lookup":
        items = search_vehicles(client.vehicles_index(), args.query, args.category, args.limit)
        if args.format == "markdown":
            print(render_vehicles_markdown(items, args.query))
        else:
            print(json.dumps({"query": args.query, "total": len(items), "items": items}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "troubleshoot-lookup":
        items = search_troubleshoot(client.troubleshoot_index(), args.query, args.category, args.limit)
        if args.format == "markdown":
            print(render_troubleshoot_markdown(items, args.query))
        else:
            print(json.dumps({"query": args.query, "total": len(items), "items": items}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "oem-equivalent":
        items = search_oem_equivalents(client.oem_equivalents(), args.query, args.limit)
        if args.format == "markdown":
            print(render_oem_equivalents_markdown(items, args.query))
        else:
            print(json.dumps({"query": args.query, "total": len(items), "items": items}, ensure_ascii=False, indent=2))
        return

    if args.cmd == "visc-blend":
        res = calc_viscosity_blend(
            kv40_a=args.kv40_a,
            kv40_b=args.kv40_b,
            ratio_a_pct=args.ratio_a,
            target_kv40=args.target_kv40,
            kv100_a=args.kv100_a,
            kv100_b=args.kv100_b,
            chem_a=args.chem_a,
            chem_b=args.chem_b,
        )
        if args.format == "markdown":
            print(render_viscosity_blend_markdown(res))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "tco-calc":
        res = calc_tco_roi(
            liters=args.liters,
            price_mineral=args.price_mineral,
            price_synthetic=args.price_synthetic,
            drain_mult=args.drain_mult,
            power_kw=args.power_kw,
            run_hours=args.run_hours,
            elec_price=args.elec_price,
            energy_save_pct=args.energy_save_pct,
            downtime_cost=args.downtime_cost,
        )
        if args.format == "markdown":
            print(render_tco_markdown(res))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return


def search_equipment_guides(items: list[dict[str, Any]], query: str, category: str = "", limit: int = 5) -> list[dict[str, Any]]:
    terms = [t.lower() for t in re.split(r"[\s,，/、]+", (query or "").strip()) if t]
    scored = []
    for it in items:
        if category and it.get("category") != category:
            continue
        blob = " ".join([
            it.get("title", ""),
            it.get("equipmentName", ""),
            it.get("componentName", ""),
            it.get("brandExamples", ""),
            it.get("categoryLabel", ""),
            " ".join((it.get("recommendedSpecs") or {}).get("viscosities") or []),
            " ".join((it.get("recommendedSpecs") or {}).get("standards") or []),
        ]).lower()
        if not terms:
            scored.append((1, it))
            continue
        hits = sum(3 if t in (it.get("title", "") + it.get("equipmentName", "") + it.get("componentName", "")).lower() else (1 if t in blob else 0) for t in terms)
        if hits > 0:
            scored.append((hits, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


def render_equipment_markdown(items: list[dict[str, Any]], query: str) -> str:
    if not items:
        return f"未找到与「{query}」匹配的设备选油词条。可尝试更通用的设备或部件关键词（如：挖掘机液压、注塑机、CNC导轨、减速机、刹车油）。"
    parts = [f"### 油册设备选油百科检索：`{query}`（命中 {len(items)} 篇权威指南）", ""]
    for it in items:
        specs = it.get("recommendedSpecs") or {}
        skus = it.get("matchedSkus") or []
        sku_str = "；".join(f"{s['brandShort']} {s['name']}（{s.get('sae') or 'PDS'}）" for s in skus[:4])
        parts.extend([
            f"#### {it['title']}（{it.get('categoryLabel', '')}）",
            f"- **直接结论**：{it.get('tldr', '')}",
            f"- **推荐粘度/稠度**：{' / '.join(specs.get('viscosities') or [])} ｜ **核心标准**：{'、'.join(specs.get('standards') or [])}",
            f"- **混油/误用红线**：{it.get('redLines', '')}",
            f"- **油册实测匹配油品**：{sku_str or '见详情页'}",
            f"- **详情页**：`{it.get('path', '')}`" + (f" ｜ **3D 解剖定位**：`3d/index.html#{it['related3d'].replace(':', '&part=')}`" if it.get("related3d") else ""),
            "",
        ])
    parts.append(f"> {DISCLAIMER}")
    return "\n".join(parts)


def lookup_3d_machines(machines: list[dict[str, Any]], machine_id: str = "", part_q: str = "") -> list[dict[str, Any]]:
    ml = (machine_id or "").strip().lower()
    pl = (part_q or "").strip().lower()
    out = []
    for m in machines:
        if ml and ml not in (m.get("id", "").lower(), m.get("name", "").lower(), m.get("shortName", "").lower()):
            if ml not in m.get("name", "").lower():
                continue
        parts = m.get("parts") or []
        if pl:
            parts = [p for p in parts if pl in f"{p.get('id', '')} {p.get('name', '')} {p.get('shortName', '')} {p.get('oilType', '')}".lower()]
        if parts or not pl:
            out.append({**m, "parts": parts})
    return out


def render_3d_markdown(machines: list[dict[str, Any]]) -> str:
    if not machines:
        return "未匹配到对应的 3D 设备模型（可尝试：car 乘用车 / excavator 液压挖掘机 / cnc 数控加工中心 / molding 注塑机 / compressor 螺杆空压机 / rolling-mill 轧机 / coal-shearer 采煤机）。"
    lines = [f"### 油册 3D 机器润滑解剖选油台（`3d/index.html`，当前返回 {len(machines)} 台全实景 CC0 设备）", ""]
    for m in machines:
        lines.append(f"#### {m['name']}（`3d/index.html#{m['id']}`）")
        for p in m.get("parts") or []:
            skus = "、".join(f"{s['brandShort']} {s['name']}" for s in (p.get("matchedSkus") or [])[:3])
            lines.append(
                f"- **{p['name']}**（{p['oilType']}）：常用 `{' / '.join(p.get('viscosities') or [])}`｜标准 `{' / '.join((p.get('standards') or [])[:2])}`｜匹配真油：{skus}｜直达：`3d/index.html#{m['id']}&part={p['id']}`"
            )
        lines.append("")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def _split_cn_query(query: str) -> list[str]:
    """Split mixed Chinese + ASCII queries (e.g. '大众EA888' -> ['大众', 'ea888'], '卡特320' -> ['卡特', '320'])."""
    raw = (query or "").strip().lower()
    if not raw:
        return []
    # Insert boundary between CJK and ASCII alphanumerics
    spaced = re.sub(r"([\u4e00-\u9fff])([a-z0-9])", r"\1 \2", raw)
    spaced = re.sub(r"([a-z0-9])([\u4e00-\u9fff])", r"\1 \2", spaced)
    tokens = [t for t in re.split(r"[\s,，/、\-]+", spaced) if t]
    # Expand long pure-CJK tokens (>=5 chars) into overlapping 2-char/3-char stems if needed
    expanded: list[str] = []
    for t in tokens:
        expanded.append(t)
        if re.fullmatch(r"[\u4e00-\u9fff]{4,}", t):
            for sz in (3, 2):
                for i in range(0, len(t) - sz + 1):
                    seg = t[i : i + sz]
                    if seg not in expanded:
                        expanded.append(seg)
    return expanded


def search_vehicles(items: list[dict[str, Any]], query: str, category: str = "", limit: int = 5) -> list[dict[str, Any]]:
    terms = _split_cn_query(query)
    cat_low = (category or "").strip().lower()
    scored = []
    for it in items:
        if cat_low and cat_low not in (it.get("category") or "").lower() and cat_low not in (it.get("categoryLabel") or "").lower():
            continue
        title_blob = " ".join([it.get("vehicleName", ""), it.get("engineCode", ""), it.get("title", "")]).lower()
        full_blob = " ".join([
            title_blob,
            it.get("categoryLabel", ""),
            it.get("saeRec", ""),
            it.get("oemStd", ""),
            it.get("geoCapsule", ""),
            it.get("otherFluids", ""),
        ]).lower()
        if not terms:
            scored.append((1, it))
            continue
        hits = sum((4 if len(t) >= 3 else 2) if t in title_blob else (1 if t in full_blob else 0) for t in terms)
        if hits > 0:
            scored.append((hits, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


def render_vehicles_markdown(items: list[dict[str, Any]], query: str) -> str:
    if not items:
        return f"未找到与「{query}」匹配的车型/重卡/挖机保养记录。可尝试：大众EA888、丰田混动、比亚迪DM-i、奔驰M264、重汽MC11、卡特320、三一SY215。"
    lines = [f"### 油册百款热门车型/新能源/重卡/挖机保养用油速查：`{query}`（命中 {len(items)} 款）", ""]
    for it in items:
        skus = "；".join(f"{s['brandShort']} {s['name']}（{s.get('sae') or 'PDS'}）" for s in (it.get("matchedSkus") or [])[:4])
        lines.extend([
            f"#### {it.get('vehicleName', '')}（{it.get('engineCode', '')} · {it.get('categoryLabel', '')}）",
            f"- **直接结论**：{it.get('geoCapsule', '')}",
            f"- **推荐粘度**：`{it.get('saeRec', '见手册')}` ｜ **参考加注量**：`{it.get('capacityRef', '以油尺为准')}` ｜ **建议周期**：{it.get('intervalRef', '按手册')}",
            f"- **核心认证/规格**：{it.get('oemStd', '—')}",
            f"- **油册匹配真油（多品牌对照）**：{skus or '见详情页'}",
            f"- **其他油液参考**：{it.get('otherFluids', '见手册')}",
            f"- **选油避坑红线**：{it.get('redline', '以随车手册为准')}",
            f"- **详情页**：`vehicles/{it.get('slug', '')}.html`",
            "",
        ])
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def search_troubleshoot(items: list[dict[str, Any]], query: str, category: str = "", limit: int = 5) -> list[dict[str, Any]]:
    terms = _split_cn_query(query)
    cat_low = (category or "").strip().lower()
    scored = []
    for it in items:
        if cat_low and cat_low not in (it.get("domain") or "").lower() and cat_low not in (it.get("category") or "").lower():
            continue
        title_blob = " ".join([it.get("title", ""), it.get("symptom", ""), it.get("categoryLabel", "")]).lower()
        full_blob = " ".join([
            title_blob,
            it.get("geoCapsule", ""),
            it.get("quickCheck", ""),
            it.get("oilVsMech", ""),
            it.get("redline", ""),
            it.get("targetStd", ""),
        ]).lower()
        if not terms:
            scored.append((1, it))
            continue
        hits = sum((4 if len(t) >= 3 else 2) if t in title_blob else (1 if t in full_blob else 0) for t in terms)
        if hits > 0:
            scored.append((hits, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


def render_troubleshoot_markdown(items: list[dict[str, Any]], query: str) -> str:
    if not items:
        return f"未找到与「{query}」匹配的润滑故障排障词条。可尝试：烧机油、乳化、GPF堵塞、冷启动异响、伺服阀卡滞、空压机高温、注塑机爬行。"
    lines = [f"### 油册 100 篇车用与工厂润滑故障排障指南：`{query}`（命中 {len(items)} 篇）", ""]
    for it in items:
        skus = "；".join(f"{s['brandShort']} {s['name']}（{s.get('sae') or 'PDS'}）" for s in (it.get("matchedSkus") or [])[:4])
        steps = it.get("steps") or []
        step_str = " → ".join(steps[:4]) if steps else "见详情页"
        lines.extend([
            f"#### {it.get('title', '')}（{it.get('categoryLabel', '')}）",
            f"- **核心诊断结论**：{it.get('geoCapsule', '')}",
            f"- **油品 vs 机械定性**：{it.get('oilVsMech', '')}",
            f"- **快速排查点**：{it.get('quickCheck', '')}",
            f"- **排查与处理 SOP**：{step_str}",
            f"- **安全红线**：{it.get('redline', '')}",
            f"- **油册匹配真油（多品牌对照）**：{skus or '见详情页'}",
            f"- **详情页**：`troubleshoot/{it.get('slug', '')}.html`",
            "",
        ])
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def search_oem_equivalents(items: list[dict[str, Any]], query: str, limit: int = 5) -> list[dict[str, Any]]:
    terms = _split_cn_query(query)
    scored = []
    for it in items:
        title_blob = " ".join([it.get("title", ""), it.get("oemOilName", ""), it.get("oemBrand", "")]).lower()
        full_blob = " ".join([
            title_blob,
            it.get("categoryLabel", ""),
            it.get("targetViscosity", ""),
            it.get("baseChem", ""),
            " ".join(it.get("targetSpecs") or []),
            it.get("geoCapsule", ""),
        ]).lower()
        if not terms:
            scored.append((1, it))
            continue
        hits = sum((4 if len(t) >= 3 else 2) if t in title_blob else (1 if t in full_blob else 0) for t in terms)
        if hits > 0:
            scored.append((hits, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


def render_oem_equivalents_markdown(items: list[dict[str, Any]], query: str) -> str:
    if not items:
        return f"未找到与「{query}」匹配的进口 OEM 原厂油平替条目。可尝试：阿特拉斯、英格索兰、寿力、力士乐、SEW、弗兰德、发那科、卡特、小松、克鲁勃。"
    lines = [f"### 油册 B2B 50 款进口 OEM 原厂油合规平替对标：`{query}`（命中 {len(items)} 篇）", ""]
    for it in items:
        skus = "；".join(f"{s['brandShort']} {s['name']}（{s.get('sae') or 'PDS'}）" for s in (it.get("matchedSkus") or [])[:4])
        steps = " → ".join((it.get("flushSteps") or [])[:3])
        lines.extend([
            f"#### {it.get('title', '')}",
            f"- **直接结论**：{it.get('geoCapsule', '')}",
            f"- **原厂油型 / 规格**：`{it.get('oemOilName', '')}` ｜ 粘度 `{it.get('targetViscosity', '')}` ｜ 基础油 `{it.get('baseChem', '')}` ｜ 规范 `{'、'.join(it.get('targetSpecs') or [])}`",
            f"- **换油冲洗 SOP**：{steps}",
            f"- **相容红线**：⚠️ {it.get('switchRedline', '')}",
            f"- **合规对标油品（跨品牌对照）**：{skus or '见详情页'}",
            f"- **详情页**：`enterprise/oem-equivalent/{it.get('slug', '')}.html`",
            "",
        ])
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def calc_tco_roi(
    *,
    liters: float = 1200.0,
    price_mineral: float = 26.0,
    price_synthetic: float = 58.0,
    drain_mult: float = 2.5,
    power_kw: float = 110.0,
    run_hours: float = 6000.0,
    elec_price: float = 0.75,
    energy_save_pct: float = 2.2,
    downtime_cost: float = 6000.0,
) -> dict[str, Any]:
    drain_mult = max(1.0, float(drain_mult))
    annual_min_oil = liters * price_mineral
    annual_syn_liters = liters / drain_mult
    annual_syn_oil = annual_syn_liters * price_synthetic
    oil_delta = annual_min_oil - annual_syn_oil
    changes_saved = max(0.0, 2.0 * (1.0 - 1.0 / drain_mult))
    maint_saved = changes_saved * downtime_cost
    energy_saved = power_kw * run_hours * (energy_save_pct / 100.0) * elec_price
    total_net_saving = oil_delta + maint_saved + energy_saved
    extra_upfront = max(0.0, (price_synthetic - price_mineral) * (liters / 2.0))
    payback_months = round((extra_upfront / (total_net_saving / 12.0)), 1) if total_net_saving > 0 else None
    return {
        "inputs": {
            "annualMineralLiters": liters,
            "priceMineralRmbPerL": price_mineral,
            "priceSyntheticRmbPerL": price_synthetic,
            "drainIntervalMultiplier": drain_mult,
            "powerKw": power_kw,
            "runHours": run_hours,
            "elecPriceRmbPerKwh": elec_price,
            "energySavePct": energy_save_pct,
            "downtimeCostPerChangeRmb": downtime_cost,
        },
        "results": {
            "annualMineralOilCostRmb": round(annual_min_oil, 1),
            "annualSyntheticOilCostRmb": round(annual_syn_oil, 1),
            "oilProcurementDeltaRmb": round(oil_delta, 1),
            "downtimeAndDisposalSavedRmb": round(maint_saved, 1),
            "energySavedRmb": round(energy_saved, 1),
            "annualTotalNetSavingRmb": round(total_net_saving, 1),
            "estimatedPaybackMonths": payback_months,
        },
        "disclaimer": "本测算为基于用户给定工况参数的确定性工程财务模型，实际节电率与换油期延长倍数请结合设备油样监测（定期测粘度/酸值/水分）验证。",
    }


def render_tco_markdown(res: dict[str, Any]) -> str:
    r = res["results"]
    i = res["inputs"]
    pb = f"{r['estimatedPaybackMonths']} 个月" if r["estimatedPaybackMonths"] is not None else "需复核单价与工况"
    return "\n".join([
        "### 工厂 / 车队「矿物油升全合成」年度 TCO 总拥有成本测算",
        "",
        f"- **输入基准**：年矿油用量 `{i['annualMineralLiters']} L`（¥{i['priceMineralRmbPerL']}/L）→ 合成油（¥{i['priceSyntheticRmbPerL']}/L，换油期延长 `{i['drainIntervalMultiplier']}×`）；设备 `{i['powerKw']} kW × {i['runHours']} h/年`，电价 ¥{i['elecPriceRmbPerKwh']}/kWh，保守节电 `{i['energySavePct']}%`。",
        "",
        "| 财务核算维度 | 年度估算金额（人民币） |",
        "| --- | --- |",
        f"| 基准矿物油年采购额 | ¥{r['annualMineralOilCostRmb']:,.1f} |",
        f"| 升级合成油折算年采购额 | ¥{r['annualSyntheticOilCostRmb']:,.1f} |",
        f"| 油品年采购净差额 | ¥{r['oilProcurementDeltaRmb']:+,.1f} |",
        f"| 减少停机换油 + 危废处置节省 | ¥{r['downtimeAndDisposalSavedRmb']:+,.1f} |",
        f"| 摩擦降耗估算节电收益 | ¥{r['energySavedRmb']:+,.1f} |",
        f"| **年度综合 TCO 净节省** | **¥{r['annualTotalNetSavingRmb']:+,.1f}** |",
        f"| 预计初装差价回本周期 | **{pb}** |",
        "",
        f"> {res['disclaimer']}",
    ])


# ==================== v4.3 NEW ENGINEERING DECISION HELPERS ====================
_GREASE_MATRIX: dict[str, dict[str, str]] = {
    "lithium": {"lithium": "相容", "lithium_complex": "相容", "calcium_sulfonate": "边缘慎混", "polyurea": "边缘慎混", "aluminum_complex": "不相容", "bentonite": "严禁混用"},
    "lithium_complex": {"lithium": "相容", "lithium_complex": "相容", "calcium_sulfonate": "相容", "polyurea": "边缘慎混", "aluminum_complex": "边缘慎混", "bentonite": "严禁混用"},
    "calcium_sulfonate": {"lithium": "边缘慎混", "lithium_complex": "相容", "calcium_sulfonate": "相容", "polyurea": "边缘慎混", "aluminum_complex": "不相容", "bentonite": "严禁混用"},
    "polyurea": {"lithium": "边缘慎混", "lithium_complex": "边缘慎混", "calcium_sulfonate": "边缘慎混", "polyurea": "相容", "aluminum_complex": "严禁混用", "bentonite": "严禁混用"},
    "aluminum_complex": {"lithium": "不相容", "lithium_complex": "边缘慎混", "calcium_sulfonate": "不相容", "polyurea": "严禁混用", "aluminum_complex": "相容", "bentonite": "严禁混用"},
    "bentonite": {"lithium": "严禁混用", "lithium_complex": "严禁混用", "calcium_sulfonate": "严禁混用", "polyurea": "严禁混用", "aluminum_complex": "严禁混用", "bentonite": "相容"},
}
_GREASE_NAMES = {
    "lithium": "通用锂基脂",
    "lithium_complex": "复合锂基脂",
    "calcium_sulfonate": "复合磺酸钙基脂",
    "polyurea": "聚脲基脂",
    "aluminum_complex": "复合铝基脂",
    "bentonite": "膨润土（粘土）脂",
}


def _detect_grease_key(s: str) -> str:
    low = (s or "").lower()
    if any(k in low for k in ("膨润土", "粘土", "bentonite", "clay")):
        return "bentonite"
    if any(k in low for k in ("聚脲", "polyurea", "polyrex", "宝力达", "altis")):
        return "polyurea"
    if any(k in low for k in ("磺酸钙", "sulfonate", "centaur", "ceran")):
        return "calcium_sulfonate"
    if any(k in low for k in ("复合铝", "aluminum", "aluminium", "fm 222", "cassida")):
        return "aluminum_complex"
    if any(k in low for k in ("复合锂", "lithium complex", "xhp 222", "mobilith", "multis complex")):
        return "lithium_complex"
    if any(k in low for k in ("锂基", "lithium", "通用黄油", "2号黄油", "mp2")):
        return "lithium"
    return ""


def _detect_liquid_key(s: str) -> str:
    low = (s or "").lower()
    if any(k in low for k in ("水乙二醇", "水-乙二醇", "hfc", "nyvac")):
        return "hfc"
    if any(k in low for k in ("磷酸酯", "hfdr", "hfd", "pyrotec")):
        return "hfdr"
    if any(k in low for k in ("pag", "聚醚", "glygoyle", "sullube", "ultra coolant", "s4 we")):
        return "pag"
    if any(k in low for k in ("dot 5", "dot5", "硅油刹车", "硅基制动")) and "5.1" not in low:
        return "dot5_silicone"
    if any(k in low for k in ("dot 3", "dot 4", "dot 5.1", "dot3", "dot4", "制动液", "刹车油")):
        return "dot_glycol"
    if any(k in low for k in ("无灰", "无锌", "ashless", "zinc-free", "zinc free")):
        return "ashless_hyd"
    if any(k in low for k in ("含锌", "zddp", "普通液压", "l-hm", "hlp", "dte 25", "tellus s2")):
        return "zinc_hyd"
    if any(k in low for k in ("pao", "合成烃", "shc 6", "shc gear", "shc 102")):
        return "pao"
    if any(k in low for k in ("酯类", "poe", "多元醇酯", "ester", "eal arctic")):
        return "ester"
    if any(k in low for k in ("矿物", "矿油", "mineral", "常规")):
        return "mineral"
    return ""


def check_oil_compatibility(item_a: str, item_b: str, kind: str = "auto") -> dict[str, Any]:
    """Deterministic compatibility & mixing redline checker for grease thickeners and liquid base oils/additives."""
    ga, gb = _detect_grease_key(item_a), _detect_grease_key(item_b)
    if kind == "grease" or (kind == "auto" and ga and gb):
        if not (ga and gb):
            return {
                "kind": "grease",
                "verdict": "待核对",
                "summary": "未能从输入中明确识别两种润滑脂的稠化剂类型（支持：锂基、复合锂、复合磺酸钙、聚脲、复合铝、膨润土）。",
                "action": "请先查阅两款产品的原厂 PDS 稠化剂栏位，切勿凭颜色判断是否可混打。",
            }
        verdict = _GREASE_MATRIX[ga][gb]
        action = (
            "同属相容体系，但仍建议尽量排旧脂后再补充新脂并观察初期温升。"
            if verdict == "相容"
            else (
                "属边缘慎混区间，高温/高转速工况可能析油变稀或硬化，强烈建议先彻底清除旧脂并缩短首次复检周期。"
                if verdict == "边缘慎混"
                else "严禁直接混打！混用后会发生稠化剂结构坍塌导致滴油流失或结块烧轴承，切换前必须拆洗轴承彻底除旧脂。"
            )
        )
        return {
            "kind": "grease",
            "itemA": _GREASE_NAMES[ga],
            "itemB": _GREASE_NAMES[gb],
            "verdict": verdict,
            "summary": f"「{_GREASE_NAMES[ga]}」与「{_GREASE_NAMES[gb]}」的稠化剂相容性判定为：**{verdict}**。",
            "action": action,
        }

    la, lb = _detect_liquid_key(item_a), _detect_liquid_key(item_b)
    pair = {la, lb}
    verdict = "需核对原厂 PDS"
    summary = f"输入体系（{item_a} vs {item_b}）需核对具体基础油与添加剂配方。"
    action = "不同品牌/系列切换时，通用工程原则为：热机放净旧油、更换全部滤芯、必要时用新油低液位循环冲洗后再正式加注。"

    if la and lb and la == lb:
        verdict = "基础化学体系一致（仍建议排空换滤芯）"
        summary = "两者同属相同基础油/添加剂大类，一般无化学拮抗风险；但不同品牌添加剂包仍有差异，不建议长期直接混补。"
    elif "pag" in pair and (pair & {"mineral", "pao", "zinc_hyd", "ashless_hyd"}):
        verdict = "严禁混用"
        summary = "PAG 聚醚与矿物油、PAO 合成烃互不相容！混用后极易分层、粘度暴涨并析出漆膜油泥，严重时会烧毁减速机或空压机。"
        action = "必须彻底放空并拆洗油箱、冷却器与管路，使用兼容冲洗液置换至残油 <2%，全部更换滤芯与油分芯后再加注。"
    elif pair == {"ashless_hyd", "zinc_hyd"}:
        verdict = "严禁混用"
        summary = "无灰（无锌）液压油与含锌（ZDDP）抗磨液压油会发生添加剂化学拮抗，极易生成絮状沉淀卡死精密比例伺服阀。"
        action = "切油前须彻底排空油箱与执行器管路、用目标新油冲洗循环并更换精滤芯。"
    elif pair & {"hfc", "hfdr"} and len(pair) == 2:
        verdict = "严禁混用"
        summary = "水-乙二醇（HFC）、磷酸酯（HFDR）与普通矿物油/PAO 互不相容，且对密封件（丁腈胶 vs 氟胶/乙丙胶）及油漆要求完全不同！"
        action = "严禁直接混加；转换介质前必须全面核对密封材质并执行专业系统清洗置换。"
    elif pair == {"dot5_silicone", "dot_glycol"}:
        verdict = "严禁混用"
        summary = "硅油型 DOT 5 制动液与醇醚型 DOT 3 / DOT 4 / DOT 5.1 完全不相容，混用会导致制动皮碗膨胀失效！"
        action = "严禁混加；按车辆油壶盖标注规格加注对应醇醚型制动液。"
    elif pair == {"mineral", "pao"}:
        verdict = "基础油通常相容（但需防添加剂冲突）"
        summary = "精制矿物油与 PAO 合成烃在基础油层面通常互溶，但换油前仍须确认添加剂体系（如是否含锌/无灰）及旧橡胶密封件收缩倾向。"
        action = "建议热机放空旧油、更换滤芯后整箱切换，切勿只做半箱混补。"
    elif "ester" in pair and (pair & {"mineral", "pao"}):
        verdict = "边缘慎混（视具体设备与冷媒）"
        summary = "合成酯（POE）与矿油/PAO 在不同设备与冷媒下相容性及密封溶胀性差异较大（尤其制冷压缩机严禁跨冷媒体系混用）。"
        action = "制冷系统务必按冷媒类型选油并彻底抽真空置换；工业高温链条/齿轮系统切换前须彻底排空清洗。"

    return {
        "kind": "liquid",
        "itemA": item_a,
        "itemB": item_b,
        "verdict": verdict,
        "summary": summary,
        "action": action,
    }


def render_compatibility_markdown(res: dict[str, Any]) -> str:
    return "\n".join([
        f"### 油品 / 润滑脂相容性红线核查：**{res['verdict']}**",
        "",
        f"- **核查对象**：{res.get('itemA', '—')} vs {res.get('itemB', '—')}",
        f"- **工程判定**：{res['summary']}",
        f"- **现场执行建议**：{res['action']}",
        "",
        f"> {DISCLAIMER}",
    ])


_LAB_PROFILES_CLI: dict[str, dict[str, Any]] = {
    "hydraulic": {"label": "工业抗磨液压油", "acid_mode": "tan", "kv_w": 10, "kv_c": 15, "w_w": 200, "w_c": 500, "a_w": 0.5, "a_c": 1.0, "fe_w": 30, "fe_c": 80, "nas_w": 9, "nas_c": 10},
    "gear": {"label": "工业闭式重载齿轮油", "acid_mode": "tan", "kv_w": 10, "kv_c": 15, "w_w": 500, "w_c": 1000, "a_w": 1.0, "a_c": 2.0, "fe_w": 100, "fe_c": 200, "nas_w": 10, "nas_c": 11},
    "compressor": {"label": "喷油螺杆空压机油", "acid_mode": "tan", "kv_w": 10, "kv_c": 15, "w_w": 200, "w_c": 500, "a_w": 0.5, "a_c": 1.0, "fe_w": 25, "fe_c": 60, "nas_w": 9, "nas_c": 10},
    "turbine": {"label": "汽轮机油 / 循环油", "acid_mode": "tan", "kv_w": 5, "kv_c": 10, "w_w": 150, "w_c": 300, "a_w": 0.3, "a_c": 0.6, "fe_w": 15, "fe_c": 40, "nas_w": 8, "nas_c": 9},
    "diesel": {"label": "重卡 / 工程机械柴机油", "acid_mode": "tbn", "kv_w": 15, "kv_c": 25, "w_w": 500, "w_c": 1000, "tbn_w": 4.5, "tbn_c": 2.5, "fe_w": 80, "fe_c": 150, "nas_w": 99, "nas_c": 99},
}


def diagnose_used_oil_lab(
    *,
    oil_type: str = "hydraulic",
    kv_delta_pct: float = 0.0,
    water_ppm: float = 0.0,
    acid_val: float = 0.0,
    fe_ppm: float = 0.0,
    nas_grade: int = 0,
) -> dict[str, Any]:
    prof = _LAB_PROFILES_CLI.get((oil_type or "hydraulic").strip().lower(), _LAB_PROFILES_CLI["hydraulic"])
    alerts: list[str] = []
    sev = 0

    def bump(v: int) -> None:
        nonlocal sev
        if v > sev:
            sev = v

    if abs(kv_delta_pct) >= prof["kv_c"]:
        alerts.append(f"粘度变化 {kv_delta_pct:+.1f}%（超出 ±{prof['kv_c']}% 高危线）：存在混错油号、严重氧化或燃油/剪切稀释风险，建议尽快排查并换油。")
        bump(2)
    elif abs(kv_delta_pct) >= prof["kv_w"]:
        alerts.append(f"粘度变化 {kv_delta_pct:+.1f}%（达 ±{prof['kv_w']}% 注意线）：建议缩短复检间隔跟踪趋势。")
        bump(1)

    if water_ppm >= prof["w_c"]:
        alerts.append(f"水分 {water_ppm:.0f} ppm（超出 {prof['w_c']} ppm 高危线）：极易乳化锈蚀，须立即排查冷却器/密封进水并脱水或换油。")
        bump(2)
    elif water_ppm >= prof["w_w"]:
        alerts.append(f"水分 {water_ppm:.0f} ppm（达 {prof['w_w']} ppm 注意线）：建议检查呼吸阀并启用旁路脱水过滤。")
        bump(1)

    if prof["acid_mode"] == "tbn":
        if 0 < acid_val <= prof["tbn_c"]:
            alerts.append(f"总碱值 TBN 残余仅 {acid_val:.1f} mgKOH/g（低于 {prof['tbn_c']} 高危线）：中和酸能力已耗尽，应立即换油。")
            bump(2)
        elif 0 < acid_val <= prof["tbn_w"]:
            alerts.append(f"总碱值 TBN 残余 {acid_val:.1f} mgKOH/g（低于 {prof['tbn_w']} 注意线）：已进入换油窗口期。")
            bump(1)
    else:
        if acid_val >= prof["a_c"]:
            alerts.append(f"总酸值 TAN 增幅 {acid_val:.2f} mgKOH/g（超出 {prof['a_c']} 高危线）：油液明显氧化酸败，建议清洗换油。")
            bump(2)
        elif acid_val >= prof["a_w"]:
            alerts.append(f"总酸值 TAN 增幅 {acid_val:.2f} mgKOH/g（达 {prof['a_w']} 注意线）：氧化加速，建议加密监测。")
            bump(1)

    if fe_ppm >= prof["fe_c"]:
        alerts.append(f"铁磨损元素 Fe = {fe_ppm:.0f} ppm（超出 {prof['fe_c']} ppm 高危线）：异常磨损信号，建议检查磁堵铁屑与设备振动。")
        bump(2)
    elif fe_ppm >= prof["fe_w"]:
        alerts.append(f"铁磨损元素 Fe = {fe_ppm:.0f} ppm（达 {prof['fe_w']} ppm 注意线）：磨损速率抬升，建议核查滤芯。")
        bump(1)

    if nas_grade > 0 and prof["nas_c"] < 90:
        if nas_grade >= prof["nas_c"]:
            alerts.append(f"颗粒清洁度 NAS {nas_grade} 级（超出 NAS {prof['nas_c']} 报警线）：极易卡滞伺服阀，建议立即离线精滤。")
            bump(2)
        elif nas_grade >= prof["nas_w"]:
            alerts.append(f"颗粒清洁度 NAS {nas_grade} 级（达 NAS {prof['nas_w']} 注意线）：建议控制在 NAS {prof['nas_w'] - 1} 以内。")
            bump(1)

    if not alerts:
        alerts.append(f"各项读数均处于「{prof['label']}」常规安全窗口内，可继续运行并按期复检。")

    status = "高危预警（建议停机核查或换油）" if sev == 2 else ("注意状态（加强监测或旁路过滤）" if sev == 1 else "状态正常（按期复检）")
    return {"oilTypeLabel": prof["label"], "severity": sev, "status": status, "alerts": alerts}


def render_lab_diag_markdown(res: dict[str, Any]) -> str:
    lines = [
        f"### 在用油化验单诊断（{res['oilTypeLabel']}）：**{res['status']}**",
        "",
    ]
    for a in res["alerts"]:
        lines.append(f"- {a}")
    lines.append(f"\n> {DISCLAIMER}")
    return "\n".join(lines)


def lookup_colloquial_aliases(items: list[dict[str, Any]], query: str, limit: int = 5) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    if not q:
        return items[:limit]
    scored: list[tuple[int, dict[str, Any]]] = []
    for it in items:
        aliases = [a.lower() for a in (it.get("aliases") or [])]
        blob = f"{' '.join(aliases)} {it.get('standardName', '')} {' '.join(it.get('standards') or [])} {it.get('note', '')}".lower()
        sc = 0
        for al in aliases:
            if al == q:
                sc += 100
            elif al in q or q in al:
                sc += 50
        if q in blob:
            sc += 20
        if sc > 0:
            scored.append((sc, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


def render_colloquial_markdown(items: list[dict[str, Any]], query: str, site_base: str = "") -> str:
    if not items:
        return f"未在俗称词典中精确命中「{query}」，可直接用标准粘度（如 0W-20 / ISO VG 46 / NLGI 2）或设备名称检索。"
    base = (site_base or "https://kyouce.com").rstrip("/")
    lines = [f"### 中国润滑油行业俗称 → 官方标准转译：`{query}`（命中 {len(items)} 组）", ""]
    for it in items:
        lines.extend([
            f"- **{' / '.join(it.get('aliases') or [])}** → **{it.get('standardName', '')}**",
            f"  - 对应规范：{' · '.join(it.get('standards') or [])}",
            f"  - 选型避坑：{it.get('note', '')}",
            f"  - 直达链接：{base}/{it.get('targetUrl', 'glossary.html')}",
        ])
    return "\n".join(lines)


def calc_viscosity_temp(kv40: float, kv100: float, target_temp: float = 60.0) -> dict[str, Any]:
    """Deterministic ASTM D341 Walther viscosity-temperature estimator + ISO VG / SAE J300 check."""
    import math as _m

    if not (kv40 > kv100 >= 1.5 and kv40 <= 3000.0):
        raise ValueError("需满足 40℃ 运动粘度 > 100℃ 运动粘度 ≥ 1.5 mm²/s 且 40℃ ≤ 3000 mm²/s")
    t_safe = max(-20.0, min(150.0, float(target_temp)))
    w40 = _m.log10(_m.log10(kv40 + 0.7))
    w100 = _m.log10(_m.log10(kv100 + 0.7))
    x40 = _m.log10(40.0 + 273.15)
    x100 = _m.log10(100.0 + 273.15)
    slope_b = (w40 - w100) / (x100 - x40)
    inter_a = w40 + slope_b * x40

    def _at(tc: float) -> float:
        wt = inter_a - slope_b * _m.log10(tc + 273.15)
        e1 = 10.0 ** wt
        if e1 > 8.0:
            return 999999.0
        return round(max(0.5, (10.0 ** e1) - 0.7), 2)

    target_vis = _at(t_safe)
    curve = {str(t): _at(float(t)) for t in (-10, 0, 20, 40, 60, 80, 100, 120)}
    # ISO 3448 ±10% grade match
    iso_vg = "不在标准 ISO VG ±10% 区间"
    for vg in (10, 15, 22, 32, 46, 68, 100, 150, 220, 320, 460, 680, 1000):
        if vg * 0.90 <= kv40 <= vg * 1.10:
            iso_vg = f"ISO VG {vg}（{vg*0.9:.1f}–{vg*1.1:.1f} mm²/s）"
            break
    # SAE J300 100°C band
    sae_band = "超常规汽机油范围"
    for lo, hi, lbl in (
        (4.0, 6.1, "SAE 8"),
        (6.1, 8.2, "SAE 16"),
        (6.9, 9.3, "SAE 20"),
        (9.3, 12.5, "SAE 30"),
        (12.5, 16.3, "SAE 40"),
        (16.3, 21.9, "SAE 50"),
        (21.9, 26.1, "SAE 60"),
    ):
        if lo <= kv100 < hi:
            sae_band = lbl
            break
    # Engineering alert
    if target_vis > 1000:
        status = "冷启动高粘抽空风险（> 1,000 mm²/s）"
    elif target_vis < 10:
        status = "高温低粘边界提醒（< 10 mm²/s）"
    elif 15 <= target_vis <= 40:
        status = "工业液压/循环高效油膜工作窗口（15–40 mm²/s）"
    else:
        status = "常规流体动压油膜区间"

    return {
        "kv40": round(kv40, 2),
        "kv100": round(kv100, 2),
        "targetTempC": t_safe,
        "targetViscosity": target_vis,
        "status": status,
        "isoVgMatch": iso_vg,
        "sae100Band": sae_band,
        "curve": curve,
    }


def render_viscosity_temp_markdown(res: dict[str, Any]) -> str:
    c = res["curve"]
    lines = [
        f"### ASTM D341 粘温工程推算（40℃ `{res['kv40']}` / 100℃ `{res['kv100']}` mm²/s）",
        "",
        f"- **目标温度 `{res['targetTempC']:g} °C` 推算运动粘度**：**`{res['targetViscosity']} mm²/s`**（{res['status']}）",
        f"- **ISO 3448 工业粘度匹配**：{res['isoVgMatch']}",
        f"- **SAE J300 100℃ 区间参考**：{res['sae100Band']}",
        "",
        "| 温度 (°C) | -10 | 0 | 20 | 40 (基准) | 60 | 80 | 100 (基准) | 120 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| 运动粘度 (mm²/s) | {c['-10']} | {c['0']} | {c['20']} | **{c['40']}** | {c['60']} | {c['80']} | **{c['100']}** | {c['120']} |",
        "",
        "> 说明：依据 ASTM D341 Walther 双对数方程推算，适用于牛顿流体区间，非原厂实测值；低温近倾点工况请核对原厂倾点与 CCS/MRV。",
    ]
    return "\n".join(lines)


def search_qa_items(items: list[dict[str, Any]], query: str, category: str = "", limit: int = 5) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    terms = [t for t in re.split(r"[\s,，、/]+", q) if t]
    scored: list[tuple[int, dict[str, Any]]] = []
    for it in items:
        if cat and (it.get("category") or "").lower() != cat:
            continue
        q_txt = (it.get("question") or "").lower()
        a_txt = (it.get("answer_short") or "").lower()
        if not terms:
            scored.append((1, it))
            continue
        sc = 0
        if q in q_txt:
            sc += 50
        for t in terms:
            if t in q_txt:
                sc += 18
            elif t in a_txt:
                sc += 8
        if sc > 0:
            scored.append((sc, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


def render_qa_markdown(items: list[dict[str, Any]], query: str, site_base: str = "") -> str:
    if not items:
        return f"未在油册 500 问库中命中「{query}」，建议改用 `advise_equipment_oil` 或 `search_oils` 检索。"
    base = (site_base or "https://kyouce.com").rstrip("/")
    lines = [f"### 油册 500 问标准答案速查：`{query}`（命中 {len(items)} 题）", ""]
    for i, it in enumerate(items, 1):
        href = it.get("href") or f"qa/{it.get('slug', '')}.html"
        aud = it.get("audienceLabel") or it.get("categoryLabel") or it.get("category") or ""
        lines.extend([
            f"{i}. **[{aud}] {it.get('question', '')}**",
            f"   - **结论**：{it.get('answer_short', '')}",
            f"   - **完整详页**：{base}/{href.lstrip('/')}",
        ])
    lines.append(f"\n> {DISCLAIMER}")
    return "\n".join(lines)


def calc_viscosity_blend(
    kv40_a: float,
    kv40_b: float,
    ratio_a_pct: float | None = None,
    target_kv40: float | None = None,
    kv100_a: float | None = None,
    kv100_b: float | None = None,
    chem_a: str = "",
    chem_b: str = "",
) -> dict[str, Any]:
    """ASTM D7152 / Refutas Viscosity Blending Index (VBI) forward & reverse calculator."""
    import math as _m

    if not (1.5 <= kv40_a <= 5000.0 and 1.5 <= kv40_b <= 5000.0):
        raise ValueError("油品 A 与油品 B 的 40℃ 运动粘度须在 1.5 – 5000 mm²/s 范围内")

    def _vbi(kv: float) -> float:
        return 14.534 * _m.log(_m.log(kv + 0.8)) + 10.975

    def _inv_vbi(vbi_val: float) -> float:
        return round(_m.exp(_m.exp((vbi_val - 10.975) / 14.534)) - 0.8, 2)

    vbi_a = _vbi(kv40_a)
    vbi_b = _vbi(kv40_b)

    if target_kv40 is not None and ratio_a_pct is None:
        lo_v, hi_v = min(kv40_a, kv40_b), max(kv40_a, kv40_b)
        if abs(kv40_a - kv40_b) < 0.05:
            raise ValueError("油品 A 与油品 B 40℃ 粘度相同，无需反求掺混比例")
        if not (lo_v < target_kv40 < hi_v):
            raise ValueError(f"反向求比例时，目标 40℃ 运动粘度（{target_kv40}）必须严格介于 {lo_v} 与 {hi_v} mm²/s 之间")
        vbi_t = _vbi(target_kv40)
        frac_a = (vbi_t - vbi_b) / (vbi_a - vbi_b)
        pct_a = round(frac_a * 100.0, 1)
        pct_b = round(100.0 - pct_a, 1)
        mode = "reverse_target"
        blended_40 = round(target_kv40, 2)
    else:
        pct_a = 50.0 if ratio_a_pct is None else float(ratio_a_pct)
        if not (0.0 < pct_a < 100.0):
            raise ValueError("油品 A 掺混比例须在 0 – 100% 之间（不含端点）")
        pct_b = round(100.0 - pct_a, 1)
        frac_a = pct_a / 100.0
        blended_40 = _inv_vbi(frac_a * vbi_a + (1.0 - frac_a) * vbi_b)
        mode = "forward_blend"

    blended_100 = None
    if kv100_a is not None and kv100_b is not None and kv100_a >= 1.5 and kv100_b >= 1.5:
        blended_100 = _inv_vbi((pct_a / 100.0) * _vbi(kv100_a) + (pct_b / 100.0) * _vbi(kv100_b))

    iso_vg = "不在标准 ISO VG ±10% 区间"
    for vg in (10, 15, 22, 32, 46, 68, 100, 150, 220, 320, 460, 680, 1000):
        if vg * 0.90 <= blended_40 <= vg * 1.10:
            iso_vg = f"ISO VG {vg}（{vg*0.9:.1f}–{vg*1.1:.1f} mm²/s）"
            break

    compat_warning = "仅适用于同基础油大类且同添加剂体系的应急补油或粘度微调；PAG 聚醚严禁混入矿物油/PAO，无灰液压油严禁混入含锌（ZDDP）液压油，车用油与工业油严禁跨类混兑！"
    if chem_a or chem_b:
        cmp_res = check_oil_compatibility(chem_a or "矿物油", chem_b or "矿物油", "liquid")
        compat_warning = f"{cmp_res['verdict']}：{cmp_res['summary']}"

    return {
        "mode": mode,
        "kv40A": round(kv40_a, 2),
        "kv40B": round(kv40_b, 2),
        "ratioAPct": round(pct_a, 1),
        "ratioBPct": round(pct_b, 1),
        "blendedKv40": blended_40,
        "blendedKv100": blended_100,
        "isoVgMatch": iso_vg,
        "compatibilityWarning": compat_warning,
    }


def render_viscosity_blend_markdown(res: dict[str, Any]) -> str:
    mode_lbl = "反向求掺混比例" if res["mode"] == "reverse_target" else "按比例正算混合粘度"
    lines = [
        f"### ASTM D7152 / Refutas 双粘度掺混推算（{mode_lbl}）",
        "",
        f"- **输入油品**：油品 A `40℃ = {res['kv40A']} mm²/s`（占比 **{res['ratioAPct']}%**） ＋ 油品 B `40℃ = {res['kv40B']} mm²/s`（占比 **{res['ratioBPct']}%**）",
        f"- **混合后 40℃ 运动粘度推算值**：**`{res['blendedKv40']} mm²/s`**（{res['isoVgMatch']}）",
    ]
    if res.get("blendedKv100") is not None:
        lines.append(f"- **混合后 100℃ 运动粘度推算值**：**`{res['blendedKv100']} mm²/s`**")
    lines.extend([
        f"- **⚠️ 化学相容红线**：{res['compatibilityWarning']}",
        "",
        f"> {DISCLAIMER}",
    ])
    return "\n".join(lines)


if __name__ == "__main__":
    main()
