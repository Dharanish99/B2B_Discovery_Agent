"""
Tests for StartupQueryBuilder (Phase 17).
"""

from __future__ import annotations

import pytest
from services.startups.startup_query_builder import build_startup_queries


def _profile(industries=None, keywords=None, location=None, services=None):
    return {
        "target_industries": industries or [],
        "suggested_keywords": keywords or [],
        "target_location": location or "",
        "services_offered": services or [],
    }


class TestBuildStartupQueries:

    def test_ai_startup_bengaluru_query(self):
        profile = _profile(industries=["Artificial Intelligence"], location="Bengaluru")
        queries = build_startup_queries(profile)
        assert any("AI startup" in q or "Bengaluru" in q for q in queries)

    def test_fintech_startup_mumbai_query(self):
        profile = _profile(industries=["fintech"], location="Mumbai")
        queries = build_startup_queries(profile)
        assert any("fintech" in q.lower() and "Mumbai" in q for q in queries)

    def test_saas_startup_chennai_query(self):
        profile = _profile(industries=["SaaS"], location="Chennai")
        queries = build_startup_queries(profile)
        assert any("SaaS" in q and "Chennai" in q for q in queries)

    def test_healthtech_india_fallback_no_location(self):
        profile = _profile(industries=["healthtech"])
        queries = build_startup_queries(profile)
        assert any("healthtech" in q.lower() or "startup" in q.lower() for q in queries)

    def test_deduplicates_queries(self):
        # Duplicate industry input should not produce duplicate queries
        profile = _profile(industries=["AI", "AI", "Artificial Intelligence"])
        queries = build_startup_queries(profile)
        q_lower = [q.lower() for q in queries]
        assert len(q_lower) == len(set(q_lower)), "Duplicate queries found"

    def test_limits_to_max_queries(self):
        profile = _profile(
            industries=["AI", "fintech", "edtech", "healthtech", "agritech", "proptech"],
            location="Bengaluru",
        )
        queries = build_startup_queries(profile, max_queries=5)
        assert len(queries) <= 5

    def test_avoids_generic_company_terms(self):
        profile = _profile(
            industries=["company", "businesses", "services"],
            keywords=["companies"],
        )
        queries = build_startup_queries(profile)
        for q in queries:
            assert "companies" not in q.lower() or "startup" in q.lower(), (
                f"Generic term found in query: {q}"
            )

    def test_includes_location_when_provided(self):
        profile = _profile(industries=["fintech"], location="Hyderabad")
        queries = build_startup_queries(profile)
        assert any("Hyderabad" in q for q in queries)

    def test_fallback_when_no_sector_detected(self):
        profile = _profile(location="Delhi")
        queries = build_startup_queries(profile)
        assert len(queries) >= 1
        assert all(isinstance(q, str) and q.strip() for q in queries)

    def test_dpiit_query_for_dpiit_keyword(self):
        profile = _profile(
            industries=["edtech"],
            keywords=["DPIIT recognized"],
            location="Bengaluru",
        )
        queries = build_startup_queries(profile)
        assert any("DPIIT" in q or "dpiit" in q.lower() for q in queries)
