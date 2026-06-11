"""
Tests for SourceRouter — IndiaMART selection/skipping logic (Phase 14).
"""
import pytest
from unittest.mock import patch, MagicMock


def _make_settings(**kwargs):
    s = MagicMock()
    s.APIFY_ENABLED             = kwargs.get("APIFY_ENABLED", True)
    s.APIFY_JUSTDIAL_ENABLED    = kwargs.get("APIFY_JUSTDIAL_ENABLED", False)
    s.APIFY_INDIAMART_ENABLED   = kwargs.get("APIFY_INDIAMART_ENABLED", True)
    s.APIFY_TOKEN               = kwargs.get("APIFY_TOKEN", "test-token-xyz")
    s.DEEP_SEARCH_ENABLED       = False
    s.FORUM_SIGNALS_ENABLED     = False
    s.STARTUP_SOURCES_ENABLED   = False
    return s


def _route(profile, **setting_overrides):
    from services.discovery.source_router import SourceRouter
    router = SourceRouter()
    settings = _make_settings(**setting_overrides)
    with patch("config.settings.get_settings", return_value=settings):
        return router.select_sources(profile)


# ── Profiles that SHOULD select IndiaMART ────────────────────────────────────

def test_packaging_supplier_profile_selects_indiamart():
    """Packaging supplier → b2b_supplier_or_manufacturer → IndiaMART primary."""
    profile = {
        "target_industries": ["packaging", "corrugated box manufacturing"],
        "suggested_keywords": ["packaging suppliers", "corrugated box manufacturers"],
    }
    decision = _route(profile)
    assert decision.search_type == "b2b_supplier_or_manufacturer"
    assert "apify_indiamart" in decision.primary_sources
    assert "apify_indiamart" not in decision.skipped_sources


def test_textile_manufacturer_profile_selects_indiamart():
    """Textile manufacturer → IndiaMART selected."""
    profile = {
        "target_industries": ["textile", "fabric manufacturing"],
        "services_offered": ["yarn supplier", "fabric exporter"],
    }
    decision = _route(profile)
    assert "apify_indiamart" in decision.primary_sources


def test_machinery_supplier_profile_selects_indiamart():
    """Industrial machinery supplier → IndiaMART selected."""
    profile = {
        "target_industries": ["machinery", "industrial equipment"],
        "suggested_keywords": ["CNC machine parts supplier", "industrial machinery dealer"],
    }
    decision = _route(profile)
    assert "apify_indiamart" in decision.primary_sources


def test_solar_panel_distributor_profile_selects_indiamart():
    """Solar equipment manufacturer → IndiaMART selected."""
    profile = {
        "target_industries": ["solar panel manufacturing", "photovoltaic equipment"],
        "suggested_keywords": ["solar panel manufacturer", "solar equipment wholesaler", "photovoltaic module exporter"],
        "business_type": "manufacturer",
    }
    decision = _route(profile)
    assert "apify_indiamart" in decision.primary_sources


def test_chemical_supplier_profile_selects_indiamart():
    """Chemical supplier → IndiaMART selected."""
    profile = {
        "target_industries": ["chemical", "polymer"],
        "suggested_keywords": ["industrial chemical suppliers"],
    }
    decision = _route(profile)
    assert "apify_indiamart" in decision.primary_sources


# ── Profiles that should SKIP IndiaMART ──────────────────────────────────────

def test_dental_clinic_profile_skips_indiamart():
    """Clinic profile → local_service_business → IndiaMART skipped."""
    profile = {
        "target_industries": ["dental", "healthcare"],
        "suggested_keywords": ["dental clinics", "dentist"],
    }
    decision = _route(profile)
    assert decision.search_type == "local_service_business"
    assert "apify_indiamart" in decision.skipped_sources
    reason = decision.skipped_sources["apify_indiamart"]
    assert "local_service_business" in reason


def test_restaurant_profile_skips_indiamart():
    """Restaurant profile → local_service_business → IndiaMART skipped."""
    profile = {
        "target_industries": ["food & beverage", "restaurant"],
        "suggested_keywords": ["restaurant", "cafe"],
    }
    decision = _route(profile)
    assert "apify_indiamart" in decision.skipped_sources


def test_salon_profile_skips_indiamart():
    """Salon profile → local_service_business → IndiaMART skipped."""
    profile = {
        "target_industries": ["beauty", "salon"],
        "suggested_keywords": ["salon", "spa"],
    }
    decision = _route(profile)
    assert "apify_indiamart" in decision.skipped_sources


def test_startup_profile_skips_indiamart():
    """Startup SaaS profile → startup_discovery → IndiaMART skipped."""
    profile = {
        "business_type": "saas startup",
        "target_industries": ["edtech", "software"],
        "suggested_keywords": ["funded startup", "mvp"],
    }
    decision = _route(profile)
    assert decision.search_type == "startup_discovery"
    assert "apify_indiamart" in decision.skipped_sources
    reason = decision.skipped_sources["apify_indiamart"]
    assert "startup_discovery" in reason


def test_indiamart_disabled_gives_skip_reason():
    """APIFY_INDIAMART_ENABLED=false → meaningful skip reason."""
    profile = {
        "target_industries": ["packaging"],
        "suggested_keywords": ["packaging supplier"],
    }
    decision = _route(profile, APIFY_INDIAMART_ENABLED=False)
    assert "apify_indiamart" in decision.skipped_sources
    reason = decision.skipped_sources["apify_indiamart"]
    assert "APIFY_INDIAMART_ENABLED" in reason


def test_apify_token_missing_skips_indiamart():
    """APIFY_TOKEN missing → IndiaMART skipped with token-missing reason."""
    profile = {
        "target_industries": ["packaging"],
        "suggested_keywords": ["packaging supplier"],
    }
    decision = _route(profile, APIFY_TOKEN="")
    assert "apify_indiamart" in decision.skipped_sources
    reason = decision.skipped_sources["apify_indiamart"]
    assert "APIFY_TOKEN" in reason
