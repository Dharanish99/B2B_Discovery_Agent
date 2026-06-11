"""
Export Service — shared data layer for CSV and Excel export (Phase 11, EXPORT-003).

Provides:
  prepare_export_data(search_id, user_id, label_filter) -> (leads, search_meta)

Responsibilities:
  - Verify search ownership and completed status (403, 409).
  - Enforce the 500-lead size limit (400).
  - Fetch all leads via the shared leads_repository layer.
  - Apply field transformations for export:
      * confidence_level: float → "85%" string (or "" if null).
      * date_found: datetime → "YYYY-MM-DD" string (or "" if null).
      * All other null values left as None (Excel builder handles them natively).
  - Fetch search metadata dict for the Search Info sheet.
  - Return (transformed_leads: list[dict], search_meta: dict).

This module is intentionally free of file-format concerns — it returns plain
dicts only. Both csv_builder and excel_builder consume the same prepared data.
"""

import logging
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status

from database.leads_repository import get_leads_for_search
from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)

MAX_EXPORT_LEADS = 500


def _fetch_search_meta(search_id: str) -> dict:
    """
    Fetch search record + joined business_profile for the Search Info sheet.
    Returns an empty dict on error (non-fatal — export continues without meta).
    """
    client = get_supabase()
    try:
        result = (
            client.table("searches")
            .select(
                "id, location, created_at, raw_leads_found, qualified_leads, "
                "duplicates_removed, hot_leads_count, warm_leads_count, "
                "business_profiles(target_industries)"
            )
            .eq("id", search_id)
            .maybe_single()
            .execute()
        )
        if not result.data:
            return {}

        row = result.data
        bp  = row.get("business_profiles") or {}

        industries = bp.get("target_industries") or []
        if isinstance(industries, str):
            industries = [industries]

        return {
            "search_id":         search_id,
            "location":          row.get("location", ""),
            "target_industries": industries,
            "created_at":        row.get("created_at", ""),
            "raw_leads_found":   row.get("raw_leads_found", 0),
            "qualified_leads":   row.get("qualified_leads", 0),
            "duplicates_removed":row.get("duplicates_removed", 0),
            "hot_leads_count":   row.get("hot_leads_count", 0),
            "warm_leads_count":  row.get("warm_leads_count", 0),
        }
    except Exception as exc:
        logger.error("[export_service] _fetch_search_meta failed: search_id=%s error=%s", search_id, exc)
        return {}


def _transform_lead(lead: dict) -> dict:
    """
    Apply export-specific field transformations to a single lead dict.

    - confidence_level: float → "XX%" string, or "" if None.
    - date_found: ISO datetime string → "YYYY-MM-DD", or "" if None.
    - All other None values are kept as None (Excel renders as empty cell).
    """
    out = dict(lead)

    # confidence_level: 0.85 → "85%"
    cl = out.get("confidence_level")
    if cl is not None:
        try:
            out["confidence_level"] = f"{int(round(float(cl) * 100))}%"
        except (TypeError, ValueError):
            out["confidence_level"] = ""
    else:
        out["confidence_level"] = ""

    # date_found: "2026-06-05T12:00:00+05:30" → "2026-06-05"
    df = out.get("date_found")
    if df is not None:
        try:
            out["date_found"] = str(df)[:10]
        except Exception:
            out["date_found"] = ""
    else:
        out["date_found"] = ""

    return out


def prepare_export_data(
    search_id: str,
    user_id: UUID,
    label_filter: Optional[str] = None,
) -> tuple[list[dict], dict]:
    """
    Prepare leads and search metadata for export.

    Args:
        search_id:    UUID string of the completed search.
        user_id:      Authenticated user UUID (ownership enforcement).
        label_filter: Optional DB label string (e.g. "Hot Lead").

    Returns:
        (transformed_leads, search_meta) — both consumed by csv_builder / excel_builder.

    Raises:
        HTTPException 403: Search not found or owned by different user.
        HTTPException 409: Search is not completed.
        HTTPException 400: Lead count exceeds MAX_EXPORT_LEADS.
        HTTPException 500: Unexpected DB error.
    """
    # ── 1. Ownership + status check via _verify_search_ownership in leads_repo ─
    try:
        # Use limit=1 to do a cheap check and get the total count
        leads_page1, total = get_leads_for_search(
            search_id=search_id,
            user_id=user_id,
            label_filter=label_filter,
            limit=1,
            offset=0,
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Search not found or access denied.",
        )
    except Exception as exc:
        logger.error("[export_service] prepare_export_data failed: search_id=%s error=%s", search_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export generation failed. Please try again.",
        )

    # ── 2. Verify search is completed ────────────────────────────────────────
    # We must check status explicitly because leads_repo doesn't enforce it.
    client = get_supabase()
    try:
        search_row = (
            client.table("searches")
            .select("status")
            .eq("id", search_id)
            .maybe_single()
            .execute()
        )
    except Exception as exc:
        logger.error("[export_service] status check failed: %s", exc)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Export generation failed. Please try again.")

    if not search_row.data:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Search not found or access denied.")

    if search_row.data.get("status") != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Export is only available for completed searches.",
        )

    # ── 3. Size limit check ───────────────────────────────────────────────────
    if total > MAX_EXPORT_LEADS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "This search has too many leads for direct export. "
                "Please filter by label and export each tier separately."
            ),
        )

    # ── 4. Fetch all leads (up to MAX_EXPORT_LEADS) ───────────────────────────
    if total == 0:
        return [], _fetch_search_meta(search_id)

    try:
        all_leads, _ = get_leads_for_search(
            search_id=search_id,
            user_id=user_id,
            label_filter=label_filter,
            limit=MAX_EXPORT_LEADS,
            offset=0,
        )
    except ValueError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Search not found or access denied.")
    except Exception as exc:
        logger.error("[export_service] full fetch failed: search_id=%s error=%s", search_id, exc)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Export generation failed. Please try again.")

    # ── 5. Transform fields ───────────────────────────────────────────────────
    transformed = [_transform_lead(lead) for lead in all_leads]

    # ── 6. Fetch search metadata ──────────────────────────────────────────────
    search_meta = _fetch_search_meta(search_id)

    logger.info(
        "[export_service] Prepared %d leads for export: search_id=%s label_filter=%s",
        len(transformed), search_id, label_filter,
    )
    return transformed, search_meta
