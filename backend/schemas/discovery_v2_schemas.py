"""
Discovery V2 Pydantic schemas (Phase 12).

These schemas define the internal data contracts for the V2 provider
architecture. They are SEPARATE from the existing raw_lead_schemas.py
(which uses RawLeadCandidate) to avoid breaking existing code.

Key types:
  RawLeadNormalized     — canonical in-memory lead from any V2 provider
  ProviderRunResult     — result envelope from one provider run
  SourceRouterDecision  — output of SourceRouter.select_sources()
  DiscoverySourceResult — summary of one provider's contribution
  SourceConfidenceBreakdown — detailed score breakdown
  CrossSourceMatchResult    — merged lead with provenance info
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ── RawLeadNormalized ─────────────────────────────────────────────────────────

class RawLeadNormalized(BaseModel):
    """
    Canonical internal lead representation produced by every V2 provider.

    All providers MUST normalize their output into this structure.
    Optional fields may be None — never raise just because phone/email/website
    is missing. Missing business_name is the only rejection criterion.
    """

    model_config = ConfigDict(extra="ignore")

    # Required
    search_id:   str
    business_name: str
    source_type: str

    # Location
    category:    Optional[str] = None
    location:    Optional[str] = None
    address:     Optional[str] = None

    # Contact
    phone:       Optional[str] = None
    email:       Optional[str] = None
    website:     Optional[str] = None

    # Source provenance
    source_url:          Optional[str] = None
    source_platform:     Optional[str] = None
    external_source_id:  Optional[str] = None

    # Directory signals
    rating:        Optional[float] = None
    review_count:  Optional[int]   = None
    verified:      Optional[bool]  = None

    # Product/service info (B2B suppliers)
    product_or_service: Optional[str]       = None
    products:           Optional[list[str]] = None
    tags:               Optional[list[str]] = None

    # Payloads (always preserved)
    raw_payload:        dict = Field(default_factory=dict)
    normalized_payload: dict = Field(default_factory=dict)

    # Startup enrichment (Phase 17 — optional, non-startup leads leave this empty)
    startup_enrichment: dict = Field(default_factory=dict)

    # Confidence (0–100, set by adapter + calculator)
    source_confidence: int = Field(default=0, ge=0, le=100)

    # Timestamp
    date_found: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("source_type")
    @classmethod
    def validate_source_type(cls, v: str) -> str:
        from services.discovery.normalization.source_type import ALL_SOURCE_TYPES
        if v not in ALL_SOURCE_TYPES:
            return "unknown"
        return v


# ── Provider run result ───────────────────────────────────────────────────────

class ProviderRunResult(BaseModel):
    """Result envelope returned by DiscoveryProvider.discover()."""

    model_config = ConfigDict(extra="ignore")

    source_type:      str
    provider_name:    str
    success:          bool
    leads:            list[RawLeadNormalized] = Field(default_factory=list)
    errors:           list[str]               = Field(default_factory=list)
    raw_count:        int = 0
    normalized_count: int = 0
    duration_ms:      int = 0
    metadata:         dict[str, Any] = Field(default_factory=dict)


# ── Source router decision ────────────────────────────────────────────────────

class SourceRouterDecision(BaseModel):
    """Output of SourceRouter.select_sources()."""

    model_config = ConfigDict(extra="ignore")

    search_type:    str
    search_mode:    str  # "normal" | "deep" | "full_pipeline_test"
    provider_mode:  str = "auto"   # "auto" | "all_enabled" (Phase 23)
    primary_sources:   list[str] = Field(default_factory=list)
    secondary_sources: list[str] = Field(default_factory=list)
    skipped_sources:   dict[str, str] = Field(default_factory=dict)  # source → reason
    deep_validation_sources: list[str] = Field(default_factory=list)


# ── Discovery source result (summary per provider) ────────────────────────────

class DiscoverySourceResult(BaseModel):
    """Aggregated summary of what one discovery source contributed."""

    model_config = ConfigDict(extra="ignore")

    source_type:   str
    provider_name: str
    leads_found:   int = 0
    success:       bool = True
    error:         Optional[str] = None
    duration_ms:   int = 0


# ── Source confidence breakdown ───────────────────────────────────────────────

class SourceConfidenceBreakdown(BaseModel):
    """Detailed breakdown of how source_confidence was calculated."""

    model_config = ConfigDict(extra="ignore")

    score:        int  # 0–100
    base_score:   int
    adjustments:  dict[str, int] = Field(default_factory=dict)  # reason → delta
    sources_used: list[str]      = Field(default_factory=list)
    conflicts:    list[str]      = Field(default_factory=list)


# ── Cross-source match result ─────────────────────────────────────────────────

class CrossSourceMatchResult(BaseModel):
    """
    Represents a canonical merged lead produced from multiple raw leads
    that were determined to be the same business.

    Raw leads are NOT deleted — they remain as audit trail.
    Only the canonical lead moves forward to qualification.
    """

    model_config = ConfigDict(extra="ignore")

    canonical_lead:        RawLeadNormalized
    matched_leads:         list[RawLeadNormalized] = Field(default_factory=list)
    sources_found:         list[str]               = Field(default_factory=list)
    merged_raw_lead_ids:   list[str]               = Field(default_factory=list)
    confidence_boost:      int = 0
    conflicts:             list[str]               = Field(default_factory=list)
    match_signals:         list[str]               = Field(default_factory=list)
