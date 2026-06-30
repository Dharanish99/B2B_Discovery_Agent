"""
Pydantic schemas for lead results API (Phase 9).

Defines response shapes for:
  - GET /api/v1/searches/{search_id}/leads  (BE-007)
  - GET /api/v1/leads/{lead_id}             (BE-008)
"""

from datetime import datetime
from typing import Any, Optional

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

    source_url: Optional[str] = None
    source_type: Optional[str] = None
    source_platform: Optional[str] = None

    fit_score: int
    label: str                           # "hot" | "warm" | "low_priority" | "not_relevant"
    match_reason: Optional[str] = None
    suggested_action: Optional[str] = None

    confidence_level: Optional[str] = None   # "high" | "medium" | "low" (stored as text in DB)
    source_confidence: Optional[int] = None
    sources_found: Optional[list[str]] = None
    data_conflicts: Optional[list[dict[str, Any]]] = None
    enrichment_summary: Optional[str] = None
    enrichment_status: Optional[str] = None
    startup_stage: Optional[str] = None
    startup_sector: Optional[str] = None
    startup_funding_status: Optional[str] = None
    startup_founders: Optional[list[str]] = None
    startup_investors: Optional[list[str]] = None
    startup_founded_year: Optional[int] = None
    dpiit_recognized: Optional[bool] = None
    startup_source_confidence: Optional[int] = None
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
    merged_from_raw_lead_ids: Optional[list[str]] = None
    enrichment_errors: Optional[Any] = None
    enrichment_evidence: Optional[dict[str, Any]] = None
    startup_enrichment: Optional[dict[str, Any]] = None


class LeadsListResponse(BaseModel):
    """Envelope for BE-007 GET /searches/{id}/leads response."""

    search_id: str
    total: int          # Total leads matching the filter (before pagination)
    returned: int       # Number of leads in this response
    offset: int
    leads: list[LeadSummary]
