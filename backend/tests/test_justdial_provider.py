"""
Tests for JustDialProvider (Phase 13 — dedicated provider class).

All Apify SDK calls are mocked — no real APIFY_TOKEN required.
"""

import pytest
from unittest.mock import MagicMock, patch
from services.discovery.normalization.source_type import APIFY_JUSTDIAL


def _make_settings(enabled=True, jd_enabled=True, token="fake_token"):
    m = MagicMock()
    m.APIFY_ENABLED           = enabled
    m.APIFY_JUSTDIAL_ENABLED  = jd_enabled
    m.APIFY_TOKEN             = token
    m.APIFY_JUSTDIAL_ACTOR_ID = "tugelbay/justdial-leads-extractor"
    m.APIFY_JUSTDIAL_MAX_ITEMS   = 10
    m.APIFY_JUSTDIAL_TIMEOUT_SECONDS = 60
    m.APIFY_JUSTDIAL_INPUT_MODE  = "category_city"
    m.APIFY_JUSTDIAL_DETAIL_MODE = False
    m.APIFY_MAX_ACTOR_RETRIES    = 0
    m.ENVIRONMENT = "production"  # disable sample saving in tests
    return m


@pytest.fixture
def provider():
    from services.discovery.providers.justdial_provider import JustDialProvider
    return JustDialProvider()


# ── is_enabled ────────────────────────────────────────────────────────────────

def test_missing_token_returns_disabled(provider, monkeypatch):
    """Provider is disabled when APIFY_TOKEN is empty."""
    monkeypatch.setattr("config.settings.get_settings",
                        lambda: _make_settings(token=""))
    assert provider.is_enabled() is False


def test_apify_disabled_returns_disabled(provider, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings",
                        lambda: _make_settings(enabled=False))
    assert provider.is_enabled() is False


def test_jd_flag_false_returns_disabled(provider, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings",
                        lambda: _make_settings(jd_enabled=False))
    assert provider.is_enabled() is False


def test_all_flags_set_returns_enabled(provider, monkeypatch):
    monkeypatch.setattr("config.settings.get_settings", lambda: _make_settings())
    assert provider.is_enabled() is True


# ── supports ──────────────────────────────────────────────────────────────────

def test_supports_local_service_business(provider):
    profile = {"target_industries": ["dental clinics", "hospital"]}
    assert provider.supports(profile, "normal") is True


def test_does_not_support_startup_discovery(provider):
    profile = {"target_industries": ["saas startup", "funded tech"]}
    result = provider.supports(profile, "normal")
    # Should return False for startup_discovery
    assert result is False


# ── discover: failure scenarios ───────────────────────────────────────────────

def test_actor_failure_returns_success_false(provider, monkeypatch):
    """When Apify actor run raises, returns ProviderRunResult(success=False)."""
    monkeypatch.setattr("config.settings.get_settings", lambda: _make_settings())

    with patch("services.discovery.providers.justdial_provider.ApifyClientWrapper") as MockClient:
        mock_client = MagicMock()
        mock_client.is_ready.return_value = True
        mock_client.run_actor_and_get_items.side_effect = Exception("Actor timeout")
        MockClient.return_value = mock_client

        result = provider.discover("s1", {"target_location": "Pune"}, {"search_mode": "normal"})

    assert result.success is False
    assert len(result.errors) > 0
    assert result.source_type == APIFY_JUSTDIAL


def test_empty_dataset_returns_success_true_zero_leads(provider, monkeypatch):
    """When actor returns 0 items, success=True but 0 leads."""
    monkeypatch.setattr("config.settings.get_settings", lambda: _make_settings())

    with patch("services.discovery.providers.justdial_provider.ApifyClientWrapper") as MockClient:
        mock_client = MagicMock()
        mock_client.is_ready.return_value = True
        mock_client.run_actor_and_get_items.return_value = []
        MockClient.return_value = mock_client

        result = provider.discover("s1", {}, {"search_mode": "normal"})

    assert result.success is True
    assert result.raw_count == 0
    assert result.normalized_count == 0
    assert len(result.leads) == 0


def test_valid_items_return_normalized_leads(provider, monkeypatch):
    """Mocked actor items are normalized and returned."""
    monkeypatch.setattr("config.settings.get_settings", lambda: _make_settings())

    mock_items = [
        {"name": "Sunrise Dental", "city": "Coimbatore", "phone": "9876543210",
         "website": "https://sunrisedental.in"},
        {"name": "Elite Clinic", "city": "Coimbatore", "phone": "9988776655"},
    ]

    with patch("services.discovery.providers.justdial_provider.ApifyClientWrapper") as MockClient:
        mock_client = MagicMock()
        mock_client.is_ready.return_value = True
        mock_client.run_actor_and_get_items.return_value = mock_items
        MockClient.return_value = mock_client

        result = provider.discover("s1", {}, {"search_mode": "normal"})

    assert result.success is True
    assert result.raw_count == 2
    assert result.normalized_count == 2
    assert len(result.leads) == 2
    assert all(lead.source_type == APIFY_JUSTDIAL for lead in result.leads)


def test_malformed_rows_skipped_valid_rows_returned(provider, monkeypatch):
    """Items without business_name are rejected; valid items are returned."""
    monkeypatch.setattr("config.settings.get_settings", lambda: _make_settings())

    mock_items = [
        {"city": "Pune"},                               # no name → rejected
        {"name": "Good Clinic", "city": "Pune"},        # valid
        {},                                              # empty → rejected
        {"name": "Another Good One", "phone": "9876543210"},  # valid
    ]

    with patch("services.discovery.providers.justdial_provider.ApifyClientWrapper") as MockClient:
        mock_client = MagicMock()
        mock_client.is_ready.return_value = True
        mock_client.run_actor_and_get_items.return_value = mock_items
        MockClient.return_value = mock_client

        result = provider.discover("s1", {}, {"search_mode": "normal"})

    assert result.success is True
    assert result.raw_count == 4
    assert result.normalized_count == 2
    assert result.metadata.get("rejected") == 2


def test_missing_apify_client_package(provider, monkeypatch):
    """When apify-client not installed, returns success=False gracefully."""
    monkeypatch.setattr("config.settings.get_settings", lambda: _make_settings())

    with patch("services.discovery.providers.justdial_provider.ApifyClientWrapper") as MockClient:
        mock_client = MagicMock()
        mock_client.is_ready.return_value = False  # simulate package missing
        MockClient.return_value = mock_client

        result = provider.discover("s1", {}, {"search_mode": "normal"})

    assert result.success is False


def test_provider_name_and_source_type(provider):
    assert provider.source_type == APIFY_JUSTDIAL
    assert "JustDial" in provider.provider_name
