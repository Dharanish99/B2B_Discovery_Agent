"""
Pydantic schemas for search operations (Phase 4).

Defines request/response shapes for:
  - POST /api/v1/searches       (BE-005)
  - GET  /api/v1/searches/{id}/status  (BE-006)
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SearchStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class SearchCreateRequest(BaseModel):
    """Request body for POST /api/v1/searches."""

    business_profile_id: UUID
    target_location: Optional[str] = Field(
        default=None,
        description="Override the profile's target location for this search run.",
    )
    desired_lead_count: Optional[int] = Field(
        default=20,
        ge=5,
        le=100,
        description="Approximate number of leads to discover. Used as a cap in Phase 5.",
    )


class SearchCreateResponse(BaseModel):
    """Response for POST /api/v1/searches — returned immediately, before job runs."""

    model_config = ConfigDict(from_attributes=True)

    search_id: UUID
    status: SearchStatus
    created_at: datetime


class SearchStatusResponse(BaseModel):
    """Response for GET /api/v1/searches/{id}/status — polled by the frontend."""

    model_config = ConfigDict(from_attributes=True)

    search_id: UUID
    status: SearchStatus
    current_stage: Optional[str] = None        # Maps to progress_stage in DB
    raw_leads_found: int = 0
    qualified_leads: int = 0
    duplicates_removed: int = 0
    hot_leads_count: int = 0
    warm_leads_count: int = 0
    failure_reason: Optional[str] = None
    queried_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    generated_queries: Optional[list[str]] = None

