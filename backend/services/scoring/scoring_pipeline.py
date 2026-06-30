"""
Scoring Pipeline Orchestrator (SCORE-001 → AI-005).

Runs the full Phase 8 scoring pass for a single search:
  1. Fetch the linked business profile
  2. Fetch all unscored qualified leads (WHERE fit_score IS NULL — idempotent)
  3. For each lead: calculate FitScore, assign label, recommend action, generate AI reason
  4. Persist results to qualified_leads table (UPDATE)
  5. Count lead tiers, persist final counts to searches table
  6. Mark search as completed

Called by search_job.py Stage 5 (Ranking leads).
Returns a summary dict: {scored, hot, warm, low_priority, not_relevant}

No external API calls (Google, Tavily, websites) — reads only from the DB.
ADR-004 compliant: FitScore is deterministic rule-based. AI is only used
for the human-readable match reason (AI-005).
"""

import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional

from services.supabase_client import get_supabase
from services.scoring.fit_score_calculator import calculate_fit_score
from services.scoring.label_assigner import (
    assign_label,
    HOT_LEAD,
    WARM_LEAD,
    LOW_PRIORITY,
    NOT_RELEVANT,
)
from services.scoring.action_recommender import recommend_action
from agents.match_reason_generator import generate_match_reason
from services.qualification.qualification_storage import fetch_business_profile_for_search

logger = logging.getLogger(__name__)


# ── DB helpers ────────────────────────────────────────────────────────────────

def _fetch_unscored_leads(search_id: str) -> list[dict]:
    """
    Fetch all qualified_leads for this search where fit_score IS NULL.
    This makes the pipeline idempotent — retrying a partially scored search
    only processes the remaining unscored leads.
    """
    try:
        supabase = get_supabase()
        result = (
            supabase.table("qualified_leads")
            .select(
                "id, search_id, business_name, category, location, address, "
                "website, phone, email, source_type, confidence_level, "
                "description, source_url, services_offered, "
                "website_quality_score, fit_score"
            )
            .eq("search_id", search_id)
            .is_("fit_score", "null")
            .execute()
        )
        return result.data or []
    except Exception as exc:
        logger.error(
            "[scoring_pipeline] _fetch_unscored_leads failed: search_id=%s error=%s",
            search_id, exc,
        )
        raise


def _persist_lead_scoring(
    lead_id: str,
    fit_score: int,
    label: str,
    match_reason: str,
    suggested_action: str,
    factor_breakdown: dict,
) -> bool:
    """
    UPDATE a single qualified_lead row with scoring results.
    Returns True on success, False on failure (caller continues to next lead).
    """
    try:
        supabase = get_supabase()
        supabase.table("qualified_leads").update({
            "fit_score":        fit_score,
            "label":            label,
            "match_reason":     match_reason[:500] if match_reason else match_reason,
            "suggested_action": suggested_action,
            "factor_breakdown": factor_breakdown,
        }).eq("id", lead_id).execute()
        return True
    except Exception as exc:
        logger.error(
            "[scoring_pipeline] _persist_lead_scoring failed: lead_id=%s error=%s",
            lead_id, exc,
        )
        return False


def _persist_search_completion(
    search_id: str,
    hot_count: int,
    warm_count: int,
) -> None:
    """
    UPDATE searches table with tier counts, status=completed, completed_at.
    """
    try:
        supabase = get_supabase()
        supabase.table("searches").update({
            "hot_leads_count":  hot_count,
            "warm_leads_count": warm_count,
            "status":           "completed",
            "completed_at":     datetime.now(timezone.utc).isoformat(),
            "progress_stage":   None,  # Clear stage on completion
            "updated_at":       datetime.now(timezone.utc).isoformat(),
        }).eq("id", search_id).execute()
        logger.info(
            "[scoring_pipeline] Search completed: search_id=%s hot=%d warm=%d",
            search_id, hot_count, warm_count,
        )
    except Exception as exc:
        logger.error(
            "[scoring_pipeline] _persist_search_completion failed: search_id=%s error=%s",
            search_id, exc,
        )
        raise


# ── Public orchestrator ───────────────────────────────────────────────────────

def run_scoring_pipeline(search_id: str) -> dict:
    """
    Full Phase 8 scoring pipeline for a single search.

    Pipeline:
      fetch profile → fetch unscored leads → score each → persist → update search

    Args:
        search_id: UUID string of the search record.

    Returns:
        Summary dict:
        {
            "scored":        int,
            "hot":           int,
            "warm":          int,
            "low_priority":  int,
            "not_relevant":  int,
            "errors":        int,
        }

    Raises only on critical failures (profile not found, DB unreachable for reads).
    Individual lead scoring errors are caught and logged; pipeline always finishes.
    """
    start_time = time.monotonic()
    logger.info("[scoring_pipeline] Starting: search_id=%s", search_id)
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
    except Exception:
        trace = None

    # ── Fetch business profile ─────────────────────────────────────────────────
    profile = fetch_business_profile_for_search(search_id)

    # ── Fetch unscored leads ───────────────────────────────────────────────────
    leads = _fetch_unscored_leads(search_id)

    if not leads:
        logger.info(
            "[scoring_pipeline] No unscored leads for search_id=%s "
            "(already scored or empty qualification result)", search_id,
        )
        # Still mark search completed if all leads were already scored
        _persist_search_completion(search_id, 0, 0)
        return {"scored": 0, "hot": 0, "warm": 0, "low_priority": 0, "not_relevant": 0, "errors": 0}

    logger.info(
        "[scoring_pipeline] Scoring %d unscored leads for search_id=%s",
        len(leads), search_id,
    )

    # ── Score each lead ────────────────────────────────────────────────────────
    counters = {HOT_LEAD: 0, WARM_LEAD: 0, LOW_PRIORITY: 0, NOT_RELEVANT: 0}
    scored_count = 0
    error_count  = 0
    score_values: list[int] = []
    factor_totals: dict[str, float] = {}
    low_factor_counts: dict[str, int] = {}
    match_reason_success = 0
    match_reason_fallback = 0

    for lead in leads:
        lead_id   = str(lead.get("id", ""))
        lead_name = lead.get("business_name", "?")

        try:
            # Step A: Calculate FitScore
            score_result     = calculate_fit_score(lead, profile)
            fit_score        = score_result["score"]
            factor_breakdown = score_result["factor_breakdown"]
            score_values.append(fit_score)
            for factor, contribution in factor_breakdown.items():
                factor_totals[factor] = factor_totals.get(factor, 0.0) + float(contribution or 0)
                if float(contribution or 0) <= 0:
                    low_factor_counts[factor] = low_factor_counts.get(factor, 0) + 1

            # Step B: Assign label
            label = assign_label(fit_score)

            # Step C: Recommend action
            suggested_action = recommend_action(label)

            # Step D: Generate AI match reason
            match_reason = generate_match_reason(
                lead             = lead,
                business_profile = profile,
                factor_breakdown = factor_breakdown,
                score            = fit_score,
                label            = label,
            )
            if match_reason:
                match_reason_success += 1
            else:
                match_reason_fallback += 1

            # Step E: Persist
            ok = _persist_lead_scoring(
                lead_id          = lead_id,
                fit_score        = fit_score,
                label            = label,
                match_reason     = match_reason,
                suggested_action = suggested_action,
                factor_breakdown = factor_breakdown,
            )

            if ok:
                scored_count        += 1
                counters[label]      = counters.get(label, 0) + 1
                logger.debug(
                    "[scoring_pipeline] Lead scored: lead_id=%s name=%r score=%d label=%s",
                    lead_id, lead_name, fit_score, label,
                )
            else:
                error_count += 1

        except Exception as exc:
            logger.error(
                "[scoring_pipeline] Unhandled error for lead '%s' (id=%s): %s",
                lead_name, lead_id, exc,
            )
            error_count += 1

    # ── Persist search completion ──────────────────────────────────────────────
    _persist_search_completion(
        search_id = search_id,
        hot_count  = counters.get(HOT_LEAD, 0),
        warm_count = counters.get(WARM_LEAD, 0),
    )

    summary = {
        "scored":       scored_count,
        "hot":          counters.get(HOT_LEAD, 0),
        "warm":         counters.get(WARM_LEAD, 0),
        "low_priority": counters.get(LOW_PRIORITY, 0),
        "not_relevant": counters.get(NOT_RELEVANT, 0),
        "errors":       error_count,
    }
    factor_averages = {
        factor: round(total / scored_count, 2)
        for factor, total in factor_totals.items()
    } if scored_count else {}
    common_low_score_reasons = sorted(
        low_factor_counts.items(),
        key=lambda item: item[1],
        reverse=True,
    )[:5]
    scoring_counts = {
        "total_scored": scored_count,
        "hot": counters.get(HOT_LEAD, 0),
        "warm": counters.get(WARM_LEAD, 0),
        "low_priority": counters.get(LOW_PRIORITY, 0),
        "not_relevant": counters.get(NOT_RELEVANT, 0),
        "errors": error_count,
        "min_score": min(score_values) if score_values else None,
        "max_score": max(score_values) if score_values else None,
        "average_score": round(sum(score_values) / len(score_values), 2) if score_values else None,
    }
    if trace:
        trace.record_event(
            search_id=search_id,
            stage="scoring",
            event_type="metric",
            status="completed",
            severity="warning" if scored_count and counters.get(NOT_RELEVANT, 0) == scored_count else "info",
            message=(
                "Scoring completed. All leads scored below the Not Relevant threshold."
                if scored_count and counters.get(NOT_RELEVANT, 0) == scored_count
                else "Scoring completed."
            ),
            counts=scoring_counts,
            metadata={
                "factor_averages": factor_averages,
                "common_low_score_reasons": [
                    {"factor": factor, "count": count}
                    for factor, count in common_low_score_reasons
                ],
            },
            duration_ms=int((time.monotonic() - start_time) * 1000),
        )
        trace.record_counts(
            search_id,
            "match_reason_generation",
            "Match reason generation completed.",
            counts={
                "eligible_for_ai_reason": scored_count,
                "skipped_below_score_threshold": 0,
                "ai_match_reason_success_count": match_reason_success,
                "fallback_reason_count": match_reason_fallback,
                "ai_errors": error_count,
            },
            metadata={"current_behavior": "Match reasons are attempted for every scored lead."},
        )

    total_ms = int((time.monotonic() - start_time) * 1000)
    logger.info(
        "[scoring_pipeline] Complete: search_id=%s  scored=%d  hot=%d  warm=%d  "
        "low_priority=%d  not_relevant=%d  errors=%d  duration_ms=%d",
        search_id, scored_count,
        counters.get(HOT_LEAD, 0), counters.get(WARM_LEAD, 0),
        counters.get(LOW_PRIORITY, 0), counters.get(NOT_RELEVANT, 0),
        error_count, total_ms,
    )
    return summary
