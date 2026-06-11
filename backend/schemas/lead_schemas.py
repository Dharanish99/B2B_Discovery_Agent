"""
Pydantic schemas for lead results API (Phase 9).

Defines response shapes for:
  - GET /api/v1/searches/{search_id}/leads  (BE-007)
  - GET /api/v1/leads/{lead_id}             (BE-008)
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class LeadSummary(BaseModel):
    """
    Lead fields returned in the ranked list (BE-007).

    All optional fields default to None so the serialiser always emits
    the key (JSON null) rather than omitting it — frontend relies on key presence.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    rank: int                            # 1-based position in score-ordered result set

    business_name: str
    category: Optional[str] = None
    location: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None

    source_url: str
    source_type: Optional[str] = None

    fit_score: int
    label: str                           # "hot" | "warm" | "low_priority" | "not_relevant"
    match_reason: Optional[str] = None
    suggested_action: Optional[str] = None

    confidence_level: Optional[str] = None   # "high" | "medium" | "low" (stored as text in DB)
    date_found: Optional[datetime] = None


class LeadDetail(LeadSummary):
    """
    Full lead record for the detail view (BE-008).
    Extends LeadSummary with deeper fields.
    """

    description: Optional[str] = None
    duplicate_group_id: Optional[str] = None
    factor_breakdown: Optional[dict] = None
    services_offered: Optional[list[str]] = None
    social_links: Optional[dict] = None
    website_quality_score: Optional[int] = None


class LeadsListResponse(BaseModel):
    """Envelope for BE-007 GET /searches/{id}/leads response."""

    search_id: str
    total: int          # Total leads matching the filter (before pagination)
    returned: int       # Number of leads in this response
    offset: int
    leads: list[LeadSummary]
