#!/usr/bin/env python3
"""
Universal Hunter - Barnacle SEO Engine (藤壶 SEO)
Surfaces high-ranking organic discussion threads (Google / Yahoo SERP + Reddit Top RSS fallback),
inspects lock/archive health without bypassing access controls, scores opportunity,
and persists high-value evergreen targets into SQLite leads table.
"""

from __future__ import annotations

import html as _html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from typing import Any

try:
    from scripts.intent_filter import score_post
    from scripts.radar import fetch_reddit_search_rss
except ImportError:
    from intent_filter import score_post
    from radar import fetch_reddit_search_rss

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def clean_reddit_url(url: str) -> str:
    """Normalize Reddit URLs to canonical https://www.reddit.com/r/{sub}/comments/{id}/{slug} format."""
    if not url:
        return ""
    raw = url.strip()
    m = re.search(
        r"(?:https?://)?(?:www\.|old\.|np\.)?reddit\.com(/r/[^/]+/comments/[a-z0-9]+(?:/[^/?#&]+)?)",
        raw,
        re.I,
    )
    if m:
        return f"https://www.reddit.com{m.group(1).rstrip('/')}"
    m_short = re.search(r"(?:https?://)?redd\.it/([a-z0-9]+)", raw, re.I)
    if m_short:
        return f"https://www.reddit.com/comments/{m_short.group(1)}"
    m_comm = re.search(r"(?:https?://)?(?:www\.|old\.)?reddit\.com/comments/([a-z0-9]+)", raw, re.I)
    if m_comm:
        return f"https://www.reddit.com/comments/{m_comm.group(1)}"
    return raw.split("?")[0].split("#")[0].rstrip("/")


def _http_get(url: str, timeout: int = 8) -> tuple[int, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/json,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    is_mocked = getattr(urllib.request.urlopen, "__module__", "") == "unittest.mock"

    if not is_mocked and os.getenv("TESTING") != "1":
        try:
            from curl_cffi import requests as cffi_requests

            resp = cffi_requests.get(url, headers=headers, impersonate="chrome131", timeout=timeout)
            return resp.status_code, resp.text or ""
        except Exception:
            pass

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        raw = resp.read()
        body = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else str(raw)
        return status, body


def _parse_google_serp_html(html_text: str, keyword: str, max_results: int = 10) -> list[dict[str, Any]]:
    if not html_text:
        return []
    if any(blk in html_text.lower() for blk in ("unusual traffic", "/sorry/", "recaptcha")):
        return []

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    rank = 1
    for m in re.finditer(r'<a[^>]+href="([^">]+)"[^>]*>(.*?)</a>', html_text, re.I | re.S):
        raw_href = m.group(1)
        inner_html = m.group(2) or ""
        if "/url?q=" in raw_href:
            m_url = re.search(r"/url\?q=([^&]+)", raw_href)
            if m_url:
                raw_href = urllib.parse.unquote(m_url.group(1))
        if "reddit.com/r/" not in raw_href or "/comments/" not in raw_href:
            continue
        canon_url = clean_reddit_url(raw_href)
        if not canon_url or canon_url in seen:
            continue
        seen.add(canon_url)

        m_h3 = re.search(r"<h3[^>]*>(.*?)</h3>", inner_html, re.I | re.S)
        raw_title = m_h3.group(1) if m_h3 else inner_html
        clean_title = _html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip() or f"Discussion: {keyword}"

        results.append({
            "rank": rank,
            "title": clean_title,
            "url": canon_url,
            "snippet": f"Organic SERP Rank #{rank} for {keyword}",
            "platform": "reddit",
        })
        rank += 1
        if len(results) >= max_results:
            break
    return results


def _parse_yahoo_serp_html(html_text: str, keyword: str, max_results: int = 10) -> list[dict[str, Any]]:
    if not html_text:
        return []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    rank = 1
    blocks = re.findall(r'<div\s+class="[^"]*algo[^"]*"[^>]*>(.*?)</li>', html_text, re.I | re.S)
    for b in blocks:
        m_url = re.search(r'href="[^"]*/RU=([^/]+)/', b)
        if not m_url:
            continue
        raw_target = urllib.parse.unquote(m_url.group(1))
        if "reddit.com/r/" not in raw_target or "/comments/" not in raw_target:
            continue
        canon_url = clean_reddit_url(raw_target)
        if not canon_url or canon_url in seen:
            continue
        seen.add(canon_url)

        m_title = re.search(r"<h3[^>]*>(.*?)</h3>", b, re.I | re.S)
        clean_title = _html.unescape(re.sub(r"<[^>]+>", "", m_title.group(1))).strip() if m_title else ""
        clean_title = re.sub(r"^Reddit\s*https?://\S+\s*", "", clean_title, flags=re.I).strip()
        if not clean_title or len(clean_title) < 5:
            clean_title = canon_url.split("/")[-1].replace("_", " ").replace("-", " ").title()

        m_snip = re.search(r'<div\s+class="[^"]*compText[^"]*"[^>]*>(.*?)</div>', b, re.I | re.S)
        clean_snip = _html.unescape(re.sub(r"<[^>]+>", "", m_snip.group(1))).strip() if m_snip else f"SERP Rank #{rank}"

        results.append({
            "rank": rank,
            "title": clean_title,
            "url": canon_url,
            "snippet": clean_snip[:280],
            "platform": "reddit",
        })
        rank += 1
        if len(results) >= max_results:
            break
    return results


def search_serp_discussions(keyword: str, max_results: int = 10) -> list[dict[str, Any]]:
    """
    Discover high-ranking Reddit discussion threads for a keyword.
    Tries Google Search -> Yahoo SERP -> Reddit Top Yearly Search RSS fallback.
    """
    clean_kw = re.sub(r"\bsite:reddit\.com\b", "", keyword or "", flags=re.I).strip()
    clean_kw = re.sub(r"\s+", " ", clean_kw).strip()
    if not clean_kw:
        return []

    try:
        g_url = f"https://www.google.com/search?q={urllib.parse.quote(f'{clean_kw} site:reddit.com')}&num={max_results * 2}&hl=en&gl=us"
        status, body = _http_get(g_url, timeout=7)
        if status == 200:
            parsed = _parse_google_serp_html(body, clean_kw, max_results=max_results)
            if parsed:
                return parsed
    except Exception:
        pass

    try:
        y_url = f"https://search.yahoo.com/search?p={urllib.parse.quote(f'{clean_kw} site:reddit.com')}&n={max_results * 2}&ei=UTF-8"
        status, body = _http_get(y_url, timeout=8)
        if status == 200:
            parsed = _parse_yahoo_serp_html(body, clean_kw, max_results=max_results)
            if parsed:
                return parsed
    except Exception:
        pass

    try:
        rss_items = fetch_reddit_search_rss(clean_kw, limit=max_results, sort="top", time_filter="year")
        return [
            {
                "rank": idx + 1,
                "title": item["title"],
                "url": clean_reddit_url(item["url"]),
                "snippet": item.get("snippet", ""),
                "platform": "reddit",
            }
            for idx, item in enumerate(rss_items)
            if "/comments/" in item.get("url", "")
        ]
    except Exception:
        return []


def inspect_thread_health(url: str) -> dict[str, Any]:
    """Check whether a Reddit thread is active, locked, or archived via public JSON endpoint."""
    canon = clean_reddit_url(url)
    res = {
        "canonical_url": canon,
        "status": "ACTIVE",
        "is_archived": False,
        "is_locked": False,
        "num_comments": 0,
        "score": 0,
    }
    if not canon:
        res["status"] = "INVALID"
        return res

    json_url = f"https://old.reddit.com{urllib.parse.urlparse(canon).path.rstrip('/')}.json"
    try:
        status, body = _http_get(json_url, timeout=8)
        if status != 200:
            res["status"] = f"UNVERIFIED_HTTP_{status}"
            return res
        payload = json.loads(body)
        post_data = payload[0]["data"]["children"][0]["data"]
        is_archived = bool(post_data.get("archived", False))
        is_locked = bool(post_data.get("locked", False))
        res.update({
            "is_archived": is_archived,
            "is_locked": is_locked,
            "num_comments": int(post_data.get("num_comments", 0) or 0),
            "score": int(post_data.get("score", 0) or 0),
            "status": "LOCKED" if is_locked else ("ARCHIVED" if is_archived else "ACTIVE"),
        })
    except Exception:
        res["status"] = "UNVERIFIED"
    return res


def hunt_barnacle(
    keyword: str,
    niche: str | None = None,
    max_results: int = 10,
    check_health: bool = True,
) -> dict[str, Any]:
    """
    Find top SERP discussion threads, filter locked/archived/already-replied posts,
    compute opportunity_score, and persist into SQLite leads table when niche is given.
    """
    raw_hits = search_serp_discussions(keyword, max_results=max_results)

    replied_urls: set[str] = set()
    hunter_db = None
    if niche:
        try:
            from scripts import db as hunter_db
        except ImportError:
            import db as hunter_db
        hunter_db.init_db()
        conn = hunter_db.get_db()
        try:
            rows = conn.execute(
                "SELECT url FROM interactions WHERE niche = ? AND action = 'reply'",
                (niche,),
            ).fetchall()
            replied_urls = {hunter_db.clean_url_str(r["url"]) for r in rows if r["url"]}
        finally:
            conn.close()

    targets: list[dict[str, Any]] = []
    skipped = 0

    for item in raw_hits:
        canon = clean_reddit_url(item["url"])
        if not canon or canon in replied_urls:
            skipped += 1
            continue

        health = inspect_thread_health(canon) if check_health else {"status": "UNCHECKED", "is_archived": False, "is_locked": False}
        if health.get("is_archived") or health.get("is_locked"):
            skipped += 1
            continue

        verdict = score_post(item.get("title", ""), item.get("snippet", ""), platform="reddit", threshold=40)
        rank_bonus = max(0, 50 - (int(item.get("rank", 10)) - 1) * 5)
        health_bonus = 15 if health.get("status") == "ACTIVE" else 0
        opp_score = min(100, int(round(rank_bonus + verdict["intent_score"] * 0.45 + health_bonus)))

        targets.append({
            "rank": item.get("rank", 0),
            "title": item.get("title", ""),
            "url": canon,
            "snippet": item.get("snippet", ""),
            "platform": "reddit",
            "health_status": health.get("status", "UNCHECKED"),
            "intent_score": verdict["intent_score"],
            "intent_type": verdict["intent_type"],
            "opportunity_score": opp_score,
            "recommended_mode": verdict["recommended_mode"],
        })

    targets.sort(key=lambda x: x["opportunity_score"], reverse=True)
    saved_count = 0
    if niche and hunter_db is not None:
        for t in targets:
            res = hunter_db.upsert_lead(
                niche=niche,
                source="barnacle",
                platform="reddit",
                url=t["url"],
                title=t["title"],
                snippet=t["snippet"],
                author="",
                intent_score=t["intent_score"],
                intent_type=t["intent_type"],
                opportunity_score=t["opportunity_score"],
                recommended_mode=t["recommended_mode"],
                emit=False,
            )
            if res.get("saved"):
                saved_count += 1

    return {
        "keyword": keyword,
        "niche": niche or "default",
        "found_count": len(raw_hits),
        "qualified_count": len(targets),
        "skipped_count": skipped,
        "saved_to_db": saved_count,
        "targets": targets,
    }


if __name__ == "__main__":
    kw_arg = sys.argv[1] if len(sys.argv) >= 2 else ""
    niche_arg = sys.argv[2] if len(sys.argv) >= 3 else None
    lim_arg = int(sys.argv[3]) if len(sys.argv) >= 4 else 10
    print(json.dumps(hunt_barnacle(kw_arg, niche=niche_arg, max_results=lim_arg), ensure_ascii=False, indent=2))
