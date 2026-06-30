"""
Pydantic schemas for search operations (Phase 4 / Phase 23).

Defines request/response shapes for:
  - POST /api/v1/searches       (BE-005)
  - GET  /api/v1/searches/{id}/status  (BE-006)

Phase 23: Added full_pipeline_test search_mode and provider_mode.
"""

from datetime import datetime
from enum import Enum
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SearchStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# Valid search modes — normal/deep are production modes,
# full_pipeline_test is developer-only (gated by ALLOW_FULL_PIPELINE_TEST_MODE).
SearchModeType = Literal["normal", "deep", "full_pipeline_test"]

# Provider mode — auto uses dynamic source routing (default),
# all_enabled forces all enabled/configured providers to run.
ProviderModeType = Literal["auto", "all_enabled"]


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
        description="Approximate number of leads to discover. Used as a cap.",
    )
    search_mode: SearchModeType = Field(
        default="normal",
        description=(
            "Discovery depth. 'full_pipeline_test' is developer-only and requires "
            "ALLOW_FULL_PIPELINE_TEST_MODE=true on the backend."
        ),
    )
    provider_mode: ProviderModeType = Field(
        default="auto",
        description=(
            "Provider selection strategy. 'auto' uses dynamic Source Router (default). "
            "'all_enabled' forces all enabled/configured providers to run. "
            "Requires ALLOW_PROVIDER_OVERRIDE=true."
        ),
    )
    include_forum_signals: bool = Field(
        default=True,
        description="In full_pipeline_test mode, include forum intelligence stage.",
    )
    include_startup_sources: bool = Field(
        default=True,
        description="In full_pipeline_test mode, include startup discovery sources.",
    )


class SearchCreateResponse(BaseModel):
    """Response for POST /api/v1/searches — returned immediately, before job runs."""

    model_config = ConfigDict(from_attributes=True)

    search_id: UUID
    status: SearchStatus
    created_at: datetime
    search_mode: str = "normal"       # str to accept all valid values
    provider_mode: str = "auto"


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
    search_mode: str = "normal"               # str to be forward-compatible
    provider_mode: str = "auto"
    detected_search_type: Optional[str] = None
    selected_sources: list[str] = Field(default_factory=list)
    skipped_sources: dict = Field(default_factory=dict)
    source_router_decision: Optional[dict] = None
    forum_signals_count: Optional[int] = 0
    forum_market_summary: Optional[str] = None
    forum_keywords: Optional[list[str]] = None
    forum_pain_points: Optional[list[str]] = None


class ForumSummaryResponse(BaseModel):
    """Safe market-insight summary for a completed search."""

    search_id: str
    forum_signals_count: int = 0
    forum_market_summary: Optional[str] = None
    forum_keywords: list[str] = Field(default_factory=list)
    forum_pain_points: list[str] = Field(default_factory=list)
    high_intent_examples: list[dict] = Field(default_factory=list)
    suggested_search_queries: list[str] = Field(default_factory=list)
