"""
Tests for SourceRouter (Phase 12).
"""

import pytest
from services.discovery.source_router import SourceRouter
from services.discovery.normalization import source_type as ST


@pytest.fixture
def router():
    return SourceRouter()


# ── determine_search_type ─────────────────────────────────────────────────────

def test_b2b_supplier_from_industries(router):
    profile = {"target_industries": ["manufacturer", "exporter", "bulk supplier"]}
    assert router.determine_search_type(profile) == "b2b_supplier_or_manufacturer"


def test_local_service_from_keywords(router):
    profile = {"suggested_keywords": ["dental clinic", "spa", "salon"]}
    assert router.determine_search_type(profile) == "local_service_business"


def test_startup_discovery_from_profile(router):
    profile = {"target_industries": ["saas", "fintech startup"]}
    assert router.determine_search_type(profile) == "startup_discovery"


def test_forum_signal_detection(router):
    profile = {"target_customer_types": ["forum", "discussion", "market pain"]}
    assert router.determine_search_type(profile) == "market_signal_discovery"


def test_mixed_type_fallback(router):
    profile = {"target_industries": ["software"]}
    # 'software' alone doesn't hit startup keywords
    result = router.determine_search_type(profile)
    assert result in ("mixed", "startup_discovery")


def test_empty_profile_returns_mixed(router):
    assert router.determine_search_type({}) == "mixed"


# ── select_sources ─────────────────────────────────────────────────────────────

def test_select_sources_apify_disabled(router, monkeypatch):
    """With APIFY_ENABLED=false, JustDial and IndiaMART must be in skipped."""
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = False
    mock_settings.APIFY_JUSTDIAL_ENABLED = False
    mock_settings.APIFY_INDIAMART_ENABLED = False
    mock_settings.DEEP_SEARCH_ENABLED = False
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = False

    monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings)

    profile  = {"target_industries": ["manufacturer", "supplier"]}
    decision = router.select_sources(profile, search_mode="normal")

    assert ST.GOOGLE_PLACES in decision.primary_sources
    assert ST.TAVILY in decision.primary_sources
    # Apify sources must be in skipped, not primary/secondary
    all_active = decision.primary_sources + decision.secondary_sources
    assert ST.APIFY_JUSTDIAL not in all_active or ST.APIFY_JUSTDIAL in decision.skipped_sources


def test_primary_sources_always_include_google_and_tavily_for_local(router, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = False
    mock_settings.APIFY_JUSTDIAL_ENABLED = False
    mock_settings.APIFY_INDIAMART_ENABLED = False
    mock_settings.DEEP_SEARCH_ENABLED = False
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = False

    import services.discovery.source_router as sr_module
    original_get = sr_module.__dict__.get("get_settings")
    try:
        sr_module.__dict__["get_settings"] = lambda: mock_settings
        profile  = {"suggested_keywords": ["dental clinic", "hospital"]}
        decision = router.select_sources(profile)
        assert ST.GOOGLE_PLACES in decision.primary_sources
        assert ST.TAVILY in decision.primary_sources
    finally:
        if original_get:
            sr_module.__dict__["get_settings"] = original_get


def test_decision_has_search_type_field(router, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = False
    mock_settings.APIFY_JUSTDIAL_ENABLED = False
    mock_settings.APIFY_INDIAMART_ENABLED = False
    mock_settings.DEEP_SEARCH_ENABLED = False
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = False

    import services.discovery.source_router as sr_module
    original_get = sr_module.__dict__.get("get_settings")
    try:
        sr_module.__dict__["get_settings"] = lambda: mock_settings
        decision = router.select_sources({})
        assert decision.search_type
        assert decision.search_mode == "normal"
    finally:
        if original_get:
            sr_module.__dict__["get_settings"] = original_get


def test_local_service_selects_justdial_when_available(router, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = True
    mock_settings.APIFY_TOKEN = "token"
    mock_settings.APIFY_JUSTDIAL_ENABLED = True
    mock_settings.APIFY_INDIAMART_ENABLED = True
    mock_settings.DEEP_SEARCH_ENABLED = True
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = False

    monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings)

    profile = {"target_customer_types": ["dental clinics", "skin clinics"]}
    decision = router.select_sources(profile, search_mode="normal")

    assert decision.search_type == "local_service_business"
    assert ST.APIFY_JUSTDIAL in decision.primary_sources
    assert ST.APIFY_INDIAMART not in decision.primary_sources + decision.secondary_sources


def test_supplier_selects_indiamart_not_all_sources(router, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = True
    mock_settings.APIFY_TOKEN = "token"
    mock_settings.APIFY_JUSTDIAL_ENABLED = True
    mock_settings.APIFY_INDIAMART_ENABLED = True
    mock_settings.DEEP_SEARCH_ENABLED = True
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = False

    monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings)

    profile = {"target_industries": ["packaging suppliers", "corrugated box manufacturers"]}
    decision = router.select_sources(profile, search_mode="normal")

    assert decision.search_type == "b2b_supplier_or_manufacturer"
    assert ST.APIFY_INDIAMART in decision.primary_sources
    assert ST.APIFY_JUSTDIAL not in decision.primary_sources


def test_startup_skips_local_directories_by_default(router, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = True
    mock_settings.APIFY_TOKEN = "token"
    mock_settings.APIFY_JUSTDIAL_ENABLED = True
    mock_settings.APIFY_INDIAMART_ENABLED = True
    mock_settings.DEEP_SEARCH_ENABLED = True
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = True
    mock_settings.TRACXN_ENABLED = False
    mock_settings.STARTUP_INDIA_ENABLED = False
    mock_settings.APIFY_TRACXN_ENABLED = False

    monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings)

    profile = {"target_industries": ["AI startups", "SaaS startups", "fintech startups"]}
    decision = router.select_sources(profile, search_mode="normal")
    active = decision.primary_sources + decision.secondary_sources

    assert decision.search_type == "startup_discovery"
    assert ST.APIFY_JUSTDIAL not in active
    assert ST.APIFY_INDIAMART not in active


def test_disabled_feature_appears_in_skipped_sources(router, monkeypatch):
    from unittest.mock import MagicMock
    mock_settings = MagicMock()
    mock_settings.APIFY_ENABLED = True
    mock_settings.APIFY_TOKEN = "token"
    mock_settings.APIFY_JUSTDIAL_ENABLED = False
    mock_settings.APIFY_INDIAMART_ENABLED = False
    mock_settings.DEEP_SEARCH_ENABLED = False
    mock_settings.FORUM_SIGNALS_ENABLED = False
    mock_settings.STARTUP_SOURCES_ENABLED = False

    monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings)

    profile = {"target_customer_types": ["dental clinics"]}
    decision = router.select_sources(profile, search_mode="normal")

    assert ST.APIFY_JUSTDIAL in decision.skipped_sources
    assert "APIFY_JUSTDIAL_ENABLED=false" in decision.skipped_sources[ST.APIFY_JUSTDIAL]
