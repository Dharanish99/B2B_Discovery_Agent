"""
Tavily Forum Provider (Phase 18 — Objective 9).

Uses the existing Tavily search client to find forum-style public discussions.
Enabled when FORUM_TAVILY_FALLBACK_ENABLED=true (default: True).

This is the safest fallback — no Apify token required.
Uses structured site: queries to target Reddit/Quora/forum discussions.

Examples:
  site:reddit.com "looking for website developer" "Coimbatore"
  site:quora.com "best CRM for clinic"
  "need packaging supplier" forum
  "recommend dental clinic marketing agency"

Privacy rules:
  - Only processes publicly indexed web search results.
  - No login, no cookies, no private data.
  - platform="tavily_forum".
  - source_type="forum_signal".
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Optional

from services.forum.providers.base_forum_provider import ForumProvider

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)

# ── Forum site prefixes for structured queries ────────────────────────────────
_FORUM_SITES = [
    "site:reddit.com",
    "site:quora.com",
    "forum",
]


class TavilyForumProvider(ForumProvider):
    platform      = "tavily_forum"
    provider_name = "tavily_forum_provider"

    def is_enabled(self) -> bool:
        try:
            from config.settings import get_settings
            s = get_settings()
            if not s.FORUM_SIGNALS_ENABLED:
                return False
            if not getattr(s, "FORUM_TAVILY_FALLBACK_ENABLED", True):
                return False
            if not getattr(s, "TAVILY_API_KEY", ""):
                return False
            return True
        except Exception:
            return False

    def supports(self, business_profile: dict) -> bool:
        return True

    def search(
        self,
        search_id: str,
        business_profile: dict,
        queries: list[str],
    ) -> "list[ForumSignalNormalized]":
        if not self.is_enabled():
            return self._skip_reason(
                "FORUM_TAVILY_FALLBACK_ENABLED=false or TAVILY_API_KEY missing"
            )

        if not queries:
            return self._skip_reason("no queries provided")

        try:
            from config.settings import get_settings
            from services.forum.forum_signal_normalizer import normalize_forum_signal

            s = get_settings()
            max_items     = getattr(s, "FORUM_MAX_ITEMS_PER_SOURCE", 25)
            store_payload = getattr(s, "FORUM_STORE_RAW_PAYLOAD", True)
            tavily_key    = s.TAVILY_API_KEY

            # Import Tavily client (uses existing discovery client)
            from services.discovery.tavily_client import TavilySearchClient
            client = TavilySearchClient(api_key=tavily_key)

            # Build forum-specific queries with site: prefixes
            forum_queries = _build_forum_queries(queries, max_queries=5)

            logger.info(
                "[tavily_forum] Running %d forum queries (max_items=%d)",
                len(forum_queries), max_items,
            )

            all_results: list[dict] = []
            start = time.monotonic()
            for q in forum_queries:
                try:
                    results = client.search(query=q, max_results=5)
                    all_results.extend(results or [])
                    if len(all_results) >= max_items:
                        break
                except Exception as qe:
                    logger.warning("[tavily_forum] Query failed: '%s': %s", q, qe)

            duration_ms = int((time.monotonic() - start) * 1000)
            logger.info(
                "[tavily_forum] Got %d Tavily results in %dms",
                len(all_results), duration_ms,
            )

            signals: list = []
            for item in all_results[:max_items]:
                normalized = _normalize_tavily_result(item)
                if not normalized:
                    continue
                if not store_payload:
                    normalized["raw_payload"] = {}
                signal = normalize_forum_signal(
                    raw=normalized,
                    search_id=search_id,
                    platform="tavily_forum",
                    business_profile=business_profile,
                    store_raw_payload=store_payload,
                )
                if signal:
                    signals.append(signal)

            logger.info("[tavily_forum] Normalized %d signals", len(signals))
            return signals

        except Exception as exc:
            return self._error_return(exc)


def _build_forum_queries(queries: list[str], max_queries: int = 5) -> list[str]:
    """
    Build forum-targeted queries by prefixing with site: patterns.
    Alternates between Reddit and Quora site: prefixes.
    """
    result: list[str] = []
    for i, q in enumerate(queries[:max_queries]):
        site = _FORUM_SITES[i % 2]  # Alternate reddit/quora
        result.append(f'{site} "{q}"')
    return result


def _normalize_tavily_result(item: dict) -> Optional[dict]:
    """
    Normalize a Tavily search result into a flat dict.
    Returns None if the result doesn't look like a discussion.
    """
    try:
        url     = item.get("url") or ""
        title   = item.get("title") or ""
        content = item.get("content") or item.get("snippet") or ""

        if not title and not content:
            return None

        # Only keep results that look like discussions
        url_lower = url.lower()
        content_lower = (title + " " + content).lower()
        is_discussion = (
            "reddit.com" in url_lower or
            "quora.com" in url_lower or
            "forum" in url_lower or
            any(kw in content_lower for kw in [
                "looking for", "need", "recommend", "best ", "suggest",
                "anyone know", "help with", "struggling with",
            ])
        )
        if not is_discussion:
            return None

        return {
            "platform":          "tavily_forum",
            "source_type":       "forum_signal",
            "thread_title":      title or None,
            "thread_url":        url or None,
            "post_url":          url or None,
            "posted_at":         None,
            "author_label":      None,
            "text_excerpt":      content[:500] or None,
            "text":              content or None,
            "location_mentioned": None,
            "industry_mentioned": None,
            "raw_payload":       item,
        }
    except Exception:
        return None
