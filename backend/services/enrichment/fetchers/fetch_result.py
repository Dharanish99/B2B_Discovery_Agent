"""
FetchResult — structured result from any fetcher (Phase 16).

Returned by StaticFetcher, PlaywrightFetcher, and FetchStrategyRouter.
Never raises on ordinary page failures — always returns a structured result.

Fields:
    url           : The URL that was requested.
    final_url     : The URL after redirects (may differ from url).
    status_code   : HTTP status code (None if fetcher didn't get an HTTP response).
    success       : True if content was retrieved and text was extracted.
    fetcher       : Which fetcher produced this result ("static" | "playwright" | "skipped").
    html          : Raw HTML (truncated to WEBSITE_MAX_HTML_CHARS). None by default.
    text          : Visible extracted text (cleaned, not raw HTML).
    title         : Page <title>.
    meta_description: <meta name="description"> value.
    text_length   : len(text) or 0.
    content_type  : Response Content-Type header value.
    duration_ms   : Wall-clock milliseconds for the fetch operation.
    error         : Short error category string (e.g. "timeout", "ssl_error").
    fallback_used : True when Playwright was used as the fallback.
    blocked_reason: Why the URL was skipped without fetching.
    metadata      : Arbitrary extras (e.g. detected_js_heavy, resources_blocked).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FetchResult:
    url: str
    final_url: Optional[str] = None
    status_code: Optional[int] = None
    success: bool = False
    fetcher: str = "static"           # "static" | "playwright" | "skipped"
    html: Optional[str] = None        # stored only if HTML_SNAPSHOT_ENABLED
    text: Optional[str] = None
    title: Optional[str] = None
    meta_description: Optional[str] = None
    text_length: int = 0
    content_type: Optional[str] = None
    duration_ms: int = 0
    error: Optional[str] = None
    fallback_used: bool = False
    blocked_reason: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    # ── Convenience ──────────────────────────────────────────────────────────

    @property
    def is_js_shell(self) -> bool:
        """True when the page was detected as a JavaScript app shell."""
        return bool(self.metadata.get("detected_js_heavy"))

    @classmethod
    def skipped(cls, url: str, reason: str) -> "FetchResult":
        """Factory for a skipped (not fetched) result."""
        return cls(url=url, fetcher="skipped", blocked_reason=reason)

    @classmethod
    def failure(cls, url: str, fetcher: str, error: str, duration_ms: int = 0) -> "FetchResult":
        """Factory for a failed fetch result."""
        return cls(url=url, fetcher=fetcher, success=False, error=error, duration_ms=duration_ms)

    def as_log_dict(self) -> dict:
        """Reduced dict for structured logging — never logs full html/text."""
        return {
            "url_domain": _domain_only(self.url),
            "fetcher": self.fetcher,
            "success": self.success,
            "status_code": self.status_code,
            "text_length": self.text_length,
            "fallback_used": self.fallback_used,
            "duration_ms": self.duration_ms,
            "error": self.error,
        }

    def as_evidence_dict(self) -> dict:
        """Safe dict for storing in enrichment_evidence — no HTML, no full text."""
        return {
            "url": self.url,
            "final_url": self.final_url,
            "fetcher": self.fetcher,
            "success": self.success,
            "status_code": self.status_code,
            "text_length": self.text_length,
            "title": self.title,
            "duration_ms": self.duration_ms,
            "fallback_used": self.fallback_used,
            "error": self.error,
            "metadata": self.metadata,
        }


def _domain_only(url: str) -> str:
    """Return just the domain part of a URL for safe logging."""
    try:
        from urllib.parse import urlparse
        return urlparse(url).netloc or url[:40]
    except Exception:
        return url[:40]
