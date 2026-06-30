"""
Search Worker Job (DISC-001).

Master orchestration function for the lead discovery pipeline.
Runs as an RQ background job — synchronous, no async/await.

Each stage updates the search record's progress_stage field so the
frontend can display meaningful progress to the user.

Pipeline stages (in order):
  1. Generating search queries  (AI-003)      — THIS PHASE
  2. Searching public sources   (DISC-002/003) — TODO: Phase 5
  3. Extracting business data   (DISC-004)     — TODO: Phase 6
  4. Removing duplicates        (DISC-005)     — TODO: Phase 7
  5. Ranking leads              (SCORE-001)    — TODO: Phase 8
  6. Preparing report           (AI-007)       — TODO: Phase 10

IMPORTANT: Do NOT modify the TODO comments below. Phase 5–10 agents
depend on finding them at these exact locations.
"""

import logging
import time
from datetime import datetime, timezone

from config.settings import get_settings
from services import search_service
from services.ai.query_generator import generate_search_queries

logger = logging.getLogger(__name__)


def _log(level: str, msg: str, **kwargs) -> None:
    """Emit a structured log line. All kwargs are appended as key=value pairs."""
    extra = "  ".join(f"{k}={v}" for k, v in kwargs.items())
    getattr(logger, level)(f"{msg}  {extra}" if extra else msg)

# ── Pipeline stage labels ─────────────────────────────────────────────────────
# These strings are surfaced in SearchStatusResponse.current_stage and rendered
# on the frontend progress page. Do not change them without updating FE-005.

STAGE_GENERATING_QUERIES  = "Generating search queries"
STAGE_SEARCHING_SOURCES   = "Searching public sources"
STAGE_EXTRACTING_DATA     = "Extracting business data"
STAGE_REMOVING_DUPLICATES = "Removing duplicates"
STAGE_RANKING_LEADS       = "Ranking leads"
STAGE_PREPARING_REPORT    = "Preparing report"

PIPELINE_STAGES = [
    STAGE_GENERATING_QUERIES,
    STAGE_SEARCHING_SOURCES,
    STAGE_EXTRACTING_DATA,
    STAGE_REMOVING_DUPLICATES,
    STAGE_RANKING_LEADS,
    STAGE_PREPARING_REPORT,
]


# ── Main job function ─────────────────────────────────────────────────────────

def run_search_job(search_id: str) -> None:
    """
    Main RQ job — orchestrates the full lead discovery pipeline.

    Called by RQ with the search record's UUID as a string.
    Updates status and progress_stage at each stage boundary.
    On any unhandled exception: marks status as 'failed' and stores the error.
    The worker process itself NEVER crashes — exceptions are contained here.
    """
    job_start = time.monotonic()
    _log("info", "[search_job] Job started", search_id=search_id, stage="job_start", status="started")
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
        trace.start_search(search_id, metadata={"search_id": search_id})
    except Exception:
        trace = None

    try:
        # ── Mark as running ───────────────────────────────────────────────────
        search_service.sync_update_search_status(
            search_id=search_id,
            status="running",
            current_stage=STAGE_GENERATING_QUERIES,
        )

        # ── Fetch search + linked profile ─────────────────────────────────────
        search_data = search_service.sync_get_search_with_profile(search_id)
        if not search_data:
            raise ValueError(f"Search '{search_id}' not found or has no linked profile.")

        profile = search_data.get("business_profiles") or {}
        target_location = search_data.get("location") or profile.get("target_location", "")
        desired_lead_count = search_data.get("desired_lead_count", 20) or 20
        search_mode = search_data.get("search_mode") or "normal"
        provider_mode = search_data.get("provider_mode") or "auto"   # Phase 23

        # Normalize: full_pipeline_test always implies all_enabled
        if search_mode == "full_pipeline_test" and provider_mode == "auto":
            provider_mode = "all_enabled"

        logger.info(
            "[search_job] Loaded search data: location='%s' desired_leads=%d mode=%s provider_mode=%s",
            target_location, desired_lead_count, search_mode, provider_mode,
        )
        if trace:
            ai_profile = profile.get("ai_profile_json") if isinstance(profile.get("ai_profile_json"), dict) else profile
            trace.record_event(
                search_id=search_id,
                stage="profile_analysis",
                event_type="completed",
                status="completed",
                severity="info",
                message="Business profile loaded for search.",
                metadata={
                    "business_type": ai_profile.get("business_type"),
                    "target_location": target_location,
                    "target_industries_count": len(ai_profile.get("target_industries") or []),
                    "services_count": len(ai_profile.get("services_offered") or ai_profile.get("services") or []),
                    "suggested_keywords_count": len(ai_profile.get("suggested_keywords") or []),
                    "search_mode": search_mode,
                    "provider_mode": provider_mode,
                    "desired_lead_count": desired_lead_count,
                    "full_pipeline_test": search_mode == "full_pipeline_test",
                },
            )

        # ── Stage 1: Generate search queries (AI-003) ─────────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="query_generation", status="started")
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="worker",
                event_type="started",
                status="started",
                severity="info",
                message="Worker stage started: query_generation.",
                metadata={"stage": "query_generation"},
            )
        stage_start = time.monotonic()
        queries = generate_search_queries(
            profile=profile,
            target_location=target_location,
            desired_lead_count=desired_lead_count,
        )
        _log("info", "[search_job] Stage completed", search_id=search_id, stage="query_generation",
             status="completed", queries_generated=len(queries),
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="worker",
                event_type="completed",
                status="completed",
                severity="info",
                message="Worker stage completed: query_generation.",
                counts={"queries_generated": len(queries)},
                duration_ms=int((time.monotonic() - stage_start) * 1000),
            )

        now_utc = datetime.now(timezone.utc)
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_SEARCHING_SOURCES,
            generated_queries=queries,
            queried_at=now_utc,
        )

        # ── Stage 2: Discover raw leads ───────────────────────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="discovery", status="started")
        if trace:
            trace.record_event(search_id=search_id, stage="worker", event_type="started", status="started", severity="info", message="Worker stage started: discovery.", metadata={"stage": "discovery"})
        stage_start = time.monotonic()

        _settings = get_settings()
        if _settings.DISCOVERY_V2_ENABLED:
            _log("info", "[search_job] Using Discovery V2 orchestrator", search_id=search_id)
            from services.discovery.discovery_orchestrator_v2 import run_discovery_v2  # noqa: PLC0415
            raw_leads_count = run_discovery_v2(
                search_id=search_id,
                business_profile=profile,
                queries=queries,
                target_location=target_location,
                desired_lead_count=desired_lead_count,
                search_mode=search_mode,
                provider_mode=provider_mode,    # Phase 23
            )
        else:
            from services.discovery import discovery_engine  # noqa: PLC0415
            raw_leads_count = discovery_engine.run(
                search_id=search_id,
                queries=queries,
                profile=profile,
                target_location=target_location,
                desired_lead_count=desired_lead_count,
            )

        _log("info", "[search_job] Stage completed", search_id=search_id, stage="discovery",
             status="completed", raw_leads_found=raw_leads_count, v2=_settings.DISCOVERY_V2_ENABLED,
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="worker",
                event_type="completed",
                status="completed",
                severity="info",
                message="Worker stage completed: discovery.",
                counts={"raw_leads_found": raw_leads_count},
                metadata={"v2": _settings.DISCOVERY_V2_ENABLED},
                duration_ms=int((time.monotonic() - stage_start) * 1000),
            )
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_EXTRACTING_DATA,
            raw_leads_found=raw_leads_count,
        )


        # ── Stage 3: Website analysis + data extraction ─────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="enrichment", status="started")
        if trace:
            trace.record_event(search_id=search_id, stage="worker", event_type="started", status="started", severity="info", message="Worker stage started: enrichment.", metadata={"stage": "enrichment"})
        stage_start = time.monotonic()

        if _settings.DISCOVERY_V2_ENABLED:
            from services.enrichment.enrichment_orchestrator_v2 import run_enrichment_v2  # noqa: PLC0415
            enriched_count = run_enrichment_v2(search_id=search_id, search_mode=search_mode)
        else:
            from services.discovery import enrichment_engine  # noqa: PLC0415
            enriched_count = enrichment_engine.run(search_id=search_id, search_mode=search_mode)

        _log("info", "[search_job] Stage completed", search_id=search_id, stage="enrichment",
             status="completed", leads_enriched=enriched_count, v2=_settings.DISCOVERY_V2_ENABLED,
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="worker",
                event_type="completed",
                status="completed",
                severity="info",
                message="Worker stage completed: enrichment.",
                counts={"leads_enriched": enriched_count},
                metadata={"v2": _settings.DISCOVERY_V2_ENABLED},
                duration_ms=int((time.monotonic() - stage_start) * 1000),
            )
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_REMOVING_DUPLICATES,
        )

        # ── Stage 4: Qualification + deduplication ────────────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="qualification", status="started")
        if trace:
            trace.record_event(search_id=search_id, stage="worker", event_type="started", status="started", severity="info", message="Worker stage started: qualification.", metadata={"stage": "qualification"})
        stage_start = time.monotonic()
        from services.qualification import qualification_engine  # noqa: PLC0415
        qualified_count = qualification_engine.run(search_id=search_id)
        _log("info", "[search_job] Stage completed", search_id=search_id, stage="qualification",
             status="completed", qualified_leads=qualified_count,
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="worker",
                event_type="completed",
                status="completed",
                severity="info",
                message="Worker stage completed: qualification.",
                counts={"qualified_leads": qualified_count},
                duration_ms=int((time.monotonic() - stage_start) * 1000),
            )
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_RANKING_LEADS,
            qualified_leads=qualified_count,
        )

        # ── Stage 5: Scoring + match reason generation (SCORE-001 → AI-005) ────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="scoring", status="started")
        if trace:
            trace.record_event(search_id=search_id, stage="worker", event_type="started", status="started", severity="info", message="Worker stage started: scoring.", metadata={"stage": "scoring"})
        stage_start = time.monotonic()
        from services.scoring import run_scoring_pipeline  # noqa: PLC0415 — local import intentional (Phase 8)
        scoring_summary = run_scoring_pipeline(search_id)
        _log("info", "[search_job] Stage completed", search_id=search_id, stage="scoring",
             status="completed",
             leads_scored=scoring_summary.get("scored", 0),
             hot=scoring_summary.get("hot", 0),
             warm=scoring_summary.get("warm", 0),
             low_priority=scoring_summary.get("low_priority", 0),
             not_relevant=scoring_summary.get("not_relevant", 0),
             errors=scoring_summary.get("errors", 0),
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="worker",
                event_type="completed",
                status="completed",
                severity="info",
                message="Worker stage completed: scoring.",
                counts=scoring_summary,
                duration_ms=int((time.monotonic() - stage_start) * 1000),
            )
        # scoring_pipeline.run_scoring_pipeline() sets status=completed internally;
        # advance stage label for the report stub that follows.
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_PREPARING_REPORT,
        )

        # ── Stage 6: AI report summary (AI-007) ──────────────────────────────
        # Non-blocking: failure here must NOT change search status.
        try:
            _log("info", "[search_job] Stage started", search_id=search_id, stage="report_summary", status="started")
            if trace:
                trace.record_event(search_id=search_id, stage="report_summary", event_type="started", status="started", severity="info", message="Report summary generation started.")
            stage_start = time.monotonic()
            from services.ai.report_summary_service import generate_report_summary  # noqa: PLC0415
            user_id = search_data.get("user_id", "")
            generate_report_summary(search_id=search_id, user_id=str(user_id))
            _log("info", "[search_job] Stage completed", search_id=search_id, stage="report_summary",
                 status="completed", duration_ms=int((time.monotonic() - stage_start) * 1000))
            if trace:
                trace.record_event(search_id=search_id, stage="report_summary", event_type="completed", status="completed", severity="info", message="Report summary generation completed.", duration_ms=int((time.monotonic() - stage_start) * 1000))
        except Exception as summary_exc:
            _log("error", "[search_job] Stage failed", search_id=search_id, stage="report_summary",
                 status="failed", error_type=type(summary_exc).__name__, error_message=str(summary_exc)[:200])
            if trace:
                trace.record_error(search_id, "report_summary", "Report summary generation failed.", summary_exc)
            # Search status remains 'completed' regardless of summary failure

        # ── Stage 7: Forum Intelligence (Phase 18) ────────────────────────────
        # Non-blocking: forum failure must NOT affect lead results or search status.
        # Runs when:
        #   a) FORUM_SIGNALS_ENABLED=true AND the source router selects FORUM_SIGNAL, OR
        #   b) Full Pipeline Test Mode (provider_mode=all_enabled) and FORUM_SIGNALS_ENABLED=true
        try:
            should_run_forum = False
            forum_skip_reason = "FORUM_SIGNALS_ENABLED=false"
            if _settings.FORUM_SIGNALS_ENABLED:
                # Phase 23: In full pipeline test mode, always run forum intelligence
                # (bypass routing check if allowed by settings)
                is_test_mode = (provider_mode == "all_enabled" or search_mode == "full_pipeline_test")
                allow_forum_in_test = getattr(_settings, "FULL_PIPELINE_TEST_ALLOW_FORUM_SIGNALS", True)
                if is_test_mode and allow_forum_in_test:
                    should_run_forum = True
                    forum_skip_reason = ""
                else:
                    try:
                        from services.discovery.normalization import source_type as ST  # noqa: PLC0415
                        from services.discovery.source_router import SourceRouter  # noqa: PLC0415

                        forum_decision = SourceRouter().select_sources(
                            profile, search_mode=search_mode, search_id=search_id,
                        )
                        active_forum_sources = (
                            forum_decision.primary_sources
                            + forum_decision.secondary_sources
                            + forum_decision.deep_validation_sources
                        )
                        should_run_forum = ST.FORUM_SIGNAL in active_forum_sources
                        forum_skip_reason = forum_decision.skipped_sources.get(
                            ST.FORUM_SIGNAL,
                            "Forum signals not selected for this search type.",
                        )
                    except Exception as route_exc:
                        forum_skip_reason = f"Could not evaluate forum routing: {route_exc}"

            if should_run_forum:
                _log("info", "[search_job] Stage started", search_id=search_id,
                     stage="forum_intelligence", status="started")
                stage_start = time.monotonic()
                from services.forum.forum_orchestrator import run_forum_intelligence  # noqa: PLC0415
                forum_report = run_forum_intelligence(
                    search_id=search_id,
                    business_profile=profile,
                )
                _log("info", "[search_job] Stage completed", search_id=search_id,
                     stage="forum_intelligence", status="completed",
                     signals_found=forum_report.get("signals_found", 0),
                     signals_saved=forum_report.get("signals_saved", 0),
                     high_intent=forum_report.get("high_intent_count", 0),
                     providers_failed=len(forum_report.get("providers_failed", [])),
                     duration_ms=int((time.monotonic() - stage_start) * 1000))
            else:
                _log("debug", "[search_job] Stage skipped", search_id=search_id,
                     stage="forum_intelligence", reason=forum_skip_reason)
                if trace:
                    trace.record_event(
                        search_id=search_id,
                        stage="provider_run",
                        event_type="skipped",
                        status="skipped",
                        severity="info",
                        message="Forum intelligence skipped.",
                        provider="Forum Intelligence",
                        source_type="forum_signal",
                        metadata={"reason": forum_skip_reason},
                    )
        except Exception as forum_exc:
            _log("warning", "[search_job] Stage failed (non-critical)", search_id=search_id,
                 stage="forum_intelligence", status="failed",
                 error_type=type(forum_exc).__name__,
                 error_message=str(forum_exc)[:200])
            # Search status is NOT changed — forum failure is never fatal


        # ── Mark completed ────────────────────────────────────────────────────
        search_service.sync_update_search_status(
            search_id=search_id,
            status="completed",
            current_stage=None,
            completed_at=datetime.now(timezone.utc),
        )
        total_ms = int((time.monotonic() - job_start) * 1000)
        _log("info", "[search_job] Job completed", search_id=search_id, stage="search_complete",
             status="completed",
             raw_leads=raw_leads_count,
             enriched=enriched_count,
             qualified=qualified_count,
             scored=scoring_summary.get("scored", 0),
             hot=scoring_summary.get("hot", 0),
             warm=scoring_summary.get("warm", 0),
             low_priority=scoring_summary.get("low_priority", 0),
             not_relevant=scoring_summary.get("not_relevant", 0),
             total_duration_ms=total_ms)
        if trace:
            trace.complete_search(
                search_id,
                metadata={
                    "duration_ms": total_ms,
                    "raw_leads_found": raw_leads_count,
                    "qualified_leads": qualified_count,
                    "duplicates_removed": search_data.get("duplicates_removed", 0),
                    "hot_leads_count": scoring_summary.get("hot", 0),
                    "warm_leads_count": scoring_summary.get("warm", 0),
                    "low_priority_count": scoring_summary.get("low_priority", 0),
                    "not_relevant_count": scoring_summary.get("not_relevant", 0),
                },
                duration_ms=total_ms,
            )

    except Exception as exc:
        total_ms = int((time.monotonic() - job_start) * 1000)
        _log("error", "[search_job] Job FAILED", search_id=search_id, stage="search_complete",
             status="failed", error_type=type(exc).__name__,
             error_message=str(exc)[:300], total_duration_ms=total_ms)
        if trace:
            trace.record_error(
                search_id,
                "worker",
                "Search worker failed.",
                exc,
                metadata={"duration_ms": total_ms},
            )
            trace.build_trace_summary(search_id)
        logger.error("[search_job] Job FAILED traceback:", exc_info=True)
        try:
            search_service.sync_update_search_status(
                search_id=search_id,
                status="failed",
                failure_reason=str(exc)[:500],
                current_stage=None,
                completed_at=datetime.now(timezone.utc),
            )
        except Exception as update_exc:
            # If even the failure update fails, just log — do NOT crash the worker
            logger.error(
                "[search_job] Could not update failure status for search_id=%s: %s",
                search_id, update_exc,
            )
