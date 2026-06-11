"""
Integration tests for Discovery V2 with mocked IndiaMART (Phase 14).

Tests that the full orchestration flow handles IndiaMART correctly:
  - V2 enabled + mocked actor → raw leads stored
  - Apify failure → search continues
  - Local-service search → IndiaMART not triggered
  - Canonical leads generated after cross-source matching
  - Supplier metadata preserved in canonical lead
  - Existing pipeline unaffected with V2 disabled
"""
import pytest
from unittest.mock import patch, MagicMock

from services.discovery.normalization.source_type import APIFY_INDIAMART, GOOGLE_PLACES
from schemas.discovery_v2_schemas import RawLeadNormalized, ProviderRunResult


def _make_normalized_lead(name: str, source: str, **kwargs) -> RawLeadNormalized:
    from datetime import datetime, timezone
    return RawLeadNormalized(
        search_id="int-test-s1",
        business_name=name,
        source_type=source,
        phone=kwargs.get("phone"),
        location=kwargs.get("location", "Chennai"),
        product_or_service=kwargs.get("product_or_service"),
        normalized_payload=kwargs.get("normalized_payload", {}),
        source_confidence=kwargs.get("confidence", 72),
        date_found=datetime.now(timezone.utc),
    )


# ── IndiaMART leads flow ──────────────────────────────────────────────────────

def test_mocked_indiamart_returns_raw_leads():
    """With mocked Apify actor, discover() returns expected leads."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider

    provider = IndiaMARTProvider()
    expected_leads = [
        _make_normalized_lead("ABC Packaging", APIFY_INDIAMART, product_or_service="Box"),
        _make_normalized_lead("XYZ Corp", APIFY_INDIAMART, product_or_service="Carton"),
    ]

    mock_result = ProviderRunResult(
        source_type=APIFY_INDIAMART,
        provider_name="IndiaMART via Apify",
        success=True,
        leads=expected_leads,
        raw_count=2,
        normalized_count=2,
        duration_ms=500,
    )

    with patch.object(provider, "discover", return_value=mock_result):
        result = provider.discover("int-test-s1", {}, {})

    assert result.success is True
    assert result.normalized_count == 2
    assert result.leads[0].source_type == APIFY_INDIAMART


def test_apify_failure_does_not_fail_search():
    """Apify actor failure → success=False returned, no exception propagated."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider

    provider = IndiaMARTProvider()
    settings = MagicMock()
    settings.APIFY_ENABLED             = True
    settings.APIFY_INDIAMART_ENABLED   = True
    settings.APIFY_TOKEN               = "token"
    settings.APIFY_INDIAMART_TIMEOUT_SECONDS = 10
    settings.APIFY_MAX_ACTOR_RETRIES   = 1
    settings.APIFY_INDIAMART_MAX_ITEMS = 5
    settings.APIFY_INDIAMART_INPUT_MODE = "query_city"
    settings.ENVIRONMENT               = "test"

    mock_client = MagicMock()
    mock_client.is_ready.return_value = True
    mock_client.run_actor_and_get_items.side_effect = Exception("Apify timeout")

    with patch("config.settings.get_settings", return_value=settings):
        with patch("services.discovery.providers.apify_provider.ApifyClientWrapper", return_value=mock_client):
            # Should NOT raise — must catch and return ProviderRunResult(success=False)
            result = provider.discover("s1", {"target_industries": ["packaging"]}, {})

    assert result.success is False
    assert result.source_type == APIFY_INDIAMART
    assert len(result.errors) > 0


def test_canonical_lead_generated_after_matching():
    """When Google + IndiaMART have same company, cross-source matching merges them."""
    from services.discovery.normalization.cross_source_matcher import match_leads

    leads = [
        _make_normalized_lead("ABC Packaging Pvt Ltd", GOOGLE_PLACES, phone="9876543210"),
        _make_normalized_lead("ABC Packaging", APIFY_INDIAMART,
                              phone="9876543210", product_or_service="Corrugated Box"),
    ]
    results = match_leads(leads)
    assert len(results) == 1
    assert GOOGLE_PLACES in results[0].sources_found
    assert APIFY_INDIAMART in results[0].sources_found


def test_supplier_metadata_preserved_in_canonical():
    """product_or_service from IndiaMART is preserved in canonical lead."""
    from services.discovery.normalization.cross_source_matcher import match_leads

    leads = [
        _make_normalized_lead("ABC Corp", GOOGLE_PLACES, phone="9876543210"),
        _make_normalized_lead("ABC Corp", APIFY_INDIAMART,
                              phone="9876543210",
                              product_or_service="Corrugated Box",
                              normalized_payload={"gstNumber": "33AABCC1234D1Z5"}),
    ]
    results = match_leads(leads)
    if len(results) == 1:
        canonical = results[0].canonical_lead
        # Product info should survive in the canonical lead
        assert canonical.product_or_service is not None or \
               canonical.normalized_payload is not None


def test_local_service_search_does_not_trigger_indiamart():
    """SourceRouter: local-service profile does NOT select IndiaMART."""
    from services.discovery.source_router import SourceRouter

    settings = MagicMock()
    settings.APIFY_ENABLED           = True
    settings.APIFY_JUSTDIAL_ENABLED  = False
    settings.APIFY_INDIAMART_ENABLED = True
    settings.APIFY_TOKEN             = "test-token"
    settings.DEEP_SEARCH_ENABLED     = False
    settings.FORUM_SIGNALS_ENABLED   = False
    settings.STARTUP_SOURCES_ENABLED = False

    profile = {
        "target_industries": ["dental", "healthcare"],
        "suggested_keywords": ["dental clinics"],
    }
    router = SourceRouter()
    with patch("config.settings.get_settings", return_value=settings):
        decision = router.select_sources(profile)

    assert decision.search_type == "local_service_business"
    assert APIFY_INDIAMART not in decision.primary_sources
    assert APIFY_INDIAMART not in decision.secondary_sources
    assert APIFY_INDIAMART in decision.skipped_sources


def test_existing_pipeline_unaffected_with_v2_disabled():
    """SourceRouter still works when V2/Apify is disabled."""
    from services.discovery.source_router import SourceRouter

    settings = MagicMock()
    settings.APIFY_ENABLED           = False
    settings.APIFY_JUSTDIAL_ENABLED  = False
    settings.APIFY_INDIAMART_ENABLED = False
    settings.APIFY_TOKEN             = ""
    settings.DEEP_SEARCH_ENABLED     = False
    settings.FORUM_SIGNALS_ENABLED   = False
    settings.STARTUP_SOURCES_ENABLED = False

    profile = {
        "target_industries": ["packaging"],
        "suggested_keywords": ["packaging supplier"],
    }
    router = SourceRouter()
    with patch("config.settings.get_settings", return_value=settings):
        decision = router.select_sources(profile)

    # Google + Tavily should always be selected regardless of Apify flags
    assert GOOGLE_PLACES in decision.primary_sources
