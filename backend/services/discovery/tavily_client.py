"""
Tavily Search API client (DISC-003).

Implements search_tavily() which calls the Tavily Search API for a query
and returns a filtered list of RawLeadCandidate objects.

URL filtering is enforced at this layer — blocked domains (LinkedIn, job boards,
social platforms) are silently skipped before candidates are returned.
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

import requests

from config.settings import Settings
from schemas.raw_lead_schemas import ConfidenceLevel, RawLeadCandidate, SourceType
from services.discovery.exceptions import DiscoveryAuthError, DiscoveryRateLimitError

logger = logging.getLogger(__name__)

_TAVILY_SEARCH_URL = "https://api.tavily.com/search"
_REQUEST_TIMEOUT = 10  # seconds

# ── Blocked domains (enforced AC-4) ──────────────────────────────────────────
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
])

# ── File extensions to skip ───────────────────────────────────────────────────
_BLOCKED_EXTENSIONS = frozenset([".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".ppt", ".pptx"])


def _is_blocked_url(url: str) -> bool:
    """Return True if the URL should be skipped (blocked domain or extension)."""
    if not url or not url.startswith(("http://", "https://")):
        return True
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        # Strip www. prefix for matching
        if domain.startswith("www."):
            domain = domain[4:]
        # Block by domain
        for blocked in _BLOCKED_DOMAINS:
            if domain == blocked or domain.endswith("." + blocked):
                return True
        # Block by extension
        path = parsed.path.lower()
        for ext in _BLOCKED_EXTENSIONS:
            if path.endswith(ext):
                return True
    except Exception:
        return True
    return False


def search_tavily(
    query: str,
    settings: Settings,
    max_results: Optional[int] = None,
) -> list[RawLeadCandidate]:
    """
    Call Tavily Search API and return filtered RawLeadCandidate list.

    Raises DiscoveryAuthError on HTTP 401, DiscoveryRateLimitError on HTTP 429.
    All other errors return an empty list (partial failure tolerance).
    """
    api_key = settings.TAVILY_API_KEY
    if not api_key:
        logger.warning("[tavily] TAVILY_API_KEY is empty — skipping source")
        raise DiscoveryAuthError("TAVILY_API_KEY is not configured.")

    cap = max_results or settings.TAVILY_MAX_RESULTS_PER_QUERY

    try:
        resp = requests.post(
            _TAVILY_SEARCH_URL,
            json={
                "api_key": api_key,
                "query": query,
                "search_depth": "basic",
                "max_results": cap,
                "include_answer": False,
                "include_raw_content": False,
            },
            timeout=_REQUEST_TIMEOUT,
        )
    except requests.exceptions.Timeout:
        logger.warning("[tavily] Request timed out for query=%r", query)
        return []
    except requests.exceptions.RequestException as exc:
        logger.warning("[tavily] Network error for query=%r: %s", query, exc)
        return []

    if resp.status_code == 401:
        raise DiscoveryAuthError("Tavily: HTTP 401 — TAVILY_API_KEY is invalid.")
    if resp.status_code == 429:
        raise DiscoveryRateLimitError("Tavily: HTTP 429 — rate limit hit.")
    if resp.status_code >= 500:
        logger.warning("[tavily] HTTP %d for query=%r", resp.status_code, query)
        return []
    if resp.status_code != 200:
        logger.warning("[tavily] Unexpected HTTP %d for query=%r", resp.status_code, query)
        return []

    body = resp.json()
    results = body.get("results", [])

    candidates: list[RawLeadCandidate] = []
    for result in results:
        url = result.get("url", "")

        if _is_blocked_url(url):
            logger.debug("[tavily] Skipping blocked URL: %s", url)
            continue

        score = result.get("score", 0.0)
        confidence = ConfidenceLevel.MEDIUM if score > 0.7 else ConfidenceLevel.LOW

        title = result.get("title") or None
        snippet = result.get("content") or None

        candidate = RawLeadCandidate(
            source_type=SourceType.TAVILY,
            source_url=url,
            search_query_used=query,
            date_found=datetime.now(timezone.utc),
            api_name=title,
            api_website=url,
            confidence_level=confidence,
            raw_data_json={
                "tavily_result": result,
                "snippet": snippet,
            },
        )
        candidates.append(candidate)

    logger.info("[tavily] query=%r → %d candidates (%d blocked)", query, len(candidates), len(results) - len(candidates))
    return candidates
