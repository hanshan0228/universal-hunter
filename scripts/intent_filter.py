#!/usr/bin/env python3
"""
Universal Hunter - Buyer Intent Scorer & Noise Gate
Filters out self-promotions, informational comparison threads, and negative noise,
scoring genuine commercial buying intent across 5 archetypes (0-100).
"""

from __future__ import annotations

import json
import re
import sys
from typing import Iterable

BUILTIN_NEGATIVE_KEYWORDS = (
    "hiring",
    "for hire",
    "job opening",
    "internship",
    "airdrop",
    "onlyfans",
    "nsfw",
    "follow back",
    "rt to win",
    "giveaway",
    "mod apk",
)

SELF_PROMO_PATTERNS = (
    r"(?m)^\s*show\s+hn\s*:",
    r"\bsubscribe\s+to\s+my\b",
    r"\bnew\s+issue\s+is\s+out\b",
    r"\bjust\s+published\b",
    r"\bread\s+the\s+full\s+(?:article|post|issue)\b",
    r"\bcheck\s+out\s+my\s+(?:newsletter|post|tool|repo|blog)\b",
    r"\bsign\s+up\s+for\s+my\b",
    r"\bi\s+built\s+(?:a|an|this)\b",
    r"\bwe\s+built\s+(?:a|an|this)\b",
)

FIRST_PERSON_QUESTION_RE = re.compile(
    r"(?i)\b(?:what\s+should\s+i|which\s+(?:one|platform|tool)\s+should\s+i|"
    r"anyone\s+(?:recommend|tried|using)|what['’]s\s+the\s+go-to|"
    r"should\s+i\s+(?:use|switch|pick)|looking\s+for\s+(?:a|an)\s+|"
    r"help\s+me\s+(?:pick|choose|decide))\b"
)

THREAD_OR_LISTICLE_PATTERNS = (
    r"(?m)^\s*1/\s+",
    r"\bthread\b\s*🧵?",
    r"🧵",
    r"\bi\s+compared\b",
    r"\bhere\s+are\s+\d+\s+",
    r"\btop\s+\d+\s+(?:tools|platforms|ways)\b",
)

INTENT_RULES: dict[str, tuple[int, tuple[str, ...]]] = {
    "switching": (
        40,
        (
            "alternative",
            "alternatives",
            "leaving ",
            "switch from",
            "switched from",
            "migrate from",
            "moving away from",
            "too expensive",
            "price hike",
            "cancel ",
            "replace ",
            "pricing",
        ),
    ),
    "comparison": (
        32,
        (
            " vs ",
            "versus",
            "which one",
            "which platform",
            "which tool",
            "compare ",
            "better than",
        ),
    ),
    "deal": (
        38,
        (
            "promo code",
            "coupon",
            "discount",
            "ad credit",
            "spend match",
            "rebate",
            "cashback",
            "worth paying",
        ),
    ),
    "troubleshoot": (
        35,
        (
            "banned",
            "suspended",
            "card declined",
            "payment failed",
            "not working",
            "deliverability",
            "error",
            "stuck",
            "daily limit",
            "hard-capped",
            "blocked",
        ),
    ),
    "buying_question": (
        35,
        (
            "recommend",
            "looking for",
            "anyone tried",
            "anyone using",
            "go-to platform",
            "worth it",
            "struggling to",
            "how do i",
            "what platform",
            "what tool",
            "should i use",
            "is mailchimp",
            "still a thing",
        ),
    ),
}


def _match_negative(text_lower: str, extra_negatives: Iterable[str] | None = None) -> str | None:
    terms = list(BUILTIN_NEGATIVE_KEYWORDS)
    if extra_negatives:
        terms.extend(str(t).strip().lower() for t in extra_negatives if str(t).strip())
    for term in terms:
        if not term:
            continue
        if len(term) <= 4 and term.isalnum():
            if re.search(rf"\b{re.escape(term)}\b", text_lower):
                return term
        elif term in text_lower:
            return term
    return None


def is_self_promo_or_thread(text: str) -> tuple[bool, str]:
    """Detect promotional blasts or educational listicle threads lacking buyer intent."""
    if not text or not text.strip():
        return True, "empty_text"

    lower = text.lower().strip()
    has_first_person_ask = bool(FIRST_PERSON_QUESTION_RE.search(lower))

    for pat in SELF_PROMO_PATTERNS:
        if re.search(pat, lower) and not has_first_person_ask:
            return True, f"self_promo:{pat}"

    thread_hits = sum(1 for pat in THREAD_OR_LISTICLE_PATTERNS if re.search(pat, lower))
    if thread_hits >= 1 and not has_first_person_ask:
        return True, "educational_thread_or_listicle"

    return False, ""


def _pick_recommended_mode(platform: str, intent_type: str) -> str:
    plat = (platform or "reddit").strip().lower()
    if plat in ("x", "twitter"):
        return "inbound_dm" if intent_type in ("switching", "comparison", "deal") else "bio_routing"
    if intent_type == "deal":
        return "inbound_dm"
    if intent_type in ("switching", "comparison"):
        return "bio_routing"
    return "bio_routing"


def score_post(
    title: str,
    body: str = "",
    negative_keywords: list[str] | None = None,
    platform: str = "reddit",
    threshold: int = 60,
    required_terms: list[str] | None = None,
) -> dict:
    """
    Score a candidate post for genuine buyer intent (0-100).
    Returns {qualified, intent_score, intent_type, signals, recommended_mode, rejected_reason}.
    """
    combined = f"{title or ''}\n{body or ''}".strip()
    if not combined:
        return {
            "qualified": False,
            "intent_score": 0,
            "intent_type": "none",
            "signals": [],
            "recommended_mode": "brand_search",
            "rejected_reason": "empty_post",
        }

    lower = combined.lower()

    if required_terms:
        req_clean = [str(t).strip().lower() for t in required_terms if str(t).strip()]
        if req_clean and not any(
            (re.search(rf"\b{re.escape(t)}\b", lower) if len(t) <= 4 and t.isalnum() else t in lower)
            for t in req_clean
        ):
            return {
                "qualified": False,
                "intent_score": 0,
                "intent_type": "off_topic",
                "signals": [],
                "recommended_mode": "brand_search",
                "rejected_reason": "off_topic",
            }

    neg_hit = _match_negative(lower, negative_keywords)
    if neg_hit:
        return {
            "qualified": False,
            "intent_score": 0,
            "intent_type": "noise",
            "signals": [],
            "recommended_mode": "brand_search",
            "rejected_reason": f"negative_keyword:{neg_hit}",
        }

    is_promo, promo_reason = is_self_promo_or_thread(combined)
    if is_promo:
        return {
            "qualified": False,
            "intent_score": 0,
            "intent_type": "self_promo_or_thread",
            "signals": [],
            "recommended_mode": "brand_search",
            "rejected_reason": promo_reason,
        }

    score = 0
    matched_signals: list[str] = []
    category_scores: dict[str, int] = {}

    for intent_name, (weight, phrases) in INTENT_RULES.items():
        hits = [p for p in phrases if p in lower]
        if hits:
            cat_score = weight + min(15, (len(hits) - 1) * 8)
            category_scores[intent_name] = cat_score
            score += cat_score
            matched_signals.extend(f"{intent_name}:{h.strip()}" for h in hits[:3])

    if "?" in combined:
        score += 18
        matched_signals.append("question_mark")

    if FIRST_PERSON_QUESTION_RE.search(lower):
        score += 20
        matched_signals.append("first_person_ask")

    if re.search(r"\b(?:i\s+want\s+to|i['’]?m\s+trying\s+to|we\s+need\s+to|help\s+me)\b", lower):
        score += 12
        matched_signals.append("first_person_need")

    intent_score = min(100, score)
    primary_intent = max(category_scores, key=lambda k: category_scores[k]) if category_scores else "general"
    qualified = intent_score >= threshold

    return {
        "qualified": qualified,
        "intent_score": intent_score,
        "intent_type": primary_intent,
        "signals": matched_signals,
        "recommended_mode": _pick_recommended_mode(platform, primary_intent),
        "rejected_reason": "" if qualified else f"below_threshold:{intent_score}<{threshold}",
    }


if __name__ == "__main__":
    text_arg = sys.argv[1] if len(sys.argv) >= 2 else ""
    neg_csv = sys.argv[2] if len(sys.argv) >= 3 else ""
    platform_arg = sys.argv[3] if len(sys.argv) >= 4 else "reddit"
    neg_list = [x.strip() for x in neg_csv.split(",") if x.strip()] if neg_csv else None
    print(json.dumps(score_post(text_arg, "", neg_list, platform_arg), ensure_ascii=False, indent=2))
