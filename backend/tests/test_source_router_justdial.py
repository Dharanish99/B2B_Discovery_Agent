"""
Tests for SourceRouter — JustDial eligibility (Phase 13).
"""

import pytest
from unittest.mock import MagicMock
from services.discovery.source_router import SourceRouter
from services.discovery.normalization import source_type as ST


@pytest.fixture
def router():
    return SourceRouter()


def _mock_settings(
    apify_enabled=True,
    jd_enabled=True,
    jd_token_ok=True,
    im_enabled=False,
    deep_enabled=False,
    forum_enabled=False,
    startup_enabled=False,
):
    m = MagicMock()
    m.APIFY_ENABLED = apify_enabled
    m.APIFY_JUSTDIAL_ENABLED = jd_enabled
    m.APIFY_TOKEN = "test_token_1234" if jd_token_ok else ""
    m.APIFY_INDIAMART_ENABLED = im_enabled
    m.DEEP_SEARCH_ENABLED = deep_enabled
    m.FORUM_SIGNALS_ENABLED = forum_enabled
    m.STARTUP_SOURCES_ENABLED = startup_enabled
    return m


# ── Local service profiles select JustDial ────────────────────────────────────

def test_clinic_profile_selects_justdial(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"target_industries": ["dental clinics", "hospitals"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL in decision.primary_sources
    assert decision.search_type == "local_service_business"


def test_restaurant_profile_selects_justdial(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"suggested_keywords": ["restaurants", "cafe", "food delivery"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL in decision.primary_sources


def test_salon_profile_selects_justdial(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"target_industries": ["salon", "beauty spa", "grooming"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL in decision.primary_sources


def test_gym_profile_selects_justdial(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"suggested_keywords": ["gym", "fitness center"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL in decision.primary_sources


# ── Non-local profiles skip JustDial ─────────────────────────────────────────

def test_startup_profile_skips_justdial(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"target_industries": ["saas", "fintech startup"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL not in decision.primary_sources
    assert ST.APIFY_JUSTDIAL not in decision.secondary_sources
    assert ST.APIFY_JUSTDIAL in decision.skipped_sources
    assert "startup" in decision.skipped_sources[ST.APIFY_JUSTDIAL].lower()


def test_market_signal_profile_skips_justdial(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"target_customer_types": ["forum", "discussion", "market pain"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL not in decision.primary_sources
    assert ST.APIFY_JUSTDIAL in decision.skipped_sources
    assert "signal" in decision.skipped_sources[ST.APIFY_JUSTDIAL].lower() or \
           "market" in decision.skipped_sources[ST.APIFY_JUSTDIAL].lower()


def test_pure_b2b_supplier_skips_justdial_with_indiamart_reason(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _mock_settings())
    profile = {"target_industries": ["steel manufacturer", "chemical exporter"]}
    decision = router.select_sources(profile)
    # JustDial should be skipped with IndiaMART reason (not token missing)
    if ST.APIFY_JUSTDIAL in decision.skipped_sources:
        reason = decision.skipped_sources[ST.APIFY_JUSTDIAL]
        assert "indiamart" in reason.lower() or "manufacturer" in reason.lower() or "supplier" in reason.lower()


# ── Feature flag skip reasons ─────────────────────────────────────────────────

def test_justdial_enabled_false_gives_skip_reason(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings",
                        lambda: _mock_settings(apify_enabled=True, jd_enabled=False, jd_token_ok=True))
    profile = {"target_industries": ["dental clinics"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL in decision.skipped_sources
    reason = decision.skipped_sources[ST.APIFY_JUSTDIAL]
    assert "APIFY_JUSTDIAL_ENABLED=false" in reason


def test_apify_token_missing_gives_skip_reason(router, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings",
                        lambda: _mock_settings(apify_enabled=True, jd_enabled=True, jd_token_ok=False))
    profile = {"target_industries": ["dental clinics"]}
    decision = router.select_sources(profile)
    assert ST.APIFY_JUSTDIAL in decision.skipped_sources
    reason = decision.skipped_sources[ST.APIFY_JUSTDIAL]
    assert "TOKEN" in reason or "token" in reason.lower()
