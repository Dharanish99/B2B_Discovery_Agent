"""
Similar-Seller Filter — Phase 26.

Detects when a discovered lead is actually a competitor (same type of seller)
rather than a potential buyer/client.

Context: A CAD software company discovers leads. The pipeline sometimes returns
  - AutoCAD Training Institute  → filtered (seller of similar software/services)
  - CADD Centre                 → filtered (direct competitor training centre)
  - SOLIDWORKS Reseller         → filtered (same market, not a buyer)
  - CNC machining company       → NOT filtered (genuine manufacturing buyer)
  - Sheet Metal Fabricators     → NOT filtered (genuine manufacturing buyer)

Design rules:
  - Only activates when business_profile indicates a software/SaaS/tech company.
    A manufacturing profile's leads are never filtered by this module.
  - Strong patterns → recommend outright filter (return is_similar_seller=True)
  - Weak patterns   → recommend penalty flag (return is_similar_seller=False, reason set)
  - Returns (is_similar_seller: bool, reason: str) never raises.
  - Uses only deterministic string matching, no AI calls.
"""

from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)


# ── Profile type detection ─────────────────────────────────────────────────────

# Keywords indicating the SEARCHING COMPANY is a software/tech company
_PROFILE_SOFTWARE_SIGNALS = frozenset({
    "software", "saas", "platform", "app", "application", "tech",
    "cad", "cam", "erp", "plm", "bom", "crm",
    "design software", "engineering software", "manufacturing software",
    "cad software", "design tool", "automation software",
    "digital", "cloud", "subscription", "license", "licensing",
})

# ── Lead filtering patterns ────────────────────────────────────────────────────

# Strong patterns → lead IS a similar seller → should be filtered
_STRONG_SIMILAR_SELLER_PATTERNS = [
    # CAD/CAM training institutes
    r"\bcadd? (?:centre|center|training|institute|school|academy|class)\b",
    r"\bautocad\s+training\b",
    r"\bsolidworks\s+training\b",
    r"\bcatia\s+training\b",
    r"\bcreo\s+training\b",
    r"\bcad\s+(?:training|course|institute|college|class)\b",
    r"\b(?:cad|cam|cae)\s+academy\b",

    # Software resellers / authorized dealers
    r"\bauthorized\s+(?:reseller|dealer|partner|distributor)\b",
    r"\bvalue.?added\s+reseller\b",
    r"\b(?:solidworks|autocad|catia|nx\s+cad|creo|inventor)\s+(?:reseller|dealer|distributor)\b",
    r"\bcad\s+software\s+(?:reseller|dealer|vendor)\b",
    r"\bsoftware\s+(?:reseller|dealer|distributor|trader)\b",

    # Direct competitors (CAD/engineering software companies)
    r"\bcad\s+software\s+(?:company|firm|solutions?|services?)\b",
    r"\b(?:engineering|design)\s+software\s+(?:company|firm|solutions?|services?|pvt|ltd)\b",
    r"\b(?:engineering\s+design|design\s+engineering)\s+software\b",
    r"\b(?:cad|cam|cae)\s+solutions?\s+(?:pvt|ltd|llc|inc|private)?\b",

    # Generic similar-type company indicators when combined with software terms
    r"\bcadd\s+(?:pvt|private|limited|ltd)\b",
    r"\bcadd\s+solutions?\b",
    r"\bcadd\s+services?\b",
]

# Compile all patterns once
_STRONG_PATTERNS_COMPILED = [
    re.compile(p, re.IGNORECASE) for p in _STRONG_SIMILAR_SELLER_PATTERNS
]


def _is_software_profile(business_profile: dict) -> bool:
    """
    Return True if the searching company is a software/SaaS/tech company.

    Only when this returns True will similar-seller filtering be applied.
    A manufacturing, clinic, or retail company will never trigger this filter.
    """
    if not business_profile:
        return False

    # Check business_type, services_offered, description, suggested_keywords
    texts_to_check = []
    for field in ("business_type", "description", "business_name", "tagline"):
        val = business_profile.get(field)
        if isinstance(val, str):
            texts_to_check.append(val.lower())

    for field in ("services_offered", "services", "suggested_keywords", "target_industries"):
        val = business_profile.get(field)
        if isinstance(val, list):
            texts_to_check.extend(str(v).lower() for v in val if v)
        elif isinstance(val, str):
            texts_to_check.append(val.lower())

    combined = " ".join(texts_to_check)
    return any(signal in combined for signal in _PROFILE_SOFTWARE_SIGNALS)


def detect_similar_seller_lead(
    lead: dict,
    business_profile: dict,
) -> tuple[bool, str]:
    """
    Check if a discovered lead is actually a similar seller (competitor).

    Returns:
        (is_similar_seller: bool, reason: str)

    If is_similar_seller=True, the lead should be filtered from results.
    If is_similar_seller=False, reason is empty string (no action needed).

    Never raises. Fast — all string matching, no I/O.

    Args:
        lead:             dict with at least 'business_name'. May also have
                          'category', 'product_or_service', 'products'.
        business_profile: The user's own business profile dict.
    """
    try:
        return _detect(lead, business_profile)
    except Exception as exc:
        logger.debug("[similar_seller_filter] Unexpected error: %s", exc)
        return False, ""


def _detect(
    lead: dict,
    business_profile: dict,
) -> tuple[bool, str]:
    # Only run filter for software/tech company profiles
    if not _is_software_profile(business_profile):
        return False, ""

    # Build the lead text to test against
    name = str(lead.get("business_name") or "").strip()
    category = str(lead.get("category") or "").strip()
    product  = str(lead.get("product_or_service") or "").strip()
    products = " ".join(str(p) for p in (lead.get("products") or []))

    full_text = f"{name} {category} {product} {products}"

    # Test strong patterns
    for pattern in _STRONG_PATTERNS_COMPILED:
        if pattern.search(full_text):
            reason = (
                f"Lead '{name}' matches similar-seller pattern: "
                f"'{pattern.pattern[:60]}' — likely a competitor, reseller, or training institute."
            )
            logger.info(
                "[similar_seller_filter] FILTERED: %r — pattern: %s",
                name, pattern.pattern[:60],
            )
            return True, reason

    return False, ""


def filter_similar_sellers(
    leads: list[dict],
    business_profile: dict,
) -> tuple[list[dict], list[tuple[dict, str]]]:
    """
    Batch filter leads using detect_similar_seller_lead().

    Returns:
        (kept_leads, filtered_leads)
        filtered_leads: list of (lead_dict, reason_string)

    Safe for empty input.
    """
    kept: list[dict] = []
    filtered: list[tuple[dict, str]] = []

    if not _is_software_profile(business_profile):
        return leads, []

    for lead in leads:
        is_seller, reason = detect_similar_seller_lead(lead, business_profile)
        if is_seller:
            filtered.append((lead, reason))
        else:
            kept.append(lead)

    if filtered:
        logger.info(
            "[similar_seller_filter] Filtered %d/%d similar-seller leads. Examples: %s",
            len(filtered),
            len(leads),
            [f[0].get("business_name", "?") for f in filtered[:5]],
        )

    return kept, filtered
