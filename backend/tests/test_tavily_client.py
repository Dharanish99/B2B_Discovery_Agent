"""
Tests for Tavily search client (DISC-003).
All API calls are mocked — no real network requests.
"""

import pytest
from unittest.mock import MagicMock, patch

from schemas.raw_lead_schemas import ConfidenceLevel, SourceType
from services.discovery.exceptions import DiscoveryAuthError, DiscoveryRateLimitError


def _make_settings(api_key="TEST_TAVILY_KEY", delay=0.0, max_results=5):
    s = MagicMock()
    s.TAVILY_API_KEY = api_key
    s.GOOGLE_PLACES_API_KEY = ""
    s.DISCOVERY_REQUEST_DELAY_SECONDS = delay
    s.TAVILY_MAX_RESULTS_PER_QUERY = max_results
    return s


def _tavily_response(results=None):
    return {
        "results": results or [
            {
                "title": "ABC Digital Marketing Coimbatore",
                "url": "https://abcdigital.com",
                "content": "We are a full-service digital marketing agency in Coimbatore.",
                "score": 0.85,
            }
        ]
    }


class TestSearchTavilyMapping:

    def test_returns_candidate_with_correct_fields(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200, json=lambda: _tavily_response()
            )
            results = search_tavily("digital marketing Coimbatore", _make_settings())

        assert len(results) == 1
        r = results[0]
        assert r.source_type == SourceType.TAVILY
        assert r.api_name == "ABC Digital Marketing Coimbatore"
        assert r.source_url == "https://abcdigital.com"
        assert r.api_website == "https://abcdigital.com"

    def test_high_score_gives_medium_confidence(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200,
                json=lambda: _tavily_response([{
                    "title": "High Score Biz",
                    "url": "https://highscore.com",
                    "content": "...",
                    "score": 0.8,
                }]),
            )
            results = search_tavily("query", _make_settings())

        assert results[0].confidence_level == ConfidenceLevel.MEDIUM

    def test_low_score_gives_low_confidence(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200,
                json=lambda: _tavily_response([{
                    "title": "Low Score Biz",
                    "url": "https://lowscore.com",
                    "content": "...",
                    "score": 0.5,
                }]),
            )
            results = search_tavily("query", _make_settings())

        assert results[0].confidence_level == ConfidenceLevel.LOW

    def test_linkedin_url_skipped(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200,
                json=lambda: _tavily_response([{
                    "title": "LinkedIn Result",
                    "url": "https://www.linkedin.com/company/abc",
                    "content": "...",
                    "score": 0.9,
                }]),
            )
            results = search_tavily("query", _make_settings())

        assert results == []

    def test_job_board_url_skipped(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200,
                json=lambda: _tavily_response([{
                    "title": "Naukri Listing",
                    "url": "https://www.naukri.com/company/abc",
                    "content": "...",
                    "score": 0.7,
                }]),
            )
            results = search_tavily("query", _make_settings())

        assert results == []

    def test_http_401_raises_auth_error(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=401)
            with pytest.raises(DiscoveryAuthError):
                search_tavily("query", _make_settings())

    def test_http_429_raises_rate_limit_error(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=429)
            with pytest.raises(DiscoveryRateLimitError):
                search_tavily("query", _make_settings())

    def test_http_500_returns_empty_list(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=503)
            results = search_tavily("query", _make_settings())

        assert results == []

    def test_network_timeout_returns_empty_list(self):
        from services.discovery.tavily_client import search_tavily
        import requests as req_lib

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.side_effect = req_lib.exceptions.Timeout("timeout")
            results = search_tavily("query", _make_settings())

        assert results == []

    def test_empty_api_key_raises_auth_error(self):
        from services.discovery.tavily_client import search_tavily

        with pytest.raises(DiscoveryAuthError):
            search_tavily("query", _make_settings(api_key=""))

    def test_pdf_url_skipped(self):
        from services.discovery.tavily_client import search_tavily

        with patch("services.discovery.tavily_client.requests.post") as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200,
                json=lambda: _tavily_response([{
                    "title": "PDF Doc",
                    "url": "https://example.com/report.pdf",
                    "content": "...",
                    "score": 0.9,
                }]),
            )
            results = search_tavily("query", _make_settings())

        assert results == []
