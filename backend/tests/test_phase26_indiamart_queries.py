"""
Phase 26 Tests — IndiaMART Query Builder.

Tests that build_indiamart_queries() produces buyer-industry search terms
and never includes seller software keywords.
"""
import pytest
from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter

# ── Test profile: CAD software company ────────────────────────────────────────

_CAD_PROFILE = {
    "business_name":    "DesignForge CAD Solutions",
    "business_type":    "CAD Software Company",
    "target_location":  "Coimbatore",
    "target_client_types": [
        "CNC machining companies",
        "mold manufacturers",
        "sheet metal fabricators",
        "precision engineering workshops",
    ],
    "target_industries": [
        "CNC machining",
        "sheet metal fabrication",
        "mold manufacturing",
    ],
    "suggested_keywords": [
        "CAD software Coimbatore",
        "2D drafting software",
        "mold design software",
    ],
    "services_offered": [
        "CAD software",
        "manufacturing design automation",
    ],
}

_MANUFACTURING_PROFILE = {
    "business_name":   "Precision Parts Co.",
    "business_type":   "CNC Machining",
    "target_location": "Pune",
    "target_client_types": ["OEM automotive companies", "aerospace companies"],
    "target_industries":   ["automotive", "aerospace"],
    "suggested_keywords":  ["CNC machining Pune", "precision parts"],
}

_EMPTY_PROFILE = {
    "business_name":    "Unknown Corp",
    "target_location":  "Mumbai",
}


@pytest.fixture
def adapter():
    return IndiaMARTActorAdapter()


class TestBuyerQueryGeneration:
    """Queries must target buyer companies, not seller product names."""

    def test_cad_profile_uses_buyer_terms(self, adapter):
        queries = adapter.build_indiamart_queries(_CAD_PROFILE)
        assert len(queries) > 0

    def test_cad_profile_no_cad_software_in_queries(self, adapter):
        """'CAD software' is a seller term — must never appear in IndiaMART queries."""
        queries = adapter.build_indiamart_queries(_CAD_PROFILE)
        for q in queries:
            assert "cad software" not in q.lower(), (
                f"Seller term 'cad software' found in query: {q!r}"
            )

    def test_cad_profile_no_2d_drafting_software(self, adapter):
        queries = adapter.build_indiamart_queries(_CAD_PROFILE)
        for q in queries:
            assert "2d drafting software" not in q.lower(), (
                f"Seller term '2d drafting software' found in query: {q!r}"
            )
            assert "drafting software" not in q.lower(), (
                f"Seller term 'drafting software' found in query: {q!r}"
            )

    def test_cad_profile_no_mold_design_software(self, adapter):
        queries = adapter.build_indiamart_queries(_CAD_PROFILE)
        for q in queries:
            assert "mold design software" not in q.lower(), (
                f"Seller term 'mold design software' found in query: {q!r}"
            )

    def test_cad_profile_includes_manufacturing_buyer_terms(self, adapter):
        """Queries should contain at least one of the buyer industry terms."""
        queries = adapter.build_indiamart_queries(_CAD_PROFILE)
        combined = " ".join(queries).lower()
        buyer_signals = [
            "cnc machining", "mold manufacturer", "sheet metal", "fabricat",
            "precision engineering",
        ]
        found = [s for s in buyer_signals if s in combined]
        assert found, (
            f"No buyer industry terms found in queries: {queries}\n"
            f"Expected at least one of: {buyer_signals}"
        )


class TestLocationSuffix:
    """Location should be appended to queries where missing."""

    def test_location_appended_when_missing(self, adapter):
        queries = adapter.build_indiamart_queries(_CAD_PROFILE)
        combined = " ".join(queries).lower()
        assert "coimbatore" in combined, (
            f"Location 'Coimbatore' not found in any query: {queries}"
        )

    def test_location_not_duplicated(self, adapter):
        """If a candidate already contains the city, it should not be appended twice."""
        profile = {
            "target_location": "Coimbatore",
            "target_client_types": ["CNC machining Coimbatore"],
        }
        queries = adapter.build_indiamart_queries(profile)
        for q in queries:
            count = q.lower().count("coimbatore")
            assert count <= 1, f"Location duplicated in query: {q!r}"

    def test_empty_location_no_suffix(self, adapter):
        profile = {
            "target_location": "",
            "target_industries": ["steel pipes"],
        }
        queries = adapter.build_indiamart_queries(profile)
        assert queries
        assert all("  " not in q for q in queries), "Extra whitespace in queries"


class TestResultLimits:
    """Query count must stay within limits."""

    def test_max_10_queries(self, adapter):
        # Even with many candidates, result ≤ 10
        profile = {
            "target_location": "Chennai",
            "target_client_types": [f"company type {i}" for i in range(20)],
        }
        queries = adapter.build_indiamart_queries(profile)
        assert len(queries) <= 10

    def test_minimum_one_query_always_returned(self, adapter):
        """Even with no profile data, always returns at least 1 query."""
        queries = adapter.build_indiamart_queries(_EMPTY_PROFILE)
        assert len(queries) >= 1

    def test_non_cad_profile_not_affected(self, adapter):
        """Manufacturing profile queries should pass through without seller-term filtering."""
        queries = adapter.build_indiamart_queries(_MANUFACTURING_PROFILE)
        assert len(queries) >= 1
        combined = " ".join(queries).lower()
        # Should contain at least one buyer-relevant term
        assert any(t in combined for t in ["automotive", "aerospace", "cnc", "precision"])


class TestFallbackBehavior:
    """Graceful fallback when all candidates are seller terms."""

    def test_all_seller_terms_fallback(self, adapter):
        """If ALL terms are seller software terms, adapter falls back to unfiltered."""
        profile = {
            "target_location": "Bangalore",
            "suggested_keywords": ["CAD software", "ERP software", "SaaS platform"],
            "target_industries": ["design software", "engineering software"],
        }
        queries = adapter.build_indiamart_queries(profile)
        # Must not raise, must return something
        assert len(queries) >= 1

    def test_empty_profile_fallback_to_manufacturers(self, adapter):
        profile = {"target_location": "Delhi"}
        queries = adapter.build_indiamart_queries(profile)
        assert len(queries) >= 1


class TestPriorityOrder:
    """target_client_types should appear before target_industries in results."""

    def test_client_types_come_before_industries(self, adapter):
        profile = {
            "target_location": "Mumbai",
            "target_client_types": ["precision_client_type"],
            "target_industries": ["precision_industry"],
        }
        queries = adapter.build_indiamart_queries(profile)
        assert len(queries) >= 2
        # client_type should appear before industry
        client_idx = next(
            (i for i, q in enumerate(queries) if "precision_client_type" in q.lower()), None
        )
        industry_idx = next(
            (i for i, q in enumerate(queries) if "precision_industry" in q.lower()), None
        )
        if client_idx is not None and industry_idx is not None:
            assert client_idx < industry_idx, (
                "target_client_types should have higher priority than target_industries"
            )
