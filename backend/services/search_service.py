"""
Search service layer (Phase 4).

All database reads and writes for the searches table go through this module.
Both async versions (used by FastAPI route handlers) and sync versions
(used by RQ worker, which runs in a sync context) are provided.

Naming convention:
  - Functions used by FastAPI routes: regular names (create_search, get_search_by_id)
  - Functions used by the RQ worker:  sync_ prefix (sync_update_search_status, etc.)

Both variants use the same service role Supabase client — the client itself is
synchronous (supabase-py). The "async" route functions are regular functions
called from async FastAPI handlers; Python's async/await does not apply to the
supabase-py sync client.
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Route-facing functions (called from async FastAPI handlers)
# ─────────────────────────────────────────────────────────────────────────────

def create_search(
    user_id: UUID,
    business_profile_id: UUID,
    target_location: Optional[str],
    desired_lead_count: int,
    search_mode: str = "normal",
    provider_mode: str = "auto",        # Phase 23
) -> dict:
    """
    Insert a new search record with status='queued'.

    Verifies that the business_profile_id belongs to user_id before inserting.
    Raises ValueError if ownership check fails (caller returns HTTP 403).

    Returns the created search row as a dict.
    """
    client = get_supabase()

    # Ownership check — defence in depth on top of RLS
    profile_result = (
        client.table("business_profiles")
        .select("id, target_location")
        .eq("id", str(business_profile_id))
        .eq("user_id", str(user_id))
        .maybe_single()
        .execute()
    )
    if not profile_result.data:
        raise ValueError(
            f"Business profile {business_profile_id} not found or does not belong to user {user_id}."
        )

    profile_row = profile_result.data
    # Use override location, fall back to profile's location
    resolved_location = target_location or profile_row.get("target_location", "")

    payload = {
        "user_id": str(user_id),
        "business_profile_id": str(business_profile_id),
        "location": resolved_location,
        "status": "queued",
        "raw_leads_found": 0,
        "qualified_leads": 0,
        "duplicates_removed": 0,
        "desired_lead_count": desired_lead_count,
        "search_mode": search_mode,
        "provider_mode": provider_mode,     # Phase 23
        "selected_sources": [],
        "skipped_sources": {},
    }

    result = client.table("searches").insert(payload).execute()
    row: dict = result.data[0]
    logger.info(
        "Created search id=%s for user_id=%s mode=%s provider_mode=%s",
        row["id"], user_id, search_mode, provider_mode,
    )
    return row


def get_search_by_id(search_id: UUID, user_id: UUID) -> Optional[dict]:
    """
    Fetch a search record, enforcing user ownership.
    Returns None if not found or owned by a different user.
    """
    client = get_supabase()
    result = (
        client.table("searches")
        .select("*")
        .eq("id", str(search_id))
        .eq("user_id", str(user_id))
        .maybe_single()
        .execute()
    )
    return result.data


def sync_update_source_router_decision(
    search_id: str,
    detected_search_type: str,
    selected_sources: list[str],
    skipped_sources: dict,
    source_router_decision: dict,
) -> None:
    """Persist source-router transparency fields for progress/results UI."""
    client = get_supabase()
    payload = {
        "detected_search_type": detected_search_type,
        "selected_sources": selected_sources,
        "skipped_sources": skipped_sources,
        "source_router_decision": source_router_decision,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        client.table("searches").update(payload).eq("id", search_id).execute()
    except Exception as exc:
        logger.warning(
            "[search_service] Could not persist source router decision for search_id=%s: %s",
            search_id, exc,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Worker-facing functions (sync_, called from RQ job — no async context)
# ─────────────────────────────────────────────────────────────────────────────

def sync_update_search_status(
    search_id: str,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    failure_reason: Optional[str] = None,
    raw_leads_found: Optional[int] = None,
    qualified_leads: Optional[int] = None,
    duplicates_removed: Optional[int] = None,
    generated_queries: Optional[list] = None,
    queried_at: Optional[datetime] = None,
    completed_at: Optional[datetime] = None,
) -> None:
    """
    Partial update of a search record. Used by the worker to report progress.

    Only non-None fields are included in the update payload to avoid
    accidentally overwriting existing values.
    """
    client = get_supabase()
    payload: dict = {"updated_at": datetime.now(timezone.utc).isoformat()}

    if status is not None:
        payload["status"] = status
    # DB column is progress_stage, schema surfaces it as current_stage
    if current_stage is not None:
        payload["progress_stage"] = current_stage
    elif status in ("completed", "failed"):
        payload["progress_stage"] = None  # Clear stage on terminal state
    if failure_reason is not None:
        payload["failure_reason"] = failure_reason[:500]
    if raw_leads_found is not None:
        payload["raw_leads_found"] = raw_leads_found
    if qualified_leads is not None:
        payload["qualified_leads"] = qualified_leads
    if duplicates_removed is not None:
        payload["duplicates_removed"] = duplicates_removed
    if generated_queries is not None:
        payload["generated_queries"] = generated_queries
    if queried_at is not None:
        payload["queried_at"] = queried_at.isoformat()
    if completed_at is not None:
        payload["completed_at"] = completed_at.isoformat()

    client.table("searches").update(payload).eq("id", search_id).execute()
    logger.debug("Updated search id=%s payload_keys=%s", search_id, list(payload.keys()))


def sync_get_search_with_profile(search_id: str) -> Optional[dict]:
    """
    Fetch a search record joined with its linked business profile.
    Used by the worker to access profile data for query generation.
    Returns None if not found.
    """
    client = get_supabase()

    # Fetch search
    search_result = (
        client.table("searches")
        .select("*, business_profiles(*)")
        .eq("id", search_id)
        .maybe_single()
        .execute()
    )
    return search_result.data


# ── AI summary helpers (Phase 10) ─────────────────────────────────────────────

def get_ai_summary(search_id: str) -> Optional[str]:
    """
    Return the cached ai_summary for a search, or None if not yet generated.
    Works from both sync (worker) and async (route) contexts.
    """
    client = get_supabase()
    try:
        result = (
            client.table("searches")
            .select("ai_summary")
            .eq("id", search_id)
            .maybe_single()
            .execute()
        )
        if result.data:
            return result.data.get("ai_summary")
        return None
    except Exception as exc:
        logger.error("[search_service] get_ai_summary failed: search_id=%s error=%s", search_id, exc)
        return None


def set_ai_summary(search_id: str, summary: str) -> None:
    """
    Persist the AI report summary on the search record.
    Used by report_summary_service after successful (or fallback) generation.
    """
    client = get_supabase()
    try:
        client.table("searches").update({"ai_summary": summary}).eq("id", search_id).execute()
        logger.debug("[search_service] set_ai_summary: search_id=%s length=%d", search_id, len(summary))
    except Exception as exc:
        logger.error("[search_service] set_ai_summary failed: search_id=%s error=%s", search_id, exc)
