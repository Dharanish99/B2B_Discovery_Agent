"""
Database access layer for qualified_leads table (Phase 9).

Provides two query functions for the results API:
  - get_leads_for_search  — ranked list with pagination and label filter
  - get_lead_by_id        — single lead detail with ownership verification

Ownership is verified by joining through business_profiles.user_id.
Both functions raise ValueError on ownership failure (caller returns 403).
"""

import logging
from typing import Optional
from uuid import UUID

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


def _verify_search_ownership(search_id: str, user_id: UUID) -> Optional[dict]:
    """
    Fetch the search record, verifying it belongs to the user.

    Returns the search row dict, or None if the search is not found.
    Raises ValueError if the search exists but belongs to a different user.
    """
    client = get_supabase()

    # Fetch search with profile join to check user ownership
    result = (
        client.table("searches")
        .select("id, status, business_profile_id, hot_leads_count, warm_leads_count, user_id")
        .eq("id", search_id)
        .maybe_single()
        .execute()
    )
    row = result.data
    if not row:
        return None

    if str(row.get("user_id", "")) != str(user_id):
        raise ValueError(f"Search {search_id} does not belong to user {user_id}")

    return row


def get_leads_for_search(
    search_id: str,
    user_id: UUID,
    label_filter: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """
    Fetch qualified leads for a search, sorted by fit_score DESC then business_name ASC.

    Args:
        search_id:    UUID string of the search.
        user_id:      Authenticated user's UUID — enforces ownership.
        label_filter: Optional label string to filter by (e.g. "Hot Lead").
        limit:        Max rows to return (default 100, max 200).
        offset:       Pagination offset (default 0).

    Returns:
        (leads list, total_count)
        leads list: dicts with computed 'rank' field (1-based from score order)
        total_count: full count before pagination (for the frontend pagination display)

    Raises:
        ValueError: If search does not belong to user_id.
        Exception:  On DB errors.
    """
    # Verify ownership first
    search_row = _verify_search_ownership(search_id, user_id)
    if search_row is None:
        # Caller interprets None as 404
        return [], 0

    client = get_supabase()

    # ── Select fields for the summary list ───────────────────────────────────
    fields = (
        "id, search_id, business_name, category, location, address, "
        "phone, email, website, source_url, source_type, source_platform, "
        "fit_score, label, match_reason, suggested_action, "
        "confidence_level, source_confidence, sources_found, data_conflicts, "
        "enrichment_summary, enrichment_status, "
        "startup_stage, startup_sector, "
        "startup_funding_status, startup_founders, startup_investors, "
        "startup_founded_year, dpiit_recognized, startup_source_confidence, "
        "date_found"
    )

    # ── Count query (total before pagination) ─────────────────────────────────
    try:
        count_query = (
            client.table("qualified_leads")
            .select("id", count="exact")
            .eq("search_id", search_id)
        )
        if label_filter:
            count_query = count_query.eq("label", label_filter)
        count_result = count_query.execute()
        total = count_result.count or 0
    except Exception as exc:
        logger.warning("[leads_repo] Count query failed: %s — defaulting to 0", exc)
        total = 0

    # ── Data query with sorting and pagination ────────────────────────────────
    try:
        query = (
            client.table("qualified_leads")
            .select(fields)
            .eq("search_id", search_id)
            .order("fit_score", desc=True)
            .order("business_name", desc=False)
            .limit(limit)
            .offset(offset)
        )
        if label_filter:
            query = query.eq("label", label_filter)

        result = query.execute()
        leads = result.data or []
    except Exception as exc:
        logger.error(
            "[leads_repo] get_leads_for_search failed: search_id=%s error=%s",
            search_id, exc,
        )
        raise

    # ── Compute 1-based rank (position in score-ordered result) ───────────────
    for idx, lead in enumerate(leads):
        lead["rank"] = offset + idx + 1

    logger.debug(
        "[leads_repo] get_leads_for_search: search_id=%s total=%d returned=%d offset=%d filter=%s",
        search_id, total, len(leads), offset, label_filter,
    )
    return leads, total


def get_lead_by_id(lead_id: str, user_id: UUID) -> Optional[dict]:
    """
    Fetch a single qualified lead by ID with full detail fields.
    Verifies the lead belongs to a search owned by the authenticated user.

    Args:
        lead_id:  UUID string of the qualified lead.
        user_id:  Authenticated user's UUID.

    Returns:
        Full lead dict with all fields, or None if not found.

    Raises:
        ValueError: If the lead's search belongs to a different user.
        Exception:  On DB errors.
    """
    client = get_supabase()

    # ── Fetch full lead record ─────────────────────────────────────────────────
    try:
        result = (
            client.table("qualified_leads")
            .select("*")
            .eq("id", lead_id)
            .maybe_single()
            .execute()
        )
    except Exception as exc:
        logger.error("[leads_repo] get_lead_by_id DB error: lead_id=%s error=%s", lead_id, exc)
        raise

    lead = result.data
    if not lead:
        return None

    # ── Verify the lead's search belongs to this user ──────────────────────────
    search_row = _verify_search_ownership(str(lead["search_id"]), user_id)
    if search_row is None:
        # Search not found at all — treat as access denied
        raise ValueError(f"Lead {lead_id} belongs to an unknown search")

    # rank is not stored — compute it as 1 for single-lead detail
    lead["rank"] = 1

    logger.debug("[leads_repo] get_lead_by_id: lead_id=%s search_id=%s", lead_id, lead.get("search_id"))
    return lead
