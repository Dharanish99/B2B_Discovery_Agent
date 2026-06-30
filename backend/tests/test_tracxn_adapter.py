"""
Tests for TracxnAdapter (Phase 17).
"""

from __future__ import annotations

import pytest
from services.discovery.adapters.tracxn_adapter import TracxnAdapter

SEARCH_ID = "test-tracxn-search-001"


@pytest.fixture
def adapter():
    return TracxnAdapter()


def _item(**overrides):
    base = {
        "companyName": "Acme AI Solutions",
        "sector": "Artificial Intelligence",
        "city": "Bengaluru",
        "website": "https://acmeai.com",
        "tracxnUrl": "https://tracxn.com/d/companies/__acmeai",
    }
    base.update(overrides)
    return base


class TestTracxnAdapterFieldMapping:

    def test_maps_company_name_to_business_name(self, adapter):
        item = _item(companyName="DeepViz Technologies")
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.business_name == "DeepViz Technologies"

    def test_maps_startup_name_variant(self, adapter):
        item = {"startupName": "FinFlow Inc", "sector": "Fintech", "website": "https://finflow.io"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.business_name == "FinFlow Inc"

    def test_maps_sector_to_category(self, adapter):
        item = _item(sector="Artificial Intelligence")
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.category is not None

    def test_maps_website(self, adapter):
        item = {
            "companyName": "WebTest Co",
            "websiteUrl": "https://example.com",
            "city": "Mumbai",
        }
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.website == "https://example.com"

    def test_maps_founders_into_startup_enrichment(self, adapter):
        item = _item(founders=["Alice Kumar", "Bob Sharma"])
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert "founders" in lead.startup_enrichment
        assert "Alice Kumar" in lead.startup_enrichment["founders"]

    def test_maps_investors_into_startup_enrichment(self, adapter):
        item = _item(investors=["Sequoia Capital", "Accel"])
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert "investors" in lead.startup_enrichment
        assert "Sequoia Capital" in lead.startup_enrichment["investors"]

    def test_maps_stage_into_startup_enrichment(self, adapter):
        item = _item(fundingStage="Series A")
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.startup_enrichment.get("stage") == "Series A"

    def test_handles_missing_funding_gracefully(self, adapter):
        # No fundingStage, investors, founders — should still produce a lead
        item = {"name": "StealthCo", "city": "Mumbai"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        # startup_enrichment may be empty or partial — no crash
        assert isinstance(lead.startup_enrichment, dict)

    def test_rejects_missing_business_name(self, adapter):
        item = {"sector": "AI", "city": "Bengaluru"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is None

    def test_preserves_raw_payload(self, adapter):
        item = _item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.raw_payload == item

    def test_sets_source_type_tracxn(self, adapter):
        item = _item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.source_type == "tracxn"

    def test_sets_source_platform_tracxn(self, adapter):
        item = _item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.source_platform == "Tracxn"
