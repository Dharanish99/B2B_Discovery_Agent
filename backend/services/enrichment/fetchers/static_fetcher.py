"""
Static Fetcher — Phase 16 Browser Fetcher V2.

First-attempt HTTP fetcher using the `requests` library.
Fast, low-cost, no browser overhead.

Returns a FetchResult on every call — never raises.

Blocked:
  - Unsupported URL schemes (file:, ftp:, mailto:, tel:, javascript:, data:)
  - Binary content types (PDF, images, video, audio, zip)
  - Blocked domains (social media, maps, directories)
  - URLs with blocked extensions (.pdf, .zip, etc.)

Respects WEBSITE_FETCH_TIMEOUT_SECONDS from settings.
"""

from __future__ import annotations

import logging
import time
from typing import Optional
from urllib.parse import urlparse

import requests

from services.enrichment.fetchers.fetch_result import FetchResult
from services.enrichment.fetchers.html_text_extractor import (
    extract_meta_description,
    extract_title,
    extract_visible_text,
    is_probably_js_shell,
    trim_html,
)

logger = logging.getLogger(__name__)

_USER_AGENT = "Mozilla/5.0 (compatible; LeadScopeBot/1.0; +https://leadscope.ai/bot)"
_DEFAULT_TIMEOUT = 8
_DEFAULT_MAX_HTML = 200_000

_UNSUPPORTED_SCHEMES = frozenset(["file", "ftp", "mailto", "tel", "javascript", "data"])

_BLOCKED_CONTENT_TYPES = frozenset([
    "application/pdf",
    "image/",
    "video/",
    "audio/",
    "application/zip",
    "application/octet-stream",
    "application/x-msdownload",
])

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
    "google.com",
    "maps.google.com",
    "maps.app.goo.gl",
    "goo.gl",
])

_BLOCKED_EXTENSIONS = frozenset([
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".zip", ".ppt", ".pptx", ".csv",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
    ".mp4", ".avi", ".mov", ".mp3", ".wav",
])

_BLOCKED_PATHS = frozenset([
    "/login", "/signin", "/sign-in", "/signup", "/sign-up",
    "/register", "/cart", "/checkout", "/admin", "/wp-admin",
    "/wp-login", "/account", "/my-account",
])


def _is_blocked_domain(url: str) -> Optional[str]:
    """Return block reason string if domain should not be fetched, else None."""
    try:
        parsed = urlparse(url)
        netloc = parsed.netloc.lower().lstrip("www.")
        for blocked in _BLOCKED_DOMAINS:
            if netloc == blocked or netloc.endswith("." + blocked):
                return f"blocked_domain:{blocked}"
        return None
    except Exception:
        return "invalid_url"


def _is_blocked_scheme(url: str) -> Optional[str]:
    """Return block reason if URL scheme is not http/https."""
    try:
        scheme = urlparse(url).scheme.lower()
        if scheme in _UNSUPPORTED_SCHEMES:
            return f"unsupported_scheme:{scheme}"
        if scheme not in ("http", "https"):
            return f"unsupported_scheme:{scheme}"
        return None
    except Exception:
        return "invalid_url"


def _is_blocked_path(url: str) -> Optional[str]:
    """Return block reason if URL path suggests a login/admin/checkout page."""
    try:
        path = urlparse(url).path.rstrip("/").lower()
        for blocked in _BLOCKED_PATHS:
            if path == blocked or path.startswith(blocked + "/"):
                return f"blocked_path:{blocked}"
        return None
    except Exception:
        return None


def _is_blocked_extension(url: str) -> Optional[str]:
    """Return block reason if URL ends with a binary file extension."""
    try:
        path = urlparse(url).path.lower()
        for ext in _BLOCKED_EXTENSIONS:
            if path.endswith(ext):
                return f"blocked_extension:{ext}"
        return None
    except Exception:
        return None


def _is_blocked_content_type(content_type: str) -> Optional[str]:
    """Return block reason if the response Content-Type is binary."""
    ct = content_type.lower()
    for blocked in _BLOCKED_CONTENT_TYPES:
        if ct.startswith(blocked):
            return f"blocked_content_type:{blocked}"
    return None


class StaticFetcher:
    """
    HTTP fetcher using requests.

    Returns FetchResult on all paths — never raises.
    """

    def __init__(self, timeout: int = _DEFAULT_TIMEOUT, max_html_chars: int = _DEFAULT_MAX_HTML):
        self.timeout = timeout
        self.max_html_chars = max_html_chars

    def fetch(self, url: str) -> FetchResult:
        """
        Fetch a URL using plain HTTP requests.

        Returns:
            FetchResult with success=True if content was retrieved.
            FetchResult with success=False (and error set) on any failure.
            FetchResult with fetcher="skipped" if the URL is blocked.
        """
        if not url:
            return FetchResult.skipped(url or "", "empty_url")

        # ── URL validation ─────────────────────────────────────────────────
        scheme_block = _is_blocked_scheme(url)
        if scheme_block:
            logger.debug("[static_fetcher] Skipping %s: %s", url[:60], scheme_block)
            return FetchResult.skipped(url, scheme_block)

        domain_block = _is_blocked_domain(url)
        if domain_block:
            logger.debug("[static_fetcher] Skipping %s: %s", url[:60], domain_block)
            return FetchResult.skipped(url, domain_block)

        ext_block = _is_blocked_extension(url)
        if ext_block:
            logger.debug("[static_fetcher] Skipping %s: %s", url[:60], ext_block)
            return FetchResult.skipped(url, ext_block)

        # ── Fetch ──────────────────────────────────────────────────────────
        start = time.monotonic()
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": _USER_AGENT},
                timeout=self.timeout,
                allow_redirects=True,
                stream=False,
            )
            duration_ms = int((time.monotonic() - start) * 1000)

            # Check content type before reading body
            content_type = resp.headers.get("Content-Type", "")
            ct_block = _is_blocked_content_type(content_type)
            if ct_block:
                logger.debug("[static_fetcher] Blocked content-type for %s: %s", url[:60], ct_block)
                return FetchResult(
                    url=url,
                    final_url=str(resp.url),
                    status_code=resp.status_code,
                    fetcher="static",
                    content_type=content_type,
                    duration_ms=duration_ms,
                    blocked_reason=ct_block,
                )

            # Handle auth walls as skipped
            if resp.status_code in (401, 403):
                return FetchResult(
                    url=url,
                    final_url=str(resp.url),
                    status_code=resp.status_code,
                    fetcher="static",
                    content_type=content_type,
                    duration_ms=duration_ms,
                    blocked_reason=f"auth_wall:{resp.status_code}",
                )

            if resp.status_code != 200:
                return FetchResult.failure(
                    url=url,
                    fetcher="static",
                    error=f"http_{resp.status_code}",
                    duration_ms=duration_ms,
                )

            html = resp.text
            final_url = str(resp.url)

            # Limit HTML size
            stored_html = trim_html(html, self.max_html_chars)

            # Extract content
            text = extract_visible_text(html)
            title = extract_title(html)
            meta_desc = extract_meta_description(html)
            js_heavy = is_probably_js_shell(html, text)

            logger.debug(
                "[static_fetcher] url=%s status=%d text_len=%d js_heavy=%s duration_ms=%d",
                url[:60], resp.status_code, len(text), js_heavy, duration_ms,
            )

            return FetchResult(
                url=url,
                final_url=final_url,
                status_code=resp.status_code,
                success=bool(text),
                fetcher="static",
                html=stored_html,
                text=text or None,
                title=title,
                meta_description=meta_desc,
                text_length=len(text),
                content_type=content_type,
                duration_ms=duration_ms,
                metadata={"detected_js_heavy": js_heavy},
            )

        except requests.exceptions.Timeout:
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.debug("[static_fetcher] Timeout for url=%s", url[:60])
            return FetchResult.failure(url, "static", "timeout", duration_ms)

        except requests.exceptions.TooManyRedirects:
            duration_ms = int((time.monotonic() - start) * 1000)
            return FetchResult.failure(url, "static", "too_many_redirects", duration_ms)

        except requests.exceptions.SSLError:
            duration_ms = int((time.monotonic() - start) * 1000)
            return FetchResult.failure(url, "static", "ssl_error", duration_ms)

        except requests.exceptions.ConnectionError:
            duration_ms = int((time.monotonic() - start) * 1000)
            return FetchResult.failure(url, "static", "connection_error", duration_ms)

        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.debug("[static_fetcher] Unexpected error for url=%s: %s", url[:60], str(exc)[:100])
            return FetchResult.failure(url, "static", f"unexpected:{type(exc).__name__}", duration_ms)
