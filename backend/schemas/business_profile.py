"""
Pydantic schemas for business profiles.

These schemas define the shape of requests coming INTO the API (Create)
and responses going OUT (Response). They are distinct from the database
row shape — this is intentional to keep the API contract stable.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BusinessProfileCreate(BaseModel):
    """Request body for POST /api/v1/business-profiles/."""

    business_name: str = Field(..., min_length=2, max_length=200)
    business_description: str = Field(
        ..., min_length=10, description="What does your business do and who do you help?"
    )
    services: list[str] = Field(..., min_length=1, description="Services or products offered")
    target_client_types: list[str] = Field(..., min_length=1, description="Types of ideal clients")
    target_industries: list[str] = Field(..., min_length=1, description="Target industry sectors")
    target_location: str = Field(..., min_length=2, description="City or region to target")
    excluded_keywords: Optional[list[str]] = Field(default=[], description="Keywords to exclude")
    desired_lead_count: Optional[int] = Field(
        default=50, ge=10, le=200, description="Approximate number of leads to find"
    )


class AIProfileOutput(BaseModel):
    """Structured output from the AI Business Profiler (AI-002).

    Validated before being stored in business_profiles.ai_profile_json.
    Unknown fields from the AI are ignored (extra='ignore').
    """

    model_config = ConfigDict(extra="ignore")

    business_type: str
    services_offered: list[str]
    target_customer_types: list[str]
    target_industries: list[str]
    target_location: str
    suggested_keywords: list[str]
    excluded_keywords: list[str]
    ideal_client_summary: str


class EnrichmentSuggestions(BaseModel):
    """
    What the AI enrichment pass added to the profile.

    Returned in the API response at profile creation time ONLY.
    This field is NOT stored in the database — it shows exactly what was
    added by enrichment so the user can accept or reject each category.
    """
    added_industries: list[str] = Field(default_factory=list)
    added_keywords:   list[str] = Field(default_factory=list)
    added_exclusions: list[str] = Field(default_factory=list)


class BusinessProfilePatch(BaseModel):
    """
    Allowed fields for PATCH /api/v1/business-profiles/{id}.

    Only these three array fields may be patched. Any other field
    present in the request body will be rejected at the Pydantic
    validation layer (extra='forbid') before reaching the route handler.
    """

    model_config = ConfigDict(extra="forbid")

    target_industries:  Optional[list[str]] = None
    suggested_keywords: Optional[list[str]] = None
    excluded_keywords:  Optional[list[str]] = None


class BusinessProfileResponse(BaseModel):
    """Response body for profile create and fetch endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    business_name: str
    business_description: Optional[str] = None
    services: Optional[list[str]] = None
    target_client_types: Optional[list[str]] = None
    target_industries: Optional[list[str]] = None
    target_location: str
    suggested_keywords: Optional[list[str]] = None
    excluded_keywords: Optional[list[str]] = None
    ai_profile_json: Optional[dict] = None
    ideal_client_summary: Optional[str] = None
    market_insight: Optional[str] = None
    created_at: datetime

    # ── Enrichment suggestions — not stored in DB, only in API response ────────
    enrichment_suggestions: Optional[EnrichmentSuggestions] = None
