"""
Search API routes (Phase 4 / Phase 23).

Endpoints:
  POST /api/v1/searches                     — Create search, enqueue job (BE-005)
  GET  /api/v1/searches/{search_id}/status  — Poll job status (BE-006)
  GET  /api/v1/discovery/provider-capabilities — Phase 23: Provider capability snapshot

Authentication: All endpoints require a valid Supabase JWT (BE-002 middleware).
User ownership is enforced: users can only create/view their own searches.

Design: POST returns immediately (<500ms) — it never waits for the job.
Status is polled by the frontend at a configurable interval.
"""

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from redis import Redis
from rq import Queue

from config.settings import get_settings
from middleware.auth import get_current_user
from schemas.search_schemas import (
    ForumSummaryResponse,
    SearchCreateRequest,
    SearchCreateResponse,
    SearchStatus,
    SearchStatusResponse,
)
from schemas.lead_schemas import LeadsListResponse, LeadSummary
from services import search_service
from services.lead_service import fetch_leads_for_search
from services.observability.search_trace_service import get_search_trace_service
from workers.search_job import run_search_job

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/searches", tags=["Searches"])


def _get_queue() -> Queue:
    """Return an RQ Queue connected to Redis. Raises on connection failure."""
    settings = get_settings()
    redis_conn = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=3)
    return Queue("searches", connection=redis_conn)


# ── POST /searches ────────────────────────────────────────────────────────────

@router.post(
    "/",
    response_model=SearchCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new search and enqueue the discovery job",
)
async def create_search(
    body: SearchCreateRequest,
    user_id: UUID = Depends(get_current_user),
) -> SearchCreateResponse:
    """
    Creates a search record (status: queued) and enqueues the background job.
    Returns the search_id and initial status immediately — does NOT wait for
    discovery to complete.

    Returns 403 if the business_profile_id belongs to a different user.
    Returns 500 if Redis is unreachable (search record is NOT created in this case).
    """
    # ── Verify queue is reachable before creating a record ─────────────────
    try:
        q = _get_queue()
    except Exception as exc:
        logger.error("Redis unavailable during search creation: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Search queue is unavailable. Please try again in a moment.",
        )

    # ── Validate search mode + provider mode (Phase 23) ───────────────────
    settings = get_settings()
    resolved_provider_mode = body.provider_mode or "auto"

    if body.search_mode == "full_pipeline_test":
        if not settings.ALLOW_FULL_PIPELINE_TEST_MODE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Full Pipeline Test Mode is disabled in this environment. "
                    "Set ALLOW_FULL_PIPELINE_TEST_MODE=true to enable."
                ),
            )
        if settings.FULL_PIPELINE_TEST_REQUIRE_DEBUG and not settings.DEBUG:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Full Pipeline Test Mode is not allowed in non-debug (production) environments. "
                    "Set FULL_PIPELINE_TEST_REQUIRE_DEBUG=false to override."
                ),
            )
        # full_pipeline_test always implies all_enabled
        resolved_provider_mode = "all_enabled"
        logger.info(
            "[searches] Full Pipeline Test Mode requested for business_profile_id=%s",
            body.business_profile_id,
        )

    if resolved_provider_mode == "all_enabled" and body.search_mode != "full_pipeline_test":
        # Standalone provider_mode=all_enabled requires explicit permission
        if not settings.ALLOW_PROVIDER_OVERRIDE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Provider mode override is disabled in this environment. "
                    "Set ALLOW_PROVIDER_OVERRIDE=true to enable."
                ),
            )

    # ── Create search record in DB ──────────────────────────────────────────
    try:
        search_row = search_service.create_search(
            user_id=user_id,
            business_profile_id=body.business_profile_id,
            target_location=body.target_location,
            desired_lead_count=body.desired_lead_count or 20,
            search_mode=body.search_mode,
            provider_mode=resolved_provider_mode,
        )
    except ValueError as exc:
        # Ownership check failed
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        logger.error("Failed to create search record: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create search. Please try again.",
        )

    search_id = search_row["id"]

    # ── Enqueue background job ──────────────────────────────────────────────
    try:
        q.enqueue(run_search_job, search_id, job_timeout=3600)
        logger.info("Enqueued search_job for search_id=%s", search_id)
    except Exception as exc:
        logger.error("Failed to enqueue search job for search_id=%s: %s", search_id, exc)
        # Update the search to failed so the user isn't left in limbo
        search_service.sync_update_search_status(
            search_id=search_id,
            status="failed",
            failure_reason="Failed to enqueue search job. Please try again.",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Search created but could not be queued. Please try again.",
        )

    return SearchCreateResponse(
        search_id=UUID(search_id),
        status=SearchStatus.QUEUED,
        created_at=search_row["created_at"],
        search_mode=search_row.get("search_mode", body.search_mode),
        provider_mode=search_row.get("provider_mode", resolved_provider_mode),
    )


# ── GET /searches/{search_id}/status ─────────────────────────────────────────

@router.get(
    "/{search_id}/status",
    response_model=SearchStatusResponse,
    summary="Poll search job status and live progress counters",
)
async def get_search_status(
    search_id: UUID,
    user_id: UUID = Depends(get_current_user),
) -> SearchStatusResponse:
    """
    Returns the current status, active pipeline stage, and live lead counts.
    Returns 404 if not found or owned by a different user (intentional —
    hides existence of other users' searches).
    """
    row = search_service.get_search_by_id(search_id, user_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search not found.",
        )

    # Map DB column names to response schema
    return SearchStatusResponse(
        search_id=UUID(row["id"]),
        status=SearchStatus(row["status"]),
        current_stage=row.get("progress_stage"),     # DB column is progress_stage
        raw_leads_found=row.get("raw_leads_found", 0),
        qualified_leads=row.get("qualified_leads", 0),
        duplicates_removed=row.get("duplicates_removed", 0),
        hot_leads_count=row.get("hot_leads_count", 0),
        warm_leads_count=row.get("warm_leads_count", 0),
        failure_reason=row.get("failure_reason"),
        queried_at=row.get("queried_at"),
        completed_at=row.get("completed_at"),
        generated_queries=row.get("generated_queries"),
        search_mode=row.get("search_mode") or "normal",
        provider_mode=row.get("provider_mode") or "auto",
        detected_search_type=row.get("detected_search_type"),
        selected_sources=row.get("selected_sources") or [],
        skipped_sources=row.get("skipped_sources") or {},
        source_router_decision=row.get("source_router_decision"),
        forum_signals_count=row.get("forum_signals_count", 0),
        forum_market_summary=row.get("forum_market_summary"),
        forum_keywords=row.get("forum_keywords") or [],
        forum_pain_points=row.get("forum_pain_points") or [],
    )


# ── GET /discovery/provider-capabilities (Phase 23) ─────────────────────────

@router.get(
    "/provider-capabilities",
    summary="Get provider capability snapshot — which providers can run for a search",
    tags=["Discovery"],
)
async def get_provider_capabilities(
    user_id: UUID = Depends(get_current_user),
) -> dict:
    """
    Returns capability status for every known discovery provider.
    Shows whether each provider is registered, enabled, configured, and ready to run.

    Useful as a pre-flight check before running Full Pipeline Test Mode.
    Does NOT call any external APIs — purely reads config/env vars.
    """
    try:
        from services.discovery.provider_capability import get_provider_capability_snapshot
        snapshot = get_provider_capability_snapshot()
    except Exception as exc:
        logger.error("[searches/provider-capabilities] failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to build provider capability snapshot.",
        )

    settings = get_settings()
    return {
        "providers": snapshot,
        "full_pipeline_test_allowed": settings.ALLOW_FULL_PIPELINE_TEST_MODE,
        "provider_override_allowed": settings.ALLOW_PROVIDER_OVERRIDE,
        "providers_can_run": [p["source"] for p in snapshot if p["can_run"]],
        "providers_skipped": [p["source"] for p in snapshot if not p["can_run"]],
    }


@router.get(
    "/{search_id}/forum-summary",
    response_model=ForumSummaryResponse,
    summary="Get safe forum market insights for a completed search",
)
async def get_forum_summary(
    search_id: UUID,
    user_id: UUID = Depends(get_current_user),
) -> ForumSummaryResponse:
    row = search_service.get_search_by_id(search_id, user_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search not found.",
        )

    try:
        from services.forum.forum_signals_repository import get_forum_signals_for_search

        signals = get_forum_signals_for_search(str(search_id), min_score=70, limit=5)
    except Exception as exc:
        logger.warning("[searches/forum-summary] failed to fetch examples: %s", exc)
        signals = []

    examples: list[dict] = []
    suggested_queries: list[str] = []
    for signal in signals:
        excerpt = (signal.get("text_excerpt") or "")[:280]
        if excerpt or signal.get("pain_point"):
            examples.append({
                "platform": signal.get("platform"),
                "buying_intent_score": signal.get("buying_intent_score"),
                "excerpt": excerpt,
                "pain_point": signal.get("pain_point"),
            })
        for query in signal.get("suggested_search_queries") or []:
            if query and query not in suggested_queries:
                suggested_queries.append(query)

    return ForumSummaryResponse(
        search_id=str(search_id),
        forum_signals_count=row.get("forum_signals_count") or 0,
        forum_market_summary=row.get("forum_market_summary"),
        forum_keywords=row.get("forum_keywords") or [],
        forum_pain_points=row.get("forum_pain_points") or [],
        high_intent_examples=examples[:3],
        suggested_search_queries=suggested_queries[:5],
    )


@router.get(
    "/{search_id}/trace",
    summary="Get structured backend pipeline trace for a search",
)
async def get_search_trace(
    search_id: UUID,
    user_id: UUID = Depends(get_current_user),
    stage: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    provider: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict:
    row = search_service.get_search_by_id(search_id, user_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search not found.",
        )

    trace = get_search_trace_service()
    summary = row.get("trace_summary") or trace.build_trace_summary(str(search_id))
    events, total = trace.get_events_for_search(
        str(search_id),
        str(user_id),
        stage=stage,
        severity=severity,
        provider=provider,
        limit=limit,
        offset=offset,
    )
    if total == -1:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Trace not available.")

    return {
        "search_id": str(search_id),
        "summary": summary or {},
        "events": events,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get(
    "/{search_id}/trace/summary",
    summary="Get compact backend pipeline trace summary for a search",
)
async def get_search_trace_summary(
    search_id: UUID,
    user_id: UUID = Depends(get_current_user),
) -> dict:
    row = search_service.get_search_by_id(search_id, user_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search not found.",
        )

    trace = get_search_trace_service()
    summary = row.get("trace_summary") or trace.build_trace_summary(str(search_id))
    return {"search_id": str(search_id), "summary": summary or {}}


# ── GET /searches/{search_id}/leads ──────────────────────────────────────────

@router.get(
    "/{search_id}/leads",
    response_model=LeadsListResponse,
    summary="Get ranked lead results for a completed search (BE-007)",
)
async def get_search_leads(
    search_id: UUID,
    user_id: UUID = Depends(get_current_user),
    limit: int = Query(default=100, ge=1, le=200, description="Max leads to return"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    label: Optional[str] = Query(default=None, description="Filter by label tier (e.g. 'Hot Lead')"),
) -> LeadsListResponse:
    """
    Returns all qualified leads for a completed search, sorted by fit_score DESC.

    - Returns 403 if the search belongs to a different user.
    - Returns 404 if the search does not exist.
    - Returns 409 if the search is not yet completed.
    - Supports pagination via limit/offset.
    - Supports in-request label filtering via the label query param.
    """
    # Verify search exists and is owned by this user
    row = search_service.get_search_by_id(search_id, user_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search not found.",
        )

    # Gate: results are only available for completed searches
    if row.get("status") != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Search is not yet completed (current status: '{row.get('status')}')."
                " Results will be available once the search pipeline finishes."
            ),
        )

    try:
        leads, total = fetch_leads_for_search(
            search_id=str(search_id),
            user_id=user_id,
            label_filter=label,
            limit=limit,
            offset=offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        logger.error("[searches/leads] fetch_leads_for_search failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leads. Please try again.",
        )

    return LeadsListResponse(
        search_id=str(search_id),
        total=total,
        returned=len(leads),
        offset=offset,
        leads=[LeadSummary(**lead) for lead in leads],
    )
