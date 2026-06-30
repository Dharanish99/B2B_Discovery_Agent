"""
Tracxn Provider (Phase 17 — Objective 3).

Official Tracxn data source for startup discovery.

IMPORTANT: This provider is a safely-implemented skeleton.
The official Tracxn API contract (endpoint path, auth scheme, request/response
schema) is NOT documented in this codebase. The provider WILL NOT make live
API calls until:
  1. TRACXN_ENABLED=true
  2. TRACXN_API_KEY is set
  3. TRACXN_API_BASE_URL is set to the official endpoint

When configured, the discover() method uses a generic HTTP client approach.
The exact endpoint path (e.g. /api/v2/companies/search) must be filled in
after reviewing the official Tracxn API documentation.

Do NOT scrape Tracxn web pages — this provider only calls the official API.
Do NOT guess endpoint paths — return success=False with clear reason.

Safety:
  - API key never logged
  - Returns ProviderRunResult(success=False) when not configured
  - Always returns ProviderRunResult — never raises
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.adapters.tracxn_adapter import TracxnAdapter
from services.discovery.normalization.source_type import TRACXN
from services.discovery.providers.base_provider import DiscoveryProvider
from services.startups.startup_query_builder import build_startup_queries

logger = logging.getLogger(__name__)

_TRACXN_ELIGIBLE_SEARCH_TYPES = frozenset({"startup_discovery"})


class TracxnProvider(DiscoveryProvider):
    """
    Official Tracxn API provider for startup discovery.

    Eligibility:
      - STARTUP_SOURCES_ENABLED=true
      - TRACXN_ENABLED=true
      - TRACXN_API_KEY non-empty
      - TRACXN_API_BASE_URL non-empty
      - Search type: startup_discovery

    TODO: Fill in official API endpoint and request format when
    Tracxn API contract is confirmed.
    """

    source_type   = TRACXN
    provider_name = "Tracxn Official Source"

    def __init__(self) -> None:
        self._adapter = TracxnAdapter()

    def is_enabled(self) -> bool:
        """
        True only when startup sources, Tracxn, and credentials are all configured.
        API key is checked for presence — never logged.
        """
        try:
            from config.settings import get_settings
            settings = get_settings()

            if not getattr(settings, "STARTUP_SOURCES_ENABLED", False):
                return False
            if not getattr(settings, "TRACXN_ENABLED", False):
                return False

            api_key = getattr(settings, "TRACXN_API_KEY", "")
            if not api_key:
                logger.warning(
                    "[TracxnProvider] TRACXN_API_KEY is missing — Tracxn disabled. "
                    "Skipped: TRACXN_API_KEY is missing."
                )
                return False

            api_base_url = getattr(settings, "TRACXN_API_BASE_URL", "")
            if not api_base_url:
                logger.warning(
                    "[TracxnProvider] TRACXN_API_BASE_URL is missing — Tracxn disabled. "
                    "Official API contract required before live enablement."
                )
                return False

            return True

        except Exception as exc:
            logger.error("[TracxnProvider] is_enabled() error: %s", exc)
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        """Tracxn only supports startup_discovery searches."""
        try:
            from services.discovery.source_router import SourceRouter
            router = SourceRouter()
            search_type = router.determine_search_type(profile)
            return search_type in _TRACXN_ELIGIBLE_SEARCH_TYPES
        except Exception:
            return False

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run Tracxn official API discovery.

        Currently returns success=False with a clear reason when the official
        API contract is not implemented. This is intentional — the provider
        skeleton is complete, but the API call itself requires official credentials
        and a confirmed endpoint.

        TODO: Implement actual API call when Tracxn API contract is confirmed:
        1. Determine the correct endpoint (e.g., POST /api/v2/companies/search)
        2. Implement auth (Bearer token vs. X-API-Key vs. OAuth)
        3. Implement request body schema
        4. Parse paginated response
        5. Pass items to self._adapter.normalize_items(items, search_id)
        """
        start = time.monotonic()

        try:
            from config.settings import get_settings
            settings     = get_settings()
            api_base_url = getattr(settings, "TRACXN_API_BASE_URL", "")
            timeout      = getattr(settings, "TRACXN_API_TIMEOUT_SECONDS", 30)
            max_results  = getattr(settings, "TRACXN_MAX_RESULTS", 50)
            environment  = getattr(settings, "ENVIRONMENT", "development")
        except Exception as exc:
            return self._failed(start, f"Settings load error: {type(exc).__name__}")

        if not api_base_url:
            return self._failed(
                start,
                "TRACXN_API_BASE_URL not configured. "
                "Official Tracxn API contract required before live enablement. "
                "Set TRACXN_API_BASE_URL and TRACXN_API_KEY to enable."
            )

        # ── Build startup queries ─────────────────────────────────────────────
        startup_queries = build_startup_queries(business_profile, max_queries=3)
        location = query_plan.get("target_location", "")

        logger.info(
            "[TracxnProvider] Starting: search_id=%s queries=%d location=%s",
            search_id, len(startup_queries), location,
        )

        # ── TODO: Official API call ───────────────────────────────────────────
        # PLACEHOLDER: Replace the block below with an actual API call.
        # Example structure (verify against official Tracxn API docs):
        #
        # import requests
        # api_key = settings.TRACXN_API_KEY  # never log this
        # headers = {"Authorization": f"Bearer {api_key}"}  # confirm auth scheme
        # endpoint = f"{api_base_url}/companies/search"      # confirm endpoint path
        # payload = {"query": startup_queries[0], "location": location, "limit": max_results}
        # response = requests.post(endpoint, json=payload, headers=headers, timeout=timeout)
        # response.raise_for_status()
        # raw_items = response.json().get("results", [])
        # leads = self._adapter.normalize_items(raw_items, search_id)
        #
        # IMPORTANT: Do not implement until official Tracxn API docs are confirmed.

        return self._failed(
            start,
            "Tracxn official API call not yet implemented. "
            "API contract (endpoint, auth scheme, request/response schema) must be "
            "confirmed from official Tracxn documentation before live enablement. "
            "Falling back to Tavily for startup discovery."
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _failed(self, start: float, reason: str) -> ProviderRunResult:
        """Return a failed ProviderRunResult."""
        duration_ms = int((time.monotonic() - start) * 1000)
        logger.warning("[TracxnProvider] tracxn_error=%r duration_ms=%d", reason[:100], duration_ms)
        return ProviderRunResult(
            source_type=TRACXN,
            provider_name=self.provider_name,
            success=False,
            errors=[reason],
            duration_ms=duration_ms,
        )

    def _save_sample(self, api_input: dict, sample_items: list[dict]) -> None:
        """Save sample API input/output in development mode."""
        try:
            base = Path(__file__).resolve().parents[4] / "docs" / "source_samples"
            base.mkdir(parents=True, exist_ok=True)

            with (base / "tracxn_sample_input.json").open("w", encoding="utf-8") as f:
                json.dump(
                    {"_note": "Auto-saved by TracxnProvider in dev mode", **api_input},
                    f, indent=2, ensure_ascii=False,
                )

            with (base / "tracxn_sample_output.json").open("w", encoding="utf-8") as f:
                json.dump(
                    {
                        "_note": "Auto-saved by TracxnProvider in dev mode",
                        "_saved_at": datetime.now(timezone.utc).isoformat(),
                        "_sample_count": len(sample_items),
                        "_observed_keys": list(sample_items[0].keys()) if sample_items else [],
                        "items": sample_items,
                    },
                    f, indent=2, ensure_ascii=False,
                )
        except Exception as exc:
            logger.debug("[TracxnProvider] Could not save sample files: %s", exc)
