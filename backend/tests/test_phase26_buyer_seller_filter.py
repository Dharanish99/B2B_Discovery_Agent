"""
Phase 26 Tests — Similar-Seller / Buyer-Seller Lead Filter.

Tests that detect_similar_seller_lead() correctly:
  - Filters CAD training institutes, SOLIDWORKS resellers, CADD Centres
  - Does NOT filter CNC machining companies, mold manufacturers, fabricators
  - Only activates for software/SaaS company profiles
"""
import pytest
from services.qualification.similar_seller_filter import (
    detect_similar_seller_lead,
    filter_similar_sellers,
    _is_software_profile,
)


# ── Test Profiles ─────────────────────────────────────────────────────────────

_CAD_SOFTWARE_PROFILE = {
    "business_name":    "DesignForge CAD Solutions",
    "business_type":    "CAD Software",
    "services_offered": ["CAD software", "manufacturing automation"],
    "description":      "B2B CAD software company.",
}

_MANUFACTURING_PROFILE = {
    "business_name":   "Precision Parts Co.",
    "business_type":   "CNC Machining",
    "services_offered": ["CNC machining", "sheet metal fabrication"],
}

_ERP_PROFILE = {
    "business_name":   "ERPflow",
    "business_type":   "ERP Software",
    "services_offered": ["ERP software", "HRMS platform", "SaaS"],
}


# ── Profile Type Detection ─────────────────────────────────────────────────────

class TestProfileTypeDetection:
    def test_cad_software_profile_is_software(self):
        assert _is_software_profile(_CAD_SOFTWARE_PROFILE) is True

    def test_erp_profile_is_software(self):
        assert _is_software_profile(_ERP_PROFILE) is True

    def test_manufacturing_profile_is_not_software(self):
        assert _is_software_profile(_MANUFACTURING_PROFILE) is False

    def test_empty_profile_is_not_software(self):
        assert _is_software_profile({}) is False

    def test_description_based_detection(self):
        profile = {"description": "B2B SaaS subscription platform"}
        assert _is_software_profile(profile) is True


# ── Strong Filter Patterns ─────────────────────────────────────────────────────

class TestStrongSimilarSellerPatterns:
    """These leads SHOULD be filtered (is_similar_seller=True)."""

    @pytest.mark.parametrize("name,category", [
        ("CADD Centre", ""),
        ("CADD Centre Coimbatore", "Training"),
        ("AutoCAD Training Institute", "Education"),
        ("SOLIDWORKS Training Centre", "CAD Training"),
        ("CATIA Training Academy", ""),
        ("Creo Training School", ""),
        ("CAD Training Course Bangalore", ""),
        ("SOLIDWORKS Reseller Pvt Ltd", "Software"),
        ("Authorized SOLIDWORKS Reseller", ""),
        ("CAD Software Dealer", "Software Distribution"),
        ("AutoCAD Authorized Dealer", ""),
        ("SolidWorks Distributor India", ""),
        ("Value Added Reseller CAD Tools", ""),
        ("CADD Solutions Pvt Ltd", "Software"),
        ("CADD Services Private Limited", ""),
        ("CAD Software Company Hyderabad", "Engineering Software"),
        ("Engineering Design Software Firm", ""),
        ("software reseller", ""),
    ])
    def test_similar_seller_lead_is_filtered(self, name, category):
        lead = {"business_name": name, "category": category, "product_or_service": ""}
        is_filtered, reason = detect_similar_seller_lead(lead, _CAD_SOFTWARE_PROFILE)
        assert is_filtered is True, (
            f"Expected '{name}' to be filtered as similar-seller, but it was NOT.\n"
            f"Reason returned: {reason!r}"
        )
        assert reason, "Reason string should not be empty when lead is filtered"


class TestGenuineBuyerLeads:
    """These leads should NOT be filtered — they are potential buyers."""

    @pytest.mark.parametrize("name,category", [
        ("CNC Precision Components Pvt Ltd", "CNC Machining"),
        ("Mold Manufacturers Coimbatore", "Mold Making"),
        ("Sheet Metal Fabrication Works", "Sheet Metal"),
        ("Precision Engineering Workshop", "Engineering"),
        ("Tool Room Industries", "Tool Making"),
        ("Automotive Component Manufacturers", "Auto Parts"),
        ("Industrial Equipment Pvt Ltd", "Industrial Machinery"),
        ("Jaya Machine Tools", "Machining"),
        ("Sri Krishna Fabricators", "Fabrication"),
        ("Coimbatore Foundry Works", "Foundry"),
        ("Arun Engineering", "Engineering"),
        ("Ram Metal Industries", "Metal Products"),
    ])
    def test_genuine_buyer_not_filtered(self, name, category):
        lead = {"business_name": name, "category": category, "product_or_service": ""}
        is_filtered, reason = detect_similar_seller_lead(lead, _CAD_SOFTWARE_PROFILE)
        assert is_filtered is False, (
            f"Expected '{name}' to NOT be filtered, but it WAS.\n"
            f"Reason returned: {reason!r}"
        )


# ── Profile Type Gating ────────────────────────────────────────────────────────

class TestProfileTypeGating:
    """Filter must NOT activate for non-software company profiles."""

    def test_filter_does_not_activate_for_manufacturing_profile(self):
        """A CNC company discovering leads should not have its results filtered."""
        lead = {"business_name": "CADD Centre", "category": "Training", "product_or_service": ""}
        is_filtered, reason = detect_similar_seller_lead(lead, _MANUFACTURING_PROFILE)
        assert is_filtered is False, (
            "Filter should NOT activate for a manufacturing company's profile. "
            f"Incorrectly filtered: {lead['business_name']!r}"
        )

    def test_filter_does_not_activate_for_empty_profile(self):
        lead = {"business_name": "SOLIDWORKS Reseller", "category": "", "product_or_service": ""}
        is_filtered, _ = detect_similar_seller_lead(lead, {})
        assert is_filtered is False

    def test_filter_activates_for_erp_profile(self):
        """ERP software company should also trigger the filter."""
        lead = {"business_name": "Software Reseller", "category": "Distribution", "product_or_service": ""}
        is_filtered, _ = detect_similar_seller_lead(lead, _ERP_PROFILE)
        assert is_filtered is True


# ── Batch Filter ───────────────────────────────────────────────────────────────

class TestBatchFilter:
    def test_filter_similar_sellers_batch(self):
        leads = [
            {"business_name": "CADD Centre",                  "category": "", "product_or_service": "", "_lead_ref": object()},
            {"business_name": "CNC Machining Pvt Ltd",         "category": "", "product_or_service": "", "_lead_ref": object()},
            {"business_name": "AutoCAD Training Institute",    "category": "", "product_or_service": "", "_lead_ref": object()},
            {"business_name": "Sheet Metal Works",             "category": "", "product_or_service": "", "_lead_ref": object()},
            {"business_name": "SOLIDWORKS Reseller India",    "category": "", "product_or_service": "", "_lead_ref": object()},
        ]
        kept, filtered = filter_similar_sellers(leads, _CAD_SOFTWARE_PROFILE)
        assert len(filtered) == 3  # CADD Centre, AutoCAD Training, SOLIDWORKS Reseller
        assert len(kept) == 2      # CNC Machining, Sheet Metal Works

    def test_batch_filter_empty_input(self):
        kept, filtered = filter_similar_sellers([], _CAD_SOFTWARE_PROFILE)
        assert kept == []
        assert filtered == []

    def test_batch_filter_inactive_for_non_software_profile(self):
        leads = [
            {"business_name": "CADD Centre", "category": "", "product_or_service": ""},
        ]
        kept, filtered = filter_similar_sellers(leads, _MANUFACTURING_PROFILE)
        assert len(kept) == 1
        assert len(filtered) == 0


# ── Edge Cases ────────────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_none_business_name_does_not_crash(self):
        lead = {"business_name": None, "category": "", "product_or_service": ""}
        is_filtered, reason = detect_similar_seller_lead(lead, _CAD_SOFTWARE_PROFILE)
        assert isinstance(is_filtered, bool)

    def test_empty_lead_does_not_crash(self):
        is_filtered, reason = detect_similar_seller_lead({}, _CAD_SOFTWARE_PROFILE)
        assert isinstance(is_filtered, bool)

    def test_detect_returns_tuple(self):
        lead = {"business_name": "Test Company", "category": "", "product_or_service": ""}
        result = detect_similar_seller_lead(lead, _CAD_SOFTWARE_PROFILE)
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], bool)
        assert isinstance(result[1], str)
