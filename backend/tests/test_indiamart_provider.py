"""
Tests for IndiaMARTProvider — Phase 14.
"""
import pytest
from unittest.mock import patch, MagicMock

from services.discovery.normalization.source_type import APIFY_INDIAMART


def _make_settings(**kwargs):
    s = MagicMock()
    s.APIFY_ENABLED             = kwargs.get("APIFY_ENABLED", True)
    s.APIFY_INDIAMART_ENABLED   = kwargs.get("APIFY_INDIAMART_ENABLED", True)
    s.APIFY_TOKEN               = kwargs.get("APIFY_TOKEN", "test-token")
    s.APIFY_INDIAMART_TIMEOUT_SECONDS = 60
    s.APIFY_MAX_ACTOR_RETRIES   = 1
    s.APIFY_INDIAMART_MAX_ITEMS = 5
    s.APIFY_INDIAMART_INPUT_MODE = "query_city"
    s.ENVIRONMENT               = "development"
    return s


# ── is_enabled() ─────────────────────────────────────────────────────────────

def test_missing_token_returns_disabled():
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings(APIFY_TOKEN="")
    with patch("config.settings.get_settings", return_value=settings):
        assert provider.is_enabled() is False


def test_apify_disabled_returns_disabled():
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings(APIFY_ENABLED=False)
    with patch("config.settings.get_settings", return_value=settings):
        assert provider.is_enabled() is False


def test_indiamart_flag_false_returns_disabled():
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings(APIFY_INDIAMART_ENABLED=False)
    with patch("config.settings.get_settings", return_value=settings):
        assert provider.is_enabled() is False


def test_all_flags_set_returns_enabled():
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings()
    with patch("config.settings.get_settings", return_value=settings):
        assert provider.is_enabled() is True


# ── supports() ───────────────────────────────────────────────────────────────

def test_supports_b2b_supplier_profile():
    """B2B supplier profile → supported."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    profile = {
        "target_industries": ["packaging"],
        "suggested_keywords": ["packaging suppliers", "corrugated box manufacturers"],
    }
    settings = _make_settings()
    with patch("config.settings.get_settings", return_value=settings):
        with patch("config.settings.get_settings", return_value=settings):
            assert provider.supports(profile, "normal") is True


def test_does_not_support_local_service_profile():
    """Dental clinic profile → not supported."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    profile = {
        "target_industries": ["dental", "healthcare"],
        "suggested_keywords": ["dental clinic"],
    }
    settings = _make_settings()
    with patch("config.settings.get_settings", return_value=settings):
        with patch("config.settings.get_settings", return_value=settings):
            assert provider.supports(profile, "normal") is False


# ── discover() ───────────────────────────────────────────────────────────────

def test_actor_failure_returns_success_false():
    """When Apify actor fails → ProviderRunResult(success=False), no exception raised."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider  = IndiaMARTProvider()
    settings  = _make_settings()

    mock_client = MagicMock()
    mock_client.is_ready.return_value = True
    mock_client.run_actor_and_get_items.side_effect = Exception("Network error")

    with patch("config.settings.get_settings", return_value=settings):
        with patch("services.discovery.providers.apify_provider.ApifyClientWrapper", return_value=mock_client):
            result = provider.discover("s1", {"target_industries": ["packaging"]}, {})
    assert result.success is False
    assert len(result.errors) > 0


def test_empty_dataset_returns_success_true_zero_leads():
    """Empty dataset → success=True, raw_count=0."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings()

    with patch("config.settings.get_settings", return_value=settings):
        with patch("services.discovery.providers.indiamart_provider.ApifyClientWrapper") as MockClient:
            instance = MockClient.return_value
            instance.is_ready.return_value = True
            instance.run_actor_and_get_items.return_value = []
            result = provider.discover("s1", {"target_industries": ["packaging"]}, {})
    assert result.success is True
    assert result.raw_count == 0
    assert result.leads == []


def test_valid_items_return_normalized_leads():
    """Valid actor output → normalized leads returned."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings()

    mock_items = [
        {"company": "ABC Corp", "productName": "Packaging Box", "city": "Chennai"},
        {"company": "XYZ Ltd",  "productName": "Corrugated Box", "city": "Mumbai"},
    ]

    with patch("config.settings.get_settings", return_value=settings):
        with patch("services.discovery.providers.indiamart_provider.ApifyClientWrapper") as MockClient:
            instance = MockClient.return_value
            instance.is_ready.return_value = True
            instance.run_actor_and_get_items.return_value = mock_items
            with patch.object(provider, "_save_sample"):
                result = provider.discover("s1", {"target_industries": ["packaging"]}, {})
    assert result.success is True
    assert result.raw_count == 2
    assert result.normalized_count == 2
    assert len(result.leads) == 2


def test_malformed_rows_skipped_valid_rows_returned():
    """Malformed items (no name) are skipped; valid items are returned."""
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    settings = _make_settings()

    mock_items = [
        {"product": "orphan product"},  # no company name → rejected
        {"company": "Valid Co", "city": "Delhi"},
    ]

    with patch("config.settings.get_settings", return_value=settings):
        with patch("services.discovery.providers.indiamart_provider.ApifyClientWrapper") as MockClient:
            instance = MockClient.return_value
            instance.is_ready.return_value = True
            instance.run_actor_and_get_items.return_value = mock_items
            with patch.object(provider, "_save_sample"):
                result = provider.discover("s1", {"target_industries": ["packaging"]}, {})
    assert result.success is True
    assert result.raw_count == 2
    assert result.normalized_count == 1
    assert len(result.leads) == 1


def test_provider_name_and_source_type():
    from services.discovery.providers.indiamart_provider import IndiaMARTProvider
    provider = IndiaMARTProvider()
    assert provider.source_type == APIFY_INDIAMART
    assert "IndiaMART" in provider.provider_name
