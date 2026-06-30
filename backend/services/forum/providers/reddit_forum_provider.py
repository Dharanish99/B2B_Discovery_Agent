"""
Reddit Forum Provider (Phase 18 — Objective 3).

Uses ApifyClientWrapper (from Phase 12/13) to run the Reddit scraper actor.
Primary:  automation-lab/reddit-scraper
Backup:   trudax/reddit-scraper

Enabled only when:
  FORUM_SIGNALS_ENABLED=true AND FORUM_REDDIT_ENABLED=true
  AND APIFY_ENABLED=true AND APIFY_TOKEN is set.

Privacy rules:
  - Never scrapes private subreddits.
  - Does not log raw text at INFO level.
  - author_label is masked by adapter.

Input modes:
  search_queries   → {searchQueries: [...], maxItems: N}
  subreddit_search → {subreddit: "...", searchQuery: "...", maxItems: N}
  start_urls       → {startUrls: [{url: "..."}], maxItems: N}
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from services.forum.providers.base_forum_provider import ForumProvider

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)


class RedditForumProvider(ForumProvider):
    platform      = "reddit"
    provider_name = "reddit_forum_provider"

    def is_enabled(self) -> bool:
        try:
            from config.settings import get_settings
            s = get_settings()
            if not s.FORUM_SIGNALS_ENABLED:
                return False
            if not s.FORUM_REDDIT_ENABLED:
                return False
            if not getattr(s, "APIFY_ENABLED", False):
                return False
            if not getattr(s, "APIFY_TOKEN", ""):
                return False
            return True
        except Exception:
            return False

    def supports(self, business_profile: dict) -> bool:
        return True  # Reddit is useful for all profile types

    def search(
        self,
        search_id: str,
        business_profile: dict,
        queries: list[str],
    ) -> "list[ForumSignalNormalized]":
        if not self.is_enabled():
            return self._skip_reason("FORUM_REDDIT_ENABLED=false or prerequisites missing")

        if not queries:
            return self._skip_reason("no queries provided")

        try:
            from config.settings import get_settings
            from services.discovery.providers.apify_provider import ApifyClientWrapper
            from services.forum.adapters.reddit_actor_adapter import normalize_reddit_item
            from services.forum.forum_signal_normalizer import normalize_forum_signal

            s = get_settings()
            client = ApifyClientWrapper(
                token=s.APIFY_TOKEN,
                timeout_seconds=getattr(s, "APIFY_DEFAULT_TIMEOUT_SECONDS", 180),
                max_retries=getattr(s, "APIFY_MAX_ACTOR_RETRIES", 2),
            )
            if not client.is_ready():
                return self._skip_reason("Apify client not ready (apify-client not installed?)")

            max_items    = getattr(s, "FORUM_MAX_ITEMS_PER_SOURCE", 25)
            actor_id     = getattr(s, "APIFY_REDDIT_ACTOR_ID", "automation-lab/reddit-scraper")
            input_mode   = getattr(s, "FORUM_REDDIT_INPUT_MODE", "search_queries")
            store_payload = getattr(s, "FORUM_STORE_RAW_PAYLOAD", True)

            actor_input = _build_reddit_input(queries, max_items, input_mode)

            logger.info(
                "[reddit_provider] Running actor=%s mode=%s queries=%d max_items=%d",
                actor_id, input_mode, len(queries), max_items,
            )
            start = time.monotonic()
            run = client.run_actor(actor_id, actor_input)

            if not run:
                logger.warning("[reddit_provider] Actor run failed — trying backup actor")
                backup_id = getattr(s, "APIFY_REDDIT_BACKUP_ACTOR_ID", "trudax/reddit-scraper")
                run = client.run_actor(backup_id, actor_input)

            if not run:
                return self._skip_reason("Both Reddit actors failed to start")

            raw_items = client.get_dataset_items(run) or []
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.info(
                "[reddit_provider] Fetched %d raw items in %dms",
                len(raw_items), duration_ms,
            )

            signals: list = []
            for item in raw_items[:max_items]:
                normalized = normalize_reddit_item(item)
                if not normalized:
                    continue
                if not store_payload:
                    normalized["raw_payload"] = {}
                signal = normalize_forum_signal(
                    raw=normalized,
                    search_id=search_id,
                    platform="reddit",
                    business_profile=business_profile,
                    store_raw_payload=store_payload,
                )
                if signal:
                    signals.append(signal)

            logger.info("[reddit_provider] Normalized %d signals", len(signals))
            return signals

        except Exception as exc:
            return self._error_return(exc)


def _build_reddit_input(queries: list[str], max_items: int, mode: str) -> dict:
    """Build Apify actor input based on input mode."""
    if mode == "start_urls":
        urls = [{"url": f"https://www.reddit.com/search/?q={q}&type=link"} for q in queries]
        return {"startUrls": urls, "maxItems": max_items}
    elif mode == "subreddit_search":
        # Use first query as subreddit search
        return {
            "searchQuery": queries[0] if queries else "",
            "maxItems":    max_items,
        }
    else:
        # Default: search_queries mode
        return {
            "searchQueries": queries,
            "maxItems":      max_items,
        }
