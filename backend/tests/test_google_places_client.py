"""
Tests for Google Places client (DISC-002).
All API calls are mocked — no real network requests.
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from schemas.raw_lead_schemas import ConfidenceLevel, SourceType
from services.discovery.exceptions import DiscoveryAuthError, DiscoveryRateLimitError


def _make_settings(api_key="TEST_KEY", delay=0.0, max_results=10):
    s = MagicMock()
    s.GOOGLE_PLACES_API_KEY = api_key
    s.TAVILY_API_KEY = ""
    s.DISCOVERY_REQUEST_DELAY_SECONDS = delay
    s.GOOGLE_PLACES_MAX_RESULTS_PER_QUERY = max_results
    return s


def _text_search_response(status="OK", results=None):
    return {
        "status": status,
        "results": results or [
            {
                "name": "ABC Accounting",
                "formatted_address": "123 Main St, Coimbatore",
                "place_id": "ChIJ_TESTID_001",
                "rating": 4.5,
            }
        ],
    }


def _details_response(name="ABC Accounting", phone="+91 9876543210", website="https://abc.com"):
    return {
        "result": {
            "name": name,
            "formatted_address": "123 Main St, Coimbatore",
            "formatted_phone_number": phone,
            "website": website,
            "rating": 4.5,
        }
    }


class TestSearchPlacesMapping:

    def test_returns_raw_lead_candidates(self):
        from services.discovery.google_places_client import search_places

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            # First call: Text Search; subsequent calls: Details
            mock_get.side_effect = [
                MagicMock(status_code=200, json=lambda: _text_search_response()),
                MagicMock(status_code=200, json=lambda: _details_response()),
            ]
            results = search_places("accountant Coimbatore", _make_settings())

        assert len(results) == 1
        assert results[0].source_type == SourceType.GOOGLE_PLACES
        assert results[0].api_name == "ABC Accounting"
        assert results[0].api_phone == "+91 9876543210"
        assert results[0].api_website == "https://abc.com"
        assert results[0].api_place_id == "ChIJ_TESTID_001"

    def test_source_url_format(self):
        from services.discovery.google_places_client import search_places

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.side_effect = [
                MagicMock(status_code=200, json=lambda: _text_search_response()),
                MagicMock(status_code=200, json=lambda: _details_response()),
            ]
            results = search_places("test query", _make_settings())

        assert results[0].source_url == "https://www.google.com/maps/place/?q=place_id:ChIJ_TESTID_001"

    def test_zero_results_returns_empty_list(self):
        from services.discovery.google_places_client import search_places

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200, json=lambda: _text_search_response(status="ZERO_RESULTS", results=[])
            )
            results = search_places("obscure query", _make_settings())

        assert results == []

    def test_over_query_limit_raises_rate_limit_error(self):
        from services.discovery.google_places_client import search_places

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200, json=lambda: _text_search_response(status="OVER_QUERY_LIMIT", results=[])
            )
            with pytest.raises(DiscoveryRateLimitError):
                search_places("query", _make_settings())

    def test_request_denied_raises_auth_error(self):
        from services.discovery.google_places_client import search_places

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: {"status": "REQUEST_DENIED", "error_message": "API key invalid"},
            )
            with pytest.raises(DiscoveryAuthError):
                search_places("query", _make_settings())

    def test_network_timeout_returns_empty_list(self):
        from services.discovery.google_places_client import search_places
        import requests as req_lib

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.side_effect = req_lib.exceptions.Timeout("timed out")
            results = search_places("query", _make_settings())

        assert results == []

    def test_deduplication_by_place_id(self):
        """Two results with same place_id → only one returned."""
        from services.discovery.google_places_client import search_places

        two_results = {
            "status": "OK",
            "results": [
                {"name": "Biz A", "formatted_address": "Addr A", "place_id": "SAME_ID"},
                {"name": "Biz A Copy", "formatted_address": "Addr A2", "place_id": "SAME_ID"},
            ],
        }

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.side_effect = [
                MagicMock(status_code=200, json=lambda: two_results),
                MagicMock(status_code=200, json=lambda: _details_response()),
                MagicMock(status_code=200, json=lambda: _details_response()),
            ]
            results = search_places("query", _make_settings())

        assert len(results) == 1

    def test_empty_api_key_raises_auth_error(self):
        from services.discovery.google_places_client import search_places

        with pytest.raises(DiscoveryAuthError):
            search_places("query", _make_settings(api_key=""))

    def test_http_non_200_returns_empty_list(self):
        from services.discovery.google_places_client import search_places

        with patch("services.discovery.google_places_client.requests.get") as mock_get:
            mock_get.return_value = MagicMock(status_code=500)
            results = search_places("query", _make_settings())

        assert results == []
