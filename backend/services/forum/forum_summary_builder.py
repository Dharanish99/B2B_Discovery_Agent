"""
Forum Summary Builder (Phase 18 — Objective 14).

Builds a compact, non-AI market summary from a list of ForumSignalNormalized.

Rules:
  - No AI required.
  - Does not expose usernames or personal data.
  - Uses excerpts carefully (short, anonymised).
  - Does not claim "market demand is high" without enough signals.
  - Returns empty summary gracefully with zero signals.
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)

# ── Thresholds ─────────────────────────────────────────────────────────────────
_MIN_SIGNALS_FOR_STRONG_CLAIM = 5
_MAX_PAIN_POINTS  = 5
_MAX_KEYWORDS     = 10
_MAX_EXAMPLES     = 3
_MAX_QUERIES      = 5


def build_forum_market_summary(
    signals: "list[ForumSignalNormalized]",
) -> dict:
    """
    Build a compact market summary from forum signals.

    Args:
        signals: List of normalized forum signals (may be empty).

    Returns:
        {
            "summary": str,
            "top_pain_points": list[str],
            "top_keywords": list[str],
            "high_intent_examples": list[dict],   # excerpt + score only
            "suggested_search_queries": list[str],
        }

    Never raises — returns empty summary on error.
    """
    try:
        if not signals:
            return _empty_summary()

        # ── Aggregate pain points ─────────────────────────────────────────────
        pain_point_counter: Counter = Counter()
        keyword_counter: Counter    = Counter()
        query_counter: Counter      = Counter()
        high_intent: list           = []

        for signal in signals:
            if signal.pain_point:
                pain_point_counter[signal.pain_point[:100]] += 1
            for kw in (signal.extracted_keywords or []):
                keyword_counter[kw.lower()] += 1
            for q in (signal.suggested_search_queries or []):
                query_counter[q] += 1
            if signal.buying_intent_score >= 70:
                high_intent.append(signal)

        top_pain_points = [p for p, _ in pain_point_counter.most_common(_MAX_PAIN_POINTS)]
        top_keywords    = [k for k, _ in keyword_counter.most_common(_MAX_KEYWORDS)]
        top_queries     = [q for q, _ in query_counter.most_common(_MAX_QUERIES)]

        # ── High-intent examples (excerpt + score only — no usernames) ────────
        high_intent_sorted = sorted(high_intent, key=lambda s: s.buying_intent_score, reverse=True)
        examples = []
        for sig in high_intent_sorted[:_MAX_EXAMPLES]:
            examples.append({
                "platform":           sig.platform,
                "buying_intent_score": sig.buying_intent_score,
                "excerpt":            sig.text_excerpt or "",
            })

        # ── Prose summary ─────────────────────────────────────────────────────
        total      = len(signals)
        high_count = len([s for s in signals if s.buying_intent_score >= 70])
        medium_count = len([s for s in signals if 40 <= s.buying_intent_score < 70])
        platforms  = list({s.platform for s in signals})

        summary = _build_prose_summary(
            total=total,
            high_count=high_count,
            medium_count=medium_count,
            top_pain_points=top_pain_points,
            top_keywords=top_keywords,
            platforms=platforms,
        )

        return {
            "summary":                summary,
            "top_pain_points":        top_pain_points,
            "top_keywords":           top_keywords,
            "high_intent_examples":   examples,
            "suggested_search_queries": top_queries,
        }

    except Exception as exc:
        logger.error("[forum_summary_builder] Error: %s", exc)
        return _empty_summary()


def _build_prose_summary(
    total: int,
    high_count: int,
    medium_count: int,
    top_pain_points: list[str],
    top_keywords: list[str],
    platforms: list[str],
) -> str:
    """Build a conservative, factual prose summary."""
    parts: list[str] = []

    # Source description
    platform_str = " and ".join(platforms) if platforms else "forum"
    parts.append(
        f"Analysed {total} public forum signal{'s' if total != 1 else ''} "
        f"from {platform_str}."
    )

    # Intent distribution — cautious claims
    if total < _MIN_SIGNALS_FOR_STRONG_CLAIM:
        parts.append(
            f"Signal volume is low ({total} signal{'s' if total != 1 else ''}). "
            "Treat results as indicative, not conclusive."
        )
    elif high_count > 0:
        parts.append(
            f"{high_count} signal{'s' if high_count != 1 else ''} "
            f"show{'s' if high_count == 1 else ''} high buying intent, "
            f"{medium_count} show{'s' if medium_count == 1 else ''} medium intent."
        )
    else:
        parts.append(
            f"No high-intent signals found. "
            f"{medium_count} signal{'s' if medium_count != 1 else ''} show medium buying intent."
        )

    # Recurring themes
    if top_pain_points:
        themes = "; ".join(f'"{p[:60]}"' for p in top_pain_points[:3])
        parts.append(f"Recurring discussion themes: {themes}.")

    # Suggested keywords
    if top_keywords:
        kw_str = ", ".join(top_keywords[:5])
        parts.append(f"Suggested follow-up keywords: {kw_str}.")

    return " ".join(parts)


def _empty_summary() -> dict:
    return {
        "summary":                "No forum signals collected for this search.",
        "top_pain_points":        [],
        "top_keywords":           [],
        "high_intent_examples":   [],
        "suggested_search_queries": [],
    }
