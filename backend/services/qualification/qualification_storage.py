"""
Qualification Storage Service (QUAL-004).

All database reads and writes for the Phase 7 qualification pipeline.
Uses the service role Supabase client — this runs inside the RQ worker,
no user JWT is available.

This module is the ONLY place in the qualification package that imports
from supabase — all other modules receive plain dicts from this module.
"""

import logging
from typing import Optional

from services.supabase_client import get_supabase
from schemas.qualification_schemas import FilterReason, QualifiedLeadRecord

logger = logging.getLogger(__name__)


# ── Read operations ────────────────────────────────────────────────────────────

def fetch_raw_leads_for_qualification(search_id: str) -> list[dict]:
    """
    Fetch all raw leads for a search that are ready for qualification:
      - qualification_status = 'pending'
      - enrichment_status != 'filtered'  (respect Phase 6 filtering)

    Returns all columns needed by filter, dedup, and merge stages.
    """
    try:
        supabase = get_supabase()
        result = (
            supabase.table("raw_leads")
            .select(
                "id, search_id, business_name, category, location, address, "
                "website, phone, email, source_url, source_type, description, "
                "confidence_level, date_found, api_place_id, resolved_location, "
                "services_offered, social_links, website_quality_score, "
                "enriched_description, enrichment_status, raw_data_json"
            )
            .eq("search_id", search_id)
            .eq("qualification_status", "pending")
            .neq("enrichment_status", "filtered")
            .execute()
        )
        return result.data or []
    except Exception as exc:
        logger.error(
            "[qual_storage] fetch_raw_leads_for_qualification failed: search_id=%s error=%s",
            search_id, exc,
        )
        raise


def fetch_business_profile_for_search(search_id: str) -> dict:
    """
    Fetch the business profile linked to a search.
    Returns the full profile including excluded_keywords, target_location,
    target_industries, and services_offered.

    Raises ValueError if search or profile not found.
    """
    try:
        supabase = get_supabase()
        # First get the search to find profile_id
        search_result = (
            supabase.table("searches")
            .select("id, business_profile_id, location")
            .eq("id", search_id)
            .single()
            .execute()
        )
        if not search_result.data:
            raise ValueError(f"Search not found: {search_id}")

        profile_id = search_result.data.get("business_profile_id")
        if not profile_id:
            raise ValueError(f"Search {search_id} has no linked business profile")

        profile_result = (
            supabase.table("business_profiles")
            .select(
                "id, business_name, business_description, services, "
                "target_client_types, target_industries, target_location, "
                "excluded_keywords, suggested_keywords"
            )
            .eq("id", profile_id)
            .single()
            .execute()
        )
        if not profile_result.data:
            raise ValueError(f"Business profile not found: {profile_id}")

        return profile_result.data

    except ValueError:
        raise
    except Exception as exc:
        logger.error(
            "[qual_storage] fetch_business_profile_for_search failed: "
            "search_id=%s error=%s", search_id, exc,
        )
        raise


# ── Write operations ───────────────────────────────────────────────────────────

def mark_leads_filtered(filtered: list[tuple[str, FilterReason]]) -> None:
    """
    Batch UPDATE raw_leads for all filtered records:
      qualification_status = 'filtered'
      filter_reason = reason.value

    Non-destructive — records are marked, never deleted.
    """
    if not filtered:
        return

    supabase = get_supabase()
    errors = 0

    for raw_lead_id, reason in filtered:
        try:
            supabase.table("raw_leads").update({
                "qualification_status": "filtered",
                "filter_reason": reason.value,
            }).eq("id", raw_lead_id).execute()
        except Exception as exc:
            logger.error(
                "[qual_storage] mark_leads_filtered failed for id=%s reason=%s: %s",
                raw_lead_id, reason.value, exc,
            )
            errors += 1

    if errors:
        logger.warning("[qual_storage] mark_leads_filtered: %d errors out of %d", errors, len(filtered))


def mark_leads_duplicate(member_ids: list[str], group_id: str) -> None:
    """
    Batch UPDATE raw_leads for all non-canonical group members:
      duplicate_group_id = group_id
      qualification_status = 'duplicate'

    Called for every member in a group — the canonical member's status is
    overwritten later by mark_lead_qualified.
    """
    if not member_ids:
        return

    supabase = get_supabase()
    errors = 0

    for raw_lead_id in member_ids:
        try:
            supabase.table("raw_leads").update({
                "duplicate_group_id": group_id,
                "qualification_status": "duplicate",
            }).eq("id", raw_lead_id).execute()
        except Exception as exc:
            logger.error(
                "[qual_storage] mark_leads_duplicate failed for id=%s: %s",
                raw_lead_id, exc,
            )
            errors += 1

    if errors:
        logger.warning("[qual_storage] mark_leads_duplicate: %d errors", errors)


def mark_lead_qualified(raw_lead_id: str, group_id: str) -> None:
    """
    UPDATE the canonical lead:
      qualification_status = 'qualified'
      duplicate_group_id = group_id

    Overwrites 'duplicate' status set by mark_leads_duplicate.
    """
    try:
        supabase = get_supabase()
        supabase.table("raw_leads").update({
            "qualification_status": "qualified",
            "duplicate_group_id": group_id,
        }).eq("id", raw_lead_id).execute()
    except Exception as exc:
        logger.error(
            "[qual_storage] mark_lead_qualified failed for id=%s: %s",
            raw_lead_id, exc,
        )
        raise


def delete_existing_qualified_leads(search_id: str) -> None:
    """
    DELETE all qualified_leads for this search_id.
    Required for idempotency — if the search is retried, start clean.
    """
    try:
        supabase = get_supabase()
        supabase.table("qualified_leads").delete().eq("search_id", search_id).execute()
        logger.debug("[qual_storage] Deleted existing qualified_leads for search_id=%s", search_id)
    except Exception as exc:
        logger.error(
            "[qual_storage] delete_existing_qualified_leads failed: search_id=%s error=%s",
            search_id, exc,
        )
        raise


def batch_insert_qualified_leads(leads: list[QualifiedLeadRecord]) -> int:
    """
    INSERT all QualifiedLeadRecord objects into the qualified_leads table.
    On individual insert failure: log and continue.
    Returns count of successfully inserted records.
    """
    if not leads:
        return 0

    supabase = get_supabase()
    inserted = 0

    for lead in leads:
        try:
            row = {
                "search_id":             lead.search_id,
                "raw_lead_id":           lead.raw_lead_id,
                "duplicate_group_id":    lead.duplicate_group_id,
                "merged_sources":        lead.merged_sources,
                "business_name":         lead.business_name,
                "category":              lead.category,
                "location":              lead.location,
                "address":               lead.address,
                "phone":                 lead.phone,
                "email":                 lead.email,
                "website":               lead.website,
                "description":           lead.description,
                "source_url":            lead.source_url,
                "source_type":           lead.source_type,
                "confidence_level":      lead.confidence_level,
                "services_offered":      lead.services_offered or [],
                "social_links":          lead.social_links,
                "website_quality_score": lead.website_quality_score,
                # Phase 8 scoring fields — null at insert time
                "fit_score":             None,
                "label":                 None,
                "match_reason":          None,
                "suggested_action":      None,
                "rank":                  None,
                "date_found":            lead.date_found,
            }
            # Remove None values to let DB defaults apply where appropriate
            # (but keep explicit None for Phase 8 fields — they are nullable)
            supabase.table("qualified_leads").insert(row).execute()
            inserted += 1
        except Exception as exc:
            logger.error(
                "[qual_storage] Failed to insert qualified lead '%s': %s",
                lead.business_name, exc,
            )

    logger.info(
        "[qual_storage] batch_insert_qualified_leads: %d/%d inserted",
        inserted, len(leads),
    )
    return inserted


def update_search_qualification_counts(
    search_id: str,
    qualified_count: int,
    duplicates_removed: int,
) -> None:
    """
    UPDATE searches table with qualification result counters.
    """
    try:
        supabase = get_supabase()
        supabase.table("searches").update({
            "qualified_leads":    qualified_count,
            "duplicates_removed": duplicates_removed,
        }).eq("id", search_id).execute()
    except Exception as exc:
        logger.error(
            "[qual_storage] update_search_qualification_counts failed: "
            "search_id=%s error=%s", search_id, exc,
        )
        raise
