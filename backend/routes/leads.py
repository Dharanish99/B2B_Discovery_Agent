"""
Leads API routes (Phase 9 — BE-008).

Endpoints:
  GET /api/v1/leads/{lead_id}  — Full lead detail with ownership verification.

Authentication: JWT required (get_current_user dependency).
User isolation: lead is returned only if its search belongs to the requesting user.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from middleware.auth import get_current_user
from schemas.lead_schemas import LeadDetail
from services.lead_service import fetch_lead_by_id

logger = logging.getLogger(__name__)
router = APIRouter()


# ── GET /leads/{lead_id} ──────────────────────────────────────────────────────

@router.get(
    "/{lead_id}",
    response_model=LeadDetail,
    summary="Get full lead detail (BE-008)",
)
async def get_lead_detail(
    lead_id: UUID,
    user_id: UUID = Depends(get_current_user),
) -> LeadDetail:
    """
    Returns the full record for a single qualified lead including factor_breakdown.

    - Returns 404 if the lead does not exist.
    - Returns 403 if the lead's search belongs to a different user.
    """
    try:
        lead = fetch_lead_by_id(lead_id=str(lead_id), user_id=user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        logger.error("[leads] get_lead_detail DB error: lead_id=%s error=%s", lead_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve lead details. Please try again.",
        )

    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found.",
        )

    return LeadDetail(**lead)
