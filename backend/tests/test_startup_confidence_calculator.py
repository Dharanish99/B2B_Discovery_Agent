"""
Tests for StartupConfidenceCalculator (Phase 17).
"""

from __future__ import annotations

import pytest
from services.startups.startup_confidence_calculator import (
    calculate_startup_source_confidence,
    _STARTUP_BASE_SCORES,
)
from services.discovery.normalization import source_type as ST


def _lead(source_type=ST.TRACXN, website=None, business_name="Acme AI"):
    return {
        "source_type": source_type,
        "business_name": business_name,
        "website": website,
    }


def _enrichment(**kwargs):
    return kwargs


class TestStartupConfidenceBaseScores:

    def test_tracxn_base_score_is_82(self):
        assert _STARTUP_BASE_SCORES[ST.TRACXN] == 82

    def test_startup_india_base_score_is_75(self):
        assert _STARTUP_BASE_SCORES[ST.STARTUP_INDIA] == 75

    def test_apify_tracxn_base_score_is_60(self):
        assert _STARTUP_BASE_SCORES[ST.APIFY_TRACXN] == 60

    def test_unknown_source_base_score_is_30(self):
        assert _STARTUP_BASE_SCORES[ST.UNKNOWN] == 30


class TestStartupConfidenceAdjustments:

    def test_website_boosts_score(self):
        lead_with_website = _lead(website="https://example.com")
        lead_without_website = _lead(website=None)

        with_score = calculate_startup_source_confidence(lead_with_website)["score"]
        without_score = calculate_startup_source_confidence(lead_without_website)["score"]
        assert with_score > without_score

    def test_sector_boosts_score(self):
        lead = _lead(website="https://x.com")
        without_enr = calculate_startup_source_confidence(lead, startup_enrichment={})["score"]
        with_enr = calculate_startup_source_confidence(
            lead, startup_enrichment=_enrichment(sector="SaaS")
        )["score"]
        assert with_enr > without_enr

    def test_dpiit_recognized_boosts_score(self):
        lead = _lead()
        without_dpiit = calculate_startup_source_confidence(lead)["score"]
        with_dpiit = calculate_startup_source_confidence(
            lead, startup_enrichment=_enrichment(dpiit_recognized=True)
        )["score"]
        assert with_dpiit > without_dpiit

    def test_two_sources_boost_score(self):
        lead = _lead()
        one_source = calculate_startup_source_confidence(lead, sources_found=[ST.TRACXN])["score"]
        two_sources = calculate_startup_source_confidence(
            lead, sources_found=[ST.TRACXN, ST.STARTUP_INDIA]
        )["score"]
        assert two_sources > one_source

    def test_conflicting_website_penalizes(self):
        lead = _lead(website="https://x.com")
        without_conflict = calculate_startup_source_confidence(lead)["score"]
        with_conflict = calculate_startup_source_confidence(
            lead, conflicts=["conflicting_website"]
        )["score"]
        assert with_conflict < without_conflict

    def test_score_capped_at_100(self):
        lead = _lead(website="https://x.com")
        result = calculate_startup_source_confidence(
            lead,
            startup_enrichment=_enrichment(
                sector="AI", city="Bengaluru", founders=["Alice"],
                investors=["Sequoia"], dpiit_recognized=True,
                funding_status="Funded", description="Great company",
                founded_year=2020,
            ),
            sources_found=[ST.TRACXN, ST.STARTUP_INDIA, ST.TAVILY],
        )
        assert result["score"] <= 100

    def test_score_not_below_zero(self):
        lead = _lead(source_type=ST.UNKNOWN)
        result = calculate_startup_source_confidence(
            lead,
            conflicts=["conflicting_website", "conflicting_location"],
        )
        assert result["score"] >= 0

    def test_returns_breakdown_dict(self):
        lead = _lead()
        result = calculate_startup_source_confidence(lead)
        assert "breakdown" in result
        assert "base" in result["breakdown"]

    def test_score_is_integer(self):
        lead = _lead()
        result = calculate_startup_source_confidence(lead)
        assert isinstance(result["score"], int)
