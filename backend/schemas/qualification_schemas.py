"""
Pydantic schemas for Phase 7 — Qualification, Deduplication, and Filtering.

These schemas define the data contracts between the four qualification stages:
  - FilterReason enum: traceable disqualification codes
  - DuplicateGroup: output of duplicate_detector
  - QualifiedLeadRecord: ready-to-insert canonical lead for qualified_leads table
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel


class FilterReason(str, Enum):
    """Traceable reason codes for disqualified raw leads (QUAL-001)."""

    # Structural disqualifiers
    JOB_POSTING           = "job_posting"
    TRAINING_INSTITUTE    = "training_institute"
    FRANCHISE_LISTING     = "franchise_listing"
    EDUCATIONAL_INSTITUTE = "educational_institute"

    # Data quality disqualifiers
    NO_BUSINESS_NAME      = "no_business_name"
    LOW_CONFIDENCE        = "low_confidence"

    # Location disqualifiers
    LOCATION_MISMATCH     = "location_mismatch"

    # Content disqualifiers
    EXCLUDED_KEYWORD      = "excluded_keyword"

    # Duplicate marker (not a filter — non-canonical duplicates)
    DUPLICATE             = "duplicate"


class DuplicateGroup(BaseModel):
    """
    Represents one group of raw leads that all map to the same real business.
    Singletons form a group of size 1.
    """

    group_id:      str        # UUID string assigned to the whole group
    canonical_id:  str        # raw_lead_id of the chosen canonical record
    member_ids:    list[str]  # all raw_lead_ids in this group (includes canonical)
    merge_signals: list[str]  # which signals triggered grouping, e.g. ["phone", "domain"]
    source_types:  list[str]  # unique source types across all members


class QualifiedLeadRecord(BaseModel):
    """
    Canonical structure for a qualified lead ready for INSERT into qualified_leads.

    All Phase 8 scoring fields (fit_score, label, match_reason, rank) are null
    at insert time — they are populated by the Phase 8 scoring engine.
    """

    search_id:             str
    raw_lead_id:           str           # canonical raw lead's UUID
    duplicate_group_id:    str
    merged_sources:        list[str]     # e.g. ["google_places", "tavily"]

    # Required identity fields
    business_name:         str
    source_url:            str
    source_type:           str
    confidence_level:      str           # high | medium | low

    # Optional business details
    category:              Optional[str] = None
    location:              Optional[str] = None
    address:               Optional[str] = None
    phone:                 Optional[str] = None
    email:                 Optional[str] = None
    website:               Optional[str] = None
    description:           Optional[str] = None

    # Enrichment fields (from Phase 6)
    services_offered:      list[str]      = []
    social_links:          Optional[dict] = None
    website_quality_score: Optional[int]  = None

    # Phase 8 scoring fields — null at insert time
    fit_score:             Optional[int] = None
    label:                 Optional[str] = None
    match_reason:          Optional[str] = None
    suggested_action:      Optional[str] = None
    rank:                  Optional[int] = None

    # Timestamps
    date_found:            Optional[str] = None
