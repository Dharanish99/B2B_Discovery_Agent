"""
Source Confidence Calculator (Phase 12 — Objective 12).

Calculates a 0-100 source_confidence score that measures how trustworthy
the DATA about a lead is — entirely separate from the business FitScore.

source_confidence = data trust (completeness + cross-source validation)
fit_score         = business relevance (how good this lead is for the searcher)

Never replace or modify fit_score. Never combine them into one number.

Usage:
    result = calculate_source_confidence(
        lead,
        matched_sources=["google_places", "apify_justdial"],
        conflicts=["conflicting_phone"],
    )
    score = result["score"]
    breakdown = result["breakdown"]
"""

from __future__ import annotations

import logging
from typing import Optional

from services.discovery.normalization import source_type as ST

logger = logging.getLogger(__name__)

# ── Base confidence by source type ─────────────────────────────────────────────
_BASE_SCORES: dict[str, int] = {
    ST.GOOGLE_PLACES:   75,
    ST.APIFY_JUSTDIAL:  70,
    ST.APIFY_INDIAMART: 72,
    ST.TAVILY:          50,
    ST.WEBSITE_SCRAPE:  65,
    ST.STARTUP_INDIA:   70,
    ST.TRACXN:          80,
    ST.FORUM_SIGNAL:    40,
    ST.UNKNOWN:         30,
}


def calculate_source_confidence(
    lead: dict,
    matched_sources: Optional[list[str]] = None,
    conflicts: Optional[list[str]] = None,
) -> dict:
    """
    Calculate source_confidence for a (possibly merged) lead.

    Args:
        lead:            Lead dict with at minimum: source_type, phone, website,
                         email, address, business_name.
        matched_sources: List of source_type strings where this lead was found.
                         Used for multi-source boost.
        conflicts:       List of conflict strings (e.g. "conflicting_phone").

    Returns:
        dict with keys:
          score (int 0-100)
          breakdown (dict of reason → delta)
          sources_used (list[str])
          conflicts (list[str])
    """
    matched_sources = matched_sources or []
    conflicts = conflicts or []

    source_type = lead.get("source_type", ST.UNKNOWN)
    base = _BASE_SCORES.get(source_type, _BASE_SCORES[ST.UNKNOWN])

    adjustments: dict[str, int] = {"base": base}

    # ── Field presence adjustments ─────────────────────────────────────────────
    phone   = lead.get("phone")
    website = lead.get("website")
    email   = lead.get("email")
    address = lead.get("address")
    rating  = lead.get("rating")
    verified = lead.get("verified")
    business_name = lead.get("business_name")

    if phone:
        adjustments["has_phone"] = 10
    if website:
        adjustments["has_website"] = 10
    if email:
        adjustments["has_email"] = 8
    if address:
        adjustments["has_address"] = 8
    if rating is not None:
        adjustments["has_rating"] = 5
    if verified:
        adjustments["is_verified"] = 5
    if not business_name:
        adjustments["missing_name"] = -20

    # Phase 13: JustDial-specific additional signals
    working_hours = lead.get("working_hours") or (
        (lead.get("normalized_payload") or {}).get("working_hours")
    )
    if working_hours:
        adjustments["has_working_hours"] = 5

    review_count = lead.get("review_count") or (
        (lead.get("normalized_payload") or {}).get("review_count")
    )
    if review_count:
        adjustments["has_review_count"] = 5

    # Penalty: if only business_name, no contact/address/website
    name_only_flag = (lead.get("normalized_payload") or {}).get("name_only")
    if name_only_flag:
        adjustments["name_only_penalty"] = -10

    # Phase 14: IndiaMART-specific additional signals (read from normalized_payload)
    payload = lead.get("normalized_payload") or {}
    if lead.get("source_type") == ST.APIFY_INDIAMART or payload.get("gstNumber") or payload.get("gstin"):
        has_gst = bool(
            payload.get("gstNumber") or payload.get("gstin") or payload.get("gst")
            or payload.get("gstVerified") or payload.get("isGSTVerified")
        )
        if has_gst:
            adjustments["has_gst"] = 8

        has_turnover = bool(payload.get("turnover") or payload.get("annualTurnover"))
        if has_turnover:
            adjustments["has_turnover"] = 5

        has_employees = bool(payload.get("employeeCount") or payload.get("numberOfEmployees"))
        if has_employees:
            adjustments["has_employee_count"] = 5

        has_product = bool(
            lead.get("product_or_service")
            or lead.get("products")
            or payload.get("product_or_service")
            or payload.get("products")
        )
        if has_product and "has_rating" not in adjustments:
            # Only boost if not already boosted via rating (avoid double-counting)
            adjustments["has_product_info"] = 10


    # ── Cross-source boosts ────────────────────────────────────────────────────
    unique_sources = set(matched_sources)
    if len(unique_sources) >= 3:
        adjustments["found_in_3_plus_sources"] = 10
    elif len(unique_sources) == 2:
        # Check for same phone/website across sources (signals passed in conflicts/matches)
        if "same_phone" in conflicts:  # will be "same_phone_boost" from matcher
            pass
        adjustments["found_in_2_sources"] = 5

    if "same_phone_boost" in conflicts:
        adjustments["same_phone_across_sources"] = 10
        conflicts = [c for c in conflicts if c != "same_phone_boost"]
    if "same_website_boost" in conflicts:
        adjustments["same_website_across_sources"] = 10
        conflicts = [c for c in conflicts if c != "same_website_boost"]

    # ── Conflict penalties ─────────────────────────────────────────────────────
    if "conflicting_phone" in conflicts:
        adjustments["conflicting_phone"] = -15
    if "conflicting_website" in conflicts:
        adjustments["conflicting_website"] = -15
    if "conflicting_location" in conflicts:
        adjustments["conflicting_location"] = -10

    # ── Calculate final score ──────────────────────────────────────────────────
    score = sum(adjustments.values())
    score = max(0, min(100, score))

    result = {
        "score":       score,
        "breakdown":   adjustments,
        "sources_used": list(unique_sources) if unique_sources else [source_type],
        "conflicts":    conflicts,
    }

    logger.debug(
        "[source_confidence] score=%d  source=%s  sources=%s  conflicts=%s",
        score, source_type, matched_sources, conflicts,
    )
    return result
