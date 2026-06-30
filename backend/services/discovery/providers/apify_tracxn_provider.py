"""
Apify Tracxn Provider (Phase 17 — Objective 7, Experimental).

EXPERIMENTAL: Uses the Apify Tracxn scraper actor for startup discovery.
This is NOT the primary startup source. Use only when official Tracxn API
access is unavailable.

Feature flags required (all must be true):
  - STARTUP_SOURCES_ENABLED=true
  - APIFY_ENABLED=true
  - APIFY_TRACXN_ENABLED=true
  - APIFY_TOKEN non-empty

Logs EXPERIMENTAL_WARNING on every run. Does not enable by default.
Do not promote this as a reliable data source — actor schema may change.

Actor: fresh_cliff/tracxn-scraper-api
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.adapters.apify_tracxn_actor_adapter import ApifyTracxnActorAdapter
from services.discovery.normalization.source_type import APIFY_TRACXN
from services.discovery.providers.apify_provider import ApifyClientWrapper
from services.discovery.providers.base_provider import DiscoveryProvider
from services.startups.startup_query_builder import build_startup_queries

logger = logging.getLogger(__name__)

_APIFY_TRACXN_ELIGIBLE_TYPES = frozenset({"startup_discovery"})


class ApifyTracxnProvider(DiscoveryProvider):
    """
    EXPERIMENTAL: Apify Tracxn scraper actor for startup discovery.

    Always logs a warning on use. Use only as last-resort fallback
    when official Tracxn access is unavailable.

    Eligibility:
      - STARTUP_SOURCES_ENABLED=true
      - APIFY_ENABLED=true
      - APIFY_TRACXN_ENABLED=true
      - APIFY_TOKEN non-empty
      - Search type: startup_discovery
    """

    source_type   = APIFY_TRACXN
    provider_name = "Tracxn via Apify (Experimental)"

    def __init__(self) -> None:
        self._adapter = ApifyTracxnActorAdapter()

    def is_enabled(self) -> bool:
        """
        True only when all required flags are set.
        APIFY_TRACXN_ENABLED=false by default — must be explicitly enabled.
        """
        try:
            from config.settings import get_settings
            settings = get_settings()

            if not getattr(settings, "STARTUP_SOURCES_ENABLED", False):
                return False
            if not getattr(settings, "APIFY_ENABLED", False):
                return False
            if not getattr(settings, "APIFY_TRACXN_ENABLED", False):
                return False

            token = getattr(settings, "APIFY_TOKEN", "")
            if not token:
                logger.warning(
                    "[ApifyTracxnProvider] APIFY_TOKEN missing — Apify Tracxn disabled."
                )
                return False

            logger.warning(
                "[ApifyTracxnProvider] EXPERIMENTAL_WARNING: Apify Tracxn actor is enabled. "
                "This is an unofficial scraper — actor schema may change without notice. "
                "Prefer official Tracxn API access when available."
            )
            return True

        except Exception as exc:
            logger.error("[ApifyTracxnProvider] is_enabled() error: %s", exc)
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        """Apify Tracxn only supports startup_discovery searches."""
        try:
            from services.discovery.source_router import SourceRouter
            router = SourceRouter()
            search_type = router.determine_search_type(profile)
            return search_type in _APIFY_TRACXN_ELIGIBLE_TYPES
        except Exception:
            return False

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run Apify Tracxn actor and return normalized startup leads.
        Never raises — all errors returned as success=False.
        """
        start = time.monotonic()

        try:
            from config.settings import get_settings
            settings     = get_settings()
            token        = getattr(settings, "APIFY_TOKEN", "")
            timeout      = getattr(settings, "APIFY_TRACXN_TIMEOUT_SECONDS", 180)
            retries      = getattr(settings, "APIFY_MAX_ACTOR_RETRIES", 2)
            limit        = getattr(settings, "APIFY_TRACXN_MAX_ITEMS", 25)
            environment  = getattr(settings, "ENVIRONMENT", "development")
        except Exception as exc:
            return self._failed(start, f"Settings load error: {type(exc).__name__}")

        if not token:
            return self._failed(start, "APIFY_TOKEN not configured")

        # Build startup queries
        startup_queries = build_startup_queries(business_profile, max_queries=3)
        startup_query_plan = {
            **query_plan,
            "queries": startup_queries,
            "desired_lead_count": limit,
        }

        # Build actor input
        try:
            actor_input = self._adapter.build_input(business_profile, startup_query_plan)
        except Exception as exc:
            return self._failed(start, f"build_input error: {type(exc).__name__}: {exc}")

        actor_id = self._adapter.actor_id

        logger.info(
            "[ApifyTracxnProvider] EXPERIMENTAL run: search_id=%s actor_id=%s "
            "query_count=%d",
            search_id, actor_id, len(startup_queries),
        )

        # Run Apify actor
        client = ApifyClientWrapper(token=token, timeout_seconds=timeout, max_retries=retries)
        if not client.is_ready():
            return self._failed(
                start,
                "apify-client not installed. Run: pip install apify-client"
            )

        try:
            raw_items = client.run_actor_and_get_items(
                actor_id=actor_id,
                actor_input=actor_input,
                limit=limit,
            )
        except Exception as exc:
            return self._failed(
                start,
                f"Actor run error: {type(exc).__name__}",
            )

        raw_count = len(raw_items)

        # Save sample in development mode
        if environment == "development" and raw_count > 0:
            self._save_sample(actor_input, raw_items[:3])

        # Log observed keys
        if raw_count > 0:
            logger.info(
                "[ApifyTracxnProvider] EXPERIMENTAL sample keys: %s",
                list(raw_items[0].keys())[:15],
            )

        # Normalize
        leads = self._adapter.normalize_items(raw_items, search_id)
        duration_ms = int((time.monotonic() - start) * 1000)

        logger.info(
            "[ApifyTracxnProvider] EXPERIMENTAL complete: search_id=%s actor_id=%s "
            "raw=%d normalized=%d duration_ms=%d",
            search_id, actor_id, raw_count, len(leads), duration_ms,
        )

        return ProviderRunResult(
            source_type=APIFY_TRACXN,
            provider_name=self.provider_name,
            success=True,
            leads=leads,
            raw_count=raw_count,
            normalized_count=len(leads),
            duration_ms=duration_ms,
            metadata={
                "actor_id":     actor_id,
                "query_count":  len(startup_queries),
                "experimental": True,
            },
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _failed(self, start: float, reason: str) -> ProviderRunResult:
        duration_ms = int((time.monotonic() - start) * 1000)
        logger.warning(
            "[ApifyTracxnProvider] apify_tracxn_error=%r duration_ms=%d",
            reason[:100], duration_ms,
        )
        return ProviderRunResult(
            source_type=APIFY_TRACXN,
            provider_name=self.provider_name,
            success=False,
            errors=[reason],
            duration_ms=duration_ms,
        )

    def _save_sample(self, actor_input: dict, sample_items: list[dict]) -> None:
        """Save sample in development mode."""
        try:
            base = Path(__file__).resolve().parents[4] / "docs" / "source_samples"
            base.mkdir(parents=True, exist_ok=True)

            with (base / "apify_tracxn_sample_input.json").open("w", encoding="utf-8") as f:
                json.dump(
                    {"_note": "Auto-saved by ApifyTracxnProvider", **actor_input},
                    f, indent=2, ensure_ascii=False,
                )

            with (base / "apify_tracxn_sample_output.json").open("w", encoding="utf-8") as f:
                json.dump(
                    {
                        "_note": "EXPERIMENTAL — auto-saved by ApifyTracxnProvider",
                        "_saved_at": datetime.now(timezone.utc).isoformat(),
                        "_sample_count": len(sample_items),
                        "_observed_keys": list(sample_items[0].keys()) if sample_items else [],
                        "items": sample_items,
                    },
                    f, indent=2, ensure_ascii=False,
                )
        except Exception as exc:
            logger.debug("[ApifyTracxnProvider] Could not save sample: %s", exc)
