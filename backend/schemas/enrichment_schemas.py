"""
Enrichment schemas (Phase 6).

Defines the output schemas for the deep website analysis and AI enrichment pass.
These schemas are separate from and additive to Phase 5's raw_lead_schemas.py.

Key invariants:
  - EnrichedLeadFields has NO phone field and NO email field (schema-level enforcement)
  - WebsiteQualitySignal is entirely rule-based — no AI inference
  - Phase 5 AIExtractedFields is NOT replaced — both schemas coexist
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel


class EnrichmentStatus(str, Enum):
    PENDING  = "pending"
    ENRICHED = "enriched"
    SKIPPED  = "skipped"
    FAILED   = "failed"


class WebsiteQualitySignal(BaseModel):
    """
    Rule-based assessment of website quality.
    All boolean fields are derived from HTML inspection — zero AI inference.

    Quality score mapping to Phase 8 FitScore weights (documented here for Phase 8 agent):
      score 70–100 → website_signal = 5 points (full weight)
      score 40–69  → website_signal = 3 points
      score 1–39   → website_signal = 1 point
      score 0      → website_signal = 0 points (no website / load failed)
    """
    has_phone_visible:       bool = False  # Indian phone pattern found in page text
    has_email_visible:       bool = False  # Email address found in page text
    has_address_visible:     bool = False  # ≥2 address-related terms in page text
    has_contact_page:        bool = False  # /contact or variant discovered
    has_about_page:          bool = False  # /about or variant discovered
    has_social_links:        bool = False  # Links to Facebook/Instagram/etc found
    has_ssl:                 bool = False  # URL starts with https://
    appears_mobile_friendly: bool = False  # <meta name="viewport"> present
    has_meta_description:    bool = False  # <meta name="description"> with content
    page_load_success:       bool = False  # Homepage fetched without error
    quality_score:           int  = 0      # 0–100 composite score from signals


class SocialLinks(BaseModel):
    """Social platform URLs discovered from business website HTML."""
    facebook:  Optional[str] = None
    instagram: Optional[str] = None
    twitter:   Optional[str] = None
    linkedin:  Optional[str] = None  # Stored only — never fetched (AC-7)
    youtube:   Optional[str] = None
    whatsapp:  Optional[str] = None


class EnrichedLeadFields(BaseModel):
    """
    Output of the deep AI enrichment extractor (Phase 6).
    Richer than Phase 5's AIExtractedFields — targets services, social links, description depth.

    CRITICAL: phone and email fields are intentionally ABSENT from this schema.
    Phone comes only from API sources (api_phone). Email is never stored.
    This is the schema-level enforcement of AC-5 / AC-3.
    """
    business_name:        Optional[str]        = None
    category:             Optional[str]        = None
    enriched_description: Optional[str]        = None   # Max 250 chars
    services_offered:     list[str]            = []     # Max 6 items, 40 chars each
    location:             Optional[str]        = None
    address:              Optional[str]        = None
    social_links:         Optional[SocialLinks] = None
    confidence:           str                  = "low"  # "high" | "medium" | "low"


class MultiPageResult(BaseModel):
    """Result of fetching up to 3 pages for one business website."""
    root_url:           str
    homepage_fetched:   bool = False
    contact_page_found: bool = False
    about_page_found:   bool = False
    combined_text:      Optional[str] = None    # Max 5000 chars, page-separated
    social_links:       Optional[SocialLinks] = None
    raw_html:           Optional[str] = None    # Homepage HTML for quality analyser


class EnrichmentResult(BaseModel):
    """Complete result of one lead's enrichment pass. Written back to raw_leads row."""
    raw_lead_id:        str
    enrichment_status:  EnrichmentStatus
    ai_fields:          Optional[EnrichedLeadFields] = None
    website_quality:    Optional[WebsiteQualitySignal] = None
    enriched_at:        Optional[datetime] = None
    failure_reason:     Optional[str] = None
