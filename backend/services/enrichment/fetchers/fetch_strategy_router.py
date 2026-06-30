"""
Fetch Strategy Router — Phase 16 Browser Fetcher V2.

Main entry point for all website fetching during enrichment and discovery.

Decision logic:
  1. Validate and pre-check URL (blocked schemes, domains, paths).
  2. Try StaticFetcher (always first, always fast).
  3. Evaluate static result quality.
  4. If quality is good → return static result.
  5. If quality is poor AND Playwright is enabled → try PlaywrightFetcher.
  6. If Playwright succeeds and improves quality → return Playwright result.
  7. If Playwright fails or is disabled → return best static result with metadata.

Per-search circuit breaker:
  If Playwright fails > PLAYWRIGHT_CIRCUIT_BREAKER_THRESHOLD times in one search,
  Playwright is disabled for the rest of that search. Pass the same router instance
  per search to use this feature.

Usage:
    from services.enrichment.fetchers.fetch_strategy_router import FetchStrategyRouter

    router = FetchStrategyRouter(settings)                   # create once per search
    result = router.fetch(url, purpose="contact")            # call per page
    result = router.fetch(url, lead=lead_dict, purpose="homepage")
"""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlparse

from services.enrichment.fetchers.fetch_result import FetchResult
from services.enrichment.fetchers.html_text_extractor import is_probably_js_shell
from services.enrichment.fetchers.playwright_fetcher import PlaywrightFetcher
from services.enrichment.fetchers.static_fetcher import StaticFetcher

logger = logging.getLogger(__name__)

# Paths that should never be fetched with a JS-heavy browser
# (login walls, checkouts, admin panels)
_SKIP_PLAYWRIGHT_PATHS = frozenset([
    "/login", "/signin", "/sign-in", "/signup", "/sign-up",
    "/register", "/cart", "/checkout", "/admin", "/wp-admin",
    "/wp-login", "/account", "/my-account", "/dashboard",
])

# Domains that should never use Playwright
_SKIP_PLAYWRIGHT_DOMAINS = frozenset([
    "linkedin.com", "facebook.com", "twitter.com", "x.com",
    "instagram.com", "tiktok.com", "pinterest.com",
    "indiamart.com", "justdial.com", "google.com",
])

# Default circuit breaker threshold
_PLAYWRIGHT_FAIL_THRESHOLD = 5


class FetchStrategyRouter:
    """
    Routes website fetch requests between StaticFetcher and PlaywrightFetcher.

    One instance per search. Tracks Playwright failure count for circuit breaking.
    """

    def __init__(self, settings=None):
        self._settings = settings
        self._static = StaticFetcher(
            timeout=getattr(settings, "WEBSITE_FETCH_TIMEOUT_SECONDS", 8),
            max_html_chars=getattr(settings, "WEBSITE_MAX_HTML_CHARS", 200_000),
        )
        self._playwright = PlaywrightFetcher(settings=settings)
        self._playwright_failures = 0       # per-search counter
        self._playwright_circuit_open = False  # True when circuit breaker trips

    # ── Public API ────────────────────────────────────────────────────────────

    def fetch(
        self,
        url: str,
        lead: Optional[dict] = None,
        purpose: str = "general",
    ) -> FetchResult:
        """
        Fetch a URL using the best available strategy.

        Args:
            url:     The URL to fetch.
            lead:    Optional lead dict (used to assess priority).
            purpose: Hint for the page type — "homepage" | "contact" | "about" |
                     "services" | "discovery" | "general".

        Returns:
            FetchResult with fetcher="static", "playwright", or "skipped".
        """
        search_id = str(lead.get("search_id")) if isinstance(lead, dict) and lead.get("search_id") else None
        trace = None
        if search_id:
            try:
                from services.observability.search_trace_service import get_search_trace_service
                trace = get_search_trace_service()
            except Exception:
                trace = None
        if not url:
            return FetchResult.skipped("", "empty_url")

        # ── Step 1: Static fetch (always first) ────────────────────────────
        static_result = self._static.fetch(url)

        # If the URL was already skipped/blocked at the static level, propagate
        if static_result.fetcher == "skipped":
            return static_result

        # ── Step 2: Evaluate static quality ───────────────────────────────
        if self._is_quality_good(static_result, purpose, lead):
            logger.debug(
                "[fetch_router] Static result sufficient: url=%s text_len=%d",
                url[:60], static_result.text_length,
            )
            if trace:
                trace.record_event(
                    search_id=search_id,
                    stage="playwright_fetch",
                    event_type="skipped",
                    status="skipped",
                    severity="debug",
                    message="Playwright fallback skipped because static fetch was sufficient.",
                    metadata={"purpose": purpose, "text_length": static_result.text_length},
                )
            return static_result

        # ── Step 3: Decide whether to use Playwright ───────────────────────
        if not self._should_use_playwright(url, lead, purpose, static_result):
            static_result.metadata["fallback_not_available"] = True
            if trace:
                trace.record_event(
                    search_id=search_id,
                    stage="playwright_fetch",
                    event_type="skipped",
                    status="skipped",
                    severity="info",
                    message="Playwright fallback skipped.",
                    metadata={
                        "purpose": purpose,
                        "playwright_enabled": getattr(self._settings, "PLAYWRIGHT_FETCHER_ENABLED", False),
                        "circuit_open": self._playwright_circuit_open,
                        "static_text_length": static_result.text_length,
                    },
                )
            return static_result

        # ── Step 4: Playwright fallback ────────────────────────────────────
        logger.info(
            "[fetch_router] Static result poor (text_len=%d, js_heavy=%s) — trying Playwright: url=%s",
            static_result.text_length,
            static_result.metadata.get("detected_js_heavy"),
            url[:60],
        )

        playwright_result = self._playwright.fetch(url)
        playwright_result.fallback_used = True
        if trace:
            trace.record_event(
                search_id=search_id,
                stage="playwright_fetch",
                event_type="fallback",
                status="completed" if playwright_result.success else "failed",
                severity="info" if playwright_result.success else "warning",
                message="Playwright fallback attempted.",
                metadata={
                    "purpose": purpose,
                    "static_text_length": static_result.text_length,
                    "playwright_text_length": playwright_result.text_length,
                    "error": playwright_result.error,
                },
            )

        # Circuit breaker: count Playwright failures
        if not playwright_result.success:
            self._playwright_failures += 1
            if self._playwright_failures >= _PLAYWRIGHT_FAIL_THRESHOLD:
                logger.warning(
                    "[fetch_router] Playwright circuit breaker tripped after %d failures for this search. "
                    "Disabling Playwright for remaining leads.",
                    self._playwright_failures,
                )
                self._playwright_circuit_open = True
                if trace:
                    trace.record_warning(
                        search_id,
                        "playwright_fetch",
                        "Playwright circuit breaker activated.",
                        metadata={"failure_count": self._playwright_failures},
                    )

            # Playwright failed — return the better of static or playwright
            playwright_result.metadata["static_fallback_used"] = True
            if static_result.success and static_result.text_length > 0:
                logger.debug(
                    "[fetch_router] Playwright failed (%s) — returning static result: url=%s",
                    playwright_result.error, url[:60],
                )
                static_result.metadata["playwright_failed"] = playwright_result.error
                return static_result

            return playwright_result

        # Playwright succeeded — check if it actually improved quality
        if playwright_result.text_length > static_result.text_length:
            logger.info(
                "[fetch_router] Playwright improved quality: static=%d playwright=%d url=%s",
                static_result.text_length, playwright_result.text_length, url[:60],
            )
            return playwright_result

        # Playwright succeeded but didn't improve — return static (it's cheaper)
        logger.debug(
            "[fetch_router] Playwright did not improve quality: static=%d playwright=%d — using static",
            static_result.text_length, playwright_result.text_length,
        )
        static_result.metadata["playwright_attempted"] = True
        return static_result

    # ── Private helpers ───────────────────────────────────────────────────────

    def _is_quality_good(
        self, result: FetchResult, purpose: str, lead: Optional[dict]
    ) -> bool:
        """
        Determine if a static fetch result is good enough to skip Playwright.

        Returns False (i.e., quality is poor) if:
        - The fetch failed entirely
        - Text is too short (< threshold)
        - The page was detected as a JS shell
        - Purpose is contact/about/services and text is sparse
        """
        settings = self._settings
        min_text = getattr(settings, "PLAYWRIGHT_MIN_TEXT_LENGTH", 300)

        if not result.success:
            return False

        if result.text_length < min_text:
            return False

        if result.is_js_shell:
            return False

        # For contact/about/services pages with very sparse content, also try Playwright
        if purpose in ("contact", "about", "services") and result.text_length < min_text * 1.5:
            return False

        return True

    def _should_use_playwright(
        self,
        url: str,
        lead: Optional[dict],
        purpose: str,
        static_result: FetchResult,
    ) -> bool:
        """
        Decide whether Playwright should be attempted for this URL.

        Returns False if:
        - PLAYWRIGHT_FETCHER_ENABLED=false in settings
        - Circuit breaker is open
        - URL is a known social/blocked domain
        - URL path is a login/admin page
        - Lead is low priority AND PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true
        - URL was already fully blocked (skipped at static level)
        """
        settings = self._settings

        # Master switch
        if not getattr(settings, "PLAYWRIGHT_FETCHER_ENABLED", False):
            return False

        # Circuit breaker
        if self._playwright_circuit_open:
            return False

        # Blocked domain check
        try:
            netloc = urlparse(url).netloc.lower().lstrip("www.")
            for domain in _SKIP_PLAYWRIGHT_DOMAINS:
                if netloc == domain or netloc.endswith("." + domain):
                    return False
        except Exception:
            pass

        # Blocked path check
        try:
            path = urlparse(url).path.rstrip("/").lower()
            for blocked in _SKIP_PLAYWRIGHT_PATHS:
                if path == blocked or path.startswith(blocked + "/"):
                    return False
        except Exception:
            pass

        # Priority filter
        if getattr(settings, "PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS", True):
            if lead and not self._is_priority_lead(lead):
                logger.debug(
                    "[fetch_router] Skipping Playwright — not a priority lead and PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true"
                )
                return False

        return True

    @staticmethod
    def _is_priority_lead(lead: dict) -> bool:
        """
        True if this lead is considered high priority for Playwright fallback.

        Priority criteria:
        - fit_score > 60, OR
        - phone is missing, OR
        - email is missing, OR
        - label is "hot" or "warm"
        """
        fit_score = lead.get("fit_score") or 0
        phone = lead.get("phone") or ""
        email = lead.get("email") or ""
        label = (lead.get("label") or "").lower()

        if fit_score > 60:
            return True
        if not phone or not email:
            return True
        if label in ("hot", "warm"):
            return True
        return False
