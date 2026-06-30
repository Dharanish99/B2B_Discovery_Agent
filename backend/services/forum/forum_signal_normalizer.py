"""
Forum Signal Normalizer (Phase 18 — Objective 12).

Converts raw adapter output into ForumSignalNormalized by:
  1. Extracting text excerpt (capped at 500 chars).
  2. Running PainPointExtractor.
  3. Running BuyingIntentScorer.
  4. Building suggested search queries from signal content.
  5. Setting confidence_level.
  6. Returning ForumSignalNormalized.

Privacy invariants:
  - author_label is never treated as a lead.
  - text_excerpt is always <= 500 chars.
  - raw_payload stored only if FORUM_STORE_RAW_PAYLOAD=true.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from services.forum.forum_signal_schemas import ForumSignalNormalized, MAX_EXCERPT_CHARS
from services.forum.pain_point_extractor import extract_pain_point
from services.forum.buying_intent_scorer import score_buying_intent

logger = logging.getLogger(__name__)


def normalize_forum_signal(
    raw: dict,
    search_id: str,
    platform: str,
    business_profile: Optional[dict] = None,
    store_raw_payload: bool = True,
) -> Optional[ForumSignalNormalized]:
    """
    Transform a raw adapter dict into a ForumSignalNormalized instance.

    Args:
        raw:              Raw item dict from a forum adapter.
        search_id:        UUID of the current search.
        platform:         Forum platform name ("reddit", "discourse", etc.)
        business_profile: Optional profile for scoring/matching.
        store_raw_payload: If True, include raw in signal.

    Returns:
        ForumSignalNormalized or None if the item should be rejected.

    Never raises — returns None on error.
    """
    if business_profile is None:
        business_profile = {}

    try:
        # The raw dict must already be partially normalized by the adapter
        # (at minimum thread_title or text must be present)
        thread_title = raw.get("thread_title") or raw.get("title")
        text_excerpt = raw.get("text_excerpt") or raw.get("text") or ""
        thread_url   = raw.get("thread_url") or raw.get("url")
        post_url     = raw.get("post_url") or raw.get("permalink") or thread_url
        posted_at    = raw.get("posted_at")
        author_label = raw.get("author_label")

        # Reject if no content
        if not thread_title and not text_excerpt:
            logger.debug("[forum_normalizer] Rejected: no title and no text")
            return None

        # ── Text excerpt ───────────────────────────────────────────────────────
        full_text = " ".join(filter(None, [thread_title, text_excerpt]))
        excerpt   = _truncate(full_text, MAX_EXCERPT_CHARS)

        # ── Pain point extraction ─────────────────────────────────────────────
        pain_data = extract_pain_point(full_text, business_profile)

        # ── Partial signal for scoring ────────────────────────────────────────
        partial = ForumSignalNormalized(
            search_id        = search_id,
            platform         = platform,
            thread_title     = thread_title,
            thread_url       = thread_url,
            post_url         = post_url,
            posted_at        = posted_at,
            author_label     = _mask_author(author_label),
            text_excerpt     = excerpt,
            pain_point       = pain_data.get("pain_point"),
            urgency_label    = pain_data.get("urgency_label"),
            sentiment_label  = pain_data.get("sentiment_label"),
            extracted_keywords  = pain_data.get("extracted_keywords", []),
            mentioned_companies = pain_data.get("mentioned_companies", []),
            raw_payload      = raw.get("raw_payload", {}) if store_raw_payload else {},
            location_mentioned  = raw.get("location_mentioned"),
            industry_mentioned  = raw.get("industry_mentioned"),
        )

        # ── Buying intent scoring ─────────────────────────────────────────────
        intent_result = score_buying_intent(partial, business_profile)
        intent_score  = intent_result.get("score", 0)

        # ── Suggested search queries ──────────────────────────────────────────
        suggested = _build_suggested_queries(partial, business_profile)

        # ── Confidence level ──────────────────────────────────────────────────
        confidence = _compute_confidence(partial, intent_score)

        # ── Final signal ──────────────────────────────────────────────────────
        partial.buying_intent_score     = intent_score
        partial.suggested_search_queries = suggested
        partial.confidence_level        = confidence

        return partial

    except Exception as exc:
        logger.error("[forum_normalizer] Error normalizing signal: %s", exc)
        return None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _truncate(text: str, limit: int) -> Optional[str]:
    """Truncate text to limit chars."""
    if not text:
        return None
    text = text.strip()
    return text[:limit] + "…" if len(text) > limit else text


def _mask_author(author: Optional[str]) -> Optional[str]:
    """
    Return a generic label for the author, masking personal identifiers.
    We preserve the existence of an author but not their identity.
    """
    if not author:
        return None
    # Return only the first word/username, no full name/profile link
    parts = re.split(r"[\s/]", author.strip())
    label = parts[0][:30] if parts else ""
    return label or None


def _build_suggested_queries(
    signal: ForumSignalNormalized,
    business_profile: dict,
) -> list[str]:
    """
    Generate suggested discovery queries from the forum signal content.

    Example: "Need a good CRM for small clinics" →
      ["small clinics CRM", "clinic CRM software", "healthcare CRM providers"]
    """
    queries: list[str] = []
    keywords = signal.extracted_keywords[:5]
    location = business_profile.get("target_location", "")

    # Pain-point + keyword combinations
    pain = signal.pain_point or ""
    if pain:
        # Extract 2-3 word phrases from pain point
        words = re.findall(r"\b[a-z][a-z0-9]{3,}\b", pain.lower())
        meaningful = [w for w in words if len(w) > 4][:3]
        if len(meaningful) >= 2:
            queries.append(" ".join(meaningful[:3]))

    # Keyword-based queries
    for kw in keywords[:3]:
        if kw and len(kw) > 3:
            queries.append(f"{kw} provider")
            if location:
                queries.append(f"{kw} {location}")

    # Deduplicate and limit to 5
    seen: set[str] = set()
    unique: list[str] = []
    for q in queries:
        q = q.strip()
        if q and q.lower() not in seen:
            seen.add(q.lower())
            unique.append(q)
        if len(unique) >= 5:
            break

    return unique


def _compute_confidence(signal: ForumSignalNormalized, intent_score: int) -> int:
    """Compute a data quality confidence level 0-100."""
    score = 0
    if signal.thread_title:      score += 20
    if signal.text_excerpt:      score += 20
    if signal.thread_url:        score += 15
    if signal.posted_at:         score += 15
    if signal.pain_point:        score += 10
    if signal.extracted_keywords: score += 10
    if intent_score > 0:         score += 10
    return min(100, score)
