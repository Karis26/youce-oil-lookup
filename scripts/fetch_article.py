#!/usr/bin/env python3
"""Pluggable 3-tier full-article text fetcher for Youce Industry Radar (SSRF-hardened).

Tier 1: Lightweight HTTP (`requests` + BeautifulSoup main-content extraction, safe hop-by-hop redirect check)
Tier 2: Local Headless Browser (`--headless=new --dump-dom`), auto-detecting:
        YOUCE_BROWSER_BIN -> Microsoft Edge -> Ego -> Google Chrome -> Linux Chromium
Tier 3: Honest fallback (returns empty body + reason when paywalled / CAPTCHA-gated;
        never bypasses paywalls or CAPTCHAs).
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FULLTEXT_CACHE_FILE = PROJECT_ROOT / "warehouse" / "radar" / "fulltext_cache.json"

MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB cap against memory exhaustion
MAX_REDIRECTS = 5
ALLOWED_PORTS = {80, 443}
BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
    "100.100.100.200",
}

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

BLOCKED_CUES = re.compile(
    r"captcha|cloudflare|just\s+a\s+moment|attention\s+required|verify\s+you\s+are\s+human|"
    r"subscribe\s+to\s+read|sign\s+in\s+to\s+continue|access\s+denied|403\s+forbidden|enable\s+javascript\s+and\s+cookies",
    re.I,
)

BROWSER_CANDIDATES = [
    os.environ.get("YOUCE_BROWSER_BIN", ""),
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Ego.app/Contents/MacOS/Ego",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("microsoft-edge") or "",
    shutil.which("msedge") or "",
    shutil.which("ego") or "",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]


def _is_non_public_ip(ip_str: str) -> bool:
    """Return True if an IPv4/IPv6 address is loopback, private, link-local, multicast, or reserved."""
    try:
        addr = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return True
    if addr.version == 6 and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    )


def validate_public_http_url(url: str, *, resolve_dns: bool = True) -> tuple[bool, str]:
    """Strict SSRF guard: allow only public http(s) URLs on port 80/443 resolving solely to global IPs."""
    raw = (url or "").strip()
    if not raw or len(raw) > 2048 or any(ch in raw for ch in ("\r", "\n", "\x00")):
        return False, "invalid_url"
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False, "invalid_scheme"
    if parsed.username or parsed.password:
        return False, "userinfo_disallowed"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in BLOCKED_HOSTNAMES or host.endswith((".local", ".internal", ".localhost")):
        return False, "blocked_host"
    if parsed.port is not None and parsed.port not in ALLOWED_PORTS:
        return False, "blocked_port"
    # Direct IP literal check (only when host is an IP literal; domain names proceed to DNS check)
    is_ip_literal = False
    try:
        ipaddress.ip_address(host.split("%", 1)[0])
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False
    if is_ip_literal:
        if _is_non_public_ip(host):
            return False, "blocked_private_ip"
        return True, "ok"
    if not resolve_dns:
        return True, "ok"
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        return False, "dns_failed"
    if not infos:
        return False, "dns_empty"
    for info in infos:
        sockaddr = info[4]
        ip_str = sockaddr[0] if sockaddr else ""
        if _is_non_public_ip(ip_str):
            return False, "blocked_resolved_private_ip"
    return True, "ok"


def detect_headless_browser() -> tuple[str, str]:
    """Return (binary_path, label) for the first available local browser binary."""
    for cand in BROWSER_CANDIDATES:
        if cand and Path(cand).exists():
            low = cand.lower()
            if "edge" in low:
                return cand, "Microsoft Edge (headless)"
            if "ego" in low:
                return cand, "Ego Browser (headless)"
            if "chrome" in low or "chromium" in low:
                return cand, "Chrome/Chromium (headless)"
            return cand, Path(cand).name
    return "", ""


def extract_clean_article_text(html_str: str) -> str:
    """Extract clean main article prose from raw HTML, stripping nav/footer/scripts/ads."""
    if not html_str or len(html_str) < 200:
        return ""
    soup = BeautifulSoup(html_str, "lxml")
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "header", "footer", "nav", "aside", "form", "button"]):
        tag.decompose()
    for sel in (
        ".sidebar", ".related", ".comments", ".comment-list", ".share", ".social",
        ".newsletter", ".cookie", ".modal", ".popup", ".advertisement", ".ad-box", ".breadcrumb",
    ):
        for el in soup.select(sel):
            el.decompose()

    candidates = []
    for sel in (
        "article",
        "[itemprop='articleBody']",
        ".entry-content",
        ".post-content",
        ".article-content",
        ".article-body",
        ".td-post-content",
        ".news-content",
        ".content-article",
        "main",
    ):
        for node in soup.select(sel):
            paras = [re.sub(r"\s+", " ", p.get_text(" ", strip=True)) for p in node.find_all(["p", "h2", "h3", "li"])]
            paras = [p for p in paras if len(p) >= 24]
            joined = "\n".join(dict.fromkeys(paras))
            if len(joined) >= 220:
                candidates.append(joined)

    if candidates:
        best = max(candidates, key=len)
    else:
        paras = [re.sub(r"\s+", " ", p.get_text(" ", strip=True)) for p in soup.find_all("p")]
        paras = [p for p in paras if len(p) >= 28]
        best = "\n".join(dict.fromkeys(paras))

    best = re.sub(r"\n{3,}", "\n\n", best).strip()
    return best[:6000]


def fetch_via_http(url: str, timeout: int = 12) -> tuple[str, str]:
    """Tier 1 fast HTTP fetch with SSRF validation on every redirect hop and 5 MB body cap."""
    cur_url = url
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    try:
        for _ in range(MAX_REDIRECTS + 1):
            ok, reason = validate_public_http_url(cur_url)
            if not ok:
                return "", f"ssrf_blocked:{reason}"
            with requests.get(
                cur_url,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            ) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("Location") or ""
                    if not loc:
                        return "", f"http_{resp.status_code}"
                    cur_url = urljoin(cur_url, loc)
                    continue
                if resp.status_code >= 400:
                    return "", f"http_{resp.status_code}"
                chunks = []
                total = 0
                for chunk in resp.iter_content(chunk_size=32768):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_RESPONSE_BYTES:
                        return "", "body_too_large"
                    chunks.append(chunk)
                raw_bytes = b"".join(chunks)
                enc = resp.encoding or "utf-8"
                try:
                    raw = raw_bytes.decode(enc, errors="replace")
                except LookupError:
                    raw = raw_bytes.decode("utf-8", errors="replace")
                if BLOCKED_CUES.search(raw[:4000]) and len(raw) < 18000:
                    return "", "blocked_or_js_gate"
                text = extract_clean_article_text(raw)
                if len(text) >= 260:
                    return text, "ok_http"
                return text, "short_http"
        return "", "too_many_redirects"
    except Exception as exc:
        return "", f"http_err:{type(exc).__name__}"


def fetch_via_headless_browser(url: str, timeout: int = 18) -> tuple[str, str, str]:
    """Tier 2 local headless browser dump-dom (Edge / Ego / Chrome / Chromium).
    Never bypasses CAPTCHAs or paywalls and strictly blocks non-public URLs.
    """
    ok, reason = validate_public_http_url(url)
    if not ok:
        return "", f"ssrf_blocked:{reason}", ""
    bin_path, label = detect_headless_browser()
    if not bin_path:
        return "", "no_browser", ""
    cmd = [
        bin_path,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--virtual-time-budget=5000",
        "--dump-dom",
        "--",
        url,
    ]
    if os.name == "posix" and os.geteuid() == 0:
        cmd.insert(2, "--no-sandbox")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        raw = (proc.stdout or "")[:MAX_RESPONSE_BYTES]
        if BLOCKED_CUES.search(raw[:4000]) and len(raw) < 20000:
            return "", "blocked_or_paywall", label
        text = extract_clean_article_text(raw)
        if len(text) >= 260:
            return text, "ok_browser", label
        return text, "short_browser", label
    except subprocess.TimeoutExpired:
        return "", "browser_timeout", label
    except Exception as exc:
        return "", f"browser_err:{type(exc).__name__}", label


def load_cache() -> dict[str, Any]:
    if FULLTEXT_CACHE_FILE.exists():
        try:
            return json.loads(FULLTEXT_CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(cache: dict[str, Any]) -> None:
    FULLTEXT_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    FULLTEXT_CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch_article(url: str, *, use_browser_fallback: bool = True, cache: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch full article text cleanly with SSRF guard + Tier 1 -> Tier 2 -> Tier 3 fallback & caching."""
    url = (url or "").strip()
    ok, reason = validate_public_http_url(url)
    if not ok:
        return {"url": url, "ok": False, "method": "none", "status": f"ssrf_blocked:{reason}", "text": ""}

    key = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    if cache is not None and key in cache:
        return cache[key]

    text, status = fetch_via_http(url)
    method = "http"
    browser_used = ""

    if len(text) < 260 and use_browser_fallback and status not in ("http_404",) and not status.startswith("ssrf_blocked"):
        b_text, b_status, b_label = fetch_via_headless_browser(url)
        if len(b_text) > len(text):
            text = b_text
            status = b_status
            method = f"browser:{b_label}"
            browser_used = b_label
        elif b_status == "blocked_or_paywall":
            status = b_status
            browser_used = b_label

    res = {
        "url": url,
        "ok": len(text) >= 260,
        "method": method,
        "browser": browser_used,
        "status": status,
        "charCount": len(text),
        "text": text,
    }
    if cache is not None:
        cache[key] = res
    return res


if __name__ == "__main__":
    import sys

    bin_p, lbl = detect_headless_browser()
    print(f"Detected local headless browser: {lbl or 'NONE'} ({bin_p or '-'})")
    if len(sys.argv) > 1:
        r = fetch_article(sys.argv[1])
        print(json.dumps({k: v for k, v in r.items() if k != "text"}, ensure_ascii=False, indent=2))
        print("\n--- EXTRACTED PREVIEW (first 500 chars) ---\n" + (r.get("text") or "")[:500])
