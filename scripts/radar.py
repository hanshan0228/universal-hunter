#!/usr/bin/env python3
"""
Universal Hunter - Zero-Key Batch Lead Radar & Config-Driven Hunt Orchestrator
- Parses niches/<niche_id>/config.md using pure stdlib (no PyYAML dependency)
- Fetches Reddit subreddit/search Atom RSS and Hacker News Algolia API without API keys
- Scores buyer intent, deduplicates against interactions, and surfaces top leads
"""

from __future__ import annotations

import html as _html
import json
import os
import re
import sys
import time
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


def _strip_yaml_comment(line: str) -> str:
    in_quote = ""
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch in ('"', "'"):
            if not in_quote:
                in_quote = ch
            elif in_quote == ch:
                in_quote = ""
        elif ch == "#" and not in_quote:
            return line[:idx].rstrip()
    return line.rstrip()


def _unquote(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1]
    return s


def _parse_inline_list(raw: str) -> list[str]:
    inner = raw.strip()[1:-1].strip()
    if not inner:
        return []
    return [_unquote(part) for part in inner.split(",") if _unquote(part)]


def load_niche_config(niche_id: str, base_dir: str | None = None) -> dict[str, Any]:
    """Parse niches/<niche_id>/config.md YAML blocks using pure Python stdlib."""
    clean_niche = (niche_id or "").strip()
    root_dir = base_dir or os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    config_path = os.path.join(root_dir, "niches", clean_niche, "config.md")
    if not clean_niche or not os.path.isfile(config_path):
        return {
            "exists": False,
            "niche_id": clean_niche,
            "config_path": config_path,
            "error": f"Config file not found: {config_path}",
        }

    with open(config_path, encoding="utf-8") as fh:
        raw_md = fh.read()

    yaml_blocks = re.findall(r"```yaml\s*\n(.*?)```", raw_md, re.S)
    scalars: dict[str, Any] = {}
    top_lists: dict[str, list[str]] = {
        "target_subreddits": [],
        "negative_keywords": [],
        "dom_exclusion_signatures": [],
        "topic_terms": [],
    }
    keywords_by_tier: dict[str, list[str]] = {}

    current_top_key = ""
    current_tier_key = ""

    for block in yaml_blocks:
        for raw_line in block.splitlines():
            clean_line = _strip_yaml_comment(raw_line)
            if not clean_line.strip():
                continue
            indent = len(clean_line) - len(clean_line.lstrip(" "))
            stripped = clean_line.strip()

            # List item
            if stripped.startswith("- "):
                item_val = _unquote(stripped[2:].strip())
                if current_top_key == "keywords" and current_tier_key:
                    keywords_by_tier.setdefault(current_tier_key, []).append(item_val)
                elif current_top_key in top_lists:
                    top_lists[current_top_key].append(item_val)
                continue

            # Key-value line
            if ":" in stripped:
                key_part, val_part = stripped.split(":", 1)
                key = key_part.strip()
                val = val_part.strip()

                if indent == 0:
                    current_top_key = key
                    current_tier_key = ""
                    if val.startswith("[") and val.endswith("]"):
                        if key in top_lists:
                            top_lists[key].extend(_parse_inline_list(val))
                    elif val and val not in ("|", ">"):
                        scalars[key] = _unquote(val)
                elif indent > 0 and current_top_key == "keywords":
                    if key.startswith("tier_"):
                        current_tier_key = key
                        if val.startswith("[") and val.endswith("]"):
                            keywords_by_tier.setdefault(key, []).extend(_parse_inline_list(val))
                        else:
                            keywords_by_tier.setdefault(key, [])

    keywords_flat: list[str] = []
    seen_kws: set[str] = set()
    for tier_items in keywords_by_tier.values():
        for kw in tier_items:
            low = kw.lower()
            if kw and low not in seen_kws:
                seen_kws.add(low)
                keywords_flat.append(kw)

    max_daily_raw = scalars.get("max_daily_limit")
    try:
        max_daily_limit = int(max_daily_raw) if max_daily_raw is not None else None
    except (ValueError, TypeError):
        max_daily_limit = None

    return {
        "exists": True,
        "config_path": config_path,
        "niche_id": scalars.get("niche_id", clean_niche),
        "name": scalars.get("name", clean_niche),
        "target_platform": (scalars.get("target_platform") or "reddit").lower(),
        "target_site": scalars.get("target_site", ""),
        "site_brand": scalars.get("site_brand", ""),
        "routing_mode": scalars.get("routing_mode", "bio_routing"),
        "max_daily_limit": max_daily_limit,
        "target_subreddits": top_lists["target_subreddits"],
        "negative_keywords": top_lists["negative_keywords"],
        "dom_exclusion_signatures": top_lists["dom_exclusion_signatures"],
        "topic_terms": top_lists["topic_terms"],
        "keywords_by_tier": keywords_by_tier,
        "keywords_flat": keywords_flat,
    }


def _fetch_text(url: str, timeout: int = 8, accept: str = "application/atom+xml,application/xml,text/xml,*/*") -> str:
    """Fetch URL content via curl_cffi (if available outside tests) with urllib fallback."""
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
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


def fetch_hackernews(keyword: str, limit: int = 15, days: int = 90) -> list[dict[str, Any]]:
    """Query Hacker News Algolia free public API for recent story / Ask HN discussions."""
    kw = (keyword or "").strip()
    if not kw:
        return []
    query_str = f'"{kw}"' if " " in kw and not kw.startswith('"') else kw
    cutoff = int(time.time()) - max(1, int(days)) * 86400
    params = {
        "query": query_str,
        "tags": "(story,ask_hn)",
        "numericFilters": f"created_at_i>{cutoff}",
        "hitsPerPage": max(1, min(int(limit), 30)),
    }
    url = f"https://hn.algolia.com/api/v1/search_by_date?{urllib.parse.urlencode(params)}"
    raw_json = _fetch_text(url, accept="application/json,*/*")
    data = json.loads(raw_json)
    results: list[dict[str, Any]] = []
    for hit in data.get("hits", []):
        obj_id = str(hit.get("objectID") or "").strip()
        title = (hit.get("title") or "").strip()
        if not obj_id or not title:
            continue
        hn_url = f"https://news.ycombinator.com/item?id={obj_id}"
        snippet = _strip_html(hit.get("story_text") or "")[:500]
        results.append({
            "title": title,
            "url": hn_url,
            "author": (hit.get("author") or "").strip(),
            "snippet": snippet,
            "subreddit": "hackernews",
            "published": (hit.get("created_at") or "").strip(),
            "points": int(hit.get("points") or 0),
            "num_comments": int(hit.get("num_comments") or 0),
            "platform": "hackernews",
        })
        if len(results) >= limit:
            break
    return results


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
    include_hn: bool = False,
    required_terms: list[str] | None = None,
) -> dict[str, Any]:
    """
    Batch scan subreddits, keyword search RSS, and optionally Hacker News Algolia,
    score commercial buyer intent, deduplicate against replied interactions,
    and persist to SQLite leads table when niche is given.
    """
    sub_list = [s.strip() for s in (subreddits or []) if s and s.strip()]
    kw_list = [k.strip() for k in (keywords or []) if k and k.strip()]

    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    errors: list[str] = []
    is_test = getattr(urllib.request.urlopen, "__module__", "") == "unittest.mock" or os.getenv("TESTING") == "1"

    for idx, sub in enumerate(sub_list):
        if idx > 0 and not is_test:
            time.sleep(0.9)
        try:
            for item in fetch_reddit_rss(sub, limit=max(limit, 20)):
                u = item["url"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    candidates.append(item)
        except Exception as exc:
            errors.append(f"subreddit:{sub}:{exc}")

    for idx, kw in enumerate(kw_list):
        if (idx > 0 or sub_list) and not is_test:
            time.sleep(0.9)
        try:
            for item in fetch_reddit_search_rss(kw, limit=max(limit, 20)):
                u = item["url"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    item["matched_keyword"] = kw
                    candidates.append(item)
        except Exception as exc:
            errors.append(f"keyword:{kw}:{exc}")

        if include_hn:
            try:
                for item in fetch_hackernews(kw, limit=max(limit, 15)):
                    u = item["url"]
                    if u not in seen_urls:
                        seen_urls.add(u)
                        item["matched_keyword"] = kw
                        candidates.append(item)
            except Exception as exc:
                errors.append(f"hackernews:{kw}:{exc}")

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
            platform=item.get("platform", "reddit"),
            threshold=min_score,
            required_terms=required_terms,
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


def _select_unused_keywords(niche_id: str, keywords_flat: list[str], max_keywords: int = 3) -> list[str]:
    if not keywords_flat or max_keywords <= 0:
        return []
    try:
        from scripts import db as hunter_db
    except ImportError:
        import db as hunter_db

    hunter_db.init_db()
    conn = hunter_db.get_db()
    try:
        rows = conn.execute(
            "SELECT DISTINCT LOWER(keyword) AS kw FROM keyword_logs WHERE niche = ? AND timestamp >= datetime('now', '-24 hours')",
            (niche_id,),
        ).fetchall()
        used = {r["kw"] for r in rows if r["kw"]}
    finally:
        conn.close()

    picked = [kw for kw in keywords_flat if kw.lower() not in used][:max_keywords]
    return picked or keywords_flat[:max_keywords]


def run_hunt(
    niche_id: str,
    max_keywords: int = 3,
    limit: int = 10,
    include_barnacle: bool = True,
    include_hn: bool = True,
) -> dict[str, Any]:
    """
    Config-driven one-shot lead hunt pipeline:
    load config.md -> check rate limit -> pick unused keywords -> Reddit RSS + HN radar -> Barnacle SEO -> top leads.
    """
    cfg = load_niche_config(niche_id)
    if not cfg.get("exists"):
        return cfg

    try:
        from scripts import db as hunter_db
    except ImportError:
        import db as hunter_db

    hunter_db.init_db()
    rate_status = hunter_db.check_rate_limit(
        niche=niche_id,
        platform=cfg["target_platform"],
        daily_limit=cfg.get("max_daily_limit"),
        emit=False,
    )

    picked_kws = _select_unused_keywords(niche_id, cfg["keywords_flat"], max_keywords=max_keywords)
    radar_res = scan_reddit_leads(
        subreddits=cfg["target_subreddits"],
        keywords=picked_kws,
        negative_keywords=cfg["negative_keywords"],
        limit=max(limit, 15),
        min_score=60,
        niche=niche_id,
        include_hn=include_hn,
        required_terms=cfg.get("topic_terms") or None,
    )

    barnacle_res: dict[str, Any] | None = None
    errors = list(radar_res.get("errors", []))
    if include_barnacle and picked_kws:
        try:
            try:
                from scripts.barnacle import hunt_barnacle
            except ImportError:
                from barnacle import hunt_barnacle
            barnacle_res = hunt_barnacle(picked_kws[0], niche=niche_id, max_results=min(limit, 8))
        except Exception as exc:
            errors.append(f"barnacle:{exc}")

    top_queue = hunter_db.list_leads(niche_id, status="new", limit=limit, emit=False)

    return {
        "niche": niche_id,
        "platform": cfg["target_platform"],
        "routing_mode": cfg["routing_mode"],
        "rate_limit": rate_status,
        "keywords_used": picked_kws,
        "subreddits_scanned": cfg["target_subreddits"],
        "radar_summary": {
            "scanned_count": radar_res["scanned_count"],
            "qualified_count": radar_res["qualified_count"],
            "rejected_count": radar_res["rejected_count"],
            "saved_to_db": radar_res["saved_to_db"],
        },
        "barnacle_summary": {
            "keyword": picked_kws[0] if picked_kws else "",
            "found_count": barnacle_res["found_count"],
            "qualified_count": barnacle_res["qualified_count"],
            "saved_to_db": barnacle_res["saved_to_db"],
        } if barnacle_res else None,
        "errors": errors,
        "top_leads": top_queue["leads"],
    }


if __name__ == "__main__":
    niche_arg = sys.argv[1] if len(sys.argv) >= 2 else "default"
    subs_arg = [s.strip() for s in sys.argv[2].split(",") if s.strip()] if len(sys.argv) >= 3 else []
    kws_arg = [k.strip() for k in sys.argv[3].split(",") if k.strip()] if len(sys.argv) >= 4 else []
    lim_arg = int(sys.argv[4]) if len(sys.argv) >= 5 else 15
    print(json.dumps(scan_reddit_leads(subs_arg, kws_arg, limit=lim_arg, niche=niche_arg), ensure_ascii=False, indent=2))
