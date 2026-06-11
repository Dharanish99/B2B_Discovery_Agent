"""
Search API routes (Phase 4).

Endpoints:
  POST /api/v1/searches                     — Create search, enqueue job (BE-005)
  GET  /api/v1/searches/{search_id}/status  — Poll job status (BE-006)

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
    SearchCreateRequest,
    SearchCreateResponse,
    SearchStatus,
    SearchStatusResponse,
)
from schemas.lead_schemas import LeadsListResponse, LeadSummary
from services import search_service
from services.lead_service import fetch_leads_for_search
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

    # ── Create search record in DB ──────────────────────────────────────────
    try:
        search_row = search_service.create_search(
            user_id=user_id,
            business_profile_id=body.business_profile_id,
            target_location=body.target_location,
            desired_lead_count=body.desired_lead_count or 20,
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
    )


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
