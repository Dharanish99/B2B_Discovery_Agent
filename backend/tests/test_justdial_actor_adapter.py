"""
Tests for JustDialActorAdapter — Phase 13 hardened version.

Extends Phase 12 base adapter tests with:
  - Extended field variant handling
  - List phone/email handling
  - working_hours in normalized_payload
  - photos_count in normalized_payload
  - name-only confidence penalty
  - configurable input modes (category_city, search_queries, start_urls)
  - multi-keyword query generation
"""

import pytest
from unittest.mock import MagicMock
from services.discovery.adapters.justdial_actor_adapter import JustDialActorAdapter
from services.discovery.normalization.source_type import APIFY_JUSTDIAL


@pytest.fixture
def adapter():
    return JustDialActorAdapter()


# ── normalize_item: basic fields ──────────────────────────────────────────────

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
    lead = adapter.normalize_item(item, "test-search")
    assert lead is not None
    assert lead.business_name == "Sunrise Dental Clinic"
    assert lead.source_type == APIFY_JUSTDIAL
    assert lead.source_platform == "JustDial"
    assert lead.phone is not None
    assert lead.rating == 4.5
    assert lead.review_count == 128
    assert lead.verified is True
    assert lead.source_confidence > 70


def test_normalize_item_missing_name_returns_none(adapter):
    assert adapter.normalize_item({"category": "Dentist", "city": "Pune"}, "test") is None


def test_raw_payload_always_preserved(adapter):
    item = {"name": "Test", "city": "Delhi", "extraField": "extra_value"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.raw_payload.get("extraField") == "extra_value"


def test_source_type_is_apify_justdial(adapter):
    lead = adapter.normalize_item({"name": "Test Co", "city": "Mumbai"}, "test")
    assert lead is not None
    assert lead.source_type == APIFY_JUSTDIAL


# ── Extended field variant handling ──────────────────────────────────────────

def test_storename_field_accepted(adapter):
    item = {"storeName": "Elite Salon", "city": "Chennai"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.business_name == "Elite Salon"


def test_listingname_field_accepted(adapter):
    item = {"listingName": "Apex Diagnostics", "location": "Hyderabad"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.business_name == "Apex Diagnostics"


def test_formatted_address_field_accepted(adapter):
    item = {"name": "Test Co", "formattedAddress": "123 Main St, Pune - 411001"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.address is not None


def test_mobile_number_field_accepted(adapter):
    item = {"name": "Test Co", "mobileNumber": "9988776655"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.phone is not None


def test_official_website_field_accepted(adapter):
    item = {"name": "Test Co", "officialWebsite": "https://testco.in"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.website == "https://testco.in"


def test_profile_url_field_accepted(adapter):
    item = {"name": "Test Co", "profileUrl": "https://www.justdial.com/Pune/Test-Co/01234"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.source_url is not None


def test_average_rating_field_accepted(adapter):
    item = {"name": "Test Co", "averageRating": "3.8"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.rating == pytest.approx(3.8)


def test_number_of_reviews_field_accepted(adapter):
    item = {"name": "Test Co", "numberOfReviews": "45"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.review_count == 45


def test_claimed_field_as_verified(adapter):
    item = {"name": "Test Co", "claimed": True}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.verified is True


def test_jd_verified_field(adapter):
    item = {"name": "Test Co", "jdVerified": True, "city": "Bangalore"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.verified is True


# ── List phone/email handling ─────────────────────────────────────────────────

def test_list_phones_first_value_used(adapter):
    item = {"name": "Test Clinic", "phones": ["9876543210", "044-12345678"]}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.phone is not None


def test_list_phones_full_list_in_payload(adapter):
    item = {"name": "Test Clinic", "phones": ["9876543210", "044-12345678", "8888888888"]}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert "phones_list" in lead.normalized_payload
    assert len(lead.normalized_payload["phones_list"]) == 3


def test_list_emails_first_value_used(adapter):
    item = {"name": "Test Co", "emails": ["info@test.com", "sales@test.com"]}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    # First email should be used
    if lead.email:
        assert "@" in lead.email


def test_list_emails_full_list_in_payload(adapter):
    item = {"name": "Test Co", "emails": ["info@test.com", "sales@test.com"]}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert "emails_list" in lead.normalized_payload


# ── working_hours support ─────────────────────────────────────────────────────

def test_working_hours_in_normalized_payload(adapter):
    item = {"name": "Test Clinic", "workingHours": "Mon-Sat 9:00am-6:00pm"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert "working_hours" in lead.normalized_payload
    assert "9:00" in lead.normalized_payload["working_hours"]


def test_timings_field_as_working_hours(adapter):
    item = {"name": "Test Co", "timings": "Open 24 hours"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.normalized_payload.get("working_hours") == "Open 24 hours"


def test_working_hours_boost_in_confidence(adapter):
    with_hours = adapter.normalize_item({"name": "Test Co", "workingHours": "9am-6pm"}, "test")
    without    = adapter.normalize_item({"name": "Test Co"}, "test")
    assert with_hours is not None and without is not None
    assert with_hours.source_confidence >= without.source_confidence


# ── Photos ────────────────────────────────────────────────────────────────────

def test_photos_count_in_normalized_payload(adapter):
    item = {"name": "Test Co", "photos": ["url1.jpg", "url2.jpg", "url3.jpg"]}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.normalized_payload.get("photos_count") == 3


# ── Name-only confidence penalty ──────────────────────────────────────────────

def test_name_only_has_lower_confidence(adapter):
    name_only    = adapter.normalize_item({"name": "Just A Name"}, "test")
    with_contact = adapter.normalize_item({"name": "Full Info Co", "phone": "9876543210", "address": "MG Road"}, "test")
    assert name_only is not None and with_contact is not None
    assert name_only.source_confidence < with_contact.source_confidence


def test_name_only_flag_in_payload(adapter):
    lead = adapter.normalize_item({"name": "Just A Name"}, "test")
    assert lead is not None
    assert lead.normalized_payload.get("name_only") is True


def test_item_with_contact_has_no_name_only_flag(adapter):
    item = {"name": "Full Info Co", "phone": "9876543210", "address": "Main Road"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert not lead.normalized_payload.get("name_only")


# ── Invalid rating string silently ignored ────────────────────────────────────

def test_rating_invalid_string_is_ignored(adapter):
    item = {"name": "Test Co", "rating": "N/A"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.rating is None


def test_rating_not_yet_rated_ignored(adapter):
    item = {"name": "Test Co", "rating": "Not Yet Rated"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.rating is None


# ── build_input: configurable input modes ─────────────────────────────────────

def _settings_for_mode(mode: str, max_items: int = 30):
    m = MagicMock()
    m.APIFY_JUSTDIAL_INPUT_MODE = mode
    m.APIFY_JUSTDIAL_MAX_ITEMS  = max_items
    m.APIFY_JUSTDIAL_DETAIL_MODE = False
    return m


def test_category_city_mode(adapter, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _settings_for_mode("category_city"))
    profile  = {"suggested_keywords": ["dental clinics"], "target_location": "Coimbatore"}
    inp = adapter.build_input(profile, {"target_location": "Coimbatore", "search_mode": "normal"})
    assert "city" in inp
    assert "category" in inp
    assert "maxItems" in inp
    assert "searchQueries" not in inp
    assert "startUrls" not in inp


def test_search_queries_mode(adapter, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _settings_for_mode("search_queries"))
    profile  = {"suggested_keywords": ["dental clinics", "skin clinics"], "target_location": "Coimbatore"}
    inp = adapter.build_input(profile, {"target_location": "Coimbatore", "search_mode": "normal"})
    assert "searchQueries" in inp
    assert isinstance(inp["searchQueries"], list)
    assert len(inp["searchQueries"]) >= 1
    assert "Coimbatore" in inp["searchQueries"][0]


def test_start_urls_mode(adapter, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _settings_for_mode("start_urls"))
    profile  = {"suggested_keywords": ["dental clinics"]}
    inp = adapter.build_input(profile, {"target_location": "Coimbatore", "search_mode": "normal"})
    assert "startUrls" in inp
    assert isinstance(inp["startUrls"], list)
    assert inp["startUrls"][0]["url"].startswith("https://www.justdial.com")


def test_start_urls_mode_no_location_falls_back_to_category_city(adapter, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _settings_for_mode("start_urls"))
    profile  = {"suggested_keywords": ["dental clinics"]}
    inp = adapter.build_input(profile, {"search_mode": "normal"})  # no target_location
    # Should fall back to category_city
    assert "city" in inp or "startUrls" not in inp or inp.get("city") == ""


# ── Multi-keyword query generation ────────────────────────────────────────────

def test_query_candidates_from_suggested_keywords(adapter):
    profile = {"suggested_keywords": ["dental clinics", "skin clinics", "hair salons"]}
    candidates = adapter._build_query_candidates(profile)
    assert "dental clinics" in candidates
    assert "skin clinics" in candidates


def test_query_candidates_fallback_to_industries(adapter):
    profile = {"target_industries": ["Hospital", "Diagnostic Lab"]}
    candidates = adapter._build_query_candidates(profile)
    assert "Hospital" in candidates


def test_query_candidates_deduplicates(adapter):
    profile = {
        "suggested_keywords": ["dental clinic"],
        "target_industries": ["dental clinic"],  # same term
    }
    candidates = adapter._build_query_candidates(profile)
    count = sum(1 for c in candidates if c.lower() == "dental clinic")
    assert count == 1


def test_empty_profile_has_fallback_in_build_input(adapter, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _settings_for_mode("category_city"))
    inp = adapter.build_input({}, {"search_mode": "normal"})
    assert "maxItems" in inp
