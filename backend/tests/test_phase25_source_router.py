"""
Phase 25 Regression Tests — Source Router Misclassification Fix.

Validates the Phase 25 fix:
1. CAD software for manufacturers → b2b_supplier_or_manufacturer (NOT startup_discovery)
2. Clinic CRM for clinics → local_service_business (NOT startup_discovery)
3. AI consulting for funded startups → startup_discovery (still works)
4. Generic software without buyer context → mixed (NOT startup_discovery)
5. ERP software for manufacturers → b2b_supplier_or_manufacturer
"""

import pytest
from unittest.mock import MagicMock
from services.discovery.source_router import SourceRouter
from services.discovery.normalization import source_type as ST


@pytest.fixture
def router():
    return SourceRouter()


@pytest.fixture
def mock_settings_full():
    """Mock with all relevant providers enabled."""
    s = MagicMock()
    s.APIFY_ENABLED = True
    s.APIFY_TOKEN = "test_token"
    s.APIFY_JUSTDIAL_ENABLED = True
    s.APIFY_INDIAMART_ENABLED = True
    s.DEEP_SEARCH_ENABLED = True
    s.FORUM_SIGNALS_ENABLED = False
    s.STARTUP_SOURCES_ENABLED = True
    s.TRACXN_ENABLED = False
    s.STARTUP_INDIA_ENABLED = False
    s.APIFY_TRACXN_ENABLED = False
    return s


# ── Test: Phase 25 Core Fix — Software companies ──────────────────────────────

class TestPhase25SoftwareMisclassification:
    """Validate that generic 'software' no longer forces startup_discovery."""

    def test_cad_software_for_manufacturers_is_b2b(self, router):
        """
        CAD Software company targeting CNC/fabrication/mold companies
        MUST classify as b2b_supplier_or_manufacturer, NOT startup_discovery.
        
        This was the primary bug: 'software' in _STARTUP_KEYWORDS caused
        b2b_score=9 to be overridden by startup_score=1.
        """
        profile = {
            "business_type": "CAD Software Provider",
            "services_offered": ["CAD software", "2D drafting software", "3D modeling software"],
            "target_customer_types": [
                "CNC machining companies", "fabrication workshops",
                "mold manufacturers", "automotive component manufacturers"
            ],
            "target_industries": [
                "Manufacturing", "CNC machining", "fabrication",
                "automotive components", "mold and die manufacturing"
            ],
            "target_location": "Coimbatore",
            "suggested_keywords": [
                "CNC machining companies Coimbatore",
                "fabrication companies Coimbatore",
                "mold manufacturers Coimbatore",
            ],
        }
        search_type = router.determine_search_type(profile)
        assert search_type == "b2b_supplier_or_manufacturer", (
            f"CAD software for manufacturers must route to b2b_supplier_or_manufacturer, "
            f"got: {search_type}"
        )

    def test_clinic_crm_for_clinics_is_local(self, router):
        """
        Clinic CRM SaaS company targeting dental/skin clinics
        MUST classify as local_service_business, NOT startup_discovery.
        """
        profile = {
            "business_type": "Clinic CRM SaaS",
            "services_offered": ["clinic CRM", "appointment management", "WhatsApp reminders"],
            "target_customer_types": [
                "dental clinics", "skin clinics", "diagnostic labs", "physiotherapy clinics"
            ],
            "target_industries": ["healthcare", "clinic", "dental", "diagnostics"],
            "target_location": "Coimbatore",
            "suggested_keywords": [
                "dental clinics Coimbatore",
                "skin clinics Coimbatore",
                "physiotherapy clinics Coimbatore",
            ],
        }
        search_type = router.determine_search_type(profile)
        assert search_type == "local_service_business", (
            f"Clinic CRM for clinics must route to local_service_business, got: {search_type}"
        )

    def test_erp_for_manufacturers_is_b2b(self, router):
        """ERP software company targeting manufacturers → b2b_supplier_or_manufacturer."""
        profile = {
            "business_type": "ERP Software Provider",
            "services_offered": ["ERP software", "inventory management", "production planning"],
            "target_customer_types": [
                "manufacturing companies", "factory owners",
                "industrial equipment manufacturers", "wholesale distributors"
            ],
            "target_industries": ["manufacturing", "industrial equipment", "wholesale"],
            "target_location": "Chennai",
        }
        search_type = router.determine_search_type(profile)
        assert search_type == "b2b_supplier_or_manufacturer", (
            f"ERP for manufacturers must route to b2b_supplier_or_manufacturer, got: {search_type}"
        )

    def test_ai_consulting_for_funded_startups_is_startup(self, router):
        """
        AI consulting targeting funded startups/SaaS founders
        MUST still classify as startup_discovery.
        """
        profile = {
            "business_type": "AI Consulting",
            "services_offered": ["AI MVP development", "ML consulting", "LLM integration"],
            "target_customer_types": [
                "funded startups", "SaaS founders", "seed-stage companies", "venture-backed founders"
            ],
            "target_industries": [
                "AI startups", "saas startups", "fintech startups", "seed stage startup"
            ],
            "target_location": "Bangalore",
        }
        search_type = router.determine_search_type(profile)
        assert search_type == "startup_discovery", (
            f"AI consulting for funded startups must route to startup_discovery, got: {search_type}"
        )

    def test_generic_software_without_buyers_is_not_startup(self, router):
        """
        A generic software profile with no clear buyer type and no startup signals
        MUST classify as 'mixed', NOT 'startup_discovery'.
        Previously 'software' alone triggered startup_discovery.
        """
        profile = {
            "target_industries": ["software"],  # Generic only — no buyer signals
        }
        result = router.determine_search_type(profile)
        # Should NOT auto-classify as startup_discovery just because of the word "software"
        assert result in ("mixed", "b2b_supplier_or_manufacturer", "local_service_business"), (
            f"Generic 'software' must not auto-classify as startup_discovery, got: {result}"
        )

    def test_digital_marketing_for_clinics_is_local(self, router):
        """
        Existing scenario: digital marketing agency for clinics/salons.
        Must still work as before.
        """
        profile = {
            "target_customer_types": ["dental clinics", "skin clinics", "salon", "spa"],
            "target_industries": ["healthcare", "clinic", "beauty", "salon"],
            "suggested_keywords": ["dental clinic Coimbatore", "salon Coimbatore"],
        }
        search_type = router.determine_search_type(profile)
        assert search_type == "local_service_business", (
            f"Digital marketing for clinics must route to local_service_business, got: {search_type}"
        )


# ── Test: Source selection for b2b_supplier (Objective 2) ────────────────────

class TestPhase25SourceSelection:
    """Validate that IndiaMART is selected for B2B supplier searches."""

    def test_cad_profile_selects_indiamart_when_b2b(self, router, monkeypatch, mock_settings_full):
        """After fix: CAD profile → b2b_supplier_or_manufacturer → IndiaMART included."""
        monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings_full)

        profile = {
            "business_type": "CAD Software Provider",
            "services_offered": ["CAD software", "3D modeling software"],
            "target_customer_types": ["CNC machining companies", "fabrication workshops", "mold makers"],
            "target_industries": ["Manufacturing", "CNC machining", "fabrication", "mold manufacturing"],
            "target_location": "Coimbatore",
        }
        decision = router.select_sources(profile, search_mode="normal")

        assert decision.search_type == "b2b_supplier_or_manufacturer", (
            f"Expected b2b_supplier_or_manufacturer, got {decision.search_type}"
        )
        active = decision.primary_sources + decision.secondary_sources
        assert ST.APIFY_INDIAMART in active, (
            f"IndiaMART must be selected for b2b_supplier_or_manufacturer. "
            f"primary={decision.primary_sources}, secondary={decision.secondary_sources}"
        )
        assert ST.TAVILY in active, "Tavily must always be selected"

    def test_clinic_crm_selects_justdial_not_indiamart(self, router, monkeypatch, mock_settings_full):
        """Clinic CRM → local_service_business → JustDial included, IndiaMART excluded."""
        monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings_full)

        profile = {
            "business_type": "Clinic CRM SaaS",
            "target_customer_types": ["dental clinics", "skin clinics", "diagnostic labs"],
            "target_industries": ["healthcare", "clinic", "dental", "diagnostics"],
        }
        decision = router.select_sources(profile, search_mode="normal")

        assert decision.search_type == "local_service_business"
        active = decision.primary_sources + decision.secondary_sources
        assert ST.APIFY_JUSTDIAL in active, "JustDial must be selected for local_service_business"
        assert ST.APIFY_INDIAMART not in active, "IndiaMART must NOT be selected for local_service_business"

    def test_startup_profile_skips_directory_sources(self, router, monkeypatch, mock_settings_full):
        """Startup profile → startup_discovery → JustDial and IndiaMART skipped."""
        monkeypatch.setattr("config.settings.get_settings", lambda: mock_settings_full)

        profile = {
            "target_industries": ["AI startups", "saas startups", "fintech startups"],
            "target_customer_types": ["funded startups", "seed stage founders"],
        }
        decision = router.select_sources(profile, search_mode="normal")

        assert decision.search_type == "startup_discovery"
        active = decision.primary_sources + decision.secondary_sources
        assert ST.APIFY_JUSTDIAL not in active
        assert ST.APIFY_INDIAMART not in active
