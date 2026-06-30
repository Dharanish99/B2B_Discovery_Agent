"""
Playwright Fetcher — Phase 16 Browser Fetcher V2.

Headless Chromium fallback for JS-rendered pages.
Only called by FetchStrategyRouter when static fetch returns poor results
AND PLAYWRIGHT_FETCHER_ENABLED=true.

Behavior:
- Launches Chromium headless (no persistent profile)
- Blocks images/fonts/media/analytics based on config
- Waits for networkidle (configurable)
- Extracts page content via html_text_extractor
- Closes browser resources reliably in finally blocks
- Never raises — returns structured FetchResult on all failures

CRITICAL RULES (enforced here):
- Do not use for JustDial, IndiaMART, LinkedIn, or other directories
- Do not scroll infinitely
- Do not click buttons (except safe cookie banners if implemented later)
- Do not bypass CAPTCHA
- Do not store screenshots by default
- Do not store full HTML by default
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from services.enrichment.fetchers.fetch_result import FetchResult
from services.enrichment.fetchers.html_text_extractor import (
    extract_meta_description,
    extract_title,
    extract_visible_text,
    is_probably_js_shell,
    trim_html,
)

logger = logging.getLogger(__name__)

# Module-level import so tests can patch `playwright_fetcher.sync_playwright`
# We attempt the import at module load time; if playwright is not installed we
# set sync_playwright=None and handle it gracefully in fetch().
try:
    from playwright.sync_api import sync_playwright
    _PLAYWRIGHT_AVAILABLE = True
except ImportError:
    sync_playwright = None  # type: ignore[assignment]
    _PLAYWRIGHT_AVAILABLE = False

# Analytics/tracking domains to block when PLAYWRIGHT_BLOCK_ANALYTICS=True
_ANALYTICS_DOMAINS = [
    "google-analytics.com",
    "googletagmanager.com",
    "facebook.net",
    "doubleclick.net",
    "hotjar.com",
    "clarity.ms",
    "analytics.twitter.com",
    "cdn.heapanalytics.com",
    "segment.io",
    "mixpanel.com",
    "amplitude.com",
]


def _build_route_handler(settings):
    """
    Build a Playwright route handler function based on config flags.
    Blocks resource types as specified by PLAYWRIGHT_BLOCK_* settings.
    """
    blocked_resource_types = set()
    if settings.PLAYWRIGHT_BLOCK_IMAGES:
        blocked_resource_types.add("image")
    if settings.PLAYWRIGHT_BLOCK_FONTS:
        blocked_resource_types.add("font")
    if settings.PLAYWRIGHT_BLOCK_MEDIA:
        blocked_resource_types.add("media")

    def handle_route(route):
        request = route.request
        # Block by resource type
        if request.resource_type in blocked_resource_types:
            route.abort()
            return
        # Block analytics domains
        if settings.PLAYWRIGHT_BLOCK_ANALYTICS:
            url = request.url.lower()
            for domain in _ANALYTICS_DOMAINS:
                if domain in url:
                    route.abort()
                    return
        route.continue_()

    return handle_route


class PlaywrightFetcher:
    """
    Playwright Chromium headless fetcher.

    Returns FetchResult on all paths — never raises.
    Closes browser/context/page reliably via finally blocks.
    """

    def __init__(self, settings=None):
        self._settings = settings

    def fetch(self, url: str) -> FetchResult:
        """
        Fetch a URL using Playwright Chromium headless.

        Returns:
            FetchResult with fetcher="playwright" and fallback_used=True.
            FetchResult with success=False on any failure (timeout, missing browser, etc.)
        """
        start = time.monotonic()
        settings = self._settings

        if not _PLAYWRIGHT_AVAILABLE or sync_playwright is None:
            logger.warning(
                "[playwright_fetcher] Playwright is not installed. "
                "Run: pip install playwright && python -m playwright install chromium"
            )
            return FetchResult.failure(url, "playwright", "playwright_not_installed")

        browser = None
        context = None
        page = None

        try:
            with sync_playwright() as p:
                # ── Launch browser ────────────────────────────────────────────
                browser_type = getattr(p, settings.PLAYWRIGHT_BROWSER if settings else "chromium")
                try:
                    browser = browser_type.launch(headless=True)
                except Exception as exc:
                    duration_ms = int((time.monotonic() - start) * 1000)
                    err_str = str(exc).lower()
                    if "executable doesn't exist" in err_str or "not found" in err_str or "browser" in err_str:
                        logger.warning(
                            "[playwright_fetcher] Browser binaries not installed. "
                            "Run: python -m playwright install chromium"
                        )
                        return FetchResult.failure(url, "playwright", "playwright_browser_not_installed", duration_ms)
                    logger.warning("[playwright_fetcher] Browser launch failed: %s", str(exc)[:200])
                    return FetchResult.failure(url, "playwright", "browser_launch_failed", duration_ms)

                try:
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (compatible; LeadScopeBot/1.0; +https://leadscope.ai/bot)",
                        java_script_enabled=True,
                        accept_downloads=False,
                        ignore_https_errors=True,
                    )

                    page = context.new_page()

                    # Apply resource blocking
                    if settings and any([
                        settings.PLAYWRIGHT_BLOCK_IMAGES,
                        settings.PLAYWRIGHT_BLOCK_FONTS,
                        settings.PLAYWRIGHT_BLOCK_MEDIA,
                        settings.PLAYWRIGHT_BLOCK_ANALYTICS,
                    ]):
                        page.route("**/*", _build_route_handler(settings))

                    # Apply navigation timeout
                    nav_timeout_ms = (
                        settings.PLAYWRIGHT_NAVIGATION_TIMEOUT_SECONDS * 1000
                        if settings else 20_000
                    )
                    page.set_default_navigation_timeout(nav_timeout_ms)
                    page.set_default_timeout(nav_timeout_ms)

                    # ── Navigate ──────────────────────────────────────────────
                    wait_until = settings.PLAYWRIGHT_WAIT_UNTIL if settings else "networkidle"
                    try:
                        response = page.goto(
                            url,
                            wait_until=wait_until,
                            timeout=nav_timeout_ms,
                        )
                    except Exception as nav_exc:
                        duration_ms = int((time.monotonic() - start) * 1000)
                        err_lower = str(nav_exc).lower()
                        if "timeout" in err_lower:
                            logger.debug("[playwright_fetcher] Navigation timeout for url=%s", url[:60])
                            return FetchResult.failure(url, "playwright", "playwright_timeout", duration_ms)
                        logger.debug("[playwright_fetcher] Navigation failed for url=%s: %s", url[:60], str(nav_exc)[:100])
                        return FetchResult.failure(url, "playwright", "navigation_error", duration_ms)

                    status_code = response.status if response else None
                    final_url = page.url

                    # ── Extract content ───────────────────────────────────────
                    html = page.content()
                    title_from_page = page.title() or None

                    text = extract_visible_text(html)
                    title = title_from_page or extract_title(html)
                    meta_desc = extract_meta_description(html)
                    js_heavy = is_probably_js_shell(html, text)

                    # Only store HTML if snapshot is enabled
                    stored_html: Optional[str] = None
                    max_html = settings.WEBSITE_MAX_HTML_CHARS if settings else 200_000
                    if settings and settings.PLAYWRIGHT_HTML_SNAPSHOT_ENABLED:
                        stored_html = trim_html(html, max_html)

                    duration_ms = int((time.monotonic() - start) * 1000)

                    logger.debug(
                        "[playwright_fetcher] url=%s status=%s text_len=%d js_heavy=%s duration_ms=%d",
                        url[:60], status_code, len(text), js_heavy, duration_ms,
                    )

                    return FetchResult(
                        url=url,
                        final_url=final_url,
                        status_code=status_code,
                        success=bool(text),
                        fetcher="playwright",
                        fallback_used=True,
                        html=stored_html,
                        text=text or None,
                        title=title,
                        meta_description=meta_desc,
                        text_length=len(text),
                        duration_ms=duration_ms,
                        metadata={
                            "detected_js_heavy": js_heavy,
                            "resources_blocked": True,
                        },
                    )

                finally:
                    # Always close page/context even if navigation fails
                    if page is not None:
                        try:
                            page.close()
                        except Exception:
                            pass
                    if context is not None:
                        try:
                            context.close()
                        except Exception:
                            pass
                    if browser is not None:
                        try:
                            browser.close()
                        except Exception:
                            pass

        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            err_str = str(exc).lower()

            if "timeout" in err_str:
                logger.debug("[playwright_fetcher] Timeout for url=%s", url[:60])
                return FetchResult.failure(url, "playwright", "playwright_timeout", duration_ms)

            logger.warning(
                "[playwright_fetcher] Unexpected error for url=%s: %s",
                url[:60], str(exc)[:200],
            )
            return FetchResult.failure(url, "playwright", f"unexpected:{type(exc).__name__}", duration_ms)
