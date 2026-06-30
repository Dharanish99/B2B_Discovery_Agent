"""
Tests for ApifyTracxnActorAdapter (Phase 17, Experimental).
"""

from __future__ import annotations

import pytest
from services.discovery.adapters.apify_tracxn_actor_adapter import ApifyTracxnActorAdapter

SEARCH_ID = "test-apify-tracxn-001"


@pytest.fixture
def adapter():
    return ApifyTracxnActorAdapter()


def _item(**overrides):
    base = {
        "name": "CloudBurst SaaS",
        "sector": "SaaS",
        "city": "Bengaluru",
        "website": "https://cloudburst.io",
    }
    base.update(overrides)
    return base


class TestApifyTracxnActorAdapter:

    def test_maps_name_to_business_name(self, adapter):
        item = _item(name="FastPay Solutions")
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.business_name == "FastPay Solutions"

    def test_maps_companyName_variant(self, adapter):
        item = {"companyName": "DataLens AI", "city": "Mumbai"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert "DataLens" in lead.business_name

    def test_sets_source_type_apify_tracxn(self, adapter):
        item = _item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.source_type == "apify_tracxn"

    def test_sets_source_platform(self, adapter):
        item = _item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.source_platform == "Tracxn (via Apify)"

    def test_handles_missing_investors_gracefully(self, adapter):
        item = _item()  # No investors field
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        # Should not raise, investors in startup_enrichment should be empty list or absent
        enr = lead.startup_enrichment
        investors = enr.get("investors", [])
        assert isinstance(investors, list)

    def test_rejects_item_without_business_name(self, adapter):
        item = {"sector": "SaaS", "city": "Bengaluru"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is None

    def test_base_confidence_lower_than_tracxn_official(self, adapter):
        from services.discovery.adapters.tracxn_adapter import TracxnAdapter
        official = TracxnAdapter()
        assert adapter.base_confidence < official.base_confidence
        assert adapter.base_confidence == 60

    def test_preserves_raw_payload(self, adapter):
        item = _item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.raw_payload == item
