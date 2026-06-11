"""
Tests for services/qualification/lead_merger.py (QUAL-003).

All tests are offline — no DB, no AI, no network calls.
Verifies canonical selection, field merge rules, and edge cases.
"""

import os
import uuid

os.environ.setdefault("SUPABASE_URL", "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "placeholder-service-role-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "placeholder-anon-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "placeholder-jwt-secret")

import pytest

from schemas.qualification_schemas import DuplicateGroup
from services.qualification.lead_merger import merge_group


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_id() -> str:
    return str(uuid.uuid4())


def _lead(lead_id: str | None = None, **kwargs) -> dict:
    lid = lead_id or _make_id()
    return {
        "id":              lid,
        "business_name":   kwargs.get("business_name", "Test Business"),
        "category":        kwargs.get("category", None),
        "location":        kwargs.get("location", "Coimbatore"),
        "resolved_location": kwargs.get("resolved_location", None),
        "address":         kwargs.get("address", None),
        "phone":           kwargs.get("phone", None),
        "email":           kwargs.get("email", None),
        "website":         kwargs.get("website", None),
        "description":     kwargs.get("description", None),
        "enriched_description": kwargs.get("enriched_description", None),
        "source_url":      kwargs.get("source_url", "https://source.example.com"),
        "source_type":     kwargs.get("source_type", "google_places"),
        "confidence_level": kwargs.get("confidence_level", "medium"),
        "services_offered": kwargs.get("services_offered", []),
        "social_links":    kwargs.get("social_links", None),
        "website_quality_score": kwargs.get("website_quality_score", None),
        "date_found":      kwargs.get("date_found", "2026-01-15T10:00:00Z"),
        "api_place_id":    kwargs.get("api_place_id", ""),
    }


def _group(canonical_id: str, member_ids: list[str], source_types: list[str] | None = None) -> DuplicateGroup:
    return DuplicateGroup(
        group_id      = _make_id(),
        canonical_id  = canonical_id,
        member_ids    = member_ids,
        merge_signals = ["phone"],
        source_types  = source_types or ["google_places"],
    )


def _merge(leads: list[dict], canonical_id: str) -> "QualifiedLeadRecord":
    """Helper: build group and run merge."""
    source_types = list({l["source_type"] for l in leads})
    group = _group(canonical_id, [l["id"] for l in leads], source_types)
    leads_by_id = {l["id"]: l for l in leads}
    result = merge_group(group, leads_by_id)
    result.search_id = "search-001"
    return result


# ── Canonical selection ───────────────────────────────────────────────────────

class TestCanonicalSelection:

    def test_high_confidence_selected_as_canonical(self):
        id_high = _make_id()
        id_low  = _make_id()
        id_med  = _make_id()
        leads = [
            _lead(id_high, confidence_level="high",   source_type="google_places"),
            _lead(id_low,  confidence_level="low",    source_type="tavily"),
            _lead(id_med,  confidence_level="medium", source_type="tavily"),
        ]
        result = _merge(leads, id_high)
        assert result.raw_lead_id == id_high

    def test_google_places_wins_over_tavily_same_confidence(self):
        id_gp  = _make_id()
        id_tav = _make_id()
        leads = [
            _lead(id_gp,  confidence_level="medium", source_type="google_places"),
            _lead(id_tav, confidence_level="medium", source_type="tavily"),
        ]
        result = _merge(leads, id_gp)  # caller pre-selects canonical (mirrors detector)
        assert result.source_type == "google_places"


# ── Phone merge ───────────────────────────────────────────────────────────────

class TestPhoneMerge:

    def test_canonical_phone_preserved(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, phone="9876543210"),
            _lead(id_mem, phone=None),
        ]
        result = _merge(leads, id_can)
        assert result.phone == "9876543210"

    def test_member_phone_carried_when_canonical_null(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, phone=None),
            _lead(id_mem, phone="8765432109"),
        ]
        result = _merge(leads, id_can)
        assert result.phone == "8765432109"

    def test_phone_never_lost(self):
        """Phone from any member must survive into the merged record."""
        id_can = _make_id()
        id_a   = _make_id()
        id_b   = _make_id()
        leads = [
            _lead(id_can, phone=None),
            _lead(id_a,   phone=None),
            _lead(id_b,   phone="7654321098"),
        ]
        result = _merge(leads, id_can)
        assert result.phone == "7654321098"


# ── Address merge ─────────────────────────────────────────────────────────────

class TestAddressMerge:

    def test_longer_address_selected(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, address="123 Main St"),
            _lead(id_mem, address="123 Main Street, RS Puram, Coimbatore - 641002"),
        ]
        result = _merge(leads, id_can)
        assert "641002" in result.address  # longer address wins

    def test_null_address_handled(self):
        id_can = _make_id()
        leads = [_lead(id_can, address=None)]
        result = _merge(leads, id_can)
        assert result.address is None


# ── Services offered merge ────────────────────────────────────────────────────

class TestServicesOfferedMerge:

    def test_union_deduplicated(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, services_offered=["SEO", "Web Design"]),
            _lead(id_mem, services_offered=["seo", "Content Writing"]),
        ]
        result = _merge(leads, id_can)
        # Should contain SEO (or seo), Web Design, Content Writing — no exact dup
        normed = [s.lower() for s in result.services_offered]
        assert "seo" in normed
        assert "web design" in normed
        assert "content writing" in normed
        assert len(result.services_offered) == 3  # deduplicated

    def test_services_capped_at_10(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, services_offered=[f"Service {i}" for i in range(7)]),
            _lead(id_mem, services_offered=[f"Extra {i}" for i in range(7)]),
        ]
        result = _merge(leads, id_can)
        assert len(result.services_offered) <= 10

    def test_empty_services_no_error(self):
        id_can = _make_id()
        leads = [_lead(id_can, services_offered=[])]
        result = _merge(leads, id_can)
        assert result.services_offered == []


# ── Social links merge ────────────────────────────────────────────────────────

class TestSocialLinksMerge:

    def test_merges_complementary_platforms(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, social_links={"facebook": "fb.com/abc"}),
            _lead(id_mem, social_links={"instagram": "ig.com/abc"}),
        ]
        result = _merge(leads, id_can)
        assert result.social_links is not None
        assert "facebook" in result.social_links
        assert "instagram" in result.social_links

    def test_first_value_wins_per_platform(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, social_links={"facebook": "fb.com/canonical"}),
            _lead(id_mem, social_links={"facebook": "fb.com/other"}),
        ]
        result = _merge(leads, id_can)
        assert result.social_links["facebook"] == "fb.com/canonical"

    def test_null_social_links_handled(self):
        id_can = _make_id()
        leads = [_lead(id_can, social_links=None)]
        result = _merge(leads, id_can)
        assert result.social_links is None


# ── Website quality score ─────────────────────────────────────────────────────

class TestWebsiteQualityScore:

    def test_max_score_selected(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, website_quality_score=40),
            _lead(id_mem, website_quality_score=75),
        ]
        result = _merge(leads, id_can)
        assert result.website_quality_score == 75

    def test_null_score_handled(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, website_quality_score=None),
            _lead(id_mem, website_quality_score=60),
        ]
        result = _merge(leads, id_can)
        assert result.website_quality_score == 60


# ── Merged sources ────────────────────────────────────────────────────────────

class TestMergedSources:

    def test_sources_deduplicated_and_sorted(self):
        id_a = _make_id()
        id_b = _make_id()
        id_c = _make_id()
        leads = [
            _lead(id_a, source_type="google_places"),
            _lead(id_b, source_type="tavily"),
            _lead(id_c, source_type="google_places"),
        ]
        result = _merge(leads, id_a)
        assert result.merged_sources == ["google_places", "tavily"]

    def test_single_source_list(self):
        id_can = _make_id()
        leads = [_lead(id_can, source_type="google_places")]
        result = _merge(leads, id_can)
        assert result.merged_sources == ["google_places"]


# ── Date found ────────────────────────────────────────────────────────────────

class TestDateFound:

    def test_earliest_date_preserved(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, date_found="2026-03-15T10:00:00Z"),
            _lead(id_mem, date_found="2026-01-01T08:00:00Z"),   # earlier
        ]
        result = _merge(leads, id_can)
        assert result.date_found == "2026-01-01T08:00:00Z"


# ── Business name invariant ───────────────────────────────────────────────────

class TestBusinessNameInvariant:

    def test_canonical_name_not_overwritten(self):
        id_can = _make_id()
        id_mem = _make_id()
        leads = [
            _lead(id_can, business_name="Raj Dental Clinic"),
            _lead(id_mem, business_name="Raj Dental Clinic Private Limited Chennai"),
        ]
        result = _merge(leads, id_can)
        assert result.business_name == "Raj Dental Clinic"


# ── Phase 8 fields null at insert ─────────────────────────────────────────────

class TestPhase8FieldsNull:

    def test_scoring_fields_are_null(self):
        id_can = _make_id()
        leads = [_lead(id_can)]
        result = _merge(leads, id_can)
        assert result.fit_score is None
        assert result.label is None
        assert result.match_reason is None
        assert result.suggested_action is None
        assert result.rank is None
