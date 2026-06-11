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

        logger.info(
            "[search_job] Loaded search data: location='%s' desired_leads=%d",
            target_location, desired_lead_count,
        )

        # ── Stage 1: Generate search queries (AI-003) ─────────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="query_generation", status="started")
        stage_start = time.monotonic()
        queries = generate_search_queries(
            profile=profile,
            target_location=target_location,
            desired_lead_count=desired_lead_count,
        )
        _log("info", "[search_job] Stage completed", search_id=search_id, stage="query_generation",
             status="completed", queries_generated=len(queries),
             duration_ms=int((time.monotonic() - stage_start) * 1000))

        now_utc = datetime.now(timezone.utc)
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_SEARCHING_SOURCES,
            generated_queries=queries,
            queried_at=now_utc,
        )

        # ── Stage 2: Discover raw leads ───────────────────────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="discovery", status="started")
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
                search_mode="normal",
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
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_EXTRACTING_DATA,
            raw_leads_found=raw_leads_count,
        )


        # ── Stage 3: Website analysis + data extraction ─────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="enrichment", status="started")
        stage_start = time.monotonic()

        if _settings.DISCOVERY_V2_ENABLED:
            from services.enrichment.enrichment_orchestrator_v2 import run_enrichment_v2  # noqa: PLC0415
            enriched_count = run_enrichment_v2(search_id=search_id)
        else:
            from services.discovery import enrichment_engine  # noqa: PLC0415
            enriched_count = enrichment_engine.run(search_id=search_id)

        _log("info", "[search_job] Stage completed", search_id=search_id, stage="enrichment",
             status="completed", leads_enriched=enriched_count, v2=_settings.DISCOVERY_V2_ENABLED,
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_REMOVING_DUPLICATES,
        )

        # ── Stage 4: Qualification + deduplication ────────────────────────────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="qualification", status="started")
        stage_start = time.monotonic()
        from services.qualification import qualification_engine  # noqa: PLC0415
        qualified_count = qualification_engine.run(search_id=search_id)
        _log("info", "[search_job] Stage completed", search_id=search_id, stage="qualification",
             status="completed", qualified_leads=qualified_count,
             duration_ms=int((time.monotonic() - stage_start) * 1000))
        search_service.sync_update_search_status(
            search_id=search_id,
            current_stage=STAGE_RANKING_LEADS,
            qualified_leads=qualified_count,
        )

        # ── Stage 5: Scoring + match reason generation (SCORE-001 → AI-005) ────
        _log("info", "[search_job] Stage started", search_id=search_id, stage="scoring", status="started")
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
            stage_start = time.monotonic()
            from services.ai.report_summary_service import generate_report_summary  # noqa: PLC0415
            user_id = search_data.get("user_id", "")
            generate_report_summary(search_id=search_id, user_id=str(user_id))
            _log("info", "[search_job] Stage completed", search_id=search_id, stage="report_summary",
                 status="completed", duration_ms=int((time.monotonic() - stage_start) * 1000))
        except Exception as summary_exc:
            _log("error", "[search_job] Stage failed", search_id=search_id, stage="report_summary",
                 status="failed", error_type=type(summary_exc).__name__, error_message=str(summary_exc)[:200])
            # Search status remains 'completed' regardless of summary failure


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

    except Exception as exc:
        total_ms = int((time.monotonic() - job_start) * 1000)
        _log("error", "[search_job] Job FAILED", search_id=search_id, stage="search_complete",
             status="failed", error_type=type(exc).__name__,
             error_message=str(exc)[:300], total_duration_ms=total_ms)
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
