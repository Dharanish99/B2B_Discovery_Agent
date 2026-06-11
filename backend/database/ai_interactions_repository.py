"""
Database access layer for the ai_interactions audit table (Phase 10).

All AI calls (Ask AI + report summary generation) are logged here for
audit purposes. This data is NOT shown to users in MVP.

Functions:
  log_interaction   — INSERT a new row, returns the generated UUID as a string.
  get_interactions  — SELECT rows for a given search (future history display).
"""

import logging
from typing import Optional
from uuid import UUID

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


def log_interaction(
    search_id: str,
    user_id: str,
    interaction_type: str,          # "ask_ai" | "report_summary"
    prompt: str,
    response: Optional[str],
    model_used: Optional[str],
) -> str:
    """
    Insert one ai_interactions audit row.

    Args:
        search_id:         UUID string of the related search.
        user_id:           UUID string of the requesting user.
        interaction_type:  "ask_ai" or "report_summary".
        prompt:            For ask_ai: the raw question. For report_summary: a descriptor.
        response:          The AI response text (may be None if generation failed).
        model_used:        The model identifier that produced the response.

    Returns:
        The UUID string of the newly created row.

    Note:
        If the INSERT fails, the error is logged but NOT re-raised — callers
        must not treat a logging failure as a fatal error (see Phase 10 spec §failure).
    """
    client = get_supabase()
    payload = {
        "search_id":        search_id,
        "user_id":          str(user_id),
        "interaction_type": interaction_type,
        "prompt":           prompt[:2000],          # guard against runaway prompts
        "response":         response,
        "model_used":       model_used,
    }
    try:
        result = client.table("ai_interactions").insert(payload).execute()
        row_id: str = result.data[0]["id"]
        logger.debug(
            "[ai_interactions] Logged %s for search_id=%s id=%s",
            interaction_type, search_id, row_id,
        )
        return row_id
    except Exception as exc:
        logger.error(
            "[ai_interactions] Failed to log %s for search_id=%s: %s",
            interaction_type, search_id, exc,
        )
        # Return a sentinel so callers always get a string, never crash
        return "00000000-0000-0000-0000-000000000000"


def get_interactions_for_search(search_id: str, user_id: str) -> list[dict]:
    """
    Return all ai_interactions rows for a given search, ordered by created_at ASC.

    Used for potential future session-history display. Empty list on error.
    """
    client = get_supabase()
    try:
        result = (
            client.table("ai_interactions")
            .select("*")
            .eq("search_id", search_id)
            .eq("user_id", user_id)
            .order("created_at", desc=False)
            .execute()
        )
        return result.data or []
    except Exception as exc:
        logger.error(
            "[ai_interactions] get_interactions_for_search failed: search_id=%s error=%s",
            search_id, exc,
        )
        return []
