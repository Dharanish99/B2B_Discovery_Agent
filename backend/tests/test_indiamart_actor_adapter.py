"""
Tests for IndiaMARTActorAdapter (Phase 12).
"""

import pytest
from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter
from services.discovery.normalization.source_type import APIFY_INDIAMART


@pytest.fixture
def adapter():
    return IndiaMARTActorAdapter()


def test_normalize_item_supplier_full(adapter):
    item = {
        "company": "Kumar Steel Works",
        "productName": "Steel Rods",
        "category": "Steel & Iron Products",
        "city": "Rajkot",
        "phone": "9988776655",
        "website": "https://kumarsteel.com",
        "gstNumber": "24AABFK1234A1Z5",
        "verified": True,
    }
    lead = adapter.normalize_item(item, "test-search")
    assert lead is not None
    assert lead.business_name == "Kumar Steel Works"
    assert lead.source_type == APIFY_INDIAMART
    assert lead.product_or_service == "Steel Rods"
    assert lead.phone is not None
    assert lead.source_confidence > adapter.base_confidence


def test_normalize_item_missing_company_returns_none(adapter):
    item = {"productName": "Steel Rods", "city": "Rajkot"}
    assert adapter.normalize_item(item, "test") is None


def test_normalize_item_alternative_names(adapter):
    item = {
        "supplierName": "ABC Textiles",   # alt field for company
        "mobile": "8765432190",           # alt field for phone
        "productUrl": "https://jd.com/abc",
    }
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.business_name == "ABC Textiles"


def test_gst_in_normalized_payload(adapter):
    item = {
        "company": "Test Chemicals",
        "gstNumber": "27AABCA1234A1Z5",
        "city": "Mumbai",
    }
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert "gstNumber" in lead.normalized_payload


def test_gst_boosts_confidence(adapter):
    item_with_gst = {
        "company": "Test Co",
        "gstNumber": "27AABCA1234A1Z5",
    }
    item_without_gst = {"company": "Test Co 2"}

    lead_with    = adapter.normalize_item(item_with_gst, "test")
    lead_without = adapter.normalize_item(item_without_gst, "test")

    assert lead_with is not None
    assert lead_without is not None
    assert lead_with.source_confidence >= lead_without.source_confidence


def test_products_list_preserved(adapter):
    item = {
        "company": "Multi Products",
        "products": ["Product A", "Product B", "Product C"],
        "city": "Surat",
    }
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.products is not None
    assert "Product A" in lead.products


def test_raw_payload_preserved(adapter):
    item = {"company": "Test", "someExtraField": "extra_data", "city": "Delhi"}
    lead = adapter.normalize_item(item, "test")
    assert lead is not None
    assert lead.raw_payload.get("someExtraField") == "extra_data"
