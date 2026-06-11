"""
Apify Provider (Phase 12 — Objective 5).

Wraps the Apify Client Python SDK to run actors and fetch dataset items.
Uses an ApifyActorAdapter subclass for actor-specific input/output mapping.

Safety rules enforced here:
  - APIFY_TOKEN never logged
  - If token missing → provider is disabled gracefully
  - Actor failure → ProviderRunResult(success=False), worker continues
  - Timeout and retries handled via SDK parameters
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.adapters.base_actor_adapter import ApifyActorAdapter
from services.discovery.providers.base_provider import DiscoveryProvider

logger = logging.getLogger(__name__)


class ApifyClientWrapper:
    """
    Thin wrapper around the apify-client SDK.

    Handles token injection, timeout, retries, and result fetching.
    Never exposes the token in logs.
    """

    def __init__(
        self,
        token: str,
        timeout_seconds: int = 180,
        max_retries: int = 2,
    ) -> None:
        self._token = token
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._client = None
        self._init_client()

    def _init_client(self) -> None:
        try:
            from apify_client import ApifyClient  # type: ignore
            self._client = ApifyClient(self._token)
        except ImportError:
            logger.error(
                "[apify] apify-client package not installed. "
                "Run: pip install apify-client"
            )
            self._client = None

    def is_ready(self) -> bool:
        return self._client is not None

    def run_actor(self, actor_id: str, actor_input: dict) -> Optional[dict]:
        """
        Run an Apify actor and return the run object dict.

        Returns None on failure. Never raises.
        Token is NOT logged.
        """
        if not self._client:
            return None

        attempt = 0
        while attempt <= self.max_retries:
            attempt += 1
            try:
                logger.info(
                    "[apify] Running actor_id=%s (attempt %d/%d timeout=%ds)",
                    actor_id, attempt, self.max_retries + 1, self.timeout_seconds,
                )
                run = (
                    self._client
                    .actor(actor_id)
                    .call(
                        run_input=actor_input,
                        timeout_secs=self.timeout_seconds,
                    )
                )
                if run:
                    logger.info(
                        "[apify] Actor run complete: actor_id=%s status=%s",
                        actor_id, run.get("status"),
                    )
                return run
            except Exception as exc:
                logger.warning(
                    "[apify] Actor run failed (attempt %d): actor_id=%s error=%s",
                    attempt, actor_id, type(exc).__name__,
                )
                if attempt > self.max_retries:
                    logger.error("[apify] All retries exhausted for actor_id=%s", actor_id)
                    return None
                time.sleep(2 ** attempt)  # exponential backoff

        return None

    def fetch_dataset_items(
        self,
        dataset_id: str,
        limit: int = 50,
    ) -> list[dict]:
        """
        Fetch items from an Apify dataset by ID.

        Returns empty list on failure.
        """
        if not self._client:
            return []
        try:
            items = (
                self._client
                .dataset(dataset_id)
                .list_items(limit=limit)
                .items
            )
            logger.info(
                "[apify] Fetched %d items from dataset_id=%s",
                len(items or []), dataset_id,
            )
            return items or []
        except Exception as exc:
            logger.error(
                "[apify] Failed to fetch dataset items (dataset_id=%s): %s",
                dataset_id, type(exc).__name__,
            )
            return []

    def run_actor_and_get_items(
        self,
        actor_id: str,
        actor_input: dict,
        limit: int = 50,
    ) -> list[dict]:
        """
        Run actor and immediately fetch its default dataset items.

        Returns empty list if the actor run failed or dataset is empty.
        """
        run = self.run_actor(actor_id, actor_input)
        if not run:
            return []

        dataset_id = run.get("defaultDatasetId")
        if not dataset_id:
            logger.warning(
                "[apify] Actor run has no defaultDatasetId: actor_id=%s", actor_id,
            )
            return []

        return self.fetch_dataset_items(dataset_id, limit=limit)


class ApifyProvider(DiscoveryProvider):
    """
    Generic Apify provider that delegates to an ApifyActorAdapter.

    One instance of ApifyProvider is created per actor adapter (JustDial,
    IndiaMART, etc.) and registered in the ProviderRegistry.
    """

    def __init__(
        self,
        adapter: ApifyActorAdapter,
        source_type_override: Optional[str] = None,
    ) -> None:
        self._adapter = adapter
        self.source_type   = source_type_override or adapter.source_type
        self.provider_name = f"apify_{adapter.source_platform.lower()}"

    def is_enabled(self) -> bool:
        """
        Check APIFY_ENABLED flag and APIFY_TOKEN availability.
        Returns False gracefully if either is missing.
        """
        try:
            from config.settings import get_settings
            settings = get_settings()
            if not getattr(settings, "APIFY_ENABLED", False):
                return False
            token = getattr(settings, "APIFY_TOKEN", "")
            if not token:
                logger.warning(
                    "[apify] APIFY_TOKEN not set — provider %s disabled",
                    self.provider_name,
                )
                return False
            return True
        except Exception as exc:
            logger.error("[apify] is_enabled() error: %s", exc)
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        """Apify providers support all profiles when enabled."""
        return True

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run the Apify actor via the adapter and return normalized leads.

        Never raises — all errors are caught and returned as success=False.
        """
        start_ms = time.monotonic()

        try:
            from config.settings import get_settings
            settings = get_settings()
            token   = getattr(settings, "APIFY_TOKEN", "")
            timeout = getattr(settings, "APIFY_DEFAULT_TIMEOUT_SECONDS", 180)
            retries = getattr(settings, "APIFY_MAX_ACTOR_RETRIES", 2)
            limit   = getattr(settings, "APIFY_MAX_ITEMS_PER_SOURCE", 50)
        except Exception as exc:
            return ProviderRunResult(
                source_type=self.source_type,
                provider_name=self.provider_name,
                success=False,
                errors=[f"Settings load error: {type(exc).__name__}"],
                duration_ms=int((time.monotonic() - start_ms) * 1000),
            )

        if not token:
            return ProviderRunResult(
                source_type=self.source_type,
                provider_name=self.provider_name,
                success=False,
                errors=["APIFY_TOKEN not configured"],
                duration_ms=int((time.monotonic() - start_ms) * 1000),
            )

        client = ApifyClientWrapper(token=token, timeout_seconds=timeout, max_retries=retries)
        if not client.is_ready():
            return ProviderRunResult(
                source_type=self.source_type,
                provider_name=self.provider_name,
                success=False,
                errors=["apify-client package not installed"],
                duration_ms=int((time.monotonic() - start_ms) * 1000),
            )

        try:
            actor_input = self._adapter.build_input(business_profile, query_plan)
            raw_items = client.run_actor_and_get_items(
                actor_id=self._adapter.actor_id,
                actor_input=actor_input,
                limit=limit,
            )
        except Exception as exc:
            logger.error(
                "[apify] Actor run failed for %s: %s",
                self._adapter.actor_id, type(exc).__name__,
            )
            return ProviderRunResult(
                source_type=self.source_type,
                provider_name=self.provider_name,
                success=False,
                errors=[f"Actor run error: {type(exc).__name__}: {str(exc)[:200]}"],
                duration_ms=int((time.monotonic() - start_ms) * 1000),
            )

        raw_count = len(raw_items)
        leads: list[RawLeadNormalized] = self._adapter.normalize_items(raw_items, search_id)

        duration_ms = int((time.monotonic() - start_ms) * 1000)
        logger.info(
            "[apify] Provider %s: raw=%d normalized=%d duration_ms=%d",
            self.provider_name, raw_count, len(leads), duration_ms,
        )

        return ProviderRunResult(
            source_type=self.source_type,
            provider_name=self.provider_name,
            success=True,
            leads=leads,
            raw_count=raw_count,
            normalized_count=len(leads),
            duration_ms=duration_ms,
            metadata={"actor_id": self._adapter.actor_id},
        )
