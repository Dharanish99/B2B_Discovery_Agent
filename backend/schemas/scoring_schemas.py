"""
Pydantic schemas for Phase 8 — FitScore, Label, and Suggested Action.

These schemas define the data contracts for scoring pipeline I/O:
  - ScoringInput:  fields consumed from the qualified_leads table
  - ScoringOutput: fields written back after scoring
"""

from typing import Optional

from pydantic import BaseModel


class ScoringInput(BaseModel):
    """
    Fields read from a qualified_leads row for scoring.

    All optional fields are safe to be None — the calculator degrades
    gracefully when data is missing rather than raising an exception.
    """

    lead_id: str
    business_name: str
    category: Optional[str] = None
    location: Optional[str] = None
    website: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    source_type: Optional[str] = None
    confidence_level: Optional[str] = None   # "high" | "medium" | "low"
    description: Optional[str] = None
    source_url: str
    services_offered: list[str] = []
    website_quality_score: Optional[int] = None


class ScoringOutput(BaseModel):
    """
    Fields written to a qualified_leads row after scoring.

    fit_score is always an integer in [0, 100].
    factor_breakdown maps each of the 8 factor names to its weighted contribution.
    """

    lead_id: str
    fit_score: int                  # 0–100
    label: str                      # "Hot Lead" | "Warm Lead" | "Low Priority" | "Not Relevant"
    match_reason: str               # AI-generated or static fallback
    suggested_action: str           # Static string per label tier
    factor_breakdown: dict          # {"location_match": float, ..., "keyword_relevance": float}
