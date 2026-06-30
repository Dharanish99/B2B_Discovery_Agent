"""
Discovery Orchestrator V2 (Phase 12 — Objective 13).

Main entry point for the V2 discovery pipeline.
Called from search_job.py when DISCOVERY_V2_ENABLED=true.

Flow:
  1. Source router → decide which sources to run
  2. Provider registry → resolve enabled providers
  3. Run each provider safely (failure of one never stops others)
  4. Normalize all leads
  5. Store raw_leads in DB with V2 fields
  6. Store lead_source_records
  7. Run cross-source matching
  8. Calculate source_confidence per canonical lead
  9. Return canonical lead count (passed to qualification pipeline)

Fallback:
  If all V2 providers fail, falls back to existing discovery_engine.run().
  The search is NEVER marked failed just because JustDial or IndiaMART failed.

Returns:
  int — total raw leads stored (compatible with existing worker contract)
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Optional

from schemas.discovery_v2_schemas import (
    CrossSourceMatchResult,
    ProviderRunResult,
    RawLeadNormalized,
    SourceRouterDecision,
)
from services.discovery.normalization.cross_source_matcher import match_leads
from services.discovery.normalization.source_confidence_calculator import calculate_source_confidence
from services.discovery.provider_registry import build_default_registry
from services.discovery.source_router import SourceRouter
from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


def run_discovery_v2(
    search_id: str,
    business_profile: dict,
    queries: list[str],
    target_location: str,
    desired_lead_count: int = 20,
    search_mode: str = "normal",
    provider_mode: str = "auto",    # Phase 23
) -> int:
    """
    V2 discovery pipeline entry point.

    Args:
        search_id:          UUID of the search record.
        business_profile:   Full business profile dict.
        queries:            AI-generated query strings from Stage 1.
        target_location:    Target city/region string.
        desired_lead_count: Soft cap hint.
        search_mode:        "normal", "deep", or "full_pipeline_test".
        provider_mode:      "auto" (dynamic routing) or "all_enabled" (Phase 23 test mode).

    Returns:
        int: Number of raw leads stored in the database.

    Raises:
        DiscoveryError (from services.discovery.exceptions) if ALL discovery
        methods fail — this propagates to search_job.py to mark search failed.
    """
    from services.discovery.exceptions import DiscoveryError

    run_start = time.monotonic()
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
    except Exception:
        trace = None

    logger.info(
        "[discovery_v2] Starting: search_id=%s mode=%s provider_mode=%s queries=%d desired=%d",
        search_id, search_mode, provider_mode, len(queries), desired_lead_count,
    )
    if trace:
        trace.record_event(
            search_id=search_id,
            stage="discovery",
            event_type="started",
            status="started",
            severity="info",
            message="Discovery V2 started.",
            metadata={
                "search_mode": search_mode,
                "provider_mode": provider_mode,
                "query_count": len(queries),
                "desired_lead_count": desired_lead_count,
                "target_location": target_location,
            },
        )
        trace.record_event(
            search_id=search_id,
            stage="capability_snapshot",
            event_type="info",
            status="completed",
            severity="info",
            message="Capability snapshot loaded.",
            metadata=_capability_snapshot(),
        )

    # ── Step 1: Source routing ────────────────────────────────────────────────
    router   = SourceRouter()
    decision = router.select_sources(
        business_profile,
        search_mode=search_mode,
        provider_mode=provider_mode,    # Phase 23
        search_id=search_id,
    )

    logger.info(
        "[discovery_v2] Router decision: type=%s primary=%s secondary=%s skipped=%s",
        decision.search_type,
        decision.primary_sources,
        decision.secondary_sources,
        list(decision.skipped_sources.keys()),
    )

    # ── Step 2: Build provider registry and resolve enabled providers ─────────
    registry  = build_default_registry()
    # Phase 23/25: pass force_run=True when provider_mode="all_enabled" so
    # Full Pipeline Test Mode bypasses the secondary supports() filter that
    # would otherwise block JustDial/IndiaMART for non-matching profile types.
    force_run = (decision.provider_mode == "all_enabled")
    providers = registry.get_providers_for_decision(
        decision, business_profile, search_id=search_id, force_run=force_run
    )
    _persist_router_decision(search_id, decision)

    if not providers:
        logger.warning("[discovery_v2] No V2 providers available — falling back to V1")
        if trace:
            trace.record_warning(
                search_id,
                "discovery",
                "No V2 providers available; falling back to V1 discovery.",
                metadata={"skipped_sources": decision.skipped_sources},
            )
        return _fallback_to_v1(search_id, queries, business_profile, target_location, desired_lead_count)

    # ── Step 3: Run each provider ─────────────────────────────────────────────
    query_plan = {
        "queries":            queries,
        "target_location":    target_location,
        "desired_lead_count": desired_lead_count,
        "search_mode":        search_mode,
    }

    all_leads:       list[RawLeadNormalized] = []
    provider_results: list[ProviderRunResult] = []
    any_provider_succeeded = False

    for provider in providers:
        p_start = time.monotonic()
        try:
            if trace:
                trace.record_provider_started(
                    search_id,
                    provider.provider_name,
                    provider.source_type,
                    metadata={
                        "query_count": len(queries),
                        "desired_lead_count": desired_lead_count,
                        "search_mode": search_mode,
                    },
                )
            result = provider.discover(search_id, business_profile, query_plan)
            provider_results.append(result)
            duration_ms = result.duration_ms or int((time.monotonic() - p_start) * 1000)

            if result.success and result.leads:
                all_leads.extend(result.leads)
                any_provider_succeeded = True
                if trace:
                    trace.record_provider_completed(
                        search_id,
                        result.provider_name,
                        result.source_type,
                        counts={
                            "raw_items": len(result.leads),
                            "normalized": len(result.leads),
                            "rejected": 0,
                        },
                        metadata={"errors": result.errors[:3]},
                        duration_ms=duration_ms,
                    )
                logger.info(
                    "[discovery_v2] Provider %s: success leads=%d duration_ms=%d",
                    result.provider_name, len(result.leads), result.duration_ms,
                )
            else:
                if trace:
                    if result.success:
                        trace.record_provider_completed(
                            search_id,
                            result.provider_name,
                            result.source_type,
                            counts={"raw_items": 0, "normalized": 0, "rejected": 0},
                            metadata={"errors": result.errors[:3]},
                            duration_ms=duration_ms,
                        )
                    else:
                        trace.record_provider_failed(
                            search_id,
                            result.provider_name,
                            result.source_type,
                            "; ".join(result.errors) or "Provider returned unsuccessful result.",
                            metadata={"duration_ms": duration_ms},
                        )
                logger.warning(
                    "[discovery_v2] Provider %s: success=%s leads=0 errors=%s",
                    result.provider_name, result.success, result.errors[:2],
                )
        except Exception as exc:
            if trace:
                trace.record_provider_failed(
                    search_id,
                    provider.provider_name,
                    provider.source_type,
                    exc,
                    metadata={"duration_ms": int((time.monotonic() - p_start) * 1000)},
                )
            logger.error(
                "[discovery_v2] Provider %s raised unhandled exception: %s — continuing",
                provider.provider_name, exc,
            )

    # ── Fallback if all V2 providers failed ───────────────────────────────────
    if not any_provider_succeeded:
        logger.warning("[discovery_v2] All V2 providers failed — falling back to V1 pipeline")
        return _fallback_to_v1(search_id, queries, business_profile, target_location, desired_lead_count)

    logger.info("[discovery_v2] Total raw leads from all providers: %d", len(all_leads))

    # ── Step 4: Filter — must have business_name ──────────────────────────────
    valid_leads = [l for l in all_leads if l.business_name and l.business_name.strip()]
    if trace:
        trace.record_counts(
            search_id,
            "normalization",
            "Normalized provider records.",
            counts={
                "raw_items_received": len(all_leads),
                "normalized_success_count": len(valid_leads),
                "rejected_count": len(all_leads) - len(valid_leads),
                "rejection_reasons": {"missing_business_name": len(all_leads) - len(valid_leads)},
            },
        )
    logger.info("[discovery_v2] Valid leads after name filter: %d/%d", len(valid_leads), len(all_leads))

    # ── Step 4b: Similar-seller filter (Phase 26) ─────────────────────────────
    # Removes leads that are competitor companies or resellers of the same product/service
    # the user's own company sells. Only activates for software/SaaS profiles.
    seller_filtered_count  = 0
    seller_filtered_names: list[str] = []
    try:
        from services.qualification.similar_seller_filter import filter_similar_sellers
        similar_seller_input = [
            {
                "business_name":     lead.business_name,
                "category":          lead.category,
                "product_or_service": lead.product_or_service,
                "products":          lead.products or [],
                "_lead_ref":         lead,   # keep reference for re-assembly
            }
            for lead in valid_leads
        ]
        kept_dicts, filtered_tuples = filter_similar_sellers(similar_seller_input, business_profile)

        if filtered_tuples:
            filtered_ref_set = {id(d["_lead_ref"]) for d in [f[0] for f in filtered_tuples]}
            seller_filtered_names = [
                f[0].get("business_name", "?") for f in filtered_tuples[:5]
            ]
            seller_filtered_count = len(filtered_tuples)
            valid_leads = [l for l in valid_leads if id(l) not in filtered_ref_set]

            logger.info(
                "[discovery_v2] Similar-seller filter removed %d leads. Examples: %s",
                seller_filtered_count, seller_filtered_names,
            )
        else:
            logger.debug("[discovery_v2] Similar-seller filter: no leads removed.")
    except Exception as filter_exc:
        # Filter is non-critical — log and continue
        logger.warning(
            "[discovery_v2] Similar-seller filter error (non-critical): %s", filter_exc
        )

    if trace and seller_filtered_count > 0:
        try:
            trace.record_event(
                search_id=search_id,
                stage="normalization",
                event_type="similar_seller_filter",
                status="completed",
                severity="info",
                message=(
                    f"Similar-seller filter removed {seller_filtered_count} competitor/reseller leads."
                ),
                counts={
                    "filtered_count": seller_filtered_count,
                    "remaining_after_filter": len(valid_leads),
                },
                metadata={
                    "examples": seller_filtered_names,
                    "filter_active": True,
                },
            )
        except Exception:
            pass



    # ── Step 5: Store raw leads ───────────────────────────────────────────────
    stored_ids = _store_raw_leads_v2(search_id, valid_leads)
    if trace:
        trace.record_counts(
            search_id,
            "raw_lead_persistence",
            "Raw lead persistence completed.",
            counts={"attempted": len(valid_leads), "stored": len(stored_ids), "duplicates_or_failed": len(valid_leads) - len(stored_ids)},
        )
    logger.info("[discovery_v2] Stored %d raw leads", len(stored_ids))

    # ── Step 6: Store lead_source_records ────────────────────────────────────
    _store_lead_source_records(search_id, valid_leads)

    # ── Step 7: Cross-source matching ─────────────────────────────────────────
    canonical_results = match_leads(valid_leads)
    if trace:
        multi_source = sum(1 for item in canonical_results if len(item.sources_found) > 1)
        conflicts = sum(len(item.conflicts or []) for item in canonical_results)
        trace.record_counts(
            search_id,
            "cross_source_matching",
            "Cross-source matching completed.",
            counts={
                "input_leads": len(valid_leads),
                "canonical_leads": len(canonical_results),
                "duplicates_merged": max(len(valid_leads) - len(canonical_results), 0),
                "multi_source_leads": multi_source,
                "conflicts_found": conflicts,
            },
        )
    logger.info(
        "[discovery_v2] Cross-source match: %d raw → %d canonical",
        len(valid_leads), len(canonical_results),
    )

    # ── Step 8: Update source_confidence on raw_leads ─────────────────────────
    _update_source_confidence(search_id, canonical_results)
    if trace:
        boosted_count = sum(1 for item in canonical_results if len(item.sources_found) > 1)
        trace.record_counts(
            search_id,
            "source_confidence",
            "Source confidence update completed.",
            counts={"canonical_leads": len(canonical_results), "multi_source_boosted": boosted_count},
        )

    # ── Step 9: Update raw_leads_found counter ────────────────────────────────
    _update_raw_leads_count(search_id, len(stored_ids))

    total_ms = int((time.monotonic() - run_start) * 1000)
    logger.info(
        "[discovery_v2] Done: raw=%d canonical=%d providers=%d duration_ms=%d",
        len(stored_ids), len(canonical_results), len(providers), total_ms,
    )
    if trace:
        trace.record_event(
            search_id=search_id,
            stage="discovery",
            event_type="completed",
            status="completed",
            severity="info",
            message="Discovery V2 completed.",
            counts={
                "raw_leads": len(stored_ids),
                "canonical_leads": len(canonical_results),
                "providers_run": len(providers),
            },
            duration_ms=total_ms,
        )

    return len(stored_ids)


def _capability_snapshot() -> dict:
    from config.settings import get_settings
    settings = get_settings()
    return {
        "DISCOVERY_V2_ENABLED": bool(getattr(settings, "DISCOVERY_V2_ENABLED", False)),
        "APIFY_ENABLED": bool(getattr(settings, "APIFY_ENABLED", False)),
        "APIFY_JUSTDIAL_ENABLED": bool(getattr(settings, "APIFY_JUSTDIAL_ENABLED", False)),
        "APIFY_INDIAMART_ENABLED": bool(getattr(settings, "APIFY_INDIAMART_ENABLED", False)),
        "APIFY_TOKEN_PRESENT": bool(getattr(settings, "APIFY_TOKEN", "")),
        "STARTUP_SOURCES_ENABLED": bool(getattr(settings, "STARTUP_SOURCES_ENABLED", False)),
        "FORUM_SIGNALS_ENABLED": bool(getattr(settings, "FORUM_SIGNALS_ENABLED", False)),
        "PLAYWRIGHT_FETCHER_ENABLED": bool(getattr(settings, "PLAYWRIGHT_FETCHER_ENABLED", False)),
        "DEEP_SEARCH_ENABLED": bool(getattr(settings, "DEEP_SEARCH_ENABLED", False)),
        "TAVILY_API_KEY_PRESENT": bool(getattr(settings, "TAVILY_API_KEY", "")),
        "GOOGLE_PLACES_API_KEY_PRESENT": bool(getattr(settings, "GOOGLE_PLACES_API_KEY", "")),
    }


def _persist_router_decision(search_id: str, decision: SourceRouterDecision) -> None:
    """Best-effort persistence of the router decision for UI transparency."""
    try:
        from services import search_service

        selected_sources = list(dict.fromkeys(
            decision.primary_sources
            + decision.secondary_sources
            + decision.deep_validation_sources
        ))
        search_service.sync_update_source_router_decision(
            search_id=search_id,
            detected_search_type=decision.search_type,
            selected_sources=selected_sources,
            skipped_sources=decision.skipped_sources,
            source_router_decision=decision.model_dump(),
        )
    except Exception as exc:
        logger.warning("[discovery_v2] Could not persist router decision: %s", exc)


# ── Storage helpers ───────────────────────────────────────────────────────────

def _store_raw_leads_v2(
    search_id: str,
    leads: list[RawLeadNormalized],
) -> list[str]:
    """
    Insert normalized leads into raw_leads with V2 extra columns.
    Skips duplicates by source_url. Returns list of inserted IDs.
    """
    if not leads:
        return []

    client = get_supabase()

    # Fetch existing source_urls to dedup
    try:
        existing = (
            client.table("raw_leads")
            .select("source_url")
            .eq("search_id", search_id)
            .execute()
        )
        existing_urls: set[str] = {
            row["source_url"] for row in (existing.data or [])
            if row.get("source_url")
        }
    except Exception:
        existing_urls = set()

    inserted_ids: list[str] = []

    for lead in leads:
        # Dedup by source_url if present
        if lead.source_url and lead.source_url in existing_urls:
            continue

        row: dict = {
            "search_id":     search_id,
            "business_name": lead.business_name,
            "source_type":   lead.source_type,
            "date_found":    lead.date_found.isoformat(),
            # V2 extra fields
            "source_platform":      lead.source_platform,
            "external_source_id":   lead.external_source_id,
            "source_confidence":    lead.source_confidence,
            "raw_payload":          lead.raw_payload or {},
            "normalized_payload":   lead.normalized_payload or {},
            "sources_found":        [lead.source_type],
        }

        # Phase 17: persist startup enrichment if present
        if lead.startup_enrichment:
            row["startup_enrichment"] = lead.startup_enrichment
            # Also flatten top-level startup fields for indexed columns
            enr = lead.startup_enrichment
            if enr.get("stage"):
                row["startup_stage"] = enr["stage"]
            if enr.get("sector") or enr.get("industry"):
                row["startup_sector"] = enr.get("sector") or enr.get("industry")
            if enr.get("funding_status"):
                row["startup_funding_status"] = enr["funding_status"]
            if enr.get("founders"):
                row["startup_founders"] = enr["founders"]
            if enr.get("investors"):
                row["startup_investors"] = enr["investors"]
            if enr.get("founded_year"):
                row["startup_founded_year"] = enr["founded_year"]
            if enr.get("city"):
                row["startup_city"] = enr["city"]
            if enr.get("country"):
                row["startup_country"] = enr["country"]
            if enr.get("website"):
                row["startup_website"] = enr["website"]
            if enr.get("dpiit_recognized") is not None:
                row["dpiit_recognized"] = enr["dpiit_recognized"]

        # Optional core fields
        for field in ("category", "location", "address", "phone", "email", "website", "source_url"):
            val = getattr(lead, field, None)
            if val is not None:
                row[field] = val

        # search_query_used — required by existing schema, use source_type as fallback
        row["search_query_used"] = lead.source_type
        # confidence_level — required by existing schema
        row["confidence_level"] = "high" if lead.phone else ("medium" if lead.website else "low")

        try:
            result = client.table("raw_leads").insert(row).execute()
            if result.data:
                inserted_ids.append(str(result.data[0].get("id", "")))
            if lead.source_url:
                existing_urls.add(lead.source_url)
        except Exception as exc:
            logger.warning(
                "[discovery_v2] Failed to insert raw lead %r: %s",
                lead.business_name, exc,
            )

    return inserted_ids


def _store_lead_source_records(
    search_id: str,
    leads: list[RawLeadNormalized],
) -> None:
    """Store one lead_source_record row per raw lead."""
    if not leads:
        return

    client = get_supabase()
    for lead in leads:
        try:
            client.table("lead_source_records").insert({
                "search_id":               search_id,
                "source_type":             lead.source_type,
                "source_platform":         lead.source_platform,
                "source_url":              lead.source_url,
                "external_id":             lead.external_source_id,
                "raw_payload":             lead.raw_payload or {},
                "normalized_payload":      lead.normalized_payload or {},
                "confidence_contribution": lead.source_confidence,
            }).execute()
        except Exception as exc:
            logger.debug(
                "[discovery_v2] lead_source_records insert failed for %r: %s",
                lead.business_name, str(exc)[:100],
            )


def _update_source_confidence(
    search_id: str,
    canonical_results: list[CrossSourceMatchResult],
) -> None:
    """Update source_confidence on raw_leads for merged leads."""
    client = get_supabase()
    for result in canonical_results:
        if len(result.sources_found) < 2:
            continue  # no boost needed for singletons
        try:
            boosted = min(
                result.canonical_lead.source_confidence + result.confidence_boost,
                100,
            )
            # Update by business_name + search_id (best effort)
            client.table("raw_leads").update(
                {"source_confidence": boosted, "sources_found": result.sources_found}
            ).eq("search_id", search_id).eq(
                "business_name", result.canonical_lead.business_name
            ).execute()
        except Exception as exc:
            logger.debug("[discovery_v2] source_confidence update failed: %s", exc)


def _update_raw_leads_count(search_id: str, count: int) -> None:
    """Update searches.raw_leads_found counter."""
    try:
        get_supabase().table("searches").update(
            {"raw_leads_found": count}
        ).eq("id", search_id).execute()
    except Exception as exc:
        logger.error("[discovery_v2] Failed to update raw_leads_found: %s", exc)


def _fallback_to_v1(
    search_id: str,
    queries: list[str],
    profile: dict,
    target_location: str,
    desired_lead_count: int,
) -> int:
    """Fall back to the existing V1 discovery engine."""
    logger.warning("[discovery_v2] Falling back to V1 discovery engine")
    from services.discovery import discovery_engine
    return discovery_engine.run(
        search_id=search_id,
        queries=queries,
        profile=profile,
        target_location=target_location,
        desired_lead_count=desired_lead_count,
    )
