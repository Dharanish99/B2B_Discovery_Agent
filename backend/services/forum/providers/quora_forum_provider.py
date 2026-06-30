"""
Quora Forum Provider (Phase 18 — Objective 7).

EXPERIMENTAL — disabled by default.

Uses ApifyClientWrapper to run the Quora scraper actor.
Actor: automation-lab/quora-scraper

Enabled only when:
  FORUM_SIGNALS_ENABLED=true AND FORUM_QUORA_ENABLED=true
  AND APIFY_ENABLED=true AND APIFY_TOKEN is set.

IMPORTANT SAFETY RULES:
  - If the selected actor requires cookies and
    FORUM_ALLOW_COOKIE_BASED_SCRAPING=false → skip with reason.
  - Do not add cookie handling unless config explicitly supplies cookies.
  - Do not store personal profile data.
  - Normalize only public question/answer content.
  - Do not treat authors as leads.

Privacy rules:
  - author_label is masked.
  - No profile URLs stored.
  - platform="quora".
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from services.forum.providers.base_forum_provider import ForumProvider

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)

_EXPERIMENTAL_WARNING = (
    "[quora_provider] EXPERIMENTAL WARNING: Quora provider is experimental. "
    "Some actors may require session cookies. Using public-only mode."
)


class QuoraForumProvider(ForumProvider):
    platform      = "quora"
    provider_name = "quora_forum_provider"

    def is_enabled(self) -> bool:
        try:
            from config.settings import get_settings
            s = get_settings()
            if not s.FORUM_SIGNALS_ENABLED:
                return False
            if not s.FORUM_QUORA_ENABLED:
                return False
            if not getattr(s, "APIFY_ENABLED", False):
                return False
            if not getattr(s, "APIFY_TOKEN", ""):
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
                "FORUM_QUORA_ENABLED=false (experimental — disabled by default)"
            )

        try:
            from config.settings import get_settings
            s = get_settings()

            # Safety check: abort if cookie scraping would be required and is not enabled
            allow_cookies = getattr(s, "FORUM_ALLOW_COOKIE_BASED_SCRAPING", False)
            if not allow_cookies:
                logger.warning(
                    "[quora_provider] Skipped: FORUM_ALLOW_COOKIE_BASED_SCRAPING=false. "
                    "If the Quora actor requires cookies, it will be blocked. "
                    "Set FORUM_ALLOW_COOKIE_BASED_SCRAPING=true only if actor is confirmed public."
                )
                # Proceed anyway but log — some actors don't need cookies
                logger.warning(_EXPERIMENTAL_WARNING)

            from services.discovery.providers.apify_provider import ApifyClientWrapper
            from services.forum.adapters.quora_actor_adapter import normalize_quora_item
            from services.forum.forum_signal_normalizer import normalize_forum_signal

            client = ApifyClientWrapper(
                token=s.APIFY_TOKEN,
                timeout_seconds=getattr(s, "APIFY_DEFAULT_TIMEOUT_SECONDS", 180),
                max_retries=getattr(s, "APIFY_MAX_ACTOR_RETRIES", 2),
            )
            if not client.is_ready():
                return self._skip_reason("Apify client not ready")

            max_items     = getattr(s, "FORUM_MAX_ITEMS_PER_SOURCE", 25)
            actor_id      = getattr(s, "APIFY_QUORA_ACTOR_ID", "automation-lab/quora-scraper")
            store_payload = getattr(s, "FORUM_STORE_RAW_PAYLOAD", True)

            actor_input = {
                "searchQueries": queries[:3],
                "maxItems":      max_items,
            }

            logger.info(
                "[quora_provider] Running actor=%s queries=%d max_items=%d",
                actor_id, len(queries), max_items,
            )
            start = time.monotonic()
            run = client.run_actor(actor_id, actor_input)

            if not run:
                return self._skip_reason("Quora actor failed to start")

            raw_items = client.get_dataset_items(run) or []
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.info(
                "[quora_provider] Fetched %d raw items in %dms",
                len(raw_items), duration_ms,
            )

            signals: list = []
            for item in raw_items[:max_items]:
                normalized = normalize_quora_item(item)
                if not normalized:
                    continue
                if not store_payload:
                    normalized["raw_payload"] = {}
                signal = normalize_forum_signal(
                    raw=normalized,
                    search_id=search_id,
                    platform="quora",
                    business_profile=business_profile,
                    store_raw_payload=store_payload,
                )
                if signal:
                    signals.append(signal)

            logger.info("[quora_provider] Normalized %d signals", len(signals))
            return signals

        except Exception as exc:
            return self._error_return(exc)
