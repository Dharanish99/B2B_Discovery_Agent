"""
Enrichment Orchestrator V2 (Phase 12 — Objective 14).

Called from search_job.py Stage 3 when DISCOVERY_V2_ENABLED=true.

Flow:
  1. Run existing enrichment_engine.run() (website fetch + AI extraction)
  2. Run directory enrichment from lead_source_records
  3. Run cross-source validation and build enrichment_summary
  4. Update qualified_leads with enrichment_summary and source_confidence

Does NOT rewrite website scraping — wraps the existing enrichment engine.
Existing fit_score is never modified here.

Returns: int — count of enriched leads (same contract as enrichment_engine.run())
"""

from __future__ import annotations

import logging

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


def run_enrichment_v2(search_id: str, search_mode: str = "normal") -> int:
    """
    V2 enrichment pass for one search.

    Args:
        search_id:   UUID of the search record.
        search_mode: "normal", "deep", or "full_pipeline_test" — controls cap.
                     Phase 25: each mode uses a separate enrichment cap.

    Returns:
        Count of successfully enriched leads.

    Never raises — errors per-lead are caught internally.
    """
    logger.info("[enrichment_v2] Starting enrichment pass for search_id=%s mode=%s", search_id, search_mode)
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
        trace.record_event(
            search_id=search_id,
            stage="enrichment",
            event_type="started",
            status="started",
            severity="info",
            message="Enrichment V2 started.",
        )
    except Exception:
        trace = None

    # ── Step 1: Run existing website enrichment (unchanged behavior) ──────────
    try:
        from services.discovery import enrichment_engine
        enriched_count = enrichment_engine.run(search_id=search_id, search_mode=search_mode)
        logger.info("[enrichment_v2] Website enrichment complete: enriched=%d", enriched_count)
    except Exception as exc:
        logger.error("[enrichment_v2] Website enrichment failed: %s", exc)
        if trace:
            trace.record_error(search_id, "website_enrichment", "Website enrichment failed.", exc)
        enriched_count = 0

    # ── Step 2: Directory enrichment from source records ──────────────────────
    dir_enriched = 0
    try:
        from services.enrichment.directory_enrichment_service import enrich_search_leads_from_directory
        dir_enriched = enrich_search_leads_from_directory(search_id)
        logger.info("[enrichment_v2] Directory enrichment: %d leads enriched", dir_enriched)
        if trace:
            trace.record_counts(
                search_id,
                "directory_enrichment",
                "Directory enrichment completed.",
                counts={"directory_records_used": dir_enriched},
            )
    except Exception as exc:
        logger.warning("[enrichment_v2] Directory enrichment failed: %s", exc)
        if trace:
            trace.record_warning(search_id, "directory_enrichment", "Directory enrichment failed.", metadata={"error": str(exc)[:200]})

    # ── Step 3: Cross-source validation on qualified leads ────────────────────
    try:
        validation_count = _run_cross_source_validation(search_id)
        if trace:
            trace.record_counts(
                search_id,
                "enrichment",
                "Enrichment V2 completed.",
                counts={
                    "website_enriched": enriched_count,
                    "directory_enriched": dir_enriched,
                    "cross_source_validated": validation_count,
                },
            )
    except Exception as exc:
        logger.warning("[enrichment_v2] Cross-source validation failed: %s", exc)
        if trace:
            trace.record_warning(search_id, "enrichment", "Cross-source validation failed.", metadata={"error": str(exc)[:200]})

    return enriched_count


def _run_cross_source_validation(search_id: str) -> int:
    """
    For each raw lead with multiple sources_found, build and store
    an enrichment_summary using the cross-source validation service.
    """
    from services.enrichment.cross_source_validation_service import (
        build_enrichment_summary,
        validate_phone_consistency,
        validate_website_consistency,
        validate_location_consistency,
    )

    client = get_supabase()

    try:
        result = (
            client.table("raw_leads")
            .select("id, business_name, phone, website, location, source_type, sources_found, data_conflicts")
            .eq("search_id", search_id)
            .execute()
        )
        leads = result.data or []
    except Exception as exc:
        logger.warning("[enrichment_v2] Could not fetch leads for cross-source validation: %s", exc)
        return 0

    for lead in leads:
        sources_found  = lead.get("sources_found") or [lead.get("source_type", "unknown")]
        data_conflicts = lead.get("data_conflicts") or []

        # For multi-source leads, fetch their source records
        source_records: list[dict] = []
        if len(sources_found) > 1:
            try:
                sr = (
                    client.table("lead_source_records")
                    .select("normalized_payload")
                    .eq("raw_lead_id", str(lead["id"]))
                    .execute()
                )
                source_records = [r.get("normalized_payload") or {} for r in (sr.data or [])]
            except Exception:
                source_records = [lead]

        sources_for_validation = source_records if source_records else [lead]

        phone_ok,    _ = validate_phone_consistency(sources_for_validation)
        website_ok,  _ = validate_website_consistency(sources_for_validation)
        location_ok, _ = validate_location_consistency(sources_for_validation)

        summary = build_enrichment_summary(
            lead=lead,
            sources_found=sources_found,
            phone_ok=phone_ok,
            website_ok=website_ok,
            location_ok=location_ok,
            conflicts=data_conflicts,
        )

        # Update raw_lead with validation results
        update: dict = {"enrichment_summary": summary[:1000]}
        if not phone_ok:
            existing_conflicts = lead.get("data_conflicts") or []
            if "conflicting_phone" not in existing_conflicts:
                existing_conflicts.append("conflicting_phone")
                update["data_conflicts"] = existing_conflicts

        try:
            client.table("raw_leads").update(update).eq("id", lead["id"]).execute()
        except Exception as exc:
            logger.debug("[enrichment_v2] Could not update enrichment_summary for lead %s: %s", lead["id"], exc)

    logger.info("[enrichment_v2] Cross-source validation complete for %d leads", len(leads))
    return len(leads)
