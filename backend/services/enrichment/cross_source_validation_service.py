"""
Cross-Source Validation Service (Phase 12 — Objective 16).

Validates data consistency across sources and produces a human-readable
enrichment_summary string that explains the data quality of a lead.

These functions are called by the enrichment orchestrator V2 after
directory enrichment to assess cross-source data trustworthiness.
"""

from __future__ import annotations

import re
from typing import Optional


def validate_phone_consistency(sources: list[dict]) -> tuple[bool, str]:
    """
    Check if phone numbers are consistent across sources.

    Returns (is_consistent: bool, message: str).
    """
    phones = [
        _norm_digits(s.get("phone"))
        for s in sources
        if s.get("phone")
    ]
    unique = set(p for p in phones if p)

    if len(unique) == 0:
        return True, "no_phone_data"
    if len(unique) == 1:
        return True, "phone_consistent"
    return False, f"conflicting_phone: {len(unique)} different numbers found"


def validate_website_consistency(sources: list[dict]) -> tuple[bool, str]:
    """
    Check if website domains are consistent across sources.

    Returns (is_consistent: bool, message: str).
    """
    domains = [
        _extract_domain(s.get("website"))
        for s in sources
        if s.get("website")
    ]
    unique = set(d for d in domains if d)

    if len(unique) == 0:
        return True, "no_website_data"
    if len(unique) == 1:
        return True, "website_consistent"
    return False, f"conflicting_website: {len(unique)} different domains found"


def validate_location_consistency(sources: list[dict]) -> tuple[bool, str]:
    """
    Check if location/city is consistent across sources.

    Returns (is_consistent: bool, message: str).
    """
    locations = [
        s.get("location", "").lower().strip()
        for s in sources
        if s.get("location")
    ]
    unique = set(l for l in locations if l)

    if len(unique) <= 1:
        return True, "location_consistent"
    return False, f"conflicting_location: {len(unique)} different locations found"


def validate_contact_completeness(lead: dict) -> dict:
    """
    Assess how complete the contact information is for a lead.

    Returns a dict with field-level completeness flags.
    """
    return {
        "has_phone":   bool(lead.get("phone")),
        "has_email":   bool(lead.get("email")),
        "has_website": bool(lead.get("website")),
        "has_address": bool(lead.get("address")),
        "has_location": bool(lead.get("location")),
        "completeness_score": sum([
            2 if lead.get("phone") else 0,
            2 if lead.get("email") else 0,
            1 if lead.get("website") else 0,
            1 if lead.get("address") else 0,
        ]),  # max 6
    }


def build_enrichment_summary(
    lead: dict,
    sources_found: list[str],
    phone_ok: bool,
    website_ok: bool,
    location_ok: bool,
    conflicts: list[str],
) -> str:
    """
    Build a human-readable enrichment_summary string for a lead.

    This is stored in qualified_leads.enrichment_summary and shown to the user.

    Examples:
      "Found across Google Places and JustDial. Phone number is consistent
       across sources. Website found from JustDial. No major conflicts."

      "Lead found across Google Places and JustDial, but phone numbers differ
       between sources. Review before outreach."
    """
    parts: list[str] = []

    # Source count
    source_count = len(sources_found)
    if source_count == 0:
        parts.append("Discovered from a single source.")
    elif source_count == 1:
        parts.append(f"Found via {_format_source(sources_found[0])}.")
    elif source_count == 2:
        parts.append(
            f"Found across {_format_source(sources_found[0])} and {_format_source(sources_found[1])}."
        )
    else:
        formatted = [_format_source(s) for s in sources_found]
        parts.append(f"Found across {len(sources_found)} sources: {', '.join(formatted)}.")

    # Contact consistency
    if source_count > 1:
        if phone_ok and lead.get("phone"):
            parts.append("Phone number is consistent across sources.")
        elif not phone_ok:
            parts.append("Phone numbers differ between sources — review before outreach.")

        if website_ok and lead.get("website"):
            parts.append("Website is consistent across sources.")
        elif not website_ok:
            parts.append("Website URLs differ between sources.")

        if not location_ok:
            parts.append("Location data conflicts across sources.")

    # Conflicts summary
    if conflicts:
        parts.append(f"Data conflicts detected: {', '.join(conflicts)}.")
    elif source_count > 1:
        parts.append("No major data conflicts detected.")

    return " ".join(parts)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _norm_digits(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) >= 10 else digits if digits else None


def _extract_domain(website: Optional[str]) -> Optional[str]:
    if not website:
        return None
    try:
        from urllib.parse import urlparse
        parsed = urlparse(website if "://" in website else "https://" + website)
        domain = parsed.netloc.lower()
        return domain.lstrip("www.") if domain else None
    except Exception:
        return None


_SOURCE_LABELS: dict[str, str] = {
    "google_places":   "Google Places",
    "tavily":          "Tavily Search",
    "apify_justdial":  "JustDial",
    "apify_indiamart": "IndiaMART",
    "tracxn":          "Tracxn",
    "startup_india":   "Startup India",
    "forum_signal":    "Forum Signals",
    "website_scrape":  "Website Scrape",
}

def _format_source(source_type: str) -> str:
    return _SOURCE_LABELS.get(source_type, source_type.replace("_", " ").title())
