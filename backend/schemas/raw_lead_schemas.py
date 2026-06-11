"""
Raw lead Pydantic schemas (Phase 5).

Defines the canonical in-memory representation of a raw lead candidate
before it is written to the `raw_leads` table. Two sections are mandatory:

  SourceFields  — data that came directly from an API without AI inference
  AIExtractedFields — data the AI inferred from content

The split is a hard architectural requirement (AC-3, no AI-invented phones).
"""

from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, model_validator


class SourceType(str, Enum):
    GOOGLE_PLACES = "google_places"
    TAVILY = "tavily"
    PUBLIC_WEB = "public_web"


class ConfidenceLevel(str, Enum):
    HIGH = "high"    # Data from API structured fields with phone
    MEDIUM = "medium"  # Data extracted from website content
    LOW = "low"     # Data inferred by AI with limited source signal


class AIExtractedFields(BaseModel):
    """
    Fields produced by AI-004 lead extractor.

    AI MUST NEVER populate phone or email — those fields are intentionally
    absent from this schema. Absence is the enforcement mechanism (AC-3).
    """
    business_name: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    address: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.LOW


class RawLeadCandidate(BaseModel):
    """
    Complete raw lead record before database insertion.

    Resolution rules (applied by raw_lead_storage.resolve_lead_fields):
    - resolved_name     = api_name ?? ai_fields.business_name
    - resolved_phone    = api_phone ONLY — never from ai_fields
    - resolved_website  = api_website ?? (valid URL from ai_fields)
    - resolved_category = ai_fields.category ?? derive from search_query_used
    - resolved_address  = api_address ?? ai_fields.address
    - resolved_description = ai_fields.description
    - confidence_level  = HIGH if api_phone else MEDIUM if website_content else LOW
    """

    # ── Source metadata (required) ─────────────────────────────────────────
    source_type: SourceType
    source_url: str
    search_query_used: str
    date_found: datetime

    # ── Direct API fields (high confidence, never AI-inferred) ─────────────
    api_name: Optional[str] = None
    api_address: Optional[str] = None
    api_phone: Optional[str] = None      # Source ONLY — never AI-invented
    api_website: Optional[str] = None
    api_place_id: Optional[str] = None   # Google Places only
    api_rating: Optional[float] = None   # Google Places only

    # ── Website content flag (for confidence resolution) ───────────────────
    had_website_content: bool = False

    # ── AI-extracted fields (inferred, phone/email intentionally excluded) ──
    ai_fields: Optional[AIExtractedFields] = None

    # ── Resolved fields (computed before DB insert) ────────────────────────
    resolved_name: Optional[str] = None
    resolved_category: Optional[str] = None
    resolved_location: Optional[str] = None
    resolved_address: Optional[str] = None
    resolved_phone: Optional[str] = None       # Source only — never AI-invented
    resolved_website: Optional[str] = None
    resolved_description: Optional[str] = None
    confidence_level: ConfidenceLevel = ConfidenceLevel.LOW

    # ── Raw API response (for audit) ───────────────────────────────────────
    raw_data_json: Optional[dict] = None
