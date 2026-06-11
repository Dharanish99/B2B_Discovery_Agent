"""
JustDial Provider — Phase 13.

Dedicated provider class for JustDial via Apify. Replaces the generic
ApifyProvider(JustDialActorAdapter) wiring from Phase 12.

This class exists as a dedicated provider (not the generic ApifyProvider)
so that JustDial-specific structured trace logging, dev-mode sample saving,
and supports() filtering can be implemented cleanly.

Safety rules:
  - APIFY_TOKEN never logged
  - Actor failure → success=False, search continues
  - JustDial only runs for eligible search types (local_service_business, mixed)
  - Empty dataset → success=True, raw_count=0, search continues
  - Malformed rows → skipped, valid rows normalized and returned
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.adapters.justdial_actor_adapter import JustDialActorAdapter
from services.discovery.normalization.source_type import APIFY_JUSTDIAL
from services.discovery.providers.base_provider import DiscoveryProvider
from services.discovery.providers.apify_provider import ApifyClientWrapper

logger = logging.getLogger(__name__)

# Eligible search types for JustDial
_JUSTDIAL_ELIGIBLE_SEARCH_TYPES = frozenset({
    "local_service_business",
    "mixed",
})


class JustDialProvider(DiscoveryProvider):
    """
    Production-grade JustDial discovery provider via Apify.

    Eligibility:
      - APIFY_ENABLED=true
      - APIFY_JUSTDIAL_ENABLED=true
      - APIFY_TOKEN non-empty
      - Search type: local_service_business or mixed

    Structured trace logging on every run:
      justdial_actor_id, justdial_input_mode, justdial_query_count,
      justdial_raw_items_count, justdial_normalized_count,
      justdial_rejected_count, justdial_duration_ms, justdial_error
    """

    source_type   = APIFY_JUSTDIAL
    provider_name = "JustDial via Apify"

    def __init__(self) -> None:
        self._adapter = JustDialActorAdapter()

    def is_enabled(self) -> bool:
        """
        True only when APIFY_ENABLED=true AND APIFY_JUSTDIAL_ENABLED=true
        AND APIFY_TOKEN is present.
        """
        try:
            from config.settings import get_settings
            settings = get_settings()
            if not getattr(settings, "APIFY_ENABLED", False):
                return False
            if not getattr(settings, "APIFY_JUSTDIAL_ENABLED", False):
                return False
            token = getattr(settings, "APIFY_TOKEN", "")
            if not token:
                logger.warning(
                    "[JustDialProvider] APIFY_TOKEN missing — JustDial disabled"
                )
                return False
            return True
        except Exception as exc:
            logger.error("[JustDialProvider] is_enabled() error: %s", exc)
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        """
        JustDial only supports local service and mixed searches.

        Startup, B2B supplier, and forum signal searches skip JustDial.
        The SourceRouter already handles routing, but this adds a second
        safety guard at the provider level.
        """
        try:
            from services.discovery.source_router import SourceRouter
            router = SourceRouter()
            search_type = router.determine_search_type(profile)
            eligible = search_type in _JUSTDIAL_ELIGIBLE_SEARCH_TYPES
            if not eligible:
                logger.info(
                    "[JustDialProvider] Not supported for search_type=%s", search_type
                )
            return eligible
        except Exception:
            return True  # fail open — let the router handle it

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run JustDial actor and return normalized leads.

        Never raises — all errors are caught and returned as success=False.
        """
        start = time.monotonic()

        try:
            from config.settings import get_settings
            settings     = get_settings()
            token        = getattr(settings, "APIFY_TOKEN", "")
            timeout      = getattr(settings, "APIFY_JUSTDIAL_TIMEOUT_SECONDS", 180)
            retries      = getattr(settings, "APIFY_MAX_ACTOR_RETRIES", 2)
            limit        = getattr(settings, "APIFY_JUSTDIAL_MAX_ITEMS", 50)
            input_mode   = getattr(settings, "APIFY_JUSTDIAL_INPUT_MODE", "category_city")
            environment  = getattr(settings, "ENVIRONMENT", "development")
        except Exception as exc:
            return self._failed(start, f"Settings load error: {type(exc).__name__}")

        if not token:
            return self._failed(start, "APIFY_TOKEN not configured")

        # Build actor input
        try:
            actor_input = self._adapter.build_input(business_profile, query_plan)
        except Exception as exc:
            return self._failed(start, f"build_input error: {type(exc).__name__}: {exc}")

        actor_id    = self._adapter.actor_id
        query_count = len(actor_input.get("searchQueries", [actor_input.get("category", "")]))

        logger.info(
            "[JustDialProvider] Starting run: search_id=%s actor_id=%s "
            "justdial_input_mode=%s justdial_query_count=%d",
            search_id, actor_id, input_mode, query_count,
        )

        # Run Apify actor
        client = ApifyClientWrapper(token=token, timeout_seconds=timeout, max_retries=retries)
        if not client.is_ready():
            return self._failed(start, "apify-client package not installed — run: pip install apify-client")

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
                actor_id=actor_id,
                input_mode=input_mode,
            )

        raw_count = len(raw_items)

        # Save sample output in development mode
        if environment == "development" and raw_count > 0:
            self._save_sample(actor_input, raw_items[:3])

        # Log observed keys on first item for schema debugging
        if raw_count > 0:
            logger.info(
                "[JustDialProvider] Sample item keys (first item): %s",
                list(raw_items[0].keys())[:15],
            )

        # Normalize
        leads: list[RawLeadNormalized] = self._adapter.normalize_items(raw_items, search_id)
        normalized_count = len(leads)
        rejected_count   = raw_count - normalized_count

        duration_ms = int((time.monotonic() - start) * 1000)

        logger.info(
            "[JustDialProvider] Complete: search_id=%s justdial_actor_id=%s "
            "justdial_input_mode=%s justdial_query_count=%d "
            "justdial_raw_items_count=%d justdial_normalized_count=%d "
            "justdial_rejected_count=%d justdial_duration_ms=%d",
            search_id, actor_id, input_mode, query_count,
            raw_count, normalized_count, rejected_count, duration_ms,
        )

        return ProviderRunResult(
            source_type=APIFY_JUSTDIAL,
            provider_name=self.provider_name,
            success=True,
            leads=leads,
            raw_count=raw_count,
            normalized_count=normalized_count,
            duration_ms=duration_ms,
            metadata={
                "actor_id":    actor_id,
                "input_mode":  input_mode,
                "query_count": query_count,
                "rejected":    rejected_count,
            },
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _failed(
        self,
        start: float,
        reason: str,
        actor_id: str = "",
        input_mode: str = "",
    ) -> ProviderRunResult:
        """Return a failed ProviderRunResult with the given reason."""
        duration_ms = int((time.monotonic() - start) * 1000)
        logger.warning(
            "[JustDialProvider] justdial_error=%s actor_id=%s duration_ms=%d",
            reason, actor_id, duration_ms,
        )
        return ProviderRunResult(
            source_type=APIFY_JUSTDIAL,
            provider_name=self.provider_name,
            success=False,
            errors=[reason],
            duration_ms=duration_ms,
            metadata={"actor_id": actor_id, "input_mode": input_mode},
        )

    def _save_sample(self, actor_input: dict, sample_items: list[dict]) -> None:
        """
        Save actor input and output samples to docs/source_samples/.

        Development only — never in production.
        Token is never written.
        """
        try:
            # Navigate to project root (backend/../docs/source_samples)
            base = Path(__file__).resolve().parents[4] / "docs" / "source_samples"
            base.mkdir(parents=True, exist_ok=True)

            input_path = base / "justdial_sample_input.json"
            with input_path.open("w", encoding="utf-8") as f:
                json.dump(
                    {"_note": "Auto-saved by JustDialProvider in dev mode", **actor_input},
                    f, indent=2, ensure_ascii=False,
                )

            output_path = base / "justdial_sample_output.json"
            with output_path.open("w", encoding="utf-8") as f:
                json.dump(
                    {
                        "_note": "Auto-saved by JustDialProvider in dev mode",
                        "_saved_at": datetime.now(timezone.utc).isoformat(),
                        "_sample_count": len(sample_items),
                        "_observed_keys": list(sample_items[0].keys()) if sample_items else [],
                        "items": sample_items,
                    },
                    f, indent=2, ensure_ascii=False,
                )

            logger.info(
                "[JustDialProvider] Saved sample files to %s", base,
            )
        except Exception as exc:
            logger.debug("[JustDialProvider] Could not save sample files: %s", exc)
