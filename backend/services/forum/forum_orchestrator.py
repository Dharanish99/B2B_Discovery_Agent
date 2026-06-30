"""
Forum Orchestrator (Phase 18 — Objective 13).

Main coordinator for Forum Intelligence.
Called from search_job.py after scoring completes.

Flow:
  1. Check FORUM_SIGNALS_ENABLED — exit early if false.
  2. Build forum queries from business_profile.
  3. Load enabled forum providers.
  4. Run providers safely (each provider failure does NOT fail orchestrator).
  5. Normalize raw records (already done inside each provider).
  6. Filter signals below FORUM_MIN_BUYING_INTENT_SCORE.
  7. Idempotency: delete existing forum_signals for this search.
  8. Save forum_signals in bulk.
  9. Build compact forum market summary.
  10. Update searches forum columns.
  11. Return report dict.

Failure rule:
  Forum failure must NEVER fail the main search.
  The run_forum_intelligence() function never raises.
"""

from __future__ import annotations

import logging
import time

from config.settings import get_settings
from services.forum.forum_query_builder import build_forum_queries
from services.forum.forum_provider_registry import get_enabled_forum_providers
from services.forum.forum_signals_repository import (
    delete_forum_signals_for_search,
    bulk_create_forum_signals,
    update_search_forum_summary,
)
from services.forum.forum_summary_builder import build_forum_market_summary

logger = logging.getLogger(__name__)


def run_forum_intelligence(
    search_id: str,
    business_profile: dict,
) -> dict:
    """
    Run the full Forum Intelligence pipeline for one search.

    Args:
        search_id:        UUID of the search being processed.
        business_profile: Profile dict from search record.

    Returns:
        Report dict with signal counts, errors, provider status.
        Never raises.
    """
    start = time.monotonic()
    report = _empty_report(search_id)

    try:
        s = get_settings()

        # ── Step 1: Master flag check ─────────────────────────────────────────
        if not s.FORUM_SIGNALS_ENABLED:
            report["enabled"] = False
            report["skipped_reason"] = "FORUM_SIGNALS_ENABLED=false"
            logger.debug(
                "[forum_orchestrator] Skipped: FORUM_SIGNALS_ENABLED=false"
            )
            return report

        report["enabled"] = True
        min_score  = getattr(s, "FORUM_MIN_BUYING_INTENT_SCORE", 40)
        max_total  = getattr(s, "FORUM_MAX_SIGNALS_PER_SEARCH", 50)

        # ── Step 2: Build forum queries ───────────────────────────────────────
        queries = build_forum_queries(business_profile)
        report["queries"] = queries

        if not queries:
            logger.warning(
                "[forum_orchestrator] No forum queries generated for search_id=%s",
                search_id,
            )

        # ── Step 3: Load enabled providers ────────────────────────────────────
        providers = get_enabled_forum_providers(business_profile)
        report["providers_run"] = [p.provider_name for p in providers]

        if not providers:
            logger.info(
                "[forum_orchestrator] No forum providers enabled for search_id=%s",
                search_id,
            )
            return report

        # ── Step 4: Run providers safely ──────────────────────────────────────
        all_signals: list = []
        for provider in providers:
            try:
                logger.info(
                    "[forum_orchestrator] Running provider=%s for search_id=%s",
                    provider.provider_name, search_id,
                )
                signals = provider.search(search_id, business_profile, queries)
                all_signals.extend(signals or [])
                logger.info(
                    "[forum_orchestrator] Provider %s returned %d signals",
                    provider.provider_name, len(signals or []),
                )
            except Exception as exc:
                err_msg = f"{provider.provider_name}: {type(exc).__name__}: {str(exc)[:100]}"
                report["providers_failed"].append(err_msg)
                report["errors"].append(err_msg)
                logger.warning(
                    "[forum_orchestrator] Provider %s FAILED (continuing): %s",
                    provider.provider_name, exc,
                )

        report["signals_found"] = len(all_signals)

        # ── Step 5: Filter by minimum buying intent ───────────────────────────
        kept = [s for s in all_signals if s.buying_intent_score >= min_score]
        kept = kept[:max_total]
        report["signals_saved"] = len(kept)
        report["high_intent_count"] = sum(
            1 for s in kept if s.buying_intent_score >= 70
        )

        # ── Step 6: Idempotency — delete existing signals ─────────────────────
        delete_forum_signals_for_search(search_id)

        # ── Step 7: Save signals ──────────────────────────────────────────────
        if kept:
            bulk_create_forum_signals(search_id, kept)
        else:
            logger.info(
                "[forum_orchestrator] No signals above min_score=%d to save for search_id=%s",
                min_score, search_id,
            )

        # ── Step 8: Build compact market summary ──────────────────────────────
        summary_data = build_forum_market_summary(kept)

        report["top_pain_points"] = summary_data.get("top_pain_points", [])
        report["top_keywords"]    = summary_data.get("top_keywords", [])
        report["suggested_search_queries"] = summary_data.get("suggested_search_queries", [])

        # ── Step 9: Update searches forum columns ─────────────────────────────
        update_search_forum_summary(
            search_id=search_id,
            summary=summary_data.get("summary", ""),
            count=len(kept),
            keywords=summary_data.get("top_keywords", []),
            pain_points=summary_data.get("top_pain_points", []),
        )

        duration_ms = int((time.monotonic() - start) * 1000)
        logger.info(
            "[forum_orchestrator] Completed for search_id=%s: "
            "found=%d saved=%d high_intent=%d duration_ms=%d",
            search_id,
            report["signals_found"],
            report["signals_saved"],
            report["high_intent_count"],
            duration_ms,
        )

        return report

    except Exception as exc:
        # Top-level catch — forum failure must never crash the worker
        err_msg = f"{type(exc).__name__}: {str(exc)[:200]}"
        report["errors"].append(err_msg)
        logger.error(
            "[forum_orchestrator] Unexpected error for search_id=%s: %s",
            search_id, exc, exc_info=True,
        )
        return report


def _empty_report(search_id: str) -> dict:
    return {
        "search_id":              search_id,
        "enabled":                False,
        "queries":                [],
        "signals_found":          0,
        "signals_saved":          0,
        "high_intent_count":      0,
        "top_pain_points":        [],
        "top_keywords":           [],
        "suggested_search_queries": [],
        "providers_run":          [],
        "providers_failed":       [],
        "errors":                 [],
        "skipped_reason":         None,
    }
