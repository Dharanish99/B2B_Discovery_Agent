"""
Tests for PlaywrightFetcher — Phase 16 (unit tests using mocks).

All tests mock the Playwright API to avoid requiring browser binaries.
Integration tests against a real browser are covered in manual validation.

Note on patching strategy:
PlaywrightFetcher imports sync_playwright lazily inside the fetch() method body:
    from playwright.sync_api import sync_playwright, Error as PlaywrightError
We therefore patch `playwright.sync_api.sync_playwright` with `create=True`.
"""

import sys
from unittest.mock import MagicMock, patch

import pytest

from services.enrichment.fetchers.fetch_result import FetchResult
from services.enrichment.fetchers.playwright_fetcher import PlaywrightFetcher


def _make_settings(
    block_images=True,
    block_fonts=True,
    block_media=True,
    block_analytics=True,
    nav_timeout=20,
    wait_until="networkidle",
    html_snapshot=False,
    browser="chromium",
    max_html=200_000,
):
    settings = MagicMock()
    settings.PLAYWRIGHT_BLOCK_IMAGES = block_images
    settings.PLAYWRIGHT_BLOCK_FONTS = block_fonts
    settings.PLAYWRIGHT_BLOCK_MEDIA = block_media
    settings.PLAYWRIGHT_BLOCK_ANALYTICS = block_analytics
    settings.PLAYWRIGHT_NAVIGATION_TIMEOUT_SECONDS = nav_timeout
    settings.PLAYWRIGHT_WAIT_UNTIL = wait_until
    settings.PLAYWRIGHT_HTML_SNAPSHOT_ENABLED = html_snapshot
    settings.PLAYWRIGHT_BROWSER = browser
    settings.WEBSITE_MAX_HTML_CHARS = max_html
    return settings


def _build_mock_chain(html_content, title="Test Title", status=200, url="https://example.com"):
    """Build a full mock Playwright context chain returning the given HTML."""
    mock_page = MagicMock()
    mock_page.content.return_value = html_content
    mock_page.title.return_value = title
    mock_page.url = url
    mock_response = MagicMock()
    mock_response.status = status
    mock_page.goto.return_value = mock_response
    mock_page.route = MagicMock()
    mock_page.set_default_navigation_timeout = MagicMock()
    mock_page.set_default_timeout = MagicMock()

    mock_context = MagicMock()
    mock_context.new_page.return_value = mock_page

    mock_browser = MagicMock()
    mock_browser.new_context.return_value = mock_context

    mock_browser_type = MagicMock()
    mock_browser_type.launch.return_value = mock_browser

    mock_pw_instance = MagicMock()
    mock_pw_instance.chromium = mock_browser_type

    mock_cm = MagicMock()
    mock_cm.__enter__ = MagicMock(return_value=mock_pw_instance)
    mock_cm.__exit__ = MagicMock(return_value=False)

    return mock_cm, mock_page, mock_context, mock_browser


class TestPlaywrightFetcherSuccess:
    def test_returns_fetch_result_on_success(self):
        html = "<html><head><title>Test Page</title></head><body><p>" + "Content here. " * 30 + "</p></body></html>"
        mock_cm, mock_page, _, _ = _build_mock_chain(html)
        fetcher = PlaywrightFetcher(settings=_make_settings())

        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            result = fetcher.fetch("https://example.com")

        assert isinstance(result, FetchResult)
        assert result.fetcher == "playwright"
        assert result.fallback_used is True
        assert result.success is True
        assert result.text is not None
        assert result.text_length > 0

    def test_html_not_stored_when_snapshot_disabled(self):
        html = "<html><body><p>" + "Content. " * 40 + "</p></body></html>"
        mock_cm, _, _, _ = _build_mock_chain(html)
        fetcher = PlaywrightFetcher(settings=_make_settings(html_snapshot=False))

        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            result = fetcher.fetch("https://example.com")

        assert result.html is None

    def test_html_stored_when_snapshot_enabled(self):
        html = "<html><body><p>" + "Content. " * 40 + "</p></body></html>"
        mock_cm, _, _, _ = _build_mock_chain(html)
        fetcher = PlaywrightFetcher(settings=_make_settings(html_snapshot=True))

        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            result = fetcher.fetch("https://example.com")

        assert result.html is not None

    def test_resource_blocking_applied_when_configured(self):
        html = "<html><body><p>" + "Content. " * 40 + "</p></body></html>"
        mock_cm, mock_page, _, _ = _build_mock_chain(html)
        fetcher = PlaywrightFetcher(settings=_make_settings(block_images=True))

        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            fetcher.fetch("https://example.com")

        mock_page.route.assert_called_once()


class TestPlaywrightFetcherErrors:
    def test_timeout_returns_structured_error(self):
        mock_page = MagicMock()
        mock_page.route = MagicMock()
        mock_page.set_default_navigation_timeout = MagicMock()
        mock_page.set_default_timeout = MagicMock()
        mock_page.goto.side_effect = Exception("Timeout exceeded: net::ERR_CONNECTION_TIMED_OUT")

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_browser_type = MagicMock()
        mock_browser_type.launch.return_value = mock_browser
        mock_pw_instance = MagicMock()
        mock_pw_instance.chromium = mock_browser_type
        mock_cm = MagicMock()
        mock_cm.__enter__ = MagicMock(return_value=mock_pw_instance)
        mock_cm.__exit__ = MagicMock(return_value=False)

        fetcher = PlaywrightFetcher(settings=_make_settings())
        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            result = fetcher.fetch("https://slow-site.example.com")

        assert result.success is False
        assert "timeout" in result.error

    def test_browser_not_installed_returns_structured_error(self):
        mock_browser_type = MagicMock()
        mock_browser_type.launch.side_effect = Exception(
            "Executable doesn't exist at /usr/bin/chromium: Browser not found"
        )
        mock_pw_instance = MagicMock()
        mock_pw_instance.chromium = mock_browser_type
        mock_cm = MagicMock()
        mock_cm.__enter__ = MagicMock(return_value=mock_pw_instance)
        mock_cm.__exit__ = MagicMock(return_value=False)

        fetcher = PlaywrightFetcher(settings=_make_settings())
        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            result = fetcher.fetch("https://example.com")

        assert result.success is False
        assert result.error == "playwright_browser_not_installed"

    def test_page_closed_even_on_navigation_exception(self):
        mock_page = MagicMock()
        mock_page.route = MagicMock()
        mock_page.set_default_navigation_timeout = MagicMock()
        mock_page.set_default_timeout = MagicMock()
        mock_page.goto.side_effect = Exception("Navigation failed")

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_browser_type = MagicMock()
        mock_browser_type.launch.return_value = mock_browser
        mock_pw_instance = MagicMock()
        mock_pw_instance.chromium = mock_browser_type
        mock_cm = MagicMock()
        mock_cm.__enter__ = MagicMock(return_value=mock_pw_instance)
        mock_cm.__exit__ = MagicMock(return_value=False)

        fetcher = PlaywrightFetcher(settings=_make_settings())
        with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", return_value=mock_cm):
            fetcher.fetch("https://example.com")

        mock_page.close.assert_called()
        mock_context.close.assert_called()
        mock_browser.close.assert_called()



class TestPlaywrightFetcherNotInstalled:
    def test_returns_failure_not_installed_gracefully(self):
        """
        If playwright is not installed, fetch() must return FetchResult(success=False)
        rather than propagating an error.

        We simulate this by patching _PLAYWRIGHT_AVAILABLE=False and sync_playwright=None,
        which is the code path triggered when playwright is absent at import time.
        """
        fetcher = PlaywrightFetcher(settings=_make_settings())
        with patch("services.enrichment.fetchers.playwright_fetcher._PLAYWRIGHT_AVAILABLE", False):
            with patch("services.enrichment.fetchers.playwright_fetcher.sync_playwright", None):
                result = fetcher.fetch("https://example.com")

        assert isinstance(result, FetchResult)
        assert result.success is False
        assert result.error == "playwright_not_installed"

