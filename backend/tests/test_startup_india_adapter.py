"""
Tests for StartupIndiaAdapter (Phase 17).
"""

from __future__ import annotations

import pytest
from services.discovery.adapters.startup_india_adapter import StartupIndiaAdapter

SEARCH_ID = "test-si-search-001"


@pytest.fixture
def adapter():
    return StartupIndiaAdapter()


def _company_item(**overrides):
    """A company-level record (has startup_name)."""
    base = {
        "startup_name": "Agricult AI Private Limited",
        "sector": "Agritech",
        "city": "Pune",
        "state": "Maharashtra",
        "website": "https://agricult.ai",
    }
    base.update(overrides)
    return base


def _aggregate_item(**overrides):
    """An aggregate-only record (no company name)."""
    base = {
        "total_startups": 15234,
        "stateTotal": "Maharashtra",
        "sectorCount": 482,
    }
    base.update(overrides)
    return base


class TestStartupIndiaAdapterAggregate:

    def test_is_aggregate_only_detects_aggregate(self, adapter):
        item = _aggregate_item()
        assert adapter.is_aggregate_only(item) is True

    def test_is_aggregate_only_false_for_company(self, adapter):
        item = _company_item()
        assert adapter.is_aggregate_only(item) is False

    def test_returns_none_for_aggregate_item(self, adapter):
        item = _aggregate_item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is None, "Must not create lead from aggregate-only data"

    def test_returns_none_for_missing_company_name(self, adapter):
        item = {"sector": "Fintech", "state": "Maharashtra"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is None


class TestStartupIndiaAdapterCompanyLevel:

    def test_creates_lead_for_company_level_record(self, adapter):
        item = _company_item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.business_name == "Agricult Ai Private Limited" or \
               "Agricult" in lead.business_name

    def test_dpiit_recognized_from_flag(self, adapter):
        item = _company_item(dpiitRecognized=True)
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.startup_enrichment.get("dpiit_recognized") is True

    def test_dpiit_recognized_from_recognition_number(self, adapter):
        item = _company_item(recognitionNumber="DIPP12345")
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.startup_enrichment.get("dpiit_recognized") is True

    def test_dpiit_recognized_none_when_no_evidence(self, adapter):
        item = _company_item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        # Neither True nor False — absent or None
        assert lead.startup_enrichment.get("dpiit_recognized") is None

    def test_sets_source_type_startup_india(self, adapter):
        item = _company_item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.source_type == "startup_india"

    def test_company_name_variant_companyName(self, adapter):
        item = {"companyName": "PayFast Technologies", "sector": "Fintech"}
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert "PayFast" in lead.business_name

    def test_preserves_raw_payload(self, adapter):
        item = _company_item()
        lead = adapter.normalize_item(item, SEARCH_ID)
        assert lead is not None
        assert lead.raw_payload == item
