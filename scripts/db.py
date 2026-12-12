#!/usr/bin/env python3
"""
Universal Hunter - Multi-Niche Tactical Database & Anti-Ban Engine (v2.0)
Handles:
- Dynamic relative path resolution (no hardcoded directories)
- Multi-niche data isolation (stats, keywords, interactions, and leads queue)
- Code-level Jaccard similarity check to prevent platform NLP clustering bans
- Platform rate limits & hourly cooldown gates
- Rolling link ratio guardian & X consecutive link auto-downgrade
- Account maturity tiering & Subreddit Karma gating
- URL sanitization and duplication prevention
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

DEFAULT_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data', 'history.db'))
DB_PATH = os.environ.get('UNIVERSAL_HUNTER_DB_PATH', DEFAULT_DB_PATH)

HIGH_RISK_COMMERCIAL_SUBS = {
    'tiktokads', 'facebookads', 'dropship', 'dropshipping',
    'shopify', 'affiliate_marketing', 'adops', 'ecommerce', 'ppc'
}

CRITICAL_RISK_COMMERCIAL_SUBS = {
    'tiktokads'
}

PLATFORM_RATE_DEFAULTS = {
    'x': {'daily_limit': 5, 'cooldown_minutes': 60},
    'twitter': {'daily_limit': 5, 'cooldown_minutes': 60},
    'reddit': {'daily_limit': 8, 'cooldown_minutes': 45},
    'forum': {'daily_limit': 15, 'cooldown_minutes': 15},
}


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='interactions'")
        row = cursor.fetchone()
        if row and "UNIQUE(niche, url, action)" not in row['sql']:
            cursor.execute("ALTER TABLE interactions RENAME TO interactions_old")
            cursor.execute('''
                CREATE TABLE interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    niche TEXT NOT NULL DEFAULT 'default',
                    platform TEXT NOT NULL,
                    tier INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reply_snippet TEXT,
                    target_user TEXT,
                    routing_mode TEXT DEFAULT 'bio_routing',
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(niche, url, action)
                )
            ''')
            cursor.execute('''
                INSERT OR IGNORE INTO interactions
                (id, niche, platform, tier, url, action, reply_snippet, target_user, routing_mode, timestamp)
                SELECT id, niche, platform, tier, url, action, reply_snippet, target_user, routing_mode, timestamp
                FROM interactions_old
            ''')
            cursor.execute("DROP TABLE interactions_old")
        elif not row:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    niche TEXT NOT NULL DEFAULT 'default',
                    platform TEXT NOT NULL,
                    tier INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reply_snippet TEXT,
                    target_user TEXT,
                    routing_mode TEXT DEFAULT 'bio_routing',
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(niche, url, action)
                )
            ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS keyword_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                niche TEXT NOT NULL DEFAULT 'default',
                keyword TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                niche TEXT NOT NULL DEFAULT 'default',
                source TEXT NOT NULL DEFAULT 'radar',
                platform TEXT NOT NULL DEFAULT 'reddit',
                url TEXT NOT NULL,
                title TEXT,
                snippet TEXT,
                author TEXT DEFAULT '',
                intent_score INTEGER DEFAULT 0,
                intent_type TEXT DEFAULT '',
                opportunity_score INTEGER DEFAULT 0,
                recommended_mode TEXT DEFAULT 'bio_routing',
                status TEXT NOT NULL DEFAULT 'new',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(niche, url)
            )
        ''')
        conn.commit()
    finally:
        conn.close()


def clean_url_str(url):
    if not url:
        return ""
    raw = url.strip()
    m_hn = re.match(r"^(https?://news\.ycombinator\.com/item)\?([^#]+)", raw, re.I)
    if m_hn:
        m_id = re.search(r"(?:^|&)id=(\d+)", m_hn.group(2))
        if m_id:
            return f"{m_hn.group(1)}?id={m_id.group(1)}"
    return raw.split('?')[0].split('#')[0].rstrip('/')


def stats(niche=None):
    conn = get_db()
    try:
        cursor = conn.cursor()
        where_niche = "WHERE niche = ?" if (niche and niche != 'all') else ""
        params = (niche,) if (niche and niche != 'all') else ()
        where_today = f"{where_niche} {'AND' if where_niche else 'WHERE'} date(timestamp) = date('now')"

        cursor.execute(f"SELECT COUNT(*) as cnt FROM interactions {where_today} AND action = 'reply'", params)
        replies_today = cursor.fetchone()['cnt']

        cursor.execute(f"SELECT COUNT(*) as cnt FROM interactions {where_today} AND action = 'dm'", params)
        dms_today = cursor.fetchone()['cnt']

        cursor.execute(f"SELECT COUNT(*) as cnt FROM interactions {where_niche}", params)
        total_interactions = cursor.fetchone()['cnt']

        cursor.execute(f"SELECT routing_mode, COUNT(*) as cnt FROM interactions {where_niche} GROUP BY routing_mode", params)
        by_routing_mode = {r['routing_mode']: r['cnt'] for r in cursor.fetchall()}

        cursor.execute(f"SELECT COUNT(*) as cnt FROM leads {where_niche} {'AND' if where_niche else 'WHERE'} status = 'new'", params)
        pending_leads = cursor.fetchone()['cnt']

        result = {
            "niche": niche or "all",
            "replies_today": replies_today,
            "dms_today": dms_today,
            "total_interactions": total_interactions,
            "pending_leads": pending_leads,
            "by_routing_mode": by_routing_mode,
            "max_daily_limit": 8,
        }
        print(json.dumps(result))
        return result
    finally:
        conn.close()


def check_keyword(keyword, niche='default'):
    kw = (keyword or "").strip().lower()
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM keyword_logs WHERE LOWER(keyword) = ? AND niche = ? AND timestamp >= datetime('now', '-24 hours')",
            (kw, niche)
        )
        cnt = cursor.fetchone()['cnt']
        result = {"used_last_24h": cnt > 0, "keyword": keyword, "niche": niche}
        print(json.dumps(result))
        return result
    finally:
        conn.close()


def log_keyword(keyword, niche='default'):
    kw = (keyword or "").strip().lower()
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO keyword_logs (keyword, niche) VALUES (?, ?)", (kw, niche))
        conn.commit()
        result = {"logged": True, "keyword": keyword, "niche": niche}
        print(json.dumps(result))
        return result
    finally:
        conn.close()


def check_url(url, niche=None, action='reply'):
    cleaned = clean_url_str(url)
    conn = get_db()
    try:
        cursor = conn.cursor()
        query = "SELECT COUNT(*) as cnt FROM interactions WHERE url = ?"
        params = [cleaned]
        if niche:
            query += " AND niche = ?"
            params.append(niche)
        if action:
            query += " AND action = ?"
            params.append(action)
        cursor.execute(query, params)
        cnt = cursor.fetchone()['cnt']
        result = {"duplicate": cnt > 0, "url": cleaned, "action": action}
        print(json.dumps(result))
        return result
    finally:
        conn.close()


def log_interaction(niche, platform, tier, url, action, reply_snippet, target_user='', routing_mode='bio_routing'):
    cleaned = clean_url_str(url)
    conn = get_db()
    try:
        cursor = conn.cursor()
        try:
            cursor.execute(
                '''INSERT INTO interactions
                   (niche, platform, tier, url, action, reply_snippet, target_user, routing_mode)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                (niche, platform, int(tier), cleaned, action, reply_snippet, target_user, routing_mode)
            )
            if action == 'reply' and cleaned:
                cursor.execute(
                    "UPDATE leads SET status = 'replied' WHERE niche = ? AND url = ?",
                    (niche, cleaned)
                )
            conn.commit()
            print(json.dumps({"logged": True, "url": cleaned, "niche": niche, "routing_mode": routing_mode}))
        except sqlite3.IntegrityError:
            print(json.dumps({"logged": False, "error": "IntegrityError (duplicate URL for this niche)"}))
    finally:
        conn.close()


def tokenize(text):
    if not text:
        return set()
    cjk_chars = re.findall(r'[\u4e00-\u9fff]', text)
    cjk_bigrams = [text[i:i+2] for i in range(len(text)-1) if re.match(r'[\u4e00-\u9fff]{2}', text[i:i+2])]
    words = set(re.findall(r'[a-zA-Z0-9]+', text.lower()))
    return words | set(cjk_bigrams) | set(cjk_chars)


def check_similarity(new_text, niche=None, threshold=0.50):
    new_tokens = tokenize(new_text)
    if not new_tokens or len(new_tokens) < 4:
        print(json.dumps({"allowed": True, "max_similarity": 0.0, "reason": "text too short to cluster"}))
        return

    conn = get_db()
    try:
        cursor = conn.cursor()
        if niche:
            cursor.execute(
                "SELECT reply_snippet FROM interactions WHERE niche = ? AND reply_snippet IS NOT NULL ORDER BY id DESC LIMIT 30",
                (niche,)
            )
        else:
            cursor.execute(
                "SELECT reply_snippet FROM interactions WHERE reply_snippet IS NOT NULL ORDER BY id DESC LIMIT 30"
            )
        rows = cursor.fetchall()
    finally:
        conn.close()

    max_sim = 0.0
    conflicting_snippet = None

    for r in rows:
        prev_text = r['reply_snippet']
        prev_tokens = tokenize(prev_text)
        if not prev_tokens:
            continue
        intersection = len(new_tokens & prev_tokens)
        union = len(new_tokens | prev_tokens)
        sim = intersection / union if union > 0 else 0.0
        if sim > max_sim:
            max_sim = sim
            conflicting_snippet = prev_text

    is_allowed = max_sim < threshold
    result = {
        "allowed": is_allowed,
        "max_similarity": round(max_sim, 3),
        "threshold": threshold
    }
    if not is_allowed and conflicting_snippet:
        result["conflict_preview"] = conflicting_snippet[:80] + "..."
        result["directive"] = "Reject comment. Re-frame from a different angle to prevent platform clustering ban."
    print(json.dumps(result))


def check_karma_gate(karma_str, subreddit):
    try:
        karma = int(karma_str)
    except (ValueError, TypeError):
        karma = 0
    sub_raw = (subreddit or "").lower().strip()
    sub_extracted = re.sub(r'^.*?/?r/', '', sub_raw).split('/')[0].strip()

    if sub_extracted in CRITICAL_RISK_COMMERCIAL_SUBS and karma < 50:
        print(json.dumps({
            "allowed": False,
            "karma": karma,
            "subreddit": subreddit,
            "clean_subreddit": sub_extracted,
            "is_critical": True,
            "reason": f"CRITICAL 极危门禁 (一票否决): Karma ({karma}) < 50。r/{sub_extracted} 存在竞品清场机器人与严厉 AutoMod，新号发帖必被秒删。严禁在此发帖。"
        }))
    elif sub_extracted in HIGH_RISK_COMMERCIAL_SUBS and karma < 50:
        print(json.dumps({
            "allowed": False,
            "karma": karma,
            "subreddit": subreddit,
            "clean_subreddit": sub_extracted,
            "is_critical": False,
            "reason": f"Karma ({karma}) < 50. High risk of AutoMod instant ban in r/{sub_extracted}. Switch to warming mode in general subreddits."
        }))
    else:
        print(json.dumps({
            "allowed": True,
            "karma": karma,
            "subreddit": subreddit,
            "clean_subreddit": sub_extracted
        }))


def check_rate_limit(niche='default', platform='reddit', cooldown_minutes=None, daily_limit=None, emit=True):
    """Enforce daily reply quota and per-platform minimum cooldown interval."""
    plat = (platform or 'reddit').strip().lower()
    defaults = PLATFORM_RATE_DEFAULTS.get(plat, {'daily_limit': 8, 'cooldown_minutes': 45})
    eff_limit = max(1, int(daily_limit)) if daily_limit is not None else defaults['daily_limit']
    eff_cooldown_min = max(0, int(cooldown_minutes)) if cooldown_minutes is not None else defaults['cooldown_minutes']

    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM interactions WHERE niche = ? AND action = 'reply' AND date(timestamp) = date('now')",
            (niche,)
        )
        replies_today = cursor.fetchone()['cnt']

        cursor.execute(
            "SELECT timestamp FROM interactions WHERE niche = ? AND action = 'reply' ORDER BY id DESC LIMIT 1",
            (niche,)
        )
        last_row = cursor.fetchone()
    finally:
        conn.close()

    wait_seconds = 0
    seconds_since_last = None
    if last_row and last_row['timestamp']:
        try:
            last_dt = datetime.strptime(last_row['timestamp'], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            now_dt = datetime.now(timezone.utc)
            seconds_since_last = max(0, int((now_dt - last_dt).total_seconds()))
            cooldown_sec = eff_cooldown_min * 60
            if seconds_since_last < cooldown_sec:
                wait_seconds = cooldown_sec - seconds_since_last
        except ValueError:
            pass

    if replies_today >= eff_limit:
        result = {
            "allowed": False,
            "niche": niche,
            "platform": plat,
            "replies_today": replies_today,
            "daily_limit": eff_limit,
            "wait_seconds": wait_seconds,
            "reason": f"Daily reply limit reached ({replies_today}/{eff_limit}). Switch to Scout-only mode.",
        }
    elif wait_seconds > 0:
        result = {
            "allowed": False,
            "niche": niche,
            "platform": plat,
            "replies_today": replies_today,
            "daily_limit": eff_limit,
            "seconds_since_last": seconds_since_last,
            "cooldown_minutes": eff_cooldown_min,
            "wait_seconds": wait_seconds,
            "reason": f"Cooldown active: wait {wait_seconds}s ({eff_cooldown_min}m interval for {plat}).",
        }
    else:
        result = {
            "allowed": True,
            "niche": niche,
            "platform": plat,
            "replies_today": replies_today,
            "daily_limit": eff_limit,
            "seconds_since_last": seconds_since_last,
            "cooldown_minutes": eff_cooldown_min,
            "wait_seconds": 0,
            "reason": "OK",
        }

    if emit:
        print(json.dumps(result, ensure_ascii=False))
    return result


def downgrade_reply_links(text, site_name=""):
    """Strip URLs into natural brand-search text when rolling link ratio or X consecutive-link guard triggers."""
    if not text:
        return ""
    brand = (site_name or "").strip()

    def _md_sub(m):
        anchor = m.group(1).strip()
        target = brand or anchor
        if anchor.startswith("http") or ("." in anchor and "/" in anchor):
            return f"(search for '{target}' on Google)" if target else ""
        return f"{anchor} (search for '{target}' online)"

    downgraded = re.sub(r'\[([^\]]+)\]\((https?://[^\)]+)\)', _md_sub, text)
    downgraded = re.sub(
        r'https?://[^\s\)]+',
        lambda _m: f"(search for '{brand or 'the tool'}' on Google)",
        downgraded,
    )
    downgraded = re.sub(r'\s{2,}', ' ', downgraded)
    downgraded = re.sub(r'\(\s+', '(', downgraded)
    return downgraded.strip()


def check_rolling_link_ratio(
    niche='default',
    platform='',
    max_ratio=0.20,
    window=10,
    candidate_text='',
    site_name='',
    emit=True,
):
    """
    Guard against >20% link density over recent replies and prevent back-to-back link posts on X.
    Returns downgraded_text + recommended_mode='brand_search' if blocked.
    """
    plat = (platform or '').strip().lower()
    win = max(1, int(window))
    cap = max(0.0, min(1.0, float(max_ratio)))

    conn = get_db()
    try:
        cursor = conn.cursor()
        if plat:
            cursor.execute(
                "SELECT reply_snippet FROM interactions WHERE niche = ? AND platform = ? AND action = 'reply' ORDER BY id DESC LIMIT ?",
                (niche, plat, win)
            )
        else:
            cursor.execute(
                "SELECT reply_snippet FROM interactions WHERE niche = ? AND action = 'reply' ORDER BY id DESC LIMIT ?",
                (niche, win)
            )
        rows = cursor.fetchall()
    finally:
        conn.close()

    total = len(rows)
    link_count = sum(1 for r in rows if re.search(r"https?://", r['reply_snippet'] or ""))
    current_ratio = round(link_count / total, 3) if total > 0 else 0.0
    candidate_has_link = bool(re.search(r"https?://", candidate_text or ""))
    last_has_link = bool(rows and re.search(r"https?://", rows[0]['reply_snippet'] or ""))

    blocked_reason = ""
    if candidate_has_link:
        if plat in ('x', 'twitter') and last_has_link:
            blocked_reason = "X consecutive link guard triggered: previous reply already contained a link."
        else:
            projected = (link_count + 1) / (total + 1)
            if projected > cap:
                blocked_reason = f"Rolling link ratio would exceed {int(cap * 100)}% ({link_count + 1}/{total + 1} = {round(projected * 100, 1)}%)."

    allowed = not bool(blocked_reason)
    result = {
        "allowed": allowed,
        "niche": niche,
        "platform": plat or "all",
        "link_count": link_count,
        "window_total": total,
        "current_ratio": current_ratio,
        "max_ratio": cap,
        "candidate_has_link": candidate_has_link,
        "recommended_mode": "adaptive" if allowed else "brand_search",
        "reason": "OK" if allowed else blocked_reason,
    }
    if not allowed and candidate_text:
        result["downgraded_text"] = downgrade_reply_links(candidate_text, site_name=site_name)
    if emit:
        print(json.dumps(result, ensure_ascii=False))
    return result


def check_maturity(karma_val, emit=True):
    """Classify account maturity tier and max allowed rolling link ratio."""
    try:
        karma = int(karma_val)
    except (ValueError, TypeError):
        karma = 0

    if karma < 10:
        tier_info = {
            "tier": "COLD",
            "karma": karma,
            "max_link_ratio": 0.0,
            "can_post_links": False,
            "advice": "COLD (<10 karma): zero external links allowed; focus on warming.",
        }
    elif karma < 100:
        tier_info = {
            "tier": "WARMING",
            "karma": karma,
            "max_link_ratio": 0.10,
            "can_post_links": True,
            "advice": "WARMING (10-99 karma): keep rolling link ratio <= 10%.",
        }
    else:
        tier_info = {
            "tier": "MATURE",
            "karma": karma,
            "max_link_ratio": 0.20,
            "can_post_links": True,
            "advice": "MATURE (>=100 karma): standard 80/20 policy, rolling link ratio <= 20%.",
        }
    if emit:
        print(json.dumps(tier_info, ensure_ascii=False))
    return tier_info


def upsert_lead(
    niche,
    source,
    platform,
    url,
    title="",
    snippet="",
    author="",
    intent_score=0,
    intent_type="",
    opportunity_score=0,
    recommended_mode="bio_routing",
    status="new",
    emit=True,
):
    cleaned = clean_url_str(url)
    if not cleaned:
        res = {"saved": False, "error": "empty_url"}
        if emit:
            print(json.dumps(res))
        return res

    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            '''INSERT INTO leads
               (niche, source, platform, url, title, snippet, author, intent_score, intent_type, opportunity_score, recommended_mode, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(niche, url) DO UPDATE SET
                 source = excluded.source,
                 title = COALESCE(NULLIF(excluded.title, ''), leads.title),
                 snippet = COALESCE(NULLIF(excluded.snippet, ''), leads.snippet),
                 intent_score = MAX(leads.intent_score, excluded.intent_score),
                 opportunity_score = MAX(leads.opportunity_score, excluded.opportunity_score),
                 recommended_mode = excluded.recommended_mode''',
            (
                niche,
                source,
                platform,
                cleaned,
                title or "",
                snippet or "",
                author or "",
                int(intent_score),
                intent_type or "",
                int(opportunity_score),
                recommended_mode or "bio_routing",
                status or "new",
            ),
        )
        conn.commit()
        res = {"saved": True, "niche": niche, "url": cleaned, "source": source}
        if emit:
            print(json.dumps(res, ensure_ascii=False))
        return res
    finally:
        conn.close()


def list_leads(niche='default', status='new', limit=10, emit=True):
    lim = max(1, int(limit))
    conn = get_db()
    try:
        cursor = conn.cursor()
        if status and status != 'all':
            cursor.execute(
                '''SELECT id, niche, source, platform, url, title, snippet, author,
                          intent_score, intent_type, opportunity_score, recommended_mode, status, created_at
                   FROM leads WHERE niche = ? AND status = ?
                   ORDER BY opportunity_score DESC, intent_score DESC, id DESC LIMIT ?''',
                (niche, status, lim),
            )
        else:
            cursor.execute(
                '''SELECT id, niche, source, platform, url, title, snippet, author,
                          intent_score, intent_type, opportunity_score, recommended_mode, status, created_at
                   FROM leads WHERE niche = ?
                   ORDER BY opportunity_score DESC, intent_score DESC, id DESC LIMIT ?''',
                (niche, lim),
            )
        rows = [dict(r) for r in cursor.fetchall()]
        res = {"niche": niche, "status": status, "count": len(rows), "leads": rows}
        if emit:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return res
    finally:
        conn.close()


def mark_lead(url, niche='default', status='skipped', emit=True):
    cleaned = clean_url_str(url)
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE leads SET status = ? WHERE niche = ? AND url = ?",
            (status, niche, cleaned),
        )
        conn.commit()
        res = {"updated": cursor.rowcount > 0, "niche": niche, "url": cleaned, "status": status}
        if emit:
            print(json.dumps(res, ensure_ascii=False))
        return res
    finally:
        conn.close()


if __name__ == '__main__':
    init_db()
    if len(sys.argv) < 2:
        print(json.dumps({"error": "No command provided"}))
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == 'stats':
        niche = sys.argv[2] if len(sys.argv) >= 3 else None
        stats(niche)
    elif cmd == 'check_keyword' and len(sys.argv) >= 3:
        niche = sys.argv[3] if len(sys.argv) >= 4 else 'default'
        check_keyword(sys.argv[2], niche)
    elif cmd == 'log_keyword' and len(sys.argv) >= 3:
        niche = sys.argv[3] if len(sys.argv) >= 4 else 'default'
        log_keyword(sys.argv[2], niche)
    elif cmd == 'check_url' and len(sys.argv) >= 3:
        niche = sys.argv[3] if len(sys.argv) >= 4 else None
        action = sys.argv[4] if len(sys.argv) >= 5 else 'reply'
        check_url(sys.argv[2], niche, action)
    elif cmd == 'log_interaction' and len(sys.argv) >= 8:
        target_user = sys.argv[8] if len(sys.argv) >= 9 else ''
        routing = sys.argv[9] if len(sys.argv) >= 10 else 'bio_routing'
        log_interaction(
            niche=sys.argv[2],
            platform=sys.argv[3],
            tier=sys.argv[4],
            url=sys.argv[5],
            action=sys.argv[6],
            reply_snippet=sys.argv[7],
            target_user=target_user,
            routing_mode=routing
        )
    elif cmd == 'check_similarity' and len(sys.argv) >= 3:
        niche = sys.argv[3] if len(sys.argv) >= 4 else None
        threshold = float(sys.argv[4]) if len(sys.argv) >= 5 else 0.50
        check_similarity(sys.argv[2], niche, threshold)
    elif cmd == 'check_karma' and len(sys.argv) >= 4:
        check_karma_gate(sys.argv[2], sys.argv[3])
    elif cmd == 'check_rate_limit' and len(sys.argv) >= 2:
        niche = sys.argv[2] if len(sys.argv) >= 3 else 'default'
        plat = sys.argv[3] if len(sys.argv) >= 4 else 'reddit'
        cd = int(sys.argv[4]) if len(sys.argv) >= 5 and sys.argv[4] else None
        dl = int(sys.argv[5]) if len(sys.argv) >= 6 and sys.argv[5] else None
        check_rate_limit(niche, plat, cd, dl)
    elif cmd == 'check_link_ratio' and len(sys.argv) >= 2:
        niche = sys.argv[2] if len(sys.argv) >= 3 else 'default'
        plat = sys.argv[3] if len(sys.argv) >= 4 else ''
        mr = float(sys.argv[4]) if len(sys.argv) >= 5 and sys.argv[4] else 0.20
        win = int(sys.argv[5]) if len(sys.argv) >= 6 and sys.argv[5] else 10
        cand = sys.argv[6] if len(sys.argv) >= 7 else ''
        check_rolling_link_ratio(niche, plat, mr, win, cand)
    elif cmd == 'check_maturity' and len(sys.argv) >= 3:
        check_maturity(sys.argv[2])
    elif cmd == 'score_intent' and len(sys.argv) >= 3:
        try:
            from scripts.intent_filter import score_post
        except ImportError:
            from intent_filter import score_post
        neg_csv = sys.argv[3] if len(sys.argv) >= 4 else ""
        plat = sys.argv[4] if len(sys.argv) >= 5 else "reddit"
        neg_list = [x.strip() for x in neg_csv.split(",") if x.strip()] if neg_csv else None
        print(json.dumps(score_post(sys.argv[2], "", neg_list, plat), ensure_ascii=False, indent=2))
    elif cmd == 'radar' and len(sys.argv) >= 5:
        try:
            from scripts.radar import scan_reddit_leads
        except ImportError:
            from radar import scan_reddit_leads
        niche = sys.argv[2]
        subs = [s.strip() for s in sys.argv[3].split(",") if s.strip()]
        kws = [k.strip() for k in sys.argv[4].split(",") if k.strip()]
        lim = int(sys.argv[5]) if len(sys.argv) >= 6 else 15
        print(json.dumps(scan_reddit_leads(subs, kws, limit=lim, niche=niche), ensure_ascii=False, indent=2))
    elif cmd == 'barnacle' and len(sys.argv) >= 3:
        try:
            from scripts.barnacle import hunt_barnacle
        except ImportError:
            from barnacle import hunt_barnacle
        kw = sys.argv[2]
        niche = sys.argv[3] if len(sys.argv) >= 4 else 'default'
        lim = int(sys.argv[4]) if len(sys.argv) >= 5 else 10
        print(json.dumps(hunt_barnacle(kw, niche=niche, max_results=lim), ensure_ascii=False, indent=2))
    elif cmd == 'show_config' and len(sys.argv) >= 3:
        try:
            from scripts.radar import load_niche_config
        except ImportError:
            from radar import load_niche_config
        print(json.dumps(load_niche_config(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd == 'hunt' and len(sys.argv) >= 3:
        try:
            from scripts.radar import run_hunt
        except ImportError:
            from radar import run_hunt
        niche = sys.argv[2]
        flags = set(sys.argv[3:])
        lim = 10
        for arg in sys.argv[3:]:
            if not arg.startswith("--") and arg.isdigit():
                lim = int(arg)
                break
        res = run_hunt(
            niche_id=niche,
            limit=lim,
            include_barnacle="--no-barnacle" not in flags,
            include_hn="--no-hn" not in flags,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif cmd == 'leads' and len(sys.argv) >= 3:
        niche = sys.argv[2]
        st = sys.argv[3] if len(sys.argv) >= 4 else 'new'
        lim = int(sys.argv[4]) if len(sys.argv) >= 5 else 10
        list_leads(niche, st, lim)
    elif cmd == 'mark_lead' and len(sys.argv) >= 5:
        mark_lead(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'humanize' and len(sys.argv) >= 3:
        try:
            from scripts.humanize import humanize_text
        except ImportError:
            from humanize import humanize_text
        print(json.dumps({"humanized": humanize_text(sys.argv[2])}, ensure_ascii=False))
    elif cmd == 'check_bio' and len(sys.argv) >= 3:
        try:
            from scripts.bio_checker import check_reddit_bio
        except ImportError:
            from bio_checker import check_reddit_bio
        res = check_reddit_bio(sys.argv[2])
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif cmd == 'check_visibility' and len(sys.argv) >= 3:
        try:
            from scripts.visibility import check_visibility
        except ImportError:
            from visibility import check_visibility
        cid = sys.argv[3] if len(sys.argv) >= 4 else ""
        res = check_visibility(sys.argv[2], cid)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif cmd == 'warm':
        try:
            from scripts.warming import run_warming_batch
        except ImportError:
            from warming import run_warming_batch
        sub = sys.argv[2] if len(sys.argv) >= 3 else "AskReddit"
        lim = int(sys.argv[3]) if len(sys.argv) >= 4 else 3
        res = run_warming_batch(sub, limit=lim)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"error": f"Unknown command or invalid args: {cmd}"}))
        sys.exit(1)
