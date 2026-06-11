"""
Ask AI API routes (Phase 10 — AI-008, AI-007).

Endpoints mounted under /api/v1/searches/:

  POST /searches/{search_id}/ask
    - Auth required (JWT middleware)
    - Body: AskAIRequest { question: str, max 500 chars }
    - Returns: AskAIResponse { answer, search_id, interaction_id }
    - 400: question too long (handled by Pydantic before route runs)
    - 401: no/invalid auth token
    - 403: search belongs to another user
    - 409: search not yet completed

  GET /searches/{search_id}/summary
    - Auth required
    - Returns: ReportSummaryResponse { search_id, summary, generated }
    - 403: search belongs to another user
    - 404: search not found
    - 409: search not yet completed
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from middleware.auth import get_current_user
from schemas.ask_ai_schemas import AskAIRequest, AskAIResponse, ReportSummaryResponse
from services import search_service
from services.ai.ask_ai_service import ask_ai
from services.ai.report_summary_service import generate_report_summary

logger = logging.getLogger(__name__)
router = APIRouter()


# ── POST /searches/{search_id}/ask ────────────────────────────────────────────

@router.post(
    "/{search_id}/ask",
    response_model=AskAIResponse,
    summary="Ask a natural-language question about search results (AI-008)",
)
async def post_ask_ai(
    search_id: UUID,
    body: AskAIRequest,
    user_id: UUID = Depends(get_current_user),
) -> AskAIResponse:
    """
    Answer a result-grounded question using AI.

    The AI is instructed to answer only from the business profile and lead
    data for this search. Off-topic questions return the guardrail refusal phrase.

    Returns a graceful error answer (HTTP 200) if the AI provider is unreachable —
    the frontend should show this to the user as a retry-able error state.
    """
    try:
        return await ask_ai(
            search_id=str(search_id),
            user_id=user_id,
            question=body.question,
        )
    except ValueError as exc:
        msg = str(exc)
        if msg == "FORBIDDEN":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Search not found or access denied.")
        if msg == "NOT_COMPLETED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ask AI is only available for completed searches.",
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    except Exception as exc:
        logger.error("[ask_ai_routes] Unexpected error: search_id=%s error=%s", search_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred. Please try again.",
        )


# ── GET /searches/{search_id}/summary ────────────────────────────────────────

@router.get(
    "/{search_id}/summary",
    response_model=ReportSummaryResponse,
    summary="Get AI-generated report summary for a completed search (AI-007)",
)
async def get_report_summary(
    search_id: UUID,
    user_id: UUID = Depends(get_current_user),
) -> ReportSummaryResponse:
    """
    Return the AI-generated report summary for a completed search.

    - First call: generates the summary (may take 5–15 seconds) and caches it.
    - Subsequent calls: returns the cached summary instantly (generated=False).
    - If searches.ai_summary is null (e.g. worker failed silently):
      triggers a fresh generation attempt.
    """
    # ── Ownership + existence check ───────────────────────────────────────────
    row = search_service.get_search_by_id(search_id, user_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search not found.")

    if row.get("status") != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report summary is only available for completed searches.",
        )

    # ── Cache check ───────────────────────────────────────────────────────────
    cached = row.get("ai_summary")
    if cached:
        logger.info("[summary] Cache hit for search_id=%s", search_id)
        return ReportSummaryResponse(
            search_id=str(search_id),
            summary=cached,
            generated=False,
        )

    # ── Generate (blocking — may be slow; frontend shows skeleton) ────────────
    logger.info("[summary] Cache miss — generating for search_id=%s", search_id)
    summary = generate_report_summary(
        search_id=str(search_id),
        user_id=str(user_id),
    )
    return ReportSummaryResponse(
        search_id=str(search_id),
        summary=summary,
        generated=True,
    )
