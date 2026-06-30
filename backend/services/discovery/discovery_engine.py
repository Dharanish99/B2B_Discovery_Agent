"""
Discovery Engine Facade (DISC-002/003 orchestration).

Single entry point called by search_job.py Stage 2.
Orchestrates: Google Places → Tavily → website fetch → AI extraction → storage.

Called as: discovery_engine.run(search_id, queries, profile, target_location, desired_lead_count)

Architecture rules enforced here:
  - Worker only imports this module — no direct API client imports in search_job.py
  - Partial failure tolerance: one source failing does not abort the job
  - Collection cap: desired_lead_count × 3 prevents unbounded collection
  - DiscoveryError (all sources failed) propagates up to search_job for failed status
"""

import logging
import time

from config.settings import get_settings
from schemas.raw_lead_schemas import RawLeadCandidate
from services.ai import lead_extractor
from services.ai.lead_extractor import LeadExtractionInput
from services.discovery import google_places_client, raw_lead_storage, tavily_client, website_fetcher
# selenium_fetcher is DEPRECATED (Phase 16) — replaced by FetchStrategyRouter.
# The import is kept as a comment to document the removal.
# from services.discovery import selenium_fetcher  # noqa: E501 — REMOVED Phase 16
from services.discovery.exceptions import DiscoveryAuthError, DiscoveryError, DiscoveryRateLimitError


logger = logging.getLogger(__name__)


def run(
    search_id: str,
    queries: list[str],
    profile: dict,
    target_location: str,
    desired_lead_count: int = 20,
) -> int:
    """
    Full discovery pipeline for one search job.

    Args:
        search_id: UUID string of the search record.
        queries: List of AI-generated query strings (from AI-003).
        profile: Business profile dict (from business_profiles joined to search).
        target_location: Target city/region string.
        desired_lead_count: Soft cap hint. Stops collection at desired_lead_count * 3.

    Returns:
        int: Number of raw leads stored in the database.

    Raises:
        DiscoveryError: Only when ALL configured sources fail to return any candidates.
                        The caller (search_job.py) catches this and marks the search failed.
    """
    settings = get_settings()
    all_candidates: list[RawLeadCandidate] = []
    collection_cap = max(desired_lead_count * 3, 30)  # Minimum 30 even for small requests

    # Phase 16: one FetchStrategyRouter per discovery run — carries circuit breaker state
    from services.enrichment.fetchers.fetch_strategy_router import FetchStrategyRouter
    fetch_router = FetchStrategyRouter(settings)
    run_start = time.monotonic()

    logger.info(
        "[discovery] Starting for search_id=%s queries=%d cap=%d",
        search_id, len(queries), collection_cap,
    )

    # ── Source 1: Google Places ───────────────────────────────────────────────
    places_candidates: list[RawLeadCandidate] = []
    consecutive_failures = 0
    src1_start = time.monotonic()

    if settings.GOOGLE_PLACES_API_KEY:
        logger.info("[discovery] Google Places: processing %d queries", len(queries))
        for query in queries:
            if len(all_candidates) + len(places_candidates) >= collection_cap:
                logger.info("[discovery] Google Places: collection cap reached — stopping early")
                break
            try:
                results = google_places_client.search_places(query, settings)
                places_candidates.extend(results)
                consecutive_failures = 0
                time.sleep(settings.DISCOVERY_REQUEST_DELAY_SECONDS)
            except (DiscoveryAuthError, DiscoveryRateLimitError) as exc:
                logger.error("[discovery] Google Places fatal error: %s. Stopping source.", exc)
                break
            except Exception as exc:
                consecutive_failures += 1
                logger.error("[discovery] Google Places error on query=%r: %s", query, exc)
                if consecutive_failures >= 3:
                    logger.error("[discovery] 3 consecutive Google Places failures — stopping source")
                    break
        logger.info("[discovery] Google Places collected %d candidates", len(places_candidates))
    else:
        logger.warning("[discovery] GOOGLE_PLACES_API_KEY not set — skipping Google Places")

    all_candidates.extend(places_candidates)
    logger.info(
        "[discovery] Source 1 (Google Places): candidates=%d  duration_ms=%d",
        len(places_candidates), int((time.monotonic() - src1_start) * 1000),
    )

    # ── Source 2: Tavily ──────────────────────────────────────────────────────
    tavily_candidates: list[RawLeadCandidate] = []
    src2_start = time.monotonic()

    if settings.TAVILY_API_KEY:
        logger.info("[discovery] Tavily: processing %d queries", len(queries))
        for query in queries:
            if len(all_candidates) >= collection_cap:
                logger.info("[discovery] Tavily: collection cap reached — stopping early")
                break
            try:
                results = tavily_client.search_tavily(query, settings)
                tavily_candidates.extend(results)
                time.sleep(settings.DISCOVERY_REQUEST_DELAY_SECONDS)
            except (DiscoveryAuthError, DiscoveryRateLimitError) as exc:
                logger.error("[discovery] Tavily fatal error: %s. Stopping source.", exc)
                break
            except Exception as exc:
                logger.error("[discovery] Tavily error on query=%r: %s", query, exc)
        logger.info("[discovery] Tavily collected %d candidates", len(tavily_candidates))
    else:
        logger.warning("[discovery] TAVILY_API_KEY not set — skipping Tavily")

    all_candidates.extend(tavily_candidates)
    logger.info(
        "[discovery] Source 2 (Tavily): candidates=%d  duration_ms=%d",
        len(tavily_candidates), int((time.monotonic() - src2_start) * 1000),
    )

    # Guard: if all sources failed to return anything
    if not all_candidates:
        raise DiscoveryError(
            "All discovery sources failed or returned no candidates. "
            "Check API keys (GOOGLE_PLACES_API_KEY, TAVILY_API_KEY) and network connectivity."
        )

    logger.info("[discovery] Total candidates before enrichment: %d", len(all_candidates))

    # ── Website fetch + AI extraction ─────────────────────────────────────────
    enriched: list[RawLeadCandidate] = []

    for i, candidate in enumerate(all_candidates):
        url = candidate.api_website or (
            candidate.source_url if candidate.source_url.startswith("http") else None
        )

        # Skip Google Maps URLs for website fetch (they're not business websites)
        if url and "google.com/maps" in url:
            url = candidate.api_website  # Only use the actual website, not the Maps link

        # Phase 16: Use FetchStrategyRouter (static first, Playwright fallback if enabled).
        # Selenium is no longer called at runtime (SELENIUM_FETCHER_ENABLED=false by default).
        content: str | None = None
        if url and "google.com/maps" not in url:
            fetch_result = fetch_router.fetch(
                url,
                lead=candidate.__dict__ if hasattr(candidate, "__dict__") else {},
                purpose="discovery",
            )
            if fetch_result.success and fetch_result.text:
                content = fetch_result.text
                candidate.had_website_content = True
                if fetch_result.fallback_used:
                    logger.debug(
                        "[discovery] Playwright fallback used for %s (text=%d chars)",
                        url[:60], fetch_result.text_length,
                    )
            elif fetch_result.error:
                logger.debug(
                    "[discovery] Fetch failed for %s: fetcher=%s error=%s",
                    url[:60], fetch_result.fetcher, fetch_result.error,
                )

        # AI extraction (per-candidate)
        try:
            extraction_input = LeadExtractionInput(
                source_name=candidate.api_name,
                source_address=candidate.api_address,
                source_website=candidate.api_website,
                website_content=content,
                search_query=candidate.search_query_used,
                target_location=target_location,
            )
            ai_fields = lead_extractor.extract(extraction_input)
            candidate.ai_fields = ai_fields
        except Exception as exc:
            logger.warning("[discovery] AI extraction failed for candidate %d: %s", i, exc)
            # Continue with whatever API fields we have

        enriched.append(candidate)

    logger.info("[discovery] Enriched %d candidates", len(enriched))

    # ── Resolve fields ────────────────────────────────────────────────────────
    resolved = [raw_lead_storage.resolve_lead_fields(c) for c in enriched]

    # ── Filter: must have a resolved name ────────────────────────────────────
    valid = [
        c for c in resolved
        if c.resolved_name and len(c.resolved_name.strip()) > 1
    ]
    logger.info("[discovery] %d/%d candidates passed name filter", len(valid), len(resolved))

    # ── Store ─────────────────────────────────────────────────────────────────
    stored_count = raw_lead_storage.batch_insert_raw_leads(search_id, valid)
    raw_lead_storage.update_raw_leads_count(search_id, stored_count)

    total_ms = int((time.monotonic() - run_start) * 1000)
    logger.info(
        "[discovery] Done: stored=%d  valid=%d  enriched=%d  total_candidates=%d  "
        "search_id=%s  duration_ms=%d",
        stored_count, len(valid), len(enriched), len(all_candidates), search_id, total_ms,
    )
    return stored_count
