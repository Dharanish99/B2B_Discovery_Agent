"""
Tests for startup discovery routing (Phase 17).
"""

from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def clear_settings_cache():
    from config.settings import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _make_settings(**overrides):
    defaults = {
        "STARTUP_SOURCES_ENABLED": False,
        "APIFY_ENABLED": False,
        "APIFY_JUSTDIAL_ENABLED": False,
        "APIFY_INDIAMART_ENABLED": False,
        "APIFY_TRACXN_ENABLED": False,
        "TRACXN_ENABLED": False,
        "TRACXN_API_KEY": "",
        "TRACXN_API_BASE_URL": "",
        "STARTUP_INDIA_ENABLED": False,
        "DEEP_SEARCH_ENABLED": False,
        "FORUM_SIGNALS_ENABLED": False,
        "APIFY_TOKEN": "",
    }
    defaults.update(overrides)
    m = MagicMock()
    for k, v in defaults.items():
        setattr(m, k, v)
    return m


def _ai_startup_profile():
    return {
        "target_industries": ["Artificial Intelligence", "SaaS"],
        "services_offered": ["AI platform"],
        "target_customer_types": ["tech startups", "founders"],
        "target_location": "Bengaluru",
    }


def _fintech_profile():
    return {
        "target_industries": ["fintech"],
        "services_offered": ["payment solutions"],
        "target_location": "Mumbai",
    }


def _local_service_profile():
    return {
        "target_industries": ["healthcare"],
        "services_offered": ["clinic management"],
        "target_location": "Chennai",
    }


def _manufacturing_startup_profile():
    return {
        "target_industries": ["deep tech manufacturing"],
        "services_offered": ["hardware startup", "product startup"],
        "target_location": "Pune",
    }


class TestStartupSearchTypeDetection:
    """Test that startup profiles are routed to startup_discovery."""

    def test_ai_startup_profile_detects_startup_discovery(self):
        from services.discovery.source_router import SourceRouter
        router = SourceRouter()
        result = router.determine_search_type(_ai_startup_profile())
        assert result == "startup_discovery"

    def test_fintech_startup_profile_detects_startup_discovery(self):
        from services.discovery.source_router import SourceRouter
        router = SourceRouter()
        result = router.determine_search_type(_fintech_profile())
        assert result == "startup_discovery"

    def test_saas_keyword_triggers_startup_discovery(self):
        from services.discovery.source_router import SourceRouter
        router = SourceRouter()
        result = router.determine_search_type({
            "target_industries": ["SaaS"],
            "services_offered": ["cloud platform"],
        })
        assert result == "startup_discovery"

    def test_local_clinic_profile_is_not_startup(self):
        from services.discovery.source_router import SourceRouter
        router = SourceRouter()
        result = router.determine_search_type(_local_service_profile())
        assert result != "startup_discovery"

    def test_dpiit_keyword_triggers_startup_discovery(self):
        from services.discovery.source_router import SourceRouter
        router = SourceRouter()
        result = router.determine_search_type({
            "target_customer_types": ["DPIIT recognized companies"],
        })
        assert result == "startup_discovery"


class TestStartupSourceRouting:
    """Test that correct sources are selected/skipped for startup_discovery."""

    def _get_decision(self, settings_overrides=None):
        """Helper: get a SourceRouterDecision with controlled settings."""
        from config.settings import get_settings
        get_settings.cache_clear()
        overrides = settings_overrides or {}
        mock_settings = _make_settings(**overrides)

        with patch("config.settings.get_settings", return_value=mock_settings):
            get_settings.cache_clear()
            from services.discovery.source_router import SourceRouter
            router = SourceRouter()
            decision = router.select_sources(_ai_startup_profile())

        get_settings.cache_clear()
        return decision

    def test_tavily_always_in_primary_for_startup(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision()
        assert ST.TAVILY in decision.primary_sources

    def test_justdial_skipped_for_startup_discovery(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision()
        assert ST.APIFY_JUSTDIAL in decision.skipped_sources

    def test_indiamart_skipped_for_normal_startup_discovery(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision()
        assert ST.APIFY_INDIAMART in decision.skipped_sources

    def test_tracxn_skipped_when_startup_sources_disabled(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision({"STARTUP_SOURCES_ENABLED": False})
        assert ST.TRACXN in decision.skipped_sources
        assert "STARTUP_SOURCES_ENABLED=false" in decision.skipped_sources[ST.TRACXN]

    def test_tracxn_skipped_when_api_key_missing(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision({
            "STARTUP_SOURCES_ENABLED": True,
            "TRACXN_ENABLED": True,
            "TRACXN_API_KEY": "",
        })
        assert ST.TRACXN in decision.skipped_sources
        assert "TRACXN_API_KEY" in decision.skipped_sources[ST.TRACXN]

    def test_apify_tracxn_skipped_by_default(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision()
        assert ST.APIFY_TRACXN in decision.skipped_sources
        # Skipped for any reason (STARTUP_SOURCES_ENABLED=false or APIFY_TRACXN_ENABLED=false)
        assert "Apify Tracxn" in decision.skipped_sources[ST.APIFY_TRACXN]

    def test_tavily_fallback_when_all_startup_sources_disabled(self):
        from services.discovery.normalization import source_type as ST
        decision = self._get_decision({"STARTUP_SOURCES_ENABLED": False})
        assert ST.TAVILY in decision.primary_sources
        assert decision.search_type == "startup_discovery"
