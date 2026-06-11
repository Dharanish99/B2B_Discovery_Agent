"""
Tests for multi_page_fetcher (Phase 6 — DISC-004 deepened).
All HTTP calls mocked — no real network requests.
"""

import pytest
from unittest.mock import MagicMock, patch
from bs4 import BeautifulSoup


def _make_settings():
    s = MagicMock()
    s.SELENIUM_PAGE_LOAD_TIMEOUT = 15
    s.SELENIUM_SCRIPT_TIMEOUT = 10
    return s


def _html_with_links(contact=True, about=True, social_instagram=None):
    links = []
    if contact:
        links.append('<a href="/contact-us">Contact</a>')
    if about:
        links.append('<a href="/about-us">About</a>')
    if social_instagram:
        links.append(f'<a href="{social_instagram}">Instagram</a>')
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width">
  <meta name="description" content="Test business">
</head>
<body>
  <p>Welcome to our accounting firm in Coimbatore.</p>
  {''.join(links)}
</body>
</html>"""


def _mock_requests_get(html, status=200, ct="text/html; charset=utf-8"):
    resp = MagicMock()
    resp.status_code = status
    resp.text = html
    resp.headers = {"Content-Type": ct}
    return resp


class TestFetchMultiPageContent:

    def test_contact_page_discovered_and_fetched(self):
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        homepage_html = _html_with_links(contact=True, about=False)
        contact_html = "<html><body><p>Call us: 0422-2345678</p></body></html>"

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value="Welcome to our firm"):
            with patch("services.discovery.multi_page_fetcher.requests.get") as mock_get:
                mock_get.side_effect = [
                    _mock_requests_get(homepage_html),    # raw HTML fetch for quality analyser
                    _mock_requests_get(contact_html),     # contact page fetch
                ]
                result = fetch_multi_page_content("https://abc.com", _make_settings())

        assert result.homepage_fetched is True
        assert result.contact_page_found is True
        assert result.combined_text is not None
        assert "Welcome to our firm" in result.combined_text

    def test_no_secondary_pages_only_homepage_returned(self):
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value="Just a homepage with no links"):
            with patch("services.discovery.multi_page_fetcher.requests.get") as mock_get:
                mock_get.return_value = _mock_requests_get(
                    "<html><body><p>No links here</p></body></html>"
                )
                result = fetch_multi_page_content("https://nopages.com", _make_settings())

        assert result.homepage_fetched is True
        assert result.contact_page_found is False
        assert result.about_page_found is False
        assert result.combined_text == "Just a homepage with no links"

    def test_off_domain_href_not_followed(self):
        """Off-domain links must be ignored — same-domain enforcement."""
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        # Homepage contains a /contact link to a completely different domain
        off_domain_html = """<html><body>
        <a href="https://otherdomain.com/contact">Contact</a>
        </body></html>"""

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value="Homepage text"):
            with patch("services.discovery.multi_page_fetcher.requests.get") as mock_get:
                mock_get.return_value = _mock_requests_get(off_domain_html)
                result = fetch_multi_page_content("https://mybiz.com", _make_settings())

        assert result.contact_page_found is False

    def test_homepage_fetch_fails_returns_empty_result(self):
        """If homepage cannot be fetched at all, returns partial MultiPageResult."""
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        with patch("services.discovery.website_fetcher.fetch_website_content", return_value=None):
            with patch("services.discovery.multi_page_fetcher.requests.get",
                       side_effect=Exception("connection refused")):
                # Selenium also mocked to fail
                with patch("services.discovery.selenium_fetcher.fetch_with_selenium",
                           return_value=None):
                    result = fetch_multi_page_content("https://broken.com", _make_settings())

        assert result.homepage_fetched is False
        assert result.combined_text is None
        assert result.contact_page_found is False

    def test_instagram_link_in_homepage_populates_social_links(self):
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        ig_url = "https://www.instagram.com/mybizaccount"
        homepage_html = _html_with_links(contact=False, about=False, social_instagram=ig_url)

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value="Accounting firm content"):
            with patch("services.discovery.multi_page_fetcher.requests.get") as mock_get:
                mock_get.return_value = _mock_requests_get(homepage_html)
                result = fetch_multi_page_content("https://abc.com", _make_settings())

        assert result.social_links is not None
        assert result.social_links.instagram == ig_url

    def test_combined_text_capped_at_5000_chars(self):
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        long_text = "word " * 500   # 2500 chars per page
        contact_html = f"<html><body><p>{'word ' * 600}</p></body></html>"
        homepage_html = _html_with_links(contact=True, about=True)

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value=long_text):
            with patch("services.discovery.multi_page_fetcher.requests.get") as mock_get:
                mock_get.side_effect = [
                    _mock_requests_get(homepage_html),
                    _mock_requests_get(contact_html),
                    _mock_requests_get(f"<html><body>{'word ' * 600}</body></html>"),
                ]
                result = fetch_multi_page_content("https://abc.com", _make_settings())

        assert result.combined_text is not None
        assert len(result.combined_text) <= 5000

    def test_linkedin_href_stored_not_fetched(self):
        """LinkedIn URL stored in social_links.linkedin but never fetched as a page."""
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        li_url = "https://www.linkedin.com/company/abc-accounting"
        homepage_html = f"""<html><body>
        <a href="{li_url}">LinkedIn</a>
        </body></html>"""

        fetch_calls = []

        def _mock_get(url, **kwargs):
            fetch_calls.append(url)
            return _mock_requests_get(homepage_html)

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value="Content"):
            with patch("services.discovery.multi_page_fetcher.requests.get", side_effect=_mock_get):
                result = fetch_multi_page_content("https://abc.com", _make_settings())

        # LinkedIn URL stored correctly
        assert result.social_links is not None
        assert result.social_links.linkedin == li_url

        # LinkedIn should NOT appear in any fetched page URL
        for url in fetch_calls:
            assert "linkedin.com" not in url, f"linkedin.com was fetched: {url}"

    def test_about_page_discovered(self):
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        homepage_html = _html_with_links(contact=False, about=True)
        about_html = "<html><body><p>About our company since 2010.</p></body></html>"

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   return_value="Homepage content"):
            with patch("services.discovery.multi_page_fetcher.requests.get") as mock_get:
                mock_get.side_effect = [
                    _mock_requests_get(homepage_html),
                    _mock_requests_get(about_html),
                ]
                result = fetch_multi_page_content("https://abc.com", _make_settings())

        assert result.about_page_found is True

    def test_never_raises_on_exception(self):
        """fetch_multi_page_content must never raise any exception."""
        from services.discovery.multi_page_fetcher import fetch_multi_page_content

        with patch("services.discovery.website_fetcher.fetch_website_content",
                   side_effect=RuntimeError("unexpected")):
            # Should not raise
            result = fetch_multi_page_content("https://any.com", _make_settings())

        assert result is not None
        assert result.homepage_fetched is False
