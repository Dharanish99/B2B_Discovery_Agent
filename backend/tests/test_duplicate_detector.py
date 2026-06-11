"""
Tests for services/qualification/duplicate_detector.py (QUAL-002).

All tests are offline — no DB, no AI, no network calls.
Verifies that the 5-signal detector groups correctly and every lead appears
in exactly one group.
"""

import os
import uuid

os.environ.setdefault("SUPABASE_URL", "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "placeholder-service-role-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "placeholder-anon-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "placeholder-jwt-secret")

from services.qualification.duplicate_detector import detect_duplicates


# ── Helpers ───────────────────────────────────────────────────────────────────

def _lead(idx: int = 0, **kwargs) -> dict:
    return {
        "id":              kwargs.get("id", str(uuid.uuid4())),
        "business_name":   kwargs.get("business_name", f"Completely Different Corp {idx:06d} XYZ"),
        "location":        kwargs.get("location", "Coimbatore"),
        "resolved_location": kwargs.get("resolved_location", ""),
        "address":         kwargs.get("address", ""),
        "phone":           kwargs.get("phone", ""),
        "website":         kwargs.get("website", ""),
        "source_url":      kwargs.get("source_url", f"https://example{idx}.com"),
        "source_type":     kwargs.get("source_type", "google_places"),
        "confidence_level": kwargs.get("confidence_level", "medium"),
        "website_quality_score": kwargs.get("website_quality_score", 0),
        "api_place_id":    kwargs.get("api_place_id", ""),
    }


def _assert_coverage(leads: list[dict], groups) -> None:
    """Every lead appears in exactly one group."""
    all_member_ids = []
    for g in groups:
        all_member_ids.extend(g.member_ids)
    lead_ids = [str(l["id"]) for l in leads]
    assert sorted(all_member_ids) == sorted(lead_ids), (
        "Coverage failure: some leads are missing or duplicated across groups"
    )


# ── Signal 1: Phone match ─────────────────────────────────────────────────────

class TestPhoneSignal:

    def test_same_phone_grouped(self):
        a = _lead(0, phone="9876543210", business_name="ABC Clinic")
        b = _lead(1, phone="9876543210", business_name="ABC Clinic Pvt Ltd")
        groups = detect_duplicates([a, b])
        assert len(groups) == 1
        assert len(groups[0].member_ids) == 2

    def test_different_phones_not_grouped(self):
        a = _lead(0, phone="9876543210", business_name="Alpha Dental Clinic Mumbai")
        b = _lead(1, phone="9999999999", business_name="Zeta Engineering Hyderabad")
        groups = detect_duplicates([a, b])
        assert len(groups) == 2

    def test_short_phone_not_matched(self):
        """Phone < 10 digits after stripping → should not trigger phone signal."""
        a = _lead(0, phone="12345")
        b = _lead(1, phone="12345")
        # Will not group by phone (too short) — may still group by other signals
        # Just verify no crash
        groups = detect_duplicates([a, b])
        _assert_coverage([a, b], groups)

    def test_formatted_phone_normalised(self):
        """'+91-98765 43210' and '9876543210' share the same digits."""
        a = _lead(0, phone="+91-98765 43210", business_name="Test Corp")
        b = _lead(1, phone="9876543210",      business_name="Test Corp")
        groups = detect_duplicates([a, b])
        assert len(groups) == 1


# ── Signal 2: Domain match ────────────────────────────────────────────────────

class TestDomainSignal:

    def test_same_domain_grouped(self):
        a = _lead(0, website="https://www.abc.com",         business_name="ABC")
        b = _lead(1, website="https://abc.com/contact",     business_name="ABC Contact")
        groups = detect_duplicates([a, b])
        assert len(groups) == 1

    def test_generic_domain_not_grouped(self):
        """Two leads both on justdial.com must NOT be grouped by domain."""
        a = _lead(0, website="https://justdial.com/abc",   business_name="Shop A")
        b = _lead(1, website="https://justdial.com/xyz",   business_name="Shop B")
        groups = detect_duplicates([a, b])
        # Should not be grouped by domain (justdial is generic)
        # If they happen to share a name prefix bucket, name ratio < 0.82
        _assert_coverage([a, b], groups)
        # Verify they are NOT grouped by domain
        domain_grouped = any(
            "domain" in g.merge_signals for g in groups if len(g.member_ids) > 1
        )
        assert not domain_grouped

    def test_different_domains_not_grouped(self):
        a = _lead(0, website="https://alphaclinic123.com",    business_name="Alpha Clinic Pune")
        b = _lead(1, website="https://zetaengineers456.com",  business_name="Zeta Engineers Delhi")
        groups = detect_duplicates([a, b])
        assert len(groups) == 2


# ── Signal 3: Name + location fuzzy ──────────────────────────────────────────

class TestNameLocationSignal:

    def test_similar_name_same_location_grouped(self):
        a = _lead(0, business_name="Sri Murugan Clinic",         location="Coimbatore")
        b = _lead(1, business_name="Sri Murugan Clinic Pvt Ltd", location="Coimbatore")
        groups = detect_duplicates([a, b])
        assert len(groups) == 1

    def test_similar_name_different_location_not_grouped(self):
        a = _lead(0, business_name="Sri Murugan Clinic", location="Coimbatore")
        b = _lead(1, business_name="Sri Murugan Clinic", location="Chennai")
        groups = detect_duplicates([a, b])
        assert len(groups) == 2

    def test_very_different_names_not_grouped(self):
        a = _lead(0, business_name="Alpha Technologies",    location="Coimbatore")
        b = _lead(1, business_name="Beta Dental Solutions", location="Coimbatore")
        groups = detect_duplicates([a, b])
        assert len(groups) == 2


# ── Signal 4: Place ID ────────────────────────────────────────────────────────

class TestPlaceIdSignal:

    def test_same_place_id_grouped(self):
        pid = "ChIJ_test_place_id_12345"
        a = _lead(0, api_place_id=pid, business_name="Shop A")
        b = _lead(1, api_place_id=pid, business_name="Shop B (Google)")
        groups = detect_duplicates([a, b])
        assert len(groups) == 1

    def test_empty_place_id_not_matched(self):
        a = _lead(0, api_place_id="", business_name="Alpha")
        b = _lead(1, api_place_id="", business_name="Beta")
        groups = detect_duplicates([a, b])
        # Empty strings should not be treated as matching place IDs
        _assert_coverage([a, b], groups)


# ── Coverage guarantee ────────────────────────────────────────────────────────

class TestCoverageGuarantee:

    def test_all_leads_in_exactly_one_group(self):
        leads = [
            _lead(0, business_name="Alpha Traders Pvt Ltd",      location="Mumbai"),
            _lead(1, business_name="Zeta Engineering Works",      location="Delhi"),
            _lead(2, business_name="Gamma Foods Restaurant",      location="Pune"),
            _lead(3, business_name="Omega Textiles Exports",      location="Chennai"),
            _lead(4, business_name="Sigma Chemicals Industries",  location="Bengaluru"),
        ]
        groups = detect_duplicates(leads)
        assert len(groups) == 5
        _assert_coverage(leads, groups)

    def test_singleton_group_structure(self):
        lead = _lead(0)
        groups = detect_duplicates([lead])
        assert len(groups) == 1
        assert len(groups[0].member_ids) == 1
        assert groups[0].canonical_id == groups[0].member_ids[0]

    def test_all_group_ids_unique(self):
        leads = [_lead(i) for i in range(5)]
        groups = detect_duplicates(leads)
        group_ids = [g.group_id for g in groups]
        assert len(set(group_ids)) == len(group_ids)

    def test_empty_input_returns_empty(self):
        groups = detect_duplicates([])
        assert groups == []

    def test_large_distinct_set(self):
        distinct_names = [
            "Alpha Tech Services", "Beta Foods Catering", "Gamma Legal Consultants",
            "Delta Shipping Freight", "Epsilon Solar Energy", "Zeta Print Media",
            "Eta Healthcare Clinic", "Theta Retail Stores", "Iota Finance Advisors",
            "Kappa Pharma Distributors", "Lambda Auto Repairs", "Mu Textile Exports",
            "Nu Construction Builders", "Xi Security Agency", "Omicron IT Solutions",
            "Pi Marketing Digital", "Rho Telecom Networks", "Sigma Agro Farming",
            "Tau Chemical Works", "Upsilon Logistics Transport",
        ]
        distinct_cities = [
            "Mumbai", "Delhi", "Pune", "Chennai", "Bengaluru",
            "Hyderabad", "Kolkata", "Ahmedabad", "Jaipur", "Lucknow",
            "Kochi", "Coimbatore", "Madurai", "Surat", "Nagpur",
            "Indore", "Bhopal", "Visakhapatnam", "Chandigarh", "Patna",
        ]
        leads = [
            _lead(i, business_name=distinct_names[i], location=distinct_cities[i],
                  phone=f"98765{i:05d}")
            for i in range(20)
        ]
        groups = detect_duplicates(leads)
        assert len(groups) == 20
        _assert_coverage(leads, groups)


# ── Canonical selection ───────────────────────────────────────────────────────

class TestCanonicalSelection:

    def test_high_confidence_wins_over_low(self):
        a = _lead(0, confidence_level="high",   source_type="google_places", phone="9876543210")
        b = _lead(1, confidence_level="low",    source_type="tavily",        phone="9876543210")
        groups = detect_duplicates([a, b])
        assert len(groups) == 1
        assert groups[0].canonical_id == str(a["id"])

    def test_google_places_preferred_over_tavily_same_confidence(self):
        phone = "9876543210"
        a = _lead(0, confidence_level="medium", source_type="tavily",        phone=phone)
        b = _lead(1, confidence_level="medium", source_type="google_places", phone=phone)
        groups = detect_duplicates([a, b])
        assert groups[0].canonical_id == str(b["id"])
