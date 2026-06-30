"""
Discourse Forum Provider (Phase 18 — Objective 5).

Uses ApifyClientWrapper to run the Discourse scraper actor.
Actor: automation-lab/discourse-scraper

Use cases:
  - Developer/SaaS community forums
  - Open-source product pain points
  - Technical B2B discussions
  - Public support communities

Enabled only when:
  FORUM_SIGNALS_ENABLED=true AND FORUM_DISCOURSE_ENABLED=true
  AND APIFY_ENABLED=true AND APIFY_TOKEN is set
  AND FORUM_DISCOURSE_START_URLS is non-empty.

Privacy rules:
  - Only scrapes public Discourse forums.
  - Does not attempt login.
  - Does not store private forum content.
"""

from __future__ import annotations

import json
import logging
import time
from typing import TYPE_CHECKING

from services.forum.providers.base_forum_provider import ForumProvider

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)


class DiscourseForumProvider(ForumProvider):
    platform      = "discourse"
    provider_name = "discourse_forum_provider"

    def is_enabled(self) -> bool:
        try:
            from config.settings import get_settings
            s = get_settings()
            if not s.FORUM_SIGNALS_ENABLED:
                return False
            if not s.FORUM_DISCOURSE_ENABLED:
                return False
            if not getattr(s, "APIFY_ENABLED", False):
                return False
            if not getattr(s, "APIFY_TOKEN", ""):
                return False
            # Also require at least one configured start URL
            start_urls = _load_start_urls(getattr(s, "FORUM_DISCOURSE_START_URLS", "[]"))
            if not start_urls:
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
                "FORUM_DISCOURSE_ENABLED=false or FORUM_DISCOURSE_START_URLS empty"
            )

        try:
            from config.settings import get_settings
            from services.discovery.providers.apify_provider import ApifyClientWrapper
            from services.forum.adapters.discourse_actor_adapter import normalize_discourse_item
            from services.forum.forum_signal_normalizer import normalize_forum_signal

            s = get_settings()
            client = ApifyClientWrapper(
                token=s.APIFY_TOKEN,
                timeout_seconds=getattr(s, "APIFY_DEFAULT_TIMEOUT_SECONDS", 180),
                max_retries=getattr(s, "APIFY_MAX_ACTOR_RETRIES", 2),
            )
            if not client.is_ready():
                return self._skip_reason("Apify client not ready")

            max_items     = getattr(s, "FORUM_MAX_ITEMS_PER_SOURCE", 25)
            actor_id      = getattr(s, "APIFY_DISCOURSE_ACTOR_ID", "automation-lab/discourse-scraper")
            start_urls    = _load_start_urls(getattr(s, "FORUM_DISCOURSE_START_URLS", "[]"))
            store_payload = getattr(s, "FORUM_STORE_RAW_PAYLOAD", True)

            actor_input = {
                "startUrls": [{"url": url} for url in start_urls],
                "maxItems":  max_items,
            }

            logger.info(
                "[discourse_provider] Running actor=%s start_urls=%d max_items=%d",
                actor_id, len(start_urls), max_items,
            )
            start = time.monotonic()
            run = client.run_actor(actor_id, actor_input)

            if not run:
                return self._skip_reason("Discourse actor failed to start")

            raw_items = client.get_dataset_items(run) or []
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.info(
                "[discourse_provider] Fetched %d raw items in %dms",
                len(raw_items), duration_ms,
            )

            signals: list = []
            for item in raw_items[:max_items]:
                normalized = normalize_discourse_item(item)
                if not normalized:
                    continue
                if not store_payload:
                    normalized["raw_payload"] = {}
                signal = normalize_forum_signal(
                    raw=normalized,
                    search_id=search_id,
                    platform="discourse",
                    business_profile=business_profile,
                    store_raw_payload=store_payload,
                )
                if signal:
                    signals.append(signal)

            logger.info("[discourse_provider] Normalized %d signals", len(signals))
            return signals

        except Exception as exc:
            return self._error_return(exc)


def _load_start_urls(json_str: str) -> list[str]:
    """Parse FORUM_DISCOURSE_START_URLS JSON string to list."""
    try:
        urls = json.loads(json_str or "[]")
        return [u for u in urls if isinstance(u, str) and u.startswith("http")]
    except Exception:
        return []
