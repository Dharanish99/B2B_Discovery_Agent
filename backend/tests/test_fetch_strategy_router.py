"""
Tests for FetchStrategyRouter — Phase 16.
"""

from unittest.mock import MagicMock, patch

import pytest

from services.enrichment.fetchers.fetch_result import FetchResult
from services.enrichment.fetchers.fetch_strategy_router import FetchStrategyRouter


def _make_settings(playwright_enabled=False, min_text=300, priority_only=True):
    settings = MagicMock()
    settings.PLAYWRIGHT_FETCHER_ENABLED = playwright_enabled
    settings.PLAYWRIGHT_MIN_TEXT_LENGTH = min_text
    settings.PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS = priority_only
    settings.WEBSITE_FETCH_TIMEOUT_SECONDS = 8
    settings.WEBSITE_MAX_HTML_CHARS = 200_000
    settings.PLAYWRIGHT_BLOCK_IMAGES = True
    settings.PLAYWRIGHT_BLOCK_FONTS = True
    settings.PLAYWRIGHT_BLOCK_MEDIA = True
    settings.PLAYWRIGHT_BLOCK_ANALYTICS = True
    settings.PLAYWRIGHT_NAVIGATION_TIMEOUT_SECONDS = 20
    settings.PLAYWRIGHT_WAIT_UNTIL = "networkidle"
    settings.PLAYWRIGHT_HTML_SNAPSHOT_ENABLED = False
    settings.PLAYWRIGHT_BROWSER = "chromium"
    return settings


def _make_good_static_result(url="https://example.com", text_len=500):
    return FetchResult(
        url=url,
        success=True,
        fetcher="static",
        text="A " * (text_len // 2),
        text_length=text_len,
        metadata={"detected_js_heavy": False},
    )


def _make_poor_static_result(url="https://example.com", text_len=50, js_heavy=True):
    return FetchResult(
        url=url,
        success=True,
        fetcher="static",
        text="A " * (text_len // 2),
        text_length=text_len,
        metadata={"detected_js_heavy": js_heavy},
    )


def _make_failed_static_result(url="https://example.com"):
    return FetchResult(
        url=url,
        success=False,
        fetcher="static",
        error="timeout",
        text_length=0,
        metadata={},
    )


class TestFetchStrategyRouterStaticSufficient:
    def test_returns_static_when_quality_is_good(self):
        settings = _make_settings(playwright_enabled=True)
        router = FetchStrategyRouter(settings)

        with patch.object(router._static, "fetch", return_value=_make_good_static_result()):
            result = router.fetch("https://example.com")

        assert result.fetcher == "static"
        assert result.fallback_used is False

    def test_does_not_call_playwright_when_static_is_good(self):
        settings = _make_settings(playwright_enabled=True)
        router = FetchStrategyRouter(settings)

        with patch.object(router._static, "fetch", return_value=_make_good_static_result()):
            with patch.object(router._playwright, "fetch") as mock_pw:
                router.fetch("https://example.com")
                mock_pw.assert_not_called()


class TestFetchStrategyRouterPlaywrightEnabled:
    def test_uses_playwright_when_static_text_too_short_and_flag_enabled(self):
        settings = _make_settings(playwright_enabled=True, priority_only=False)
        router = FetchStrategyRouter(settings)

        poor_static = _make_poor_static_result(text_len=50)
        good_playwright = FetchResult(
            url="https://example.com",
            success=True,
            fetcher="playwright",
            text="Long content " * 50,
            text_length=650,
            fallback_used=True,
            metadata={},
        )

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch", return_value=good_playwright):
                result = router.fetch("https://example.com")

        assert result.fetcher == "playwright"
        assert result.fallback_used is True

    def test_does_not_use_playwright_when_flag_disabled(self):
        settings = _make_settings(playwright_enabled=False)
        router = FetchStrategyRouter(settings)

        poor_static = _make_poor_static_result(text_len=50)

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch") as mock_pw:
                result = router.fetch("https://example.com")
                mock_pw.assert_not_called()

        assert result.fetcher == "static"
        assert result.metadata.get("fallback_not_available") is True


class TestFetchStrategyRouterBlockedPaths:
    def test_does_not_use_playwright_for_login_path(self):
        settings = _make_settings(playwright_enabled=True, priority_only=False)
        router = FetchStrategyRouter(settings)

        poor_static = _make_poor_static_result(url="https://example.com/login")

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch") as mock_pw:
                result = router.fetch("https://example.com/login")
                mock_pw.assert_not_called()

    def test_does_not_use_playwright_for_linkedin(self):
        settings = _make_settings(playwright_enabled=True, priority_only=False)
        router = FetchStrategyRouter(settings)

        # LinkedIn should be skipped at the static level
        skipped_result = FetchResult.skipped("https://linkedin.com/in/user", "blocked_domain")

        with patch.object(router._static, "fetch", return_value=skipped_result):
            with patch.object(router._playwright, "fetch") as mock_pw:
                result = router.fetch("https://linkedin.com/in/user")
                mock_pw.assert_not_called()

        assert result.fetcher == "skipped"


class TestFetchStrategyRouterPlaywrightFails:
    def test_returns_static_when_playwright_fails(self):
        settings = _make_settings(playwright_enabled=True, priority_only=False)
        router = FetchStrategyRouter(settings)

        poor_static = _make_poor_static_result(text_len=100)
        poor_static.success = True  # static succeeded but weak

        failed_playwright = FetchResult.failure("https://example.com", "playwright", "playwright_timeout")

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch", return_value=failed_playwright):
                result = router.fetch("https://example.com")

        # Should fall back to static result
        assert result.fetcher == "static"
        assert result.metadata.get("playwright_failed") == "playwright_timeout"

    def test_fallback_metadata_marked_correctly(self):
        settings = _make_settings(playwright_enabled=True, priority_only=False)
        router = FetchStrategyRouter(settings)

        good_playwright = FetchResult(
            url="https://example.com",
            success=True,
            fetcher="playwright",
            text="Long content " * 50,
            text_length=650,
            fallback_used=True,
            metadata={},
        )

        with patch.object(router._static, "fetch", return_value=_make_poor_static_result()):
            with patch.object(router._playwright, "fetch", return_value=good_playwright):
                result = router.fetch("https://example.com")

        assert result.fallback_used is True


class TestFetchStrategyRouterCircuitBreaker:
    def test_circuit_breaker_trips_after_threshold_failures(self):
        settings = _make_settings(playwright_enabled=True, priority_only=False)
        router = FetchStrategyRouter(settings)

        poor_static = _make_poor_static_result(text_len=50)
        failed_playwright = FetchResult.failure("https://example.com", "playwright", "playwright_timeout")

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch", return_value=failed_playwright) as mock_pw:
                # Trigger 5 failures
                for _ in range(5):
                    router.fetch("https://example.com")

                assert router._playwright_circuit_open is True
                call_count_before = mock_pw.call_count

                # Next call should NOT invoke Playwright (circuit is open)
                router.fetch("https://example.com")
                assert mock_pw.call_count == call_count_before  # no new calls

    def test_empty_url_returns_skipped(self):
        settings = _make_settings()
        router = FetchStrategyRouter(settings)
        result = router.fetch("")
        assert result.fetcher == "skipped"
        assert result.blocked_reason == "empty_url"


class TestFetchStrategyRouterPriorityFiltering:
    def test_skips_playwright_for_low_priority_lead_when_flag_set(self):
        settings = _make_settings(playwright_enabled=True, priority_only=True)
        router = FetchStrategyRouter(settings)

        low_priority_lead = {
            "fit_score": 30,
            "phone": "+91 9999999999",
            "email": "test@example.com",
            "label": "low_priority",
        }

        poor_static = _make_poor_static_result()

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch") as mock_pw:
                router.fetch("https://example.com", lead=low_priority_lead)
                mock_pw.assert_not_called()

    def test_uses_playwright_for_high_priority_lead(self):
        settings = _make_settings(playwright_enabled=True, priority_only=True)
        router = FetchStrategyRouter(settings)

        high_priority_lead = {
            "fit_score": 85,
            "phone": "",
            "email": "",
            "label": "hot",
        }

        poor_static = _make_poor_static_result()
        playwright_result = FetchResult(
            url="https://example.com",
            success=True,
            fetcher="playwright",
            text="Long content " * 50,
            text_length=650,
            fallback_used=True,
            metadata={},
        )

        with patch.object(router._static, "fetch", return_value=poor_static):
            with patch.object(router._playwright, "fetch", return_value=playwright_result) as mock_pw:
                result = router.fetch("https://example.com", lead=high_priority_lead)
                mock_pw.assert_called_once()

        assert result.fetcher == "playwright"
