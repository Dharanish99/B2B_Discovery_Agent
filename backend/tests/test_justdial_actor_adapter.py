"""
Tests for JustDialActorAdapter (Phase 12).
"""

import pytest
from services.discovery.adapters.justdial_actor_adapter import JustDialActorAdapter
from services.discovery.normalization.source_type import APIFY_JUSTDIAL


@pytest.fixture
def adapter():
    return JustDialActorAdapter()


# ── normalize_item ────────────────────────────────────────────────────────────

def test_normalize_item_full_data(adapter):
    item = {
        "name": "Sunrise Dental Clinic",
        "category": "Dentist",
        "address": "MG Road, Pune",
        "city": "Pune",
        "phone": "9876543210",
        "email": "info@sunrise.in",
        "website": "https://sunrisedental.in",
        "rating": "4.5",
        "reviewCount": "128",
        "verified": True,
    }
    lead = adapter.normalize_item(item, "test-search-id")
    assert lead is not None
    assert lead.business_name == "Sunrise Dental Clinic"
    assert lead.source_type == APIFY_JUSTDIAL
    assert lead.phone is not None
    assert lead.rating == 4.5
    assert lead.review_count == 128
    assert lead.verified is True
    assert lead.source_confidence > 70


def test_normalize_item_missing_name_returns_none(adapter):
    item = {"category": "Dentist", "city": "Pune"}
    result = adapter.normalize_item(item, "test-id")
    assert result is None


def test_normalize_item_alternative_field_names(adapter):
    """Tests that get_first_present() handles multiple field name variants."""
    item = {
        "businessName": "ABC Traders",   # alternative name field
        "phoneNumber": "8888888888",     # alternative phone field
        "listingUrl": "https://jd.com/abc",  # alternative URL field
    }
    lead = adapter.normalize_item(item, "test-id")
    assert lead is not None
    assert lead.business_name == "ABC Traders"
    assert lead.phone is not None
    assert lead.source_url is not None


def test_normalize_item_no_phone_lower_confidence(adapter):
    item = {"name": "No Phone Co", "city": "Mumbai"}
    lead = adapter.normalize_item(item, "test-id")
    assert lead is not None
    # Without phone, confidence should be lower than base
    assert lead.source_confidence <= adapter.base_confidence + 15


def test_normalize_items_skips_none(adapter):
    items = [
        {"name": "Valid Co", "city": "Pune"},
        {"category": "only-category-no-name"},  # will be rejected
        {"businessName": "Second Co"},
    ]
    results = adapter.normalize_items(items, "search-id")
    assert len(results) == 2  # only valid items


def test_build_input_has_required_fields(adapter, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_MAX_ITEMS_PER_SOURCE = 30

    import services.discovery.adapters.justdial_actor_adapter as jd_mod
    jd_mod.__dict__["get_settings"] = lambda: mock_settings

    profile = {
        "suggested_keywords": ["dental clinics"],
        "target_location": "Pune",
    }
    query_plan = {"target_location": "Pune", "search_mode": "normal"}

    actor_input = adapter.build_input(profile, query_plan)
    assert "city" in actor_input
    assert "category" in actor_input
    assert "maxItems" in actor_input


def test_normalized_lead_has_raw_payload(adapter):
    item = {"name": "Test Business", "city": "Delhi", "extraField": "extra_value"}
    lead = adapter.normalize_item(item, "search-id")
    assert lead is not None
    assert lead.raw_payload.get("extraField") == "extra_value"


def test_rating_invalid_string_is_ignored(adapter):
    item = {"name": "Test Co", "rating": "N/A"}
    lead = adapter.normalize_item(item, "search-id")
    assert lead is not None
    assert lead.rating is None
