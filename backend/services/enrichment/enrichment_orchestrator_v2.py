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


def run_enrichment_v2(search_id: str) -> int:
    """
    V2 enrichment pass for one search.

    Args:
        search_id: UUID of the search record.

    Returns:
        Count of successfully enriched leads.

    Never raises — errors per-lead are caught internally.
    """
    logger.info("[enrichment_v2] Starting enrichment pass for search_id=%s", search_id)

    # ── Step 1: Run existing website enrichment (unchanged behavior) ──────────
    try:
        from services.discovery import enrichment_engine
        enriched_count = enrichment_engine.run(search_id=search_id)
        logger.info("[enrichment_v2] Website enrichment complete: enriched=%d", enriched_count)
    except Exception as exc:
        logger.error("[enrichment_v2] Website enrichment failed: %s", exc)
        enriched_count = 0

    # ── Step 2: Directory enrichment from source records ──────────────────────
    try:
        from services.enrichment.directory_enrichment_service import enrich_search_leads_from_directory
        dir_enriched = enrich_search_leads_from_directory(search_id)
        logger.info("[enrichment_v2] Directory enrichment: %d leads enriched", dir_enriched)
    except Exception as exc:
        logger.warning("[enrichment_v2] Directory enrichment failed: %s", exc)

    # ── Step 3: Cross-source validation on qualified leads ────────────────────
    try:
        _run_cross_source_validation(search_id)
    except Exception as exc:
        logger.warning("[enrichment_v2] Cross-source validation failed: %s", exc)

    return enriched_count


def _run_cross_source_validation(search_id: str) -> None:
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
        return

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
