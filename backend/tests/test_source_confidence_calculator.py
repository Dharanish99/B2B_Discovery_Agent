"""
Tests for source_confidence_calculator (Phase 12).
"""

import pytest
from services.discovery.normalization.source_confidence_calculator import calculate_source_confidence
from services.discovery.normalization import source_type as ST


def _lead(source_type=ST.GOOGLE_PLACES, phone=None, website=None,
          email=None, address=None, rating=None, verified=None):
    return {
        "source_type":   source_type,
        "business_name": "Test Business",
        "phone":         phone,
        "website":       website,
        "email":         email,
        "address":       address,
        "rating":        rating,
        "verified":      verified,
    }


# ── Base score by source type ─────────────────────────────────────────────────

def test_google_places_base_score():
    result = calculate_source_confidence(_lead(ST.GOOGLE_PLACES))
    assert result["score"] >= 70  # base=75, no field adjustments

def test_tavily_base_score_lower():
    google = calculate_source_confidence(_lead(ST.GOOGLE_PLACES))
    tavily = calculate_source_confidence(_lead(ST.TAVILY))
    assert google["score"] > tavily["score"]

def test_apify_justdial_base_score():
    result = calculate_source_confidence(_lead(ST.APIFY_JUSTDIAL))
    assert result["score"] >= 65

def test_unknown_source_lowest_base():
    result = calculate_source_confidence(_lead(ST.UNKNOWN))
    assert result["score"] < 50


# ── Field adjustments ─────────────────────────────────────────────────────────

def test_phone_increases_score():
    without = calculate_source_confidence(_lead())
    with_phone = calculate_source_confidence(_lead(phone="9876543210"))
    assert with_phone["score"] > without["score"]

def test_website_increases_score():
    without = calculate_source_confidence(_lead())
    with_web = calculate_source_confidence(_lead(website="https://example.com"))
    assert with_web["score"] > without["score"]

def test_email_increases_score():
    without = calculate_source_confidence(_lead())
    with_email = calculate_source_confidence(_lead(email="test@test.com"))
    assert with_email["score"] > without["score"]

def test_verified_increases_score():
    without = calculate_source_confidence(_lead())
    with_ver = calculate_source_confidence(_lead(verified=True))
    assert with_ver["score"] > without["score"]

def test_max_score_capped_at_100():
    lead = _lead(
        source_type=ST.TRACXN,
        phone="9876543210",
        website="https://example.com",
        email="test@test.com",
        address="123 Main St",
        rating=4.5,
        verified=True,
    )
    result = calculate_source_confidence(lead, matched_sources=[ST.TRACXN, ST.GOOGLE_PLACES, ST.TAVILY])
    assert result["score"] <= 100

def test_min_score_capped_at_zero():
    lead = {"source_type": ST.UNKNOWN, "business_name": None}
    result = calculate_source_confidence(lead)
    assert result["score"] >= 0


# ── Multi-source boosts ───────────────────────────────────────────────────────

def test_two_sources_boost():
    single = calculate_source_confidence(_lead(), matched_sources=[ST.GOOGLE_PLACES])
    multi  = calculate_source_confidence(_lead(), matched_sources=[ST.GOOGLE_PLACES, ST.APIFY_JUSTDIAL])
    assert multi["score"] >= single["score"]

def test_three_sources_bigger_boost():
    two   = calculate_source_confidence(_lead(), matched_sources=[ST.GOOGLE_PLACES, ST.TAVILY])
    three = calculate_source_confidence(_lead(), matched_sources=[ST.GOOGLE_PLACES, ST.TAVILY, ST.APIFY_JUSTDIAL])
    assert three["score"] >= two["score"]


# ── Conflict penalties ────────────────────────────────────────────────────────

def test_conflicting_phone_penalizes():
    clean    = calculate_source_confidence(_lead(phone="9876543210"))
    conflict = calculate_source_confidence(_lead(phone="9876543210"), conflicts=["conflicting_phone"])
    assert conflict["score"] < clean["score"]

def test_conflicting_website_penalizes():
    clean    = calculate_source_confidence(_lead(website="https://x.com"))
    conflict = calculate_source_confidence(_lead(website="https://x.com"), conflicts=["conflicting_website"])
    assert conflict["score"] < clean["score"]


# ── Return structure ──────────────────────────────────────────────────────────

def test_returns_required_keys():
    result = calculate_source_confidence(_lead())
    assert "score" in result
    assert "breakdown" in result
    assert "sources_used" in result
    assert "conflicts" in result

def test_breakdown_has_base_entry():
    result = calculate_source_confidence(_lead())
    assert "base" in result["breakdown"]
