"""
Buying Intent Scorer (Phase 18 — Objective 11).

Rule-based scoring of forum signals for buying intent.
Score range: 0-100.

IMPORTANT: buying_intent_score is NOT fit_score.
It measures the likelihood that a forum post represents genuine
market demand. It never modifies FitScore or lead ranking.

Scoring factors:
  +25  Direct need/want phrase detected
  +20  Service/product keyword matches profile
  +15  Location mentioned matches target location
  +10  Industry mentioned matches target industry
  +10  Urgency phrase detected
  +10  Recommendation/request phrase
  +5   Recent post (within 90 days)
  +5   Engagement exists (votes/comments)
  -20  Purely informational/academic question
  -20  Unrelated topic
  -30  Complaint about different category
  -20  No demand signal detected

Labels:
  0-39  low
  40-69 medium
  70-100 high
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)

# ── Phrase categories ─────────────────────────────────────────────────────────
_DIRECT_NEED_PATTERNS = re.compile(
    r"\b(looking for|need|want to (?:find|hire|get)|searching for|require|"
    r"want|seek(?:ing)?)\b",
    re.IGNORECASE,
)
_RECOMMENDATION_PATTERNS = re.compile(
    r"\b(recommend|suggest|any (?:good )?(?:recommendation|suggestion)|"
    r"best (?:\w+ )?for|alternative to|who (?:should|can) i)\b",
    re.IGNORECASE,
)
_INFORMATIONAL_PATTERNS = re.compile(
    r"\b(what is|how does|explain|difference between|definition of|"
    r"history of|when was|who invented|just curious|for (?:fun|learning)|"
    r"academic|research paper|thesis|textbook)\b",
    re.IGNORECASE,
)
_COMPLAINT_DIFF_PATTERNS = re.compile(
    r"\b(terrible|awful|scam|fraud|hate|worst|avoid at all costs|"
    r"never use|stay away)\b",
    re.IGNORECASE,
)

_DAYS_90_SECONDS = 90 * 24 * 3600


def score_buying_intent(
    signal: "ForumSignalNormalized",
    business_profile: Optional[dict] = None,
) -> dict:
    """
    Compute buying intent score for a forum signal.

    Args:
        signal:           Partially populated ForumSignalNormalized.
        business_profile: Profile dict for keyword/location/industry matching.

    Returns:
        {
            "score": int (0-100),
            "label": "low" | "medium" | "high",
            "breakdown": dict  # scoring reasons
        }

    Never raises — returns score=0, label="low" on error.
    """
    if business_profile is None:
        business_profile = {}

    try:
        text = " ".join(filter(None, [
            signal.thread_title or "",
            signal.text_excerpt or "",
            signal.pain_point or "",
        ]))
        text_lower = text.lower()

        breakdown: dict[str, int] = {}
        score = 0

        # ── +25 Direct need phrase ─────────────────────────────────────────────
        if _DIRECT_NEED_PATTERNS.search(text):
            breakdown["direct_need_phrase"] = 25
            score += 25

        # ── +10 Recommendation/request phrase ─────────────────────────────────
        if _RECOMMENDATION_PATTERNS.search(text):
            breakdown["recommendation_phrase"] = 10
            score += 10

        # ── +20 Service/product keyword match ─────────────────────────────────
        services = business_profile.get("services_offered") or []
        if isinstance(services, str):
            services = [services]
        keywords = business_profile.get("suggested_keywords") or []
        if isinstance(keywords, str):
            keywords = [keywords]
        all_service_terms = [s.lower().strip() for s in services + keywords if s]

        keyword_match = any(
            t and len(t) > 3 and t in text_lower
            for t in all_service_terms
        )
        if keyword_match:
            breakdown["service_keyword_match"] = 20
            score += 20
        elif signal.extracted_keywords:
            # Partial: signal keywords overlap with profile terms
            sig_kws = {k.lower() for k in signal.extracted_keywords}
            if sig_kws & {t for t in all_service_terms if len(t) > 3}:
                breakdown["keyword_overlap"] = 10
                score += 10

        # ── +15 Location match ────────────────────────────────────────────────
        target_location = (
            business_profile.get("target_location") or
            business_profile.get("location") or ""
        ).lower().strip()
        if (
            target_location
            and signal.location_mentioned
            and target_location in signal.location_mentioned.lower()
        ):
            breakdown["location_match"] = 15
            score += 15

        # ── +10 Industry match ────────────────────────────────────────────────
        target_industries = business_profile.get("target_industries") or []
        if isinstance(target_industries, str):
            target_industries = [target_industries]
        industry_terms = [i.lower().strip() for i in target_industries if i]
        if signal.industry_mentioned and any(
            t and t in signal.industry_mentioned.lower()
            for t in industry_terms
        ):
            breakdown["industry_match"] = 10
            score += 10

        # ── +10 Urgency ────────────────────────────────────────────────────────
        if signal.urgency_label == "high":
            breakdown["urgency_high"] = 10
            score += 10
        elif signal.urgency_label == "medium":
            breakdown["urgency_medium"] = 5
            score += 5

        # ── +5 Recent post ─────────────────────────────────────────────────────
        if signal.posted_at:
            try:
                now = datetime.now(timezone.utc)
                posted = signal.posted_at
                if posted.tzinfo is None:
                    posted = posted.replace(tzinfo=timezone.utc)
                age_seconds = (now - posted).total_seconds()
                if age_seconds < _DAYS_90_SECONDS:
                    breakdown["recent_post"] = 5
                    score += 5
            except Exception:
                pass

        # ── +5 Engagement ─────────────────────────────────────────────────────
        engagement = signal.raw_payload.get("score") or signal.raw_payload.get("upvotes") or \
                     signal.raw_payload.get("commentsCount") or signal.raw_payload.get("numComments")
        if engagement and int(engagement) > 0:
            breakdown["engagement"] = 5
            score += 5

        # ── -20 Purely informational ──────────────────────────────────────────
        if _INFORMATIONAL_PATTERNS.search(text):
            breakdown["informational_penalty"] = -20
            score -= 20

        # ── -20 No demand signal detected ─────────────────────────────────────
        if not _DIRECT_NEED_PATTERNS.search(text) and not _RECOMMENDATION_PATTERNS.search(text):
            if not signal.pain_point:
                breakdown["no_demand_signal"] = -20
                score -= 20

        # ── -30 Complaint about different category ────────────────────────────
        if _COMPLAINT_DIFF_PATTERNS.search(text):
            # Only penalise if NOT matching profile service (i.e. unrelated complaint)
            if not keyword_match:
                breakdown["unrelated_complaint"] = -30
                score -= 30

        # ── Clamp and label ────────────────────────────────────────────────────
        score = max(0, min(100, score))
        label = "high" if score >= 70 else ("medium" if score >= 40 else "low")

        return {
            "score":     score,
            "label":     label,
            "breakdown": breakdown,
        }

    except Exception as exc:
        logger.error("[buying_intent_scorer] Error: %s", exc)
        return {"score": 0, "label": "low", "breakdown": {"error": str(exc)[:100]}}
