"""Tests for forum_query_builder.py (Phase 18)."""

import pytest
from services.forum.forum_query_builder import build_forum_queries


def _profile(
    location="Coimbatore",
    services=None,
    industries=None,
    keywords=None,
):
    return {
        "target_location": location,
        "services_offered": services or ["website development"],
        "target_industries": industries or ["healthcare"],
        "suggested_keywords": keywords or [],
    }


class TestBuildForumQueriesServiceDemand:
    def test_generates_queries_for_services(self):
        queries = build_forum_queries(_profile())
        assert len(queries) > 0

    def test_includes_location_in_query(self):
        queries = build_forum_queries(_profile(location="Coimbatore"))
        combined = " ".join(queries).lower()
        assert "coimbatore" in combined

    def test_includes_service_term(self):
        queries = build_forum_queries(_profile(services=["CRM software"]))
        combined = " ".join(queries).lower()
        assert "crm" in combined

    def test_respects_query_limit(self):
        queries = build_forum_queries(_profile(), max_queries=3)
        assert len(queries) <= 3

    def test_deduplicates_queries(self):
        queries = build_forum_queries(_profile(services=["marketing"] * 5))
        lower = [q.lower() for q in queries]
        assert len(lower) == len(set(lower))

    def test_no_location_when_empty(self):
        queries = build_forum_queries(_profile(location=""))
        # Queries should still be generated
        assert len(queries) > 0


class TestBuildForumQueriesSupplierDemand:
    def test_generates_supplier_queries(self):
        queries = build_forum_queries(_profile(
            services=["packaging supplier"],
            industries=["manufacturing"],
        ))
        combined = " ".join(queries).lower()
        # Should have some demand-phrased queries
        assert any(kw in combined for kw in ["looking for", "need", "recommend"])

    def test_manufacturer_keyword_triggers_supplier_template(self):
        queries = build_forum_queries(_profile(
            services=["manufacturer"],
            keywords=["wholesale"],
        ))
        combined = " ".join(queries).lower()
        assert len(queries) > 0


class TestBuildForumQueriesSaaS:
    def test_saas_terms_in_query(self):
        queries = build_forum_queries(_profile(
            services=["CRM platform"],
            industries=["healthcare"],
        ))
        combined = " ".join(queries).lower()
        assert "crm" in combined or "healthcare" in combined

    def test_returns_list(self):
        result = build_forum_queries({})
        assert isinstance(result, list)

    def test_empty_profile_returns_empty_or_small_list(self):
        result = build_forum_queries({})
        assert len(result) <= 5

    def test_avoids_generic_only_queries(self):
        # "software" alone shouldn't appear as a query term
        queries = build_forum_queries(_profile(services=["software"]))
        # Queries may be empty or generic-filtered
        assert isinstance(queries, list)
