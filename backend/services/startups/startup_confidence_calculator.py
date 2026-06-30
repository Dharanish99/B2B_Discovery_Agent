"""
Startup Source Confidence Calculator (Phase 17 — Objective 8).

Calculates startup_source_confidence (0-100) for startup leads.

This measures DATA TRUSTWORTHINESS — it is completely separate from fit_score.
Never replace or modify fit_score. Never combine startup_source_confidence
with fit_score into a single number.

startup_source_confidence = evidence quality for a startup lead
fit_score                 = business relevance for the searcher

Usage:
    result = calculate_startup_source_confidence(
        lead=lead_dict,
        startup_enrichment=enrichment_dict,
        sources_found=["tracxn", "tavily"],
        conflicts=["conflicting_website"],
    )
    score = result["score"]
    breakdown = result["breakdown"]
"""

from __future__ import annotations

import logging
from typing import Optional

from services.discovery.normalization import source_type as ST

logger = logging.getLogger(__name__)

# ── Base confidence by source type ────────────────────────────────────────────

_STARTUP_BASE_SCORES: dict[str, int] = {
    ST.TRACXN:          82,
    ST.STARTUP_INDIA:   75,
    ST.APIFY_TRACXN:    60,
    ST.TAVILY:          50,
    ST.STARTUP_WEBSITE: 65,
    ST.WEBSITE_SCRAPE:  65,
    ST.GOOGLE_PLACES:   55,
    ST.UNKNOWN:         30,
}


def calculate_startup_source_confidence(
    lead: dict,
    startup_enrichment: Optional[dict] = None,
    sources_found: Optional[list[str]] = None,
    conflicts: Optional[list[str]] = None,
) -> dict:
    """
    Calculate startup_source_confidence for a startup lead.

    Args:
        lead:               Lead dict with at minimum source_type, business_name, website.
        startup_enrichment: StartupEnrichment dict (from startup_schemas).
        sources_found:      List of source_type strings where this lead was found.
        conflicts:          List of conflict strings (e.g. "conflicting_website").

    Returns:
        dict with keys:
          score (int 0-100)
          breakdown (dict of reason → delta)
          sources_used (list[str])
          conflicts (list[str])
    """
    startup_enrichment = startup_enrichment or {}
    sources_found = sources_found or []
    conflicts = list(conflicts or [])

    source_type = lead.get("source_type", ST.UNKNOWN)
    base = _STARTUP_BASE_SCORES.get(source_type, _STARTUP_BASE_SCORES[ST.UNKNOWN])

    adjustments: dict[str, int] = {"base": base}

    # ── Lead-level field presence ──────────────────────────────────────────────
    if lead.get("website"):
        adjustments["has_website"] = 10
    else:
        adjustments["missing_website"] = -10

    if lead.get("business_name"):
        pass  # required, no bonus
    else:
        adjustments["missing_business_name"] = -20

    if lead.get("source_url"):
        adjustments["has_source_profile_url"] = 10

    # ── Startup enrichment field presence ────────────────────────────────────
    if startup_enrichment.get("sector") or startup_enrichment.get("industry"):
        adjustments["has_sector"] = 10

    city_val = startup_enrichment.get("city") or lead.get("location")
    if city_val:
        adjustments["has_city"] = 8

    if startup_enrichment.get("founders"):
        adjustments["has_founders"] = 8

    funding_status = startup_enrichment.get("funding_status")
    stage = startup_enrichment.get("stage")
    if funding_status or stage:
        adjustments["has_funding_or_stage"] = 8

    if startup_enrichment.get("investors"):
        adjustments["has_investors"] = 8

    if startup_enrichment.get("dpiit_recognized") is True:
        adjustments["dpiit_recognized"] = 8

    if startup_enrichment.get("founded_year"):
        adjustments["has_founded_year"] = 5

    if startup_enrichment.get("description"):
        adjustments["has_description"] = 5

    # ── Cross-source boosts ───────────────────────────────────────────────────
    unique_sources = set(sources_found) if sources_found else {source_type}
    if len(unique_sources) >= 2:
        adjustments["found_in_2_plus_sources"] = 10

    # Domain match across sources — signalled via conflict-as-boost pattern
    if "same_website_boost" in conflicts:
        adjustments["website_domain_match_across_sources"] = 10
        conflicts = [c for c in conflicts if c != "same_website_boost"]

    # CIN match — very strong signal
    if "same_cin_boost" in conflicts:
        adjustments["cin_match_across_sources"] = 15
        conflicts = [c for c in conflicts if c != "same_cin_boost"]

    # DPIIT number match
    if "same_dpiit_boost" in conflicts:
        adjustments["dpiit_number_match_across_sources"] = 12
        conflicts = [c for c in conflicts if c != "same_dpiit_boost"]

    # ── Conflict penalties ────────────────────────────────────────────────────
    if "conflicting_website" in conflicts:
        adjustments["conflicting_website"] = -15
    if "conflicting_location" in conflicts:
        adjustments["conflicting_location"] = -10

    # ── Calculate final score ─────────────────────────────────────────────────
    score = sum(adjustments.values())
    score = max(0, min(100, score))

    result = {
        "score":       score,
        "breakdown":   adjustments,
        "sources_used": list(unique_sources),
        "conflicts":    conflicts,
    }

    logger.debug(
        "[startup_confidence] score=%d source=%s sources=%s",
        score, source_type, list(unique_sources),
    )
    return result
