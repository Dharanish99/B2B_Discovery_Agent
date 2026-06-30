"""
Enrichment Engine Orchestrator (Phase 6 — Objective 4).

Called from search_job.py Stage 3 to run a full enrichment pass over the
raw leads persisted by Phase 5's discovery engine.

For each lead:
  1. Multi-page website fetch (homepage + contact + about)
  2. Rule-based website quality analysis
  3. Deep AI extraction of services, social links, description
  4. Write enriched fields back to raw_leads row (UPDATE only)

Fault-tolerant: one failed lead never aborts the pass.
Per-lead timeout budget: 30 seconds enforced via time tracking.
Hard cap: ENRICHMENT_MAX_LEADS (default 100) leads per pass.
"""

import logging
import time
from datetime import datetime, timezone

from config.settings import get_settings
from schemas.enrichment_schemas import (
    EnrichedLeadFields,
    EnrichmentResult,
    EnrichmentStatus,
)
from services.discovery import enrichment_storage, multi_page_fetcher, website_quality
from services.ai.enrichment_extractor import extract_enriched_fields

logger = logging.getLogger(__name__)

_PER_LEAD_TIMEOUT = 90  # seconds — per-lead budget across all fetches + AI call


def run(search_id: str, search_mode: str = "normal") -> int:
    """
    Full enrichment pass for one search.

    Args:
        search_id:   UUID of the search record.
        search_mode: "normal", "deep", or "full_pipeline_test" — controls cap.
                     Phase 25: each mode uses a separate cap from settings.

    Returns:
        Count of successfully enriched leads.

    Never raises — all errors are caught per-lead and marked 'failed'.
    """
    settings = get_settings()
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
    except Exception:
        trace = None

    # Phase 25: use per-mode enrichment cap
    if search_mode == "full_pipeline_test":
        enrichment_cap = getattr(settings, "ENRICHMENT_MAX_LEADS_FULL_TEST", settings.ENRICHMENT_MAX_LEADS)
    elif search_mode == "deep":
        enrichment_cap = getattr(settings, "ENRICHMENT_MAX_LEADS_DEEP", settings.ENRICHMENT_MAX_LEADS)
    else:  # normal
        enrichment_cap = getattr(settings, "ENRICHMENT_MAX_LEADS_NORMAL", settings.ENRICHMENT_MAX_LEADS)

    leads = enrichment_storage.fetch_leads_for_enrichment(
        search_id,
        max_leads=enrichment_cap,
    )

    logger.info(
        "[enrichment] Starting enrichment pass: %d leads (cap=%d mode=%s) search_id=%s",
        len(leads), enrichment_cap, search_mode, search_id,
    )

    enriched_count = 0
    skipped_no_url = 0
    failed_count = 0
    websites_attempted = 0
    website_successes = 0
    emails_found = 0
    phones_found = 0

    for lead in leads:
        raw_lead_id = str(lead["id"])
        url = lead.get("website") or lead.get("source_url")

        # ── Skip leads with no usable URL ─────────────────────────────────────
        if not url or not url.startswith("http"):
            logger.debug("[enrichment] Skipping lead %s — no URL", raw_lead_id)
            enrichment_storage.mark_lead_skipped(raw_lead_id)
            skipped_no_url += 1
            continue

        lead_start = time.monotonic()

        try:
            # ── Multi-page website fetch ───────────────────────────────────────
            websites_attempted += 1
            multi_result = multi_page_fetcher.fetch_multi_page_content(url, settings)
            if multi_result.combined_text:
                website_successes += 1

            elapsed = time.monotonic() - lead_start
            if elapsed > _PER_LEAD_TIMEOUT:
                raise TimeoutError(
                    f"Per-lead timeout exceeded ({elapsed:.1f}s) during fetch"
                )

            # ── Rule-based quality analysis ────────────────────────────────────
            quality_signal = website_quality.analyse_website_quality(
                root_url=url,
                raw_html=multi_result.raw_html,
                multi_page_result=multi_result,
            )
            if quality_signal.has_email_visible:
                emails_found += 1
            if quality_signal.has_phone_visible:
                phones_found += 1

            # ── Deep AI extraction ─────────────────────────────────────────────
            ai_fields: EnrichedLeadFields = EnrichedLeadFields()   # safe default

            if multi_result.combined_text:
                elapsed = time.monotonic() - lead_start
                if elapsed > _PER_LEAD_TIMEOUT:
                    raise TimeoutError(
                        f"Per-lead timeout exceeded ({elapsed:.1f}s) before AI call"
                    )
                ai_fields = extract_enriched_fields(
                    source_name     = lead.get("business_name"),
                    source_website  = url,
                    target_location = lead.get("location") or "",
                    combined_text   = multi_result.combined_text,
                )
            else:
                logger.debug(
                    "[enrichment] No website content for lead %s — skipping AI extraction",
                    raw_lead_id,
                )

            # ── Prefer HTML-discovered social links (more reliable than AI) ────
            if multi_result.social_links:
                ai_fields.social_links = multi_result.social_links

            # ── Build and persist enrichment result ────────────────────────────
            result = EnrichmentResult(
                raw_lead_id       = raw_lead_id,
                enrichment_status = EnrichmentStatus.ENRICHED,
                ai_fields         = ai_fields,
                website_quality   = quality_signal,
                enriched_at       = datetime.now(timezone.utc),
            )

            enrichment_storage.update_lead_enrichment(result)
            enriched_count += 1

            logger.debug(
                "[enrichment] Lead %s enriched: quality=%d services=%d",
                raw_lead_id,
                quality_signal.quality_score,
                len(ai_fields.services_offered),
            )

        except Exception as exc:
            logger.error(
                "[enrichment] Lead %s failed: %s", raw_lead_id, exc, exc_info=False
            )
            enrichment_storage.mark_lead_failed(raw_lead_id, str(exc)[:300])
            failed_count += 1

        time.sleep(settings.ENRICHMENT_REQUEST_DELAY_SECONDS)

    logger.info(
        "[enrichment] Pass complete: enriched=%d/%d, search_id=%s",
        enriched_count, len(leads), search_id,
    )
    if trace:
        trace.record_counts(
            search_id,
            "website_enrichment",
            "Website enrichment completed.",
            counts={
                "leads_considered": len(leads),
                "leads_enriched": enriched_count,
                "leads_skipped_no_url": skipped_no_url,
                "leads_skipped_due_to_cap": 0,  # leads fetched = already capped
                "failed": failed_count,
                "websites_attempted": websites_attempted,
                "website_successes": website_successes,
                "emails_found": emails_found,
                "phones_found": phones_found,
            },
            metadata={
                "enrichment_cap": enrichment_cap,
                "search_mode": search_mode,
                "playwright_enabled": getattr(settings, "PLAYWRIGHT_FETCHER_ENABLED", False),
            },
        )
    return enriched_count
