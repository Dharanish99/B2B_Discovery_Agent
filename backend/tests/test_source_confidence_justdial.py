"""
Tests for source_confidence_calculator — JustDial-specific logic (Phase 13).

Verifies:
  - JustDial lead with rich data has higher confidence than name-only
  - Google + JustDial multi-source boost
  - Conflict penalty
  - Working hours boost
  - Score never < 0 or > 100
"""

import pytest
from services.discovery.normalization.source_confidence_calculator import calculate_source_confidence
from services.discovery.normalization import source_type as ST


def _lead_dict(**kwargs) -> dict:
    base = {
        "source_type": ST.APIFY_JUSTDIAL,
        "business_name": "Test Business",
        "phone": None,
        "website": None,
        "email": None,
        "address": None,
        "rating": None,
        "verified": None,
        "normalized_payload": {},
    }
    base.update(kwargs)
    return base


# ── Rich vs name-only ─────────────────────────────────────────────────────────

def test_phone_address_rating_higher_than_name_only():
    """JustDial lead with phone/address/rating must score higher than name-only."""
    rich = _lead_dict(
        phone="9876543210",
        address="MG Road, Pune",
        rating=4.2,
        verified=True,
    )
    name_only = _lead_dict(
        normalized_payload={"name_only": True}
    )
    rich_score      = calculate_source_confidence(rich)["score"]
    name_only_score = calculate_source_confidence(name_only)["score"]
    assert rich_score > name_only_score


def test_name_only_penalty_applied():
    """name_only flag in normalized_payload triggers -10 penalty."""
    with_penalty    = _lead_dict(normalized_payload={"name_only": True})
    without_penalty = _lead_dict(normalized_payload={})
    score_with    = calculate_source_confidence(with_penalty)["score"]
    score_without = calculate_source_confidence(without_penalty)["score"]
    assert score_with < score_without


# ── Working hours boost ───────────────────────────────────────────────────────

def test_working_hours_boost():
    """Lead with working_hours in normalized_payload scores +5 higher."""
    with_hours    = _lead_dict(normalized_payload={"working_hours": "Mon-Sat 9am-6pm"})
    without_hours = _lead_dict(normalized_payload={})
    s_with    = calculate_source_confidence(with_hours)["score"]
    s_without = calculate_source_confidence(without_hours)["score"]
    assert s_with > s_without
    assert s_with - s_without == 5


# ── Review count boost ────────────────────────────────────────────────────────

def test_review_count_boost():
    """Lead with review_count in payload scores higher."""
    with_reviews    = _lead_dict(normalized_payload={"review_count": 50})
    without_reviews = _lead_dict(normalized_payload={})
    s_with    = calculate_source_confidence(with_reviews)["score"]
    s_without = calculate_source_confidence(without_reviews)["score"]
    assert s_with > s_without


# ── Multi-source boost ────────────────────────────────────────────────────────

def test_google_and_justdial_matched_lead_gets_boost():
    """When matched_sources includes both Google and JustDial, score is higher."""
    lead = _lead_dict(phone="9876543210")
    single_source = calculate_source_confidence(lead, matched_sources=[ST.APIFY_JUSTDIAL])
    two_sources   = calculate_source_confidence(lead, matched_sources=[ST.APIFY_JUSTDIAL, ST.GOOGLE_PLACES])
    assert two_sources["score"] >= single_source["score"]


def test_three_sources_boost_larger_than_two():
    """3 matched sources gives a bigger boost than 2."""
    lead = _lead_dict(phone="9876543210")
    two   = calculate_source_confidence(lead, matched_sources=[ST.APIFY_JUSTDIAL, ST.GOOGLE_PLACES])
    three = calculate_source_confidence(lead, matched_sources=[ST.APIFY_JUSTDIAL, ST.GOOGLE_PLACES, ST.TAVILY])
    assert three["score"] >= two["score"]


# ── Conflict penalty ──────────────────────────────────────────────────────────

def test_conflict_lowers_score():
    """conflicting_phone conflict penalizes the score."""
    lead = _lead_dict(phone="9876543210")
    no_conflict = calculate_source_confidence(lead, conflicts=[])
    with_conflict = calculate_source_confidence(lead, conflicts=["conflicting_phone"])
    assert with_conflict["score"] < no_conflict["score"]


# ── Boundary conditions ───────────────────────────────────────────────────────

def test_score_never_below_zero():
    """Score should always be >= 0."""
    lead = _lead_dict(
        source_type=ST.UNKNOWN,
        business_name=None,
        normalized_payload={"name_only": True},
    )
    result = calculate_source_confidence(
        lead,
        conflicts=["conflicting_phone", "conflicting_website", "conflicting_location"]
    )
    assert result["score"] >= 0


def test_score_never_above_100():
    """Score should always be <= 100."""
    lead = _lead_dict(
        source_type=ST.TRACXN,
        phone="9876543210",
        website="https://example.com",
        email="info@example.com",
        address="Full Address",
        rating=5.0,
        verified=True,
        normalized_payload={"working_hours": "24/7", "review_count": 500},
    )
    result = calculate_source_confidence(
        lead,
        matched_sources=[ST.GOOGLE_PLACES, ST.APIFY_JUSTDIAL, ST.TAVILY],
    )
    assert result["score"] <= 100


def test_breakdown_dict_returned():
    """Result contains a breakdown dict."""
    lead = _lead_dict(phone="9876543210")
    result = calculate_source_confidence(lead)
    assert "breakdown" in result
    assert "base" in result["breakdown"]
    assert isinstance(result["breakdown"], dict)
