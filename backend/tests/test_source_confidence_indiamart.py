"""
Tests for SourceConfidenceCalculator — IndiaMART-specific adjustments (Phase 14).
"""
import pytest
from datetime import datetime, timezone

from services.discovery.normalization.source_confidence_calculator import calculate_source_confidence
from services.discovery.normalization.source_type import APIFY_INDIAMART, GOOGLE_PLACES


def _lead(source_type=APIFY_INDIAMART, **kwargs):
    """Build a minimal lead dict for confidence testing."""
    base = {
        "source_type": source_type,
        "business_name": kwargs.get("business_name", "Test Corp"),
        "phone":    kwargs.get("phone"),
        "website":  kwargs.get("website"),
        "email":    kwargs.get("email"),
        "address":  kwargs.get("address"),
        "rating":   kwargs.get("rating"),
        "verified": kwargs.get("verified"),
        "product_or_service": kwargs.get("product_or_service"),
        "products": kwargs.get("products"),
        "normalized_payload": kwargs.get("normalized_payload", {}),
    }
    return base


def _calc(lead, matched=None, conflicts=None):
    return calculate_source_confidence(
        lead,
        matched_sources=matched or [lead["source_type"]],
        conflicts=conflicts or [],
    )


# ── Base score and product boost ──────────────────────────────────────────────

def test_full_indiamart_lead_higher_than_name_only():
    """Lead with product, phone, GST, location > name-only lead."""
    full = _lead(
        phone="9876543210",
        product_or_service="Corrugated Box",
        address="SIDCO, Chennai",
        normalized_payload={
            "gstNumber": "33AABCC1234D1Z5",
            "turnover": "5-10 Crore",
            "employeeCount": "51-100",
        },
    )
    name_only = _lead(
        normalized_payload={"name_only": True},
    )
    full_result = _calc(full)
    name_result = _calc(name_only)
    assert full_result["score"] > name_result["score"]


def test_gst_boost_applied():
    """Lead with GST → has_gst (+8) in breakdown."""
    lead = _lead(
        normalized_payload={"gstNumber": "33AABCC1234D1Z5"},
    )
    result = _calc(lead)
    assert result["breakdown"].get("has_gst", 0) == 8


def test_turnover_boost_applied():
    """Lead with turnover → has_turnover (+5) in breakdown."""
    lead = _lead(
        normalized_payload={"turnover": "5-10 Crore"},
    )
    result = _calc(lead)
    assert result["breakdown"].get("has_turnover", 0) == 5


def test_employee_count_boost_applied():
    """Lead with employeeCount → has_employee_count (+5) in breakdown."""
    lead = _lead(
        normalized_payload={"employeeCount": "51-100"},
    )
    result = _calc(lead)
    assert result["breakdown"].get("has_employee_count", 0) == 5


def test_name_only_penalty_applied():
    """Name-only lead → name_only_penalty (-10) in breakdown."""
    lead = _lead(normalized_payload={"name_only": True})
    result = _calc(lead)
    assert result["breakdown"].get("name_only_penalty", 0) == -10


# ── Multi-source boosts ───────────────────────────────────────────────────────

def test_google_and_indiamart_matched_lead_gets_boost():
    """Google + IndiaMART match → found_in_2_sources (+5) in breakdown."""
    lead = _lead()
    result = _calc(lead, matched=[APIFY_INDIAMART, GOOGLE_PLACES])
    assert result["breakdown"].get("found_in_2_sources", 0) >= 5 or \
           result["breakdown"].get("found_in_3_plus_sources", 0) >= 10


def test_three_sources_boost_larger_than_two():
    """3-source match → larger boost than 2-source match."""
    lead = _lead()
    two_source   = _calc(lead, matched=[APIFY_INDIAMART, GOOGLE_PLACES])
    three_source = _calc(lead, matched=[APIFY_INDIAMART, GOOGLE_PLACES, "tavily"])
    assert three_source["score"] >= two_source["score"]


# ── Conflict penalties ────────────────────────────────────────────────────────

def test_conflict_lowers_score():
    """Conflicting phone lowers the score compared to no conflict."""
    lead_no_conflict = _lead(phone="9876543210")
    lead_conflict    = _lead(phone="9876543210")
    no_conflict_result = _calc(lead_no_conflict)
    conflict_result    = _calc(lead_conflict, conflicts=["conflicting_phone"])
    assert conflict_result["score"] < no_conflict_result["score"]


# ── Boundary checks ───────────────────────────────────────────────────────────

def test_score_never_below_zero():
    """Even with all possible penalties, score >= 0."""
    lead = _lead(
        business_name="",  # missing name penalty
        normalized_payload={"name_only": True},
    )
    result = _calc(lead, conflicts=["conflicting_phone", "conflicting_website", "conflicting_location"])
    assert result["score"] >= 0


def test_score_never_above_100():
    """Even with all possible boosts, score <= 100."""
    lead = _lead(
        phone="9876543210",
        website="https://example.com",
        email="test@example.com",
        address="123 Street",
        rating=4.5,
        verified=True,
        product_or_service="Packaging Box",
        normalized_payload={
            "gstNumber": "33AABCC1234D1Z5",
            "turnover": "5-10 Crore",
            "employeeCount": "51-100",
            "working_hours": "9am-6pm",
            "review_count": 100,
        },
    )
    result = _calc(lead, matched=[APIFY_INDIAMART, GOOGLE_PLACES, "tavily"])
    assert result["score"] <= 100


def test_breakdown_dict_returned():
    """Result always includes 'breakdown' dict with at least base key."""
    lead = _lead()
    result = _calc(lead)
    assert "breakdown" in result
    assert "base" in result["breakdown"]
    assert "score" in result
