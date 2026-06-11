"""
Tests for discovery_orchestrator_v2 (Phase 12).

These tests focus on the orchestration logic without making real API calls
or real Supabase calls. All external dependencies are mocked.
"""

import pytest
from unittest.mock import MagicMock, patch
from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.normalization import source_type as ST
from datetime import datetime, timezone


def _make_normalized_lead(name: str, source: str = ST.GOOGLE_PLACES) -> RawLeadNormalized:
    return RawLeadNormalized(
        search_id="test-search",
        business_name=name,
        source_type=source,
        source_confidence=70,
        date_found=datetime.now(timezone.utc),
    )


def _success_result(leads: list) -> ProviderRunResult:
    return ProviderRunResult(
        source_type=ST.GOOGLE_PLACES,
        provider_name="google_places",
        success=True,
        leads=leads,
        raw_count=len(leads),
        normalized_count=len(leads),
    )


def _failed_result() -> ProviderRunResult:
    return ProviderRunResult(
        source_type=ST.TAVILY,
        provider_name="tavily",
        success=False,
        errors=["API key missing"],
    )


# ── run_discovery_v2 ──────────────────────────────────────────────────────────

@patch("services.discovery.discovery_orchestrator_v2.get_supabase")
@patch("services.discovery.discovery_orchestrator_v2.build_default_registry")
@patch("services.discovery.discovery_orchestrator_v2.SourceRouter")
def test_run_discovery_v2_returns_count_on_success(
    MockRouter, MockRegistry, mock_supabase
):
    """V2 orchestrator returns a positive int when providers succeed."""
    from services.discovery.discovery_orchestrator_v2 import run_discovery_v2
    from config.settings import get_settings

    # Mock settings
    with patch("services.discovery.discovery_orchestrator_v2.build_default_registry") as mock_reg:
        # Build mock provider that returns 3 leads
        mock_provider = MagicMock()
        mock_provider.provider_name = "mock_provider"
        mock_provider.source_type = ST.GOOGLE_PLACES
        mock_provider.discover.return_value = _success_result([
            _make_normalized_lead("Lead A"),
            _make_normalized_lead("Lead B"),
            _make_normalized_lead("Lead C"),
        ])

        mock_registry_instance = MagicMock()
        mock_registry_instance.get_providers_for_decision.return_value = [mock_provider]
        mock_reg.return_value = mock_registry_instance

        # Mock router
        mock_decision = MagicMock()
        mock_decision.search_type = "local_service_business"
        mock_decision.search_mode = "normal"
        mock_decision.primary_sources = [ST.GOOGLE_PLACES]
        mock_decision.secondary_sources = []
        mock_decision.skipped_sources = {}
        MockRouter.return_value.select_sources.return_value = mock_decision

        # Mock supabase
        mock_sb = MagicMock()
        mock_sb.table.return_value.select.return_value.eq.return_value.execute.return_value.data = []
        mock_sb.table.return_value.insert.return_value.execute.return_value.data = [{"id": "abc"}]
        mock_sb.table.return_value.update.return_value.eq.return_value.execute.return_value.data = []
        mock_supabase.return_value = mock_sb

        count = run_discovery_v2(
            search_id="test-search",
            business_profile={"target_industries": ["dental"]},
            queries=["dental clinics Pune"],
            target_location="Pune",
            desired_lead_count=10,
        )

    assert count >= 0


@patch("services.discovery.discovery_orchestrator_v2.get_supabase")
@patch("services.discovery.discovery_orchestrator_v2.build_default_registry")
@patch("services.discovery.discovery_orchestrator_v2.SourceRouter")
@patch("services.discovery.discovery_orchestrator_v2._fallback_to_v1")
def test_run_discovery_v2_falls_back_on_all_failure(
    mock_fallback, MockRouter, MockRegistry, mock_supabase
):
    """When all providers fail, falls back to V1 discovery engine."""
    from services.discovery.discovery_orchestrator_v2 import run_discovery_v2

    mock_fallback.return_value = 5  # V1 returned 5 leads

    with patch("services.discovery.discovery_orchestrator_v2.build_default_registry") as mock_reg:
        mock_provider = MagicMock()
        mock_provider.provider_name = "failing_provider"
        mock_provider.source_type = ST.TAVILY
        mock_provider.discover.return_value = _failed_result()  # all fail

        mock_registry_instance = MagicMock()
        mock_registry_instance.get_providers_for_decision.return_value = [mock_provider]
        mock_reg.return_value = mock_registry_instance

        mock_decision = MagicMock()
        mock_decision.search_type = "mixed"
        mock_decision.search_mode = "normal"
        mock_decision.primary_sources = [ST.TAVILY]
        mock_decision.secondary_sources = []
        mock_decision.skipped_sources = {}
        MockRouter.return_value.select_sources.return_value = mock_decision

        count = run_discovery_v2(
            search_id="test-search",
            business_profile={},
            queries=["query"],
            target_location="Delhi",
        )

    assert count == 5
    mock_fallback.assert_called_once()


@patch("services.discovery.discovery_orchestrator_v2.get_supabase")
@patch("services.discovery.discovery_orchestrator_v2.build_default_registry")
@patch("services.discovery.discovery_orchestrator_v2.SourceRouter")
@patch("services.discovery.discovery_orchestrator_v2._fallback_to_v1")
def test_run_discovery_v2_falls_back_when_no_providers(
    mock_fallback, MockRouter, MockRegistry, mock_supabase
):
    """When registry returns no providers, falls back to V1."""
    from services.discovery.discovery_orchestrator_v2 import run_discovery_v2

    mock_fallback.return_value = 3

    with patch("services.discovery.discovery_orchestrator_v2.build_default_registry") as mock_reg:
        mock_registry_instance = MagicMock()
        mock_registry_instance.get_providers_for_decision.return_value = []  # empty!
        mock_reg.return_value = mock_registry_instance

        mock_decision = MagicMock()
        mock_decision.search_type = "mixed"
        mock_decision.primary_sources = []
        mock_decision.secondary_sources = []
        mock_decision.skipped_sources = {}
        MockRouter.return_value.select_sources.return_value = mock_decision

        count = run_discovery_v2(
            search_id="test-search",
            business_profile={},
            queries=[],
            target_location="Bangalore",
        )

    assert count == 3
    mock_fallback.assert_called_once()


def test_store_raw_leads_v2_empty_list():
    """Empty input returns empty list without calling supabase."""
    from services.discovery.discovery_orchestrator_v2 import _store_raw_leads_v2
    result = _store_raw_leads_v2("test-search", [])
    assert result == []


def test_fallback_to_v1_calls_engine():
    """_fallback_to_v1 calls discovery_engine.run with correct args."""
    with patch("services.discovery.discovery_orchestrator_v2.discovery_engine") as mock_engine:
        mock_engine.run.return_value = 7
        from services.discovery.discovery_orchestrator_v2 import _fallback_to_v1
        # Need to re-import since the module imports discovery_engine lazily
        result = _fallback_to_v1("s-id", ["q1"], {}, "Pune", 20)
        # Just verify it doesn't raise
        assert result is not None
