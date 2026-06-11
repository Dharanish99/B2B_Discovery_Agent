"""
Tests for website_fetcher (DISC-004).
HTTP requests are mocked — no real network calls.
"""

import pytest
from unittest.mock import MagicMock, patch


class TestShouldSkip:
    """Tests for the URL skip-list logic."""

    def test_linkedin_url_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip("https://www.linkedin.com/company/abc") is True

    def test_pdf_url_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip("https://example.com/file.pdf") is True

    def test_valid_business_url_not_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip("https://abcaccounting.com") is False

    def test_http_url_not_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip("http://smallbiz.in") is False

    def test_none_url_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip(None) is True

    def test_empty_string_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip("") is True

    def test_non_http_scheme_skipped(self):
        from services.discovery.website_fetcher import _should_skip
        assert _should_skip("ftp://files.example.com") is True


class TestFetchWebsiteContent:

    def _mock_html_response(self, html: str, content_type="text/html; charset=utf-8", status=200):
        resp = MagicMock()
        resp.status_code = status
        resp.headers = {"Content-Type": content_type}
        resp.text = html
        return resp

    def test_valid_html_returns_text(self):
        from services.discovery.website_fetcher import fetch_website_content

        html = "<html><body><main><p>We are an accounting firm in Coimbatore.</p></main></body></html>"
        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.return_value = self._mock_html_response(html)
            result = fetch_website_content("https://abcaccounting.com")

        assert result is not None
        assert "accounting" in result.lower()
        assert "Coimbatore" in result

    def test_non_html_content_type_returns_none(self):
        from services.discovery.website_fetcher import fetch_website_content

        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.return_value = self._mock_html_response(
                '{"data": 123}', content_type="application/json"
            )
            result = fetch_website_content("https://api.example.com/data")

        assert result is None

    def test_timeout_returns_none_no_exception(self):
        from services.discovery.website_fetcher import fetch_website_content
        import requests as req_lib

        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.side_effect = req_lib.exceptions.Timeout()
            result = fetch_website_content("https://slow.example.com")

        assert result is None  # Never raises

    def test_linkedin_url_returns_none_immediately(self):
        from services.discovery.website_fetcher import fetch_website_content

        result = fetch_website_content("https://www.linkedin.com/company/test")
        assert result is None  # Should not even call requests.get

    def test_pdf_url_returns_none_immediately(self):
        from services.discovery.website_fetcher import fetch_website_content

        result = fetch_website_content("https://example.com/brochure.pdf")
        assert result is None

    def test_script_and_style_tags_removed(self):
        from services.discovery.website_fetcher import fetch_website_content

        html = """<html><body>
        <script>alert('hack')</script>
        <style>.hidden { display: none; }</style>
        <p>Real business content here.</p>
        </body></html>"""

        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.return_value = self._mock_html_response(html)
            result = fetch_website_content("https://example.com")

        assert result is not None
        assert "alert" not in result
        assert "display: none" not in result
        assert "Real business content" in result

    def test_output_truncated_to_3000_chars(self):
        from services.discovery.website_fetcher import fetch_website_content

        long_text = "word " * 1000  # 5000 chars
        html = f"<html><body><p>{long_text}</p></body></html>"

        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.return_value = self._mock_html_response(html)
            result = fetch_website_content("https://example.com")

        assert result is not None
        assert len(result) <= 3000

    def test_403_response_returns_none(self):
        from services.discovery.website_fetcher import fetch_website_content

        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.return_value = self._mock_html_response("", status=403)
            result = fetch_website_content("https://protected.com")

        assert result is None

    def test_ssl_error_returns_none(self):
        from services.discovery.website_fetcher import fetch_website_content
        import requests as req_lib

        with patch("services.discovery.website_fetcher.requests.get") as mock_get:
            mock_get.side_effect = req_lib.exceptions.SSLError()
            result = fetch_website_content("https://badssl.example.com")

        assert result is None
