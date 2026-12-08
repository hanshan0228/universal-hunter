#!/usr/bin/env python3
"""
Universal Hunter - Zero-Key Batch Lead Radar
Fetches Reddit subreddit feeds and search Atom RSS without API keys or OAuth,
filters out noise/self-promo via intent_filter, deduplicates against interactions,
and optionally saves high-intent leads into SQLite.
"""

from __future__ import annotations

import html as _html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

try:
    from scripts.intent_filter import score_post
except ImportError:
    from intent_filter import score_post

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _fetch_text(url: str, timeout: int = 8) -> str:
    """Fetch URL content via curl_cffi (if available outside tests) with urllib fallback."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/atom+xml,application/xml,text/xml,*/*"}
    is_mocked = getattr(urllib.request.urlopen, "__module__", "") == "unittest.mock"

    if not is_mocked and os.getenv("TESTING") != "1":
        try:
            from curl_cffi import requests as cffi_requests

            resp = cffi_requests.get(url, headers=headers, impersonate="chrome131", timeout=timeout)
            if resp.status_code == 200 and resp.text:
                return resp.text
        except Exception:
            pass

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if getattr(resp, "status", 200) != 200:
            raise RuntimeError(f"HTTP {resp.status} for {url}")
        raw = resp.read()
        return raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else str(raw)


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = _html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"\s+", " ", text).strip()


def parse_atom_entries(xml_text: str, limit: int = 20, default_subreddit: str = "") -> list[dict[str, Any]]:
    """Parse Atom XML (Reddit RSS / Search RSS) into normalized lead candidate dicts."""
    if not xml_text or not xml_text.strip():
        return []

    root = ET.fromstring(xml_text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)
    if not entries:
        entries = root.findall("entry")

    results: list[dict[str, Any]] = []
    for entry in entries:
        t_el = entry.find("atom:title", ns)
        if t_el is None:
            t_el = entry.find("title")
        title = (t_el.text or "").strip() if t_el is not None else ""

        link_el = entry.find("atom:link", ns)
        if link_el is None:
            link_el = entry.find("link")
        href = (link_el.get("href") or "").strip() if link_el is not None else ""

        if not title or not href:
            continue

        author_el = entry.find("atom:author/atom:name", ns)
        if author_el is None:
            author_el = entry.find("author/name")
        author = (author_el.text or "").strip().lstrip("/u/") if author_el is not None else ""

        content_el = entry.find("atom:content", ns)
        if content_el is None:
            content_el = entry.find("content")
        snippet = _strip_html((content_el.text or "") if content_el is not None else "")[:500]

        upd_el = entry.find("atom:updated", ns)
        if upd_el is None:
            upd_el = entry.find("updated")
        published = (upd_el.text or "").strip() if upd_el is not None else ""

        sub = default_subreddit
        m_sub = re.search(r"/r/([^/]+)/", href, re.I)
        if m_sub:
            sub = m_sub.group(1)

        results.append({
            "title": title,
            "url": href.split("?")[0].split("#")[0].rstrip("/"),
            "author": author,
            "snippet": snippet,
            "subreddit": sub,
            "published": published,
            "platform": "reddit",
        })
        if len(results) >= limit:
            break

    return results


def fetch_reddit_rss(subreddit: str, limit: int = 20) -> list[dict[str, Any]]:
    sub_clean = re.sub(r"^/?r/", "", (subreddit or "").strip(), flags=re.I).strip("/")
    if not sub_clean:
        return []
    url = f"https://www.reddit.com/r/{urllib.parse.quote(sub_clean)}/new.rss?limit={max(1, min(limit, 50))}"
    xml_text = _fetch_text(url)
    return parse_atom_entries(xml_text, limit=limit, default_subreddit=sub_clean)


def fetch_reddit_search_rss(keyword: str, limit: int = 20, sort: str = "new", time_filter: str = "") -> list[dict[str, Any]]:
    kw = (keyword or "").strip()
    if not kw:
        return []
    params = {"q": kw, "sort": sort}
    if time_filter:
        params["t"] = time_filter
    url = f"https://www.reddit.com/search.rss?{urllib.parse.urlencode(params)}"
    xml_text = _fetch_text(url)
    return parse_atom_entries(xml_text, limit=limit)


def _get_replied_urls(niche: str | None) -> set[str]:
    if not niche:
        return set()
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
        return {hunter_db.clean_url_str(r["url"]) for r in rows if r["url"]}
    finally:
        conn.close()


def _save_leads_to_db(niche: str, leads: list[dict[str, Any]], source: str = "radar") -> int:
    try:
        from scripts import db as hunter_db
    except ImportError:
        import db as hunter_db

    saved = 0
    for item in leads:
        res = hunter_db.upsert_lead(
            niche=niche,
            source=source,
            platform=item.get("platform", "reddit"),
            url=item["url"],
            title=item.get("title", ""),
            snippet=item.get("snippet", ""),
            author=item.get("author", ""),
            intent_score=item.get("intent_score", 0),
            intent_type=item.get("intent_type", ""),
            opportunity_score=item.get("opportunity_score", item.get("intent_score", 0)),
            recommended_mode=item.get("recommended_mode", "bio_routing"),
            emit=False,
        )
        if res.get("saved"):
            saved += 1
    return saved


def scan_reddit_leads(
    subreddits: list[str] | None = None,
    keywords: list[str] | None = None,
    negative_keywords: list[str] | None = None,
    limit: int = 15,
    min_score: int = 60,
    niche: str | None = None,
) -> dict[str, Any]:
    """
    Batch scan subreddits and keywords via public RSS, score commercial buyer intent,
    deduplicate against existing replied interactions, and optionally persist to leads table.
    """
    sub_list = [s.strip() for s in (subreddits or []) if s and s.strip()]
    kw_list = [k.strip() for k in (keywords or []) if k and k.strip()]

    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    errors: list[str] = []

    for sub in sub_list:
        try:
            for item in fetch_reddit_rss(sub, limit=max(limit, 20)):
                u = item["url"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    candidates.append(item)
        except Exception as exc:
            errors.append(f"subreddit:{sub}:{exc}")

    for kw in kw_list:
        try:
            for item in fetch_reddit_search_rss(kw, limit=max(limit, 20)):
                u = item["url"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    item["matched_keyword"] = kw
                    candidates.append(item)
        except Exception as exc:
            errors.append(f"keyword:{kw}:{exc}")

    replied_urls = _get_replied_urls(niche)
    qualified_leads: list[dict[str, Any]] = []
    rejected_count = 0

    for item in candidates:
        if item["url"] in replied_urls:
            rejected_count += 1
            continue
        verdict = score_post(
            title=item.get("title", ""),
            body=item.get("snippet", ""),
            negative_keywords=negative_keywords,
            platform="reddit",
            threshold=min_score,
        )
        if not verdict["qualified"]:
            rejected_count += 1
            continue
        enriched = {
            **item,
            "intent_score": verdict["intent_score"],
            "intent_type": verdict["intent_type"],
            "signals": verdict["signals"],
            "recommended_mode": verdict["recommended_mode"],
            "opportunity_score": verdict["intent_score"],
        }
        qualified_leads.append(enriched)

    qualified_leads.sort(key=lambda x: x["intent_score"], reverse=True)
    top_leads = qualified_leads[: max(1, limit)]

    saved_count = _save_leads_to_db(niche, top_leads, source="radar") if niche and top_leads else 0

    return {
        "niche": niche or "default",
        "scanned_count": len(candidates),
        "qualified_count": len(top_leads),
        "rejected_count": rejected_count,
        "saved_to_db": saved_count,
        "errors": errors,
        "leads": top_leads,
    }


if __name__ == "__main__":
    niche_arg = sys.argv[1] if len(sys.argv) >= 2 else "default"
    subs_arg = [s.strip() for s in sys.argv[2].split(",") if s.strip()] if len(sys.argv) >= 3 else []
    kws_arg = [k.strip() for k in sys.argv[3].split(",") if k.strip()] if len(sys.argv) >= 4 else []
    lim_arg = int(sys.argv[4]) if len(sys.argv) >= 5 else 15
    print(json.dumps(scan_reddit_leads(subs_arg, kws_arg, limit=lim_arg, niche=niche_arg), ensure_ascii=False, indent=2))
