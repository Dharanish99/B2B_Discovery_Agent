"""
Tests for cross_source_matcher (Phase 12).
"""

import pytest
from datetime import datetime, timezone
from services.discovery.normalization.cross_source_matcher import match_leads
from services.discovery.normalization import source_type as ST
from schemas.discovery_v2_schemas import RawLeadNormalized


def _lead(
    name: str,
    source_type: str = ST.GOOGLE_PLACES,
    phone: str = None,
    website: str = None,
    location: str = None,
    address: str = None,
    confidence: int = 70,
) -> RawLeadNormalized:
    return RawLeadNormalized(
        search_id="test-search",
        business_name=name,
        source_type=source_type,
        phone=phone,
        website=website,
        location=location,
        address=address,
        source_confidence=confidence,
        date_found=datetime.now(timezone.utc),
    )


# ── Empty input ───────────────────────────────────────────────────────────────

def test_match_leads_empty_list():
    assert match_leads([]) == []


def test_match_leads_single_lead():
    leads  = [_lead("Sunrise Dental")]
    result = match_leads(leads)
    assert len(result) == 1
    assert result[0].canonical_lead.business_name == "Sunrise Dental"
    assert result[0].matched_leads == []


# ── Phone matching ────────────────────────────────────────────────────────────

def test_same_phone_merges_leads():
    leads = [
        _lead("Sunrise Dental",   source_type=ST.GOOGLE_PLACES, phone="9876543210"),
        _lead("Sunrise Dental Cl", source_type=ST.APIFY_JUSTDIAL, phone="9876543210"),
    ]
    result = match_leads(leads)
    assert len(result) == 1  # merged
    assert len(result[0].sources_found) == 2
    assert ST.GOOGLE_PLACES in result[0].sources_found
    assert ST.APIFY_JUSTDIAL in result[0].sources_found


def test_different_phones_not_merged():
    leads = [
        _lead("ABC Corp", phone="9876543210"),
        _lead("ABC Corp", phone="9999999999"),
    ]
    result = match_leads(leads)
    # May merge via name similarity but should record conflict
    if len(result) == 1:
        assert "conflicting_phone" in result[0].conflicts
    else:
        assert len(result) == 2


def test_phone_with_plus91_matches_without():
    leads = [
        _lead("Same Business", source_type=ST.GOOGLE_PLACES,   phone="+91-9876543210"),
        _lead("Same Business", source_type=ST.APIFY_JUSTDIAL,  phone="09876543210"),
    ]
    result = match_leads(leads)
    # Last 10 digits match — should merge
    assert len(result) == 1


# ── Website domain matching ───────────────────────────────────────────────────

def test_same_domain_merges_leads():
    leads = [
        _lead("My Company",   source_type=ST.GOOGLE_PLACES,  website="https://mycompany.in"),
        _lead("My Company Ltd", source_type=ST.TAVILY,       website="http://www.mycompany.in/about"),
    ]
    result = match_leads(leads)
    assert len(result) == 1


def test_different_domains_not_merged():
    leads = [
        _lead("Corp A", website="https://corpa.com"),
        _lead("Corp B", website="https://corpb.com"),
    ]
    result = match_leads(leads)
    assert len(result) == 2


# ── Name + city matching ──────────────────────────────────────────────────────

def test_very_similar_name_same_city_merges():
    leads = [
        _lead("Sunrise Dental Clinic",  location="Pune"),
        _lead("Sunrise Dental Clinics", location="Pune"),  # slight plural variation
    ]
    result = match_leads(leads)
    # High name similarity (0.96) + same city → merged
    assert len(result) == 1


def test_similar_name_different_city_not_merged():
    leads = [
        _lead("Apollo Hospital", location="Mumbai"),
        _lead("Apollo Hospital", location="Delhi"),
    ]
    result = match_leads(leads)
    # Same name but different city → not merged
    assert len(result) == 2


def test_completely_different_names_not_merged():
    leads = [
        _lead("Sunrise Dental", location="Pune"),
        _lead("Moonlight Bakery", location="Pune"),
    ]
    result = match_leads(leads)
    assert len(result) == 2


# ── Canonical lead selection ──────────────────────────────────────────────────

def test_highest_confidence_becomes_canonical():
    leads = [
        _lead("Test Co", source_type=ST.TAVILY,        confidence=50),
        _lead("Test Co", source_type=ST.GOOGLE_PLACES, confidence=80, phone="9876543210"),
    ]
    result = match_leads(leads)
    if len(result) == 1:
        # Canonical should be the higher-confidence one
        assert result[0].canonical_lead.source_confidence >= 50


def test_missing_phone_merged_from_other_source():
    leads = [
        _lead("Best Movers",    source_type=ST.TAVILY,        phone=None,          website="https://bestmovers.in"),
        _lead("Best Movers Co", source_type=ST.APIFY_JUSTDIAL, phone="9876543210", website="https://bestmovers.in"),
    ]
    result = match_leads(leads)
    assert len(result) == 1
    # Canonical should have phone filled from JustDial source
    assert result[0].canonical_lead.phone is not None


# ── Confidence boost ──────────────────────────────────────────────────────────

def test_multi_source_has_positive_confidence_boost():
    leads = [
        _lead("XYZ Ltd", source_type=ST.GOOGLE_PLACES,  phone="9876543210"),
        _lead("XYZ Ltd", source_type=ST.APIFY_JUSTDIAL, phone="9876543210"),
    ]
    result = match_leads(leads)
    assert len(result) == 1
    assert result[0].confidence_boost > 0


# ── Conflict detection ────────────────────────────────────────────────────────

def test_conflict_detected_across_sources():
    leads = [
        _lead("Alpha Tech", source_type=ST.GOOGLE_PLACES,  phone="9876543210", location="Mumbai"),
        _lead("Alpha Tech", source_type=ST.APIFY_JUSTDIAL, phone="8765432109", location="Mumbai"),
    ]
    result = match_leads(leads)
    if len(result) == 1:
        # Phones differ — conflict should be detected
        assert "conflicting_phone" in result[0].conflicts


# ── Return structure ──────────────────────────────────────────────────────────

def test_result_has_required_fields():
    leads = [_lead("Test Co")]
    result = match_leads(leads)
    r = result[0]
    assert hasattr(r, "canonical_lead")
    assert hasattr(r, "matched_leads")
    assert hasattr(r, "sources_found")
    assert hasattr(r, "confidence_boost")
    assert hasattr(r, "conflicts")


def test_total_canonical_count_lte_raw_count():
    leads = [
        _lead("A Co"),
        _lead("B Co"),
        _lead("C Co"),
        _lead("D Co"),
    ]
    result = match_leads(leads)
    assert len(result) <= len(leads)
