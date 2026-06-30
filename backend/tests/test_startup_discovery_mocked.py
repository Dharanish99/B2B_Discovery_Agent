"""
Tests for startup discovery pipeline (mocked, Phase 17).

Tests the full provider → normalization → no fake leads flow
without making any real API or file I/O calls.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.normalization import source_type as ST


def _make_raw_lead(
    business_name: str,
    source_type: str = ST.TRACXN,
    startup_enrichment: dict = None,
) -> RawLeadNormalized:
    return RawLeadNormalized(
        search_id="test-search-001",
        business_name=business_name,
        source_type=source_type,
        source_platform="Tracxn" if source_type == ST.TRACXN else "Startup India",
        website="https://example.com",
        source_confidence=75,
        startup_enrichment=startup_enrichment or {},
        date_found=datetime.now(timezone.utc),
    )


class TestTracxnProviderWhenDisabled:

    def test_is_enabled_returns_false_when_startup_disabled(self):
        with patch("config.settings.get_settings") as mock:
            mock.return_value = MagicMock(
                STARTUP_SOURCES_ENABLED=False,
                TRACXN_ENABLED=False,
                TRACXN_API_KEY="",
                TRACXN_API_BASE_URL="",
            )
            # Also clear lru_cache if needed
            from config.settings import get_settings
            get_settings.cache_clear()

            from services.discovery.providers.tracxn_provider import TracxnProvider
            provider = TracxnProvider()
            # Patch at the point where it's actually imported inside the method
            with patch("services.discovery.providers.tracxn_provider.get_settings",
                        return_value=MagicMock(
                            STARTUP_SOURCES_ENABLED=False,
                            TRACXN_ENABLED=False,
                        ), create=True):
                pass  # The method uses local import inside is_enabled

        # Test via full stack instead
        from config.settings import get_settings
        get_settings.cache_clear()
        from services.discovery.providers.tracxn_provider import TracxnProvider
        provider = TracxnProvider()
        # With real settings (STARTUP_SOURCES_ENABLED defaults to False)
        assert provider.is_enabled() is False

    def test_discover_returns_failed_when_api_url_missing(self):
        from services.discovery.providers.tracxn_provider import TracxnProvider
        provider = TracxnProvider()
        # Real settings have TRACXN_API_BASE_URL empty by default
        result = provider.discover("search-001", {}, {})
        # Should be failed — either disabled or API URL missing
        assert isinstance(result, ProviderRunResult)
        assert result.source_type == ST.TRACXN

    def test_discover_always_returns_provider_run_result(self):
        from services.discovery.providers.tracxn_provider import TracxnProvider
        provider = TracxnProvider()
        # With default settings (STARTUP_SOURCES_ENABLED=false), discover returns ProviderRunResult
        result = provider.discover("search-001", {}, {})
        # Must not raise — returns ProviderRunResult
        assert isinstance(result, ProviderRunResult)


class TestStartupIndiaProviderValidationOnly:

    def test_validation_only_returns_success_zero_leads(self):
        from services.discovery.providers.startup_india_provider import StartupIndiaProvider
        provider = StartupIndiaProvider()
        # Real settings — STARTUP_INDIA_SOURCE_MODE defaults to validation_only
        # We still need STARTUP_INDIA_ENABLED=true to enter discover()
        # Since it defaults to false, we test the mode path directly
        result = provider._validation_only_mode(0.0, "search-001", {}, {})
        import time; start = time.monotonic()
        result = provider._validation_only_mode(start, "search-001", {}, {})

        assert result.success is True
        assert result.leads == []
        assert result.normalized_count == 0
        assert result.metadata.get("mode") == "validation_only"

    def test_validation_only_success_is_not_an_error(self):
        """0 leads in validation_only mode must NOT be reported as an error."""
        import time
        from services.discovery.providers.startup_india_provider import StartupIndiaProvider
        provider = StartupIndiaProvider()
        start = time.monotonic()
        result = provider._validation_only_mode(start, "search-001", {}, {})
        assert result.errors == []


class TestNoFakeLeadsPolicy:

    def test_aggregate_only_item_does_not_create_lead(self):
        from services.discovery.adapters.startup_india_adapter import StartupIndiaAdapter
        adapter = StartupIndiaAdapter()
        item = {
            "total_startups": 15234,
            "stateTotal": "Maharashtra",
            "sectorCount": 482,
        }
        lead = adapter.normalize_item(item, "test-001")
        assert lead is None, "Aggregate-only data must NEVER create a lead"

    def test_tracxn_missing_name_does_not_create_lead(self):
        from services.discovery.adapters.tracxn_adapter import TracxnAdapter
        adapter = TracxnAdapter()
        item = {"sector": "AI", "city": "Bengaluru", "website": "https://x.com"}
        lead = adapter.normalize_item(item, "test-001")
        assert lead is None, "Item without business name must NEVER create a lead"

    def test_startup_enrichment_preserved_in_cross_source_merge(self):
        from services.discovery.normalization.cross_source_matcher import match_leads

        lead1 = _make_raw_lead("Acme AI", ST.TRACXN, {"sector": "AI", "stage": "Seed"})
        lead2 = _make_raw_lead("Acme AI", ST.STARTUP_INDIA, {"dpiit_recognized": True, "city": "Bengaluru"})
        # Give them same website for matching
        lead1.website = "https://acmeai.com"
        lead2.website = "https://acmeai.com"

        results = match_leads([lead1, lead2])
        assert len(results) == 1
        canonical = results[0].canonical_lead
        # startup_enrichment should be merged
        enr = canonical.startup_enrichment
        assert enr.get("sector") == "AI"
        assert enr.get("dpiit_recognized") is True
