"""
Qualification Engine Orchestrator (QUAL-001 → QUAL-004).

Runs the full qualification pipeline for one search in strict stage order:
  1. Irrelevance filter (QUAL-001)
  2. Duplicate detection (QUAL-002)
  3. Canonical selection + merge (QUAL-003)
  4. Qualified lead storage (QUAL-004)

Called by search_job.py Stage 4 ("Removing duplicates").
Returns count of qualified leads stored.

No AI calls in this module. ADR-004.
"""

import logging

from config.settings import get_settings
from schemas.qualification_schemas import QualifiedLeadRecord
from services.qualification import (
    irrelevance_filter,
    duplicate_detector,
    lead_merger,
    qualification_storage,
)

logger = logging.getLogger(__name__)


def run(search_id: str) -> int:
    """
    Full qualification pipeline for one search.

    Pipeline:
      fetch inputs → filter → dedup → merge → store

    Args:
        search_id: UUID string of the search record.

    Returns:
        Count of qualified leads stored in qualified_leads table.

    Never raises — all exceptions propagate to the worker's top-level handler
    which marks the search as failed.
    """
    settings = get_settings()
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
    except Exception:
        trace = None

    # ── Fetch inputs ──────────────────────────────────────────────────────────
    raw_leads = qualification_storage.fetch_raw_leads_for_qualification(search_id)
    profile   = qualification_storage.fetch_business_profile_for_search(search_id)

    if not raw_leads:
        logger.warning(
            "[qualification] No raw leads to process for search_id=%s", search_id
        )
        qualification_storage.update_search_qualification_counts(search_id, 0, 0)
        if trace:
            trace.record_counts(
                search_id,
                "qualification",
                "Qualification skipped because no raw leads were available.",
                counts={"input_leads": 0, "qualified_count": 0},
            )
        return 0

    logger.info(
        "[qualification] Starting pipeline: %d raw leads, search_id=%s",
        len(raw_leads), search_id,
    )

    target_location   = profile.get("target_location") or ""
    excluded_keywords = profile.get("excluded_keywords") or []

    # ── Stage 1: Irrelevance filter (QUAL-001) ────────────────────────────────
    passed_leads, filtered_list = irrelevance_filter.filter_raw_leads(
        leads             = raw_leads,
        target_location   = target_location,
        excluded_keywords = excluded_keywords,
        settings          = settings,
    )
    qualification_storage.mark_leads_filtered(filtered_list)
    filter_reason_counts: dict[str, int] = {}
    for _, reason in filtered_list:
        reason_key = getattr(reason, "value", str(reason))
        filter_reason_counts[reason_key] = filter_reason_counts.get(reason_key, 0) + 1
    logger.info(
        "[qualification] Filter complete: %d passed, %d filtered",
        len(passed_leads), len(filtered_list),
    )

    if not passed_leads:
        logger.warning(
            "[qualification] All %d leads filtered — search_id=%s",
            len(filtered_list), search_id,
        )
        qualification_storage.update_search_qualification_counts(search_id, 0, 0)
        if trace:
            trace.record_counts(
                search_id,
                "qualification",
                "All raw leads were filtered during qualification.",
                counts={
                    "input_leads": len(raw_leads),
                    "invalid_removed": filter_reason_counts.get("no_business_name", 0),
                    "irrelevant_removed": len(filtered_list),
                    "qualified_count": 0,
                    "filter_reasons": filter_reason_counts,
                },
            )
        return 0

    # ── Stage 2: Duplicate detection (QUAL-002) ───────────────────────────────
    groups = duplicate_detector.detect_duplicates(passed_leads)
    total_leads        = len(passed_leads)
    total_groups       = len(groups)
    duplicates_removed = total_leads - total_groups

    logger.info(
        "[qualification] Dedup complete: %d leads → %d groups (%d duplicates removed)",
        total_leads, total_groups, duplicates_removed,
    )

    leads_by_id = {str(lead["id"]): lead for lead in passed_leads}

    # ── Stage 3: Merge + canonical selection (QUAL-003) ───────────────────────
    qualified_records: list[QualifiedLeadRecord] = []

    for group in groups:
        # Mark ALL members with group_id (status = 'duplicate' initially)
        qualification_storage.mark_leads_duplicate(
            member_ids = group.member_ids,
            group_id   = group.group_id,
        )

        # Merge fields → build QualifiedLeadRecord
        merged = lead_merger.merge_group(group, leads_by_id)
        merged.search_id = search_id
        qualified_records.append(merged)

        # Override canonical member's status → 'qualified'
        qualification_storage.mark_lead_qualified(
            raw_lead_id = group.canonical_id,
            group_id    = group.group_id,
        )

    logger.info(
        "[qualification] Merge complete: %d qualified lead records ready",
        len(qualified_records),
    )

    # ── Stage 4: Store qualified leads (QUAL-004) ─────────────────────────────
    qualification_storage.delete_existing_qualified_leads(search_id)
    stored_count = qualification_storage.batch_insert_qualified_leads(qualified_records)
    qualification_storage.update_search_qualification_counts(
        search_id          = search_id,
        qualified_count    = stored_count,
        duplicates_removed = duplicates_removed,
    )
    if trace:
        trace.record_counts(
            search_id,
            "qualification",
            "Qualification completed.",
            counts={
                "input_leads": len(raw_leads),
                "passed_filter": len(passed_leads),
                "invalid_removed": filter_reason_counts.get("no_business_name", 0),
                "duplicates_removed": duplicates_removed,
                "irrelevant_removed": len(filtered_list),
                "location_mismatch_removed": filter_reason_counts.get("location_mismatch", 0),
                "training_job_institute_filtered": (
                    filter_reason_counts.get("job_posting", 0)
                    + filter_reason_counts.get("training_institute", 0)
                ),
                "qualified_count": stored_count,
                "filter_reasons": filter_reason_counts,
            },
        )

    logger.info(
        "[qualification] Pipeline complete: stored=%d, dupes_removed=%d, search_id=%s",
        stored_count, duplicates_removed, search_id,
    )
    return stored_count
