"""
Website content fetcher using requests + BeautifulSoup (DISC-004).

Provides fetch_website_content() — the primary fetch path.
Returns cleaned readable text (max 3000 chars) or None on any failure.
Never raises — all exceptions are caught and logged.

Selenium fallback is in selenium_fetcher.py and is called only when this
function returns None/empty.
"""

import logging
import re
from typing import Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_USER_AGENT = "Mozilla/5.0 (compatible; LeadScopeBot/1.0; +https://leadscope.ai/bot)"
_MAX_TEXT_CHARS = 3000
_FETCH_TIMEOUT = 8  # seconds (connect + read combined)

# Same blocklist as Tavily client — must stay in sync
_BLOCKED_DOMAINS = frozenset([
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "indiamart.com",
    "justdial.com",
    "naukri.com",
    "indeed.com",
    "glassdoor.com",
    "shine.com",
    "monster.com",
    "sulekha.com",
    "yellowpages.in",
    # Google Maps place URLs — not real business websites, Selenium cannot scrape them
    "google.com",
    "maps.google.com",
    "maps.app.goo.gl",
    "goo.gl",
])

_BLOCKED_EXTENSIONS = frozenset([
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".zip", ".ppt", ".pptx", ".csv", ".txt",
])


def _should_skip(url: str) -> bool:
    """Return True if the URL should be skipped without fetching."""
    if not url or not url.startswith(("http://", "https://")):
        return True
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower().lstrip("www.")
        for blocked in _BLOCKED_DOMAINS:
            if domain == blocked or domain.endswith("." + blocked):
                return True
        path = parsed.path.lower()
        for ext in _BLOCKED_EXTENSIONS:
            if path.endswith(ext):
                return True
    except Exception:
        return True
    return False


def _extract_text(html: str) -> str:
    """
    Parse HTML and return cleaned readable text.
    Removes scripts, styles, nav, footer, header.
    Prefers <main>, <article>, <section> over full body.
    """
    soup = BeautifulSoup(html, "lxml")

    # Strip noise tags
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
        tag.decompose()

    # Prefer content containers
    text = ""
    for selector in ["main", "article", "section", "[class*='content']", "[class*='body']"]:
        target = soup.select_one(selector)
        if target:
            text = target.get_text(separator=" ", strip=True)
            break

    if not text:
        body = soup.find("body")
        text = body.get_text(separator=" ", strip=True) if body else soup.get_text(separator=" ", strip=True)

    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text[:_MAX_TEXT_CHARS]


def fetch_website_content(url: Optional[str], timeout: int = _FETCH_TIMEOUT) -> Optional[str]:
    """
    Fetch a public page and return cleaned readable text (max 3000 chars).

    Returns None if:
    - URL is None/empty/non-HTTP
    - URL is in the blocked domain list
    - URL ends with a binary file extension
    - Content-Type is not text/html
    - Any network error occurs
    - Page is empty after cleaning

    Never raises — all exceptions are caught.
    """
    if not url or _should_skip(url):
        logger.debug("[fetcher] Skipping URL (blocked or invalid): %s", url)
        return None

    try:
        resp = requests.get(
            url,
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )

        # Skip non-HTML responses
        content_type = resp.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type:
            logger.debug("[fetcher] Non-HTML content-type=%r for url=%s", content_type, url)
            return None

        # Skip non-200 that might be auth walls
        if resp.status_code in (401, 403):
            logger.debug("[fetcher] Auth wall HTTP %d: %s", resp.status_code, url)
            return None

        if resp.status_code != 200:
            logger.debug("[fetcher] HTTP %d for url=%s", resp.status_code, url)
            return None

        text = _extract_text(resp.text)
        if not text:
            logger.debug("[fetcher] Empty text after cleaning for url=%s", url)
            return None

        logger.debug("[fetcher] Fetched %d chars from %s", len(text), url)
        return text

    except requests.exceptions.Timeout:
        logger.debug("[fetcher] Timeout fetching url=%s", url)
        return None
    except requests.exceptions.TooManyRedirects:
        logger.debug("[fetcher] Too many redirects for url=%s", url)
        return None
    except requests.exceptions.SSLError:
        logger.debug("[fetcher] SSL error for url=%s", url)
        return None
    except Exception as exc:
        logger.debug("[fetcher] Unexpected error for url=%s: %s", url, exc)
        return None
