"""
Forum Signals Repository (Phase 18 — Objective 15).

Database access layer for forum_signals table and forum summary
columns on searches table.

Methods:
  bulk_create_forum_signals(search_id, signals)
  get_forum_signals_for_search(search_id, min_score, limit)
  get_forum_signal_summary(search_id)
  delete_forum_signals_for_search(search_id)
  update_search_forum_summary(search_id, summary_dict, count, keywords, pain_points)

Idempotency:
  On worker retry, existing forum_signals for the search are deleted
  and re-created (delete-and-rerun strategy). This avoids duplicate
  signals without complex dedup logic.

Privacy rules:
  - author_label is already masked before reaching this layer.
  - No personal profile URLs are stored.
  - Forum signals NEVER appear in qualified_leads.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)


def bulk_create_forum_signals(
    search_id: str,
    signals: "list[ForumSignalNormalized]",
) -> int:
    """
    Insert a batch of forum signals into forum_signals table.
    Returns the count of successfully inserted rows.
    Never raises — returns 0 on error.
    """
    if not signals:
        return 0

    try:
        from services.supabase_client import get_supabase
        client = get_supabase()

        rows = [s.to_db_row() for s in signals]
        result = client.table("forum_signals").insert(rows).execute()

        count = len(result.data) if result.data else 0
        logger.info(
            "[forum_repo] Inserted %d forum signals for search_id=%s",
            count, search_id,
        )
        return count

    except Exception as exc:
        logger.error(
            "[forum_repo] Failed to insert forum signals for search_id=%s: %s",
            search_id, exc,
        )
        return 0


def get_forum_signals_for_search(
    search_id: str,
    min_score: Optional[int] = None,
    limit: int = 50,
) -> "list[dict]":
    """
    Fetch forum signals for a search, optionally filtered by minimum score.

    Args:
        search_id: UUID string of the search.
        min_score: If set, return only signals with buying_intent_score >= min_score.
        limit:     Maximum number of records to return.

    Returns:
        List of raw row dicts. Never raises.
    """
    try:
        from services.supabase_client import get_supabase
        client = get_supabase()

        query = (
            client.table("forum_signals")
            .select(
                "id, platform, thread_title, thread_url, pain_point, "
                "buying_intent_score, sentiment_label, urgency_label, "
                "extracted_keywords, suggested_search_queries, text_excerpt, "
                "location_mentioned, confidence_level, created_at"
            )
            .eq("search_id", search_id)
            .order("buying_intent_score", desc=True)
            .limit(limit)
        )

        if min_score is not None:
            query = query.gte("buying_intent_score", min_score)

        result = query.execute()
        return result.data or []

    except Exception as exc:
        logger.error(
            "[forum_repo] Failed to get signals for search_id=%s: %s",
            search_id, exc,
        )
        return []


def get_forum_signal_summary(search_id: str) -> dict:
    """
    Return aggregate summary counts for a search's forum signals.
    Returns empty summary on error.
    """
    try:
        from services.supabase_client import get_supabase
        client = get_supabase()

        result = (
            client.table("forum_signals")
            .select("buying_intent_score, platform")
            .eq("search_id", search_id)
            .execute()
        )
        rows = result.data or []

        total      = len(rows)
        high_count = sum(1 for r in rows if r.get("buying_intent_score", 0) >= 70)
        med_count  = sum(1 for r in rows if 40 <= r.get("buying_intent_score", 0) < 70)
        platforms  = list({r.get("platform", "unknown") for r in rows})

        return {
            "total_signals":     total,
            "high_intent_count": high_count,
            "medium_intent_count": med_count,
            "platforms":         platforms,
        }

    except Exception as exc:
        logger.error(
            "[forum_repo] Failed to get summary for search_id=%s: %s",
            search_id, exc,
        )
        return {"total_signals": 0, "high_intent_count": 0,
                "medium_intent_count": 0, "platforms": []}


def delete_forum_signals_for_search(search_id: str) -> int:
    """
    Delete all forum signals for a search (used for idempotent retry).
    Returns count of deleted rows. Never raises.
    """
    try:
        from services.supabase_client import get_supabase
        client = get_supabase()

        result = (
            client.table("forum_signals")
            .delete()
            .eq("search_id", search_id)
            .execute()
        )
        count = len(result.data) if result.data else 0
        if count > 0:
            logger.info(
                "[forum_repo] Deleted %d existing signals for search_id=%s (retry cleanup)",
                count, search_id,
            )
        return count

    except Exception as exc:
        logger.warning(
            "[forum_repo] Could not delete signals for search_id=%s: %s",
            search_id, exc,
        )
        return 0


def update_search_forum_summary(
    search_id: str,
    summary: str,
    count: int,
    keywords: list[str],
    pain_points: list[str],
) -> bool:
    """
    Update forum summary columns on the searches table.
    Returns True on success, False on error.
    """
    try:
        from services.supabase_client import get_supabase
        client = get_supabase()

        client.table("searches").update({
            "forum_signals_count":  count,
            "forum_market_summary": summary[:2000] if summary else None,
            "forum_keywords":       keywords[:20],
            "forum_pain_points":    pain_points[:10],
        }).eq("id", search_id).execute()

        logger.info(
            "[forum_repo] Updated forum summary for search_id=%s: "
            "count=%d keywords=%d pain_points=%d",
            search_id, count, len(keywords), len(pain_points),
        )
        return True

    except Exception as exc:
        logger.error(
            "[forum_repo] Failed to update forum summary for search_id=%s: %s",
            search_id, exc,
        )
        return False
