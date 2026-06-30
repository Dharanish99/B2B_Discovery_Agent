"""
Selenium headless Chrome fallback fetcher (DISC-005).

DEPRECATED — Phase 16.
===========================
This module is no longer called in the default runtime path.
The FetchStrategyRouter in services/enrichment/fetchers/ now handles
all dynamic fetching using Playwright as the fallback.

Selenium is disabled by SELENIUM_FETCHER_ENABLED=false (the default).
This file is kept temporarily for reference and backward compatibility.
It will be removed in a future phase once all references are confirmed clean.

To re-enable Selenium (not recommended):
  Set SELENIUM_FETCHER_ENABLED=true in .env
  AND DYNAMIC_FETCHER_PROVIDER=selenium

Activated ONLY when fetch_website_content() returns None or empty and the
URL passes the skip-list check. Do not call for every URL — Selenium is
expensive and slow.

Hard timeouts enforced:
  Page load: SELENIUM_PAGE_LOAD_TIMEOUT = 15 seconds
  Script:    SELENIUM_SCRIPT_TIMEOUT    = 10 seconds
"""

import logging
import re
import time
from typing import Optional

from services.discovery.website_fetcher import _should_skip, _MAX_TEXT_CHARS

logger = logging.getLogger(__name__)


def _clean_page_source(html: str) -> str:
    """Same cleaning pipeline as website_fetcher for consistency."""
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
            tag.decompose()
        text = ""
        for selector in ["main", "article", "section"]:
            target = soup.select_one(selector)
            if target:
                text = target.get_text(separator=" ", strip=True)
                break
        if not text:
            body = soup.find("body")
            text = body.get_text(separator=" ", strip=True) if body else soup.get_text(separator=" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:_MAX_TEXT_CHARS]
    except Exception as exc:
        logger.debug("[selenium_fetcher] HTML parse error: %s", exc)
        return ""


def fetch_with_selenium(url: Optional[str]) -> Optional[str]:
    """
    Headless Chrome fallback for JS-rendered pages.

    DEPRECATED (Phase 16) — Use FetchStrategyRouter instead.

    Returns cleaned text (max 3000 chars) or None. Never raises.

    This function now checks SELENIUM_FETCHER_ENABLED and returns None
    immediately when disabled (the default). This preserves the call signature
    for any remaining references without performing expensive Chrome startup.
    """
    # ── Phase 16 Deprecation Guard ────────────────────────────────────────────
    try:
        from config.settings import get_settings
        s = get_settings()
        if not getattr(s, "SELENIUM_FETCHER_ENABLED", False):
            logger.debug(
                "[selenium_fetcher] DISABLED (SELENIUM_FETCHER_ENABLED=false). "
                "Use FetchStrategyRouter for dynamic fetching."
            )
            return None
    except Exception:
        # If settings cannot be loaded, default to disabled for safety
        logger.debug("[selenium_fetcher] Settings unavailable — defaulting to disabled.")
        return None
    # ─────────────────────────────────────────────────────────────────────────

    if not url or _should_skip(url):
        return None

    driver = None
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options

        options = Options()
        options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1280,800")
        options.add_argument(
            "--user-agent=Mozilla/5.0 (compatible; LeadScopeBot/1.0; +https://leadscope.ai/bot)"
        )

        # Read timeouts from settings (with safe fallback if settings unavailable)
        try:
            from config.settings import get_settings
            s = get_settings()
            page_timeout = s.SELENIUM_PAGE_LOAD_TIMEOUT
            script_timeout = s.SELENIUM_SCRIPT_TIMEOUT
        except Exception:
            page_timeout = 15
            script_timeout = 10

        # selenium-manager (built-in since Selenium 4.6) auto-downloads the correct
        # ChromeDriver for the installed Chrome. No Service() or webdriver-manager needed.
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(page_timeout)
        driver.set_script_timeout(script_timeout)

        logger.debug("[selenium_fetcher] Fetching url=%s", url)
        driver.get(url)

        # Brief pause for JS to settle
        time.sleep(2)

        html = driver.page_source
        text = _clean_page_source(html)

        if not text:
            logger.debug("[selenium_fetcher] Empty after cleaning: %s", url)
            return None

        logger.debug("[selenium_fetcher] Got %d chars from %s", len(text), url)
        return text

    except Exception as exc:
        logger.warning("[selenium_fetcher] Failed for url=%s: %s", url, str(exc)[:200])
        return None
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception as quit_exc:
                logger.debug("[selenium_fetcher] driver.quit() failed: %s", quit_exc)

