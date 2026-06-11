"""
Irrelevance Filter (QUAL-001).

Rule-based filter that removes structurally disqualified raw leads before
deduplication. Filtering is non-destructive — records get a filter_reason
tag, they are never deleted.

Rules are evaluated in priority order; first match wins.

Rules:
  1. No business name
  2. Job posting signals (2+ signals in combined text)
  3. Training/educational institute signals
  4. Franchise/aggregator listing
  5. Location mismatch (clear different-city signals only)
  6. Excluded keywords (whole-word match, case-insensitive)
  7. Low confidence (configurable — default 'low' = disabled)

No AI calls are made in this module. ADR-004: explainable rule-based only.
"""

from __future__ import annotations

import logging
import re
import string

from schemas.qualification_schemas import FilterReason

logger = logging.getLogger(__name__)

# ── Signal word lists ─────────────────────────────────────────────────────────

JOB_POSTING_SIGNALS: list[str] = [
    "hiring", "vacancy", "job opening", "recruitment", "apply now",
    "we are hiring", "career opportunity", "wanted:", "required:",
    "walk-in interview", "fresher", "experience required",
    "salary:", "ctc:", "lpa", "per annum", "job description",
    "join our team", "urgently required",
]

TRAINING_SIGNALS: list[str] = [
    "coaching", "tuition", "tutorial", "academy", "institute",
    "training center", "training centre", "centre",
    "school", "college", "university", "classes", "course", "batch",
    "certification course", "skill development", "neet", "jee",
    "upsc", "ielts", "spoken english", "abacus", "learning center",
    "learning centre",
]

FRANCHISE_SIGNALS: list[str] = [
    "franchise available", "franchise opportunity", "dealership",
    "distributorship", "become a partner", "apply for franchise",
    "franchise enquiry", "franchise model",
]

# Well-known Indian cities for location mismatch detection
KNOWN_CITIES: list[str] = [
    "chennai", "bangalore", "bengaluru", "mumbai", "delhi",
    "new delhi", "hyderabad", "pune", "kolkata", "ahmedabad",
    "jaipur", "lucknow", "kochi", "cochin", "coimbatore", "madurai",
    "trichy", "tiruchirappalli", "salem", "erode", "tirupur",
    "tiruppur", "surat", "nagpur", "indore", "bhopal",
    "visakhapatnam", "vizag", "chandigarh", "patna", "vadodara",
    "baroda", "guwahati", "bhubaneswar", "thiruvananthapuram",
    "trivandrum", "mangalore", "mangaluru",
]


# ── Text normalisation helpers ────────────────────────────────────────────────

def _normalise(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    text = text.lower()
    text = text.translate(str.maketrans("", "", string.punctuation))
    return " ".join(text.split())


def _combined_text(lead: dict) -> str:
    """Combine business_name + description into one searchable string."""
    parts = [
        lead.get("business_name") or "",
        lead.get("description") or "",
        lead.get("enriched_description") or "",
    ]
    return " ".join(p for p in parts if p).lower()


# ── Individual rule checkers ──────────────────────────────────────────────────

def _check_no_business_name(lead: dict) -> bool:
    name = lead.get("business_name") or ""
    return len(name.strip()) < 2


def _check_job_posting(lead: dict) -> bool:
    text = _combined_text(lead)
    hits = sum(1 for s in JOB_POSTING_SIGNALS if s in text)
    return hits >= 2


def _check_training_institute(lead: dict) -> bool:
    name = _normalise(lead.get("business_name") or "")
    # Two or more signals in the name → flag
    name_hits = sum(1 for s in TRAINING_SIGNALS if s in name)
    if name_hits >= 2:
        return True
    # Single signal at the start of the name → flag
    for signal in TRAINING_SIGNALS:
        if name.startswith(signal):
            return True
    return False


def _check_franchise_listing(lead: dict) -> bool:
    text = _combined_text(lead)
    return any(s in text for s in FRANCHISE_SIGNALS)


def _check_location_mismatch(lead: dict, target_location: str) -> bool:
    """
    Return True only when we are certain the lead is in a different city.
    Conservative — ambiguous / missing location data always passes.
    """
    raw_loc = lead.get("resolved_location") or lead.get("location") or ""
    if not raw_loc or not raw_loc.strip():
        return False  # Unknown location → do not disqualify

    lead_loc = _normalise(raw_loc)
    target_loc = _normalise(target_location)

    # If target location appears in the lead location → pass
    if target_loc and target_loc in lead_loc:
        return False

    # Find if lead location matches a known city
    lead_city: str | None = None
    for city in KNOWN_CITIES:
        if city in lead_loc:
            lead_city = city
            break

    if lead_city is None:
        return False  # Lead city not recognisable → do not penalise

    # Find if the target location matches a known city
    target_city: str | None = None
    for city in KNOWN_CITIES:
        if city in target_loc:
            target_city = city
            break

    if target_city is None:
        return False  # Target city not recognisable → conservative, pass

    # Both cities known and they differ → mismatch
    return lead_city != target_city


def _check_excluded_keywords(lead: dict, excluded_keywords: list[str]) -> bool:
    """
    Whole-word, case-insensitive match of any excluded keyword
    in business_name or category.
    """
    if not excluded_keywords:
        return False

    text = " ".join([
        lead.get("business_name") or "",
        lead.get("category") or "",
    ]).lower()

    for kw in excluded_keywords:
        pattern = r"\b" + re.escape(kw.lower()) + r"\b"
        if re.search(pattern, text):
            return True
    return False


def _check_low_confidence(lead: dict, min_confidence: str) -> bool:
    """
    Return True only when min_confidence is tightened beyond 'low'.
    Default 'low' means this rule never fires for MVP.
    """
    if min_confidence == "medium":
        return lead.get("confidence_level") == "low"
    if min_confidence == "high":
        return lead.get("confidence_level") in ("low", "medium")
    return False  # default: 'low' — rule disabled


# ── Public filter function ────────────────────────────────────────────────────

def filter_raw_leads(
    leads: list[dict],
    target_location: str,
    excluded_keywords: list[str],
    settings,
) -> tuple[list[dict], list[tuple[str, FilterReason]]]:
    """
    Evaluate each lead against all disqualification rules in priority order.
    First match wins — no further rules are checked once a lead is flagged.

    Args:
        leads:             All pending raw leads for the search.
        target_location:   Business profile target location string.
        excluded_keywords: Business profile excluded keywords list.
        settings:          App settings (for QUALIFICATION_MIN_CONFIDENCE).

    Returns:
        (passed, filtered) where:
          passed:   list of lead dicts that cleared all rules
          filtered: list of (raw_lead_id, FilterReason) for disqualified leads
    """
    passed: list[dict] = []
    filtered: list[tuple[str, FilterReason]] = []

    min_confidence = getattr(settings, "QUALIFICATION_MIN_CONFIDENCE", "low")

    for lead in leads:
        raw_id = str(lead.get("id", ""))
        reason: FilterReason | None = None

        # Rule 1 — no business name
        if _check_no_business_name(lead):
            reason = FilterReason.NO_BUSINESS_NAME

        # Rule 2 — job posting
        elif _check_job_posting(lead):
            reason = FilterReason.JOB_POSTING

        # Rule 3 — training / educational institute
        elif _check_training_institute(lead):
            reason = FilterReason.TRAINING_INSTITUTE

        # Rule 4 — franchise / aggregator listing
        elif _check_franchise_listing(lead):
            reason = FilterReason.FRANCHISE_LISTING

        # Rule 5 — location mismatch
        elif target_location and _check_location_mismatch(lead, target_location):
            reason = FilterReason.LOCATION_MISMATCH

        # Rule 6 — excluded keywords
        elif _check_excluded_keywords(lead, excluded_keywords):
            reason = FilterReason.EXCLUDED_KEYWORD

        # Rule 7 — low confidence (configurable)
        elif _check_low_confidence(lead, min_confidence):
            reason = FilterReason.LOW_CONFIDENCE

        if reason is not None:
            filtered.append((raw_id, reason))
            logger.debug(
                "[filter] Filtered lead '%s' (id=%s): %s",
                lead.get("business_name", "?"), raw_id, reason.value,
            )
        else:
            passed.append(lead)

    return passed, filtered
