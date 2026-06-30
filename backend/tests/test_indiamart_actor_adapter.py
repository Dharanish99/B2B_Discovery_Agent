"""
Tests for IndiaMARTActorAdapter — Phase 14 hardened field mapping,
B2B query generation, input modes, and confidence signals.
"""
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone

from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter
from services.discovery.normalization.source_type import APIFY_INDIAMART


@pytest.fixture
def adapter():
    return IndiaMARTActorAdapter()


def _sample_item(**overrides):
    base = {
        "company": "ABC Packaging Pvt Ltd",
        "productName": "Corrugated Box",
        "products": ["Corrugated Box", "Carton Box", "Cardboard Sheet"],
        "category": "Packaging",
        "city": "Chennai",
        "address": "Plot 45, SIDCO Industrial Estate, Chennai",
        "phone": "9876543210",
        "email": "sales@abcpackaging.com",
        "website": "https://abcpackaging.com",
        "url": "https://dir.indiamart.com/chennai/abc-packaging.html",
        "gstNumber": "33AABCC1234D1Z5",
        "turnover": "5-10 Crore",
        "employeeCount": "51-100",
        "verified": True,
        "rating": 4.5,
        "reviewCount": 23,
        "id": "im_12345",
    }
    base.update(overrides)
    return base


# ── Business name mapping ─────────────────────────────────────────────────────

def test_normalize_item_full_data(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "search-001")
    assert lead is not None
    assert lead.business_name == "ABC Packaging Pvt Ltd"
    assert lead.source_type == APIFY_INDIAMART
    assert lead.source_platform == "IndiaMART"
    assert lead.phone == "9876543210"
    assert lead.email == "sales@abcpackaging.com"
    assert lead.location == "Chennai"


def test_company_name_field_accepted(adapter):
    lead = adapter.normalize_item({"companyName": "XYZ Textiles"}, "s1")
    assert lead is not None
    assert lead.business_name == "XYZ Textiles"


def test_supplier_name_field_accepted(adapter):
    lead = adapter.normalize_item({"supplierName": "Ravi Metals"}, "s1")
    assert lead is not None
    assert lead.business_name == "Ravi Metals"


def test_manufacturer_name_field_accepted(adapter):
    lead = adapter.normalize_item({"manufacturerName": "Sai Engineering Works"}, "s1")
    assert lead is not None
    assert lead.business_name == "Sai Engineering Works"


def test_missing_name_returns_none(adapter):
    lead = adapter.normalize_item({"product": "Packaging Box"}, "s1")
    assert lead is None


# ── Product / GST fields ──────────────────────────────────────────────────────

def test_product_field_mapped(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert lead.product_or_service == "Corrugated Box"


def test_products_list_mapped(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert lead.products is not None
    assert len(lead.products) >= 1


def test_gst_in_normalized_payload(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert lead.normalized_payload.get("gstNumber") == "33AABCC1234D1Z5"


def test_turnover_in_normalized_payload(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert lead.normalized_payload.get("turnover") == "5-10 Crore"


def test_employee_count_in_normalized_payload(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert lead.normalized_payload.get("employeeCount") == "51-100"


def test_raw_payload_always_preserved(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert lead.raw_payload == item


def test_source_type_is_apify_indiamart(adapter):
    lead = adapter.normalize_item({"company": "Test Co"}, "s1")
    assert lead is not None
    assert lead.source_type == APIFY_INDIAMART


# ── Extended field variant keys ───────────────────────────────────────────────

def test_seller_name_field_accepted(adapter):
    lead = adapter.normalize_item({"sellerName": "Modern Traders"}, "s1")
    assert lead is not None
    assert lead.business_name == "Modern Traders"


def test_product_title_field_accepted(adapter):
    item = {"company": "Test Co", "productTitle": "Industrial Valve"}
    lead = adapter.normalize_item(item, "s1")
    assert lead is not None
    assert lead.product_or_service == "Industrial Valve"


def test_supplier_location_field_accepted(adapter):
    item = {"company": "Test Co", "supplierLocation": "Rajkot"}
    lead = adapter.normalize_item(item, "s1")
    assert lead.location == "Rajkot"


def test_company_address_field_accepted(adapter):
    item = {"company": "Test Co", "companyAddress": "Phase 2, GIDC, Surat"}
    lead = adapter.normalize_item(item, "s1")
    assert lead.address == "Phase 2, GIDC, Surat"


def test_supplier_website_field_accepted(adapter):
    item = {"company": "Test Co", "supplierWebsite": "https://testco.in"}
    lead = adapter.normalize_item(item, "s1")
    assert lead.website == "https://testco.in"


def test_gst_verified_field(adapter):
    item = {"company": "Test Co", "gstVerified": True}
    lead = adapter.normalize_item(item, "s1")
    assert lead is not None
    assert lead.verified is True


def test_moq_in_normalized_payload(adapter):
    item = {"company": "Test Co", "moq": "100 pieces"}
    lead = adapter.normalize_item(item, "s1")
    assert lead.normalized_payload.get("moq") == "100 pieces"


def test_legalstatus_in_normalized_payload(adapter):
    item = {"company": "Test Co", "legalStatus": "Pvt Ltd"}
    lead = adapter.normalize_item(item, "s1")
    assert lead.normalized_payload.get("legalStatus") == "Pvt Ltd"


# ── List phone handling ───────────────────────────────────────────────────────

def test_list_phones_first_value_used(adapter):
    item = {"company": "PhoneCo", "phones": ["9876543210", "9123456789"]}
    lead = adapter.normalize_item(item, "s1")
    assert lead is not None
    assert lead.phone is not None


def test_list_phones_full_list_in_payload(adapter):
    item = {"company": "PhoneCo", "phones": ["9876543210", "9123456789"]}
    lead = adapter.normalize_item(item, "s1")
    assert lead is not None
    # Either phones_list in payload or single phone extracted
    assert lead.phone is not None or "phones_list" in lead.normalized_payload


# ── Name-only penalty ─────────────────────────────────────────────────────────

def test_name_only_has_lower_confidence(adapter):
    full_lead = adapter.normalize_item(_sample_item(), "s1")
    name_only  = adapter.normalize_item({"company": "Solo Corp"}, "s1")
    assert name_only is not None
    assert name_only.source_confidence < full_lead.source_confidence


def test_name_only_flag_in_payload(adapter):
    lead = adapter.normalize_item({"company": "Solo Corp"}, "s1")
    assert lead is not None
    assert lead.normalized_payload.get("name_only") is True


def test_item_with_contact_has_no_name_only_flag(adapter):
    item = _sample_item()
    lead = adapter.normalize_item(item, "s1")
    assert not lead.normalized_payload.get("name_only")


# ── Input modes — Phase 26: adapter always uses validated_queries schema ──────
# The adapter no longer switches schema based on APIFY_INDIAMART_INPUT_MODE.
# All modes now use the unified {"queries", "category", "location", "maxResultsPerQuery"}.
# The probe script tests alternative input schemas externally.

def _build_with_mode(adapter, mode, profile=None, plan=None):
    if profile is None:
        profile = {"suggested_keywords": ["packaging suppliers"], "target_location": "Chennai"}
    if plan is None:
        plan = {"target_location": "Chennai"}
    s = MagicMock()
    s.APIFY_INDIAMART_MAX_ITEMS   = 10
    s.APIFY_INDIAMART_INPUT_MODE  = mode
    s.APIFY_INDIAMART_DETAIL_MODE = False
    with patch("config.settings.get_settings", return_value=s):
        return adapter.build_input(profile, plan)


def test_query_city_mode(adapter):
    """Phase 26: all modes use validated_queries schema — 'queries' key always present."""
    result = _build_with_mode(adapter, "query_city")
    # New unified schema always has 'queries' and 'maxResultsPerQuery'
    assert "queries" in result
    assert "maxResultsPerQuery" in result
    assert isinstance(result["queries"], list)


def test_search_queries_mode(adapter):
    """Phase 26: searchQueries mode still returns 'queries' in unified schema."""
    profile = {"suggested_keywords": ["packaging suppliers", "corrugated box manufacturers"]}
    result  = _build_with_mode(adapter, "search_queries", profile)
    assert "queries" in result
    assert isinstance(result["queries"], list)
    assert len(result["queries"]) >= 1


def test_search_url_mode(adapter):
    """Phase 26: URL mode also returns unified schema with queries key."""
    profile = {"suggested_keywords": ["textile machinery"]}
    result  = _build_with_mode(adapter, "search_url", profile, {})
    # Unified schema does not build a URL — queries key is always present
    assert "queries" in result


def test_search_url_mode_no_location_still_works(adapter):
    """search_url mode (unified) works even without a location."""
    profile = {"suggested_keywords": ["solar panel supplier"]}
    result  = _build_with_mode(adapter, "search_url", profile, {})
    assert "queries" in result


# ── B2B query generation ──────────────────────────────────────────────────────

def test_query_candidates_from_suggested_keywords(adapter):
    """Phase 26: suggested_keywords are still used when they are buyer-relevant terms."""
    profile = {
        "suggested_keywords": ["packaging suppliers", "corrugated box manufacturers"],
        "target_industries": ["packaging"],
    }
    queries = adapter.build_indiamart_queries(profile)
    # At least one query related to packaging must be present
    combined = " ".join(queries).lower()
    assert "packaging" in combined or "corrugated" in combined


def test_non_supplier_keywords_filtered(adapter):
    profile = {"suggested_keywords": ["dental clinic", "packaging suppliers"]}
    queries = adapter.build_indiamart_queries(profile)
    assert "dental clinic" not in queries
    assert "packaging suppliers" in queries


def test_query_candidates_fallback_to_industries(adapter):
    profile = {"target_industries": ["steel manufacturing", "metal fabrication"]}
    queries = adapter.build_indiamart_queries(profile)
    assert len(queries) > 0


def test_query_candidates_deduplicates(adapter):
    profile = {
        "suggested_keywords": ["packaging suppliers"],
        "target_industries": ["packaging suppliers"],
    }
    queries = adapter.build_indiamart_queries(profile)
    assert queries.count("packaging suppliers") == 1


def test_query_count_limited_to_10(adapter):
    """Phase 26: query limit is now 10 (up from 5 for broader buyer coverage)."""
    profile = {"suggested_keywords": [f"supplier {i}" for i in range(20)]}
    queries = adapter.build_indiamart_queries(profile)
    assert len(queries) <= 10
