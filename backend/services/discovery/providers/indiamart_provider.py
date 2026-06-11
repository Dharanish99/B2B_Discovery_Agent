"""
IndiaMART Provider — Phase 14.

Dedicated provider class for IndiaMART via Apify. Replaces the generic
ApifyProvider(IndiaMARTActorAdapter) wiring from Phase 12.

Use case: B2B supplier / manufacturer / wholesaler / distributor / exporter
          discovery in India.

Safety rules:
  - APIFY_TOKEN never logged
  - Actor failure → success=False, search continues with other providers
  - IndiaMART only runs for b2b_supplier_or_manufacturer and eligible mixed searches
  - Empty dataset → success=True, raw_count=0, search continues
  - Malformed rows → skipped, valid rows returned
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter
from services.discovery.normalization.source_type import APIFY_INDIAMART
from services.discovery.providers.base_provider import DiscoveryProvider
from services.discovery.providers.apify_provider import ApifyClientWrapper

logger = logging.getLogger(__name__)

# Eligible search types for IndiaMART
_INDIAMART_ELIGIBLE_SEARCH_TYPES = frozenset({
    "b2b_supplier_or_manufacturer",
    "mixed",
})

# Supplier signal keywords for mixed-mode filtering
_SUPPLIER_SIGNAL_KEYWORDS = frozenset({
    "supplier", "manufacturer", "exporter", "wholesaler", "distributor",
    "vendor", "product", "industrial", "machinery", "equipment", "factory",
    "packaging", "textile", "chemical", "bulk", "oem", "raw material",
    "fabrication", "engineering", "trader", "trading",
})


class IndiaMARTProvider(DiscoveryProvider):
    """
    Production-grade IndiaMART discovery provider via Apify.

    Eligibility:
      - APIFY_ENABLED=true
      - APIFY_INDIAMART_ENABLED=true
      - APIFY_TOKEN non-empty
      - Search type: b2b_supplier_or_manufacturer OR mixed with supplier signals

    Structured trace logging on every run:
      indiamart_actor_id, indiamart_input_mode, indiamart_query_count,
      indiamart_raw_items_count, indiamart_normalized_count,
      indiamart_rejected_count, indiamart_duration_ms, indiamart_error
    """

    source_type   = APIFY_INDIAMART
    provider_name = "IndiaMART via Apify"

    def __init__(self) -> None:
        self._adapter = IndiaMARTActorAdapter()

    def is_enabled(self) -> bool:
        """
        True only when APIFY_ENABLED=true AND APIFY_INDIAMART_ENABLED=true
        AND APIFY_TOKEN is present.
        """
        try:
            from config.settings import get_settings
            settings = get_settings()
            if not getattr(settings, "APIFY_ENABLED", False):
                return False
            if not getattr(settings, "APIFY_INDIAMART_ENABLED", False):
                return False
            token = getattr(settings, "APIFY_TOKEN", "")
            if not token:
                logger.warning(
                    "[IndiaMARTProvider] APIFY_TOKEN missing — IndiaMART disabled"
                )
                return False
            return True
        except Exception as exc:
            logger.error("[IndiaMARTProvider] is_enabled() error: %s", exc)
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        """
        IndiaMART supports B2B supplier/manufacturer and mixed searches with
        supplier signals. Not suitable for local service businesses.
        """
        try:
            from services.discovery.source_router import SourceRouter
            router = SourceRouter()
            search_type = router.determine_search_type(profile)

            if search_type == "b2b_supplier_or_manufacturer":
                return True

            if search_type == "mixed":
                combined = router._profile_text(profile)
                return any(kw in combined for kw in _SUPPLIER_SIGNAL_KEYWORDS)

            logger.info(
                "[IndiaMARTProvider] Not supported for search_type=%s", search_type
            )
            return False
        except Exception:
            return True  # fail open — let the router handle it

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run IndiaMART actor and return normalized leads.

        Never raises — all errors are caught and returned as success=False.
        """
        start = time.monotonic()

        try:
            from config.settings import get_settings
            settings     = get_settings()
            token        = getattr(settings, "APIFY_TOKEN", "")
            timeout      = getattr(settings, "APIFY_INDIAMART_TIMEOUT_SECONDS", 180)
            retries      = getattr(settings, "APIFY_MAX_ACTOR_RETRIES", 2)
            limit        = getattr(settings, "APIFY_INDIAMART_MAX_ITEMS", 50)
            input_mode   = getattr(settings, "APIFY_INDIAMART_INPUT_MODE", "query_city")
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
        query_count = len(actor_input.get("searchQueries", [actor_input.get("query", "")]))

        logger.info(
            "[IndiaMARTProvider] Starting run: search_id=%s actor_id=%s "
            "indiamart_input_mode=%s indiamart_query_count=%d",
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
                "[IndiaMARTProvider] Sample item keys (first item): %s",
                list(raw_items[0].keys())[:15],
            )

        # Normalize
        leads: list[RawLeadNormalized] = self._adapter.normalize_items(raw_items, search_id)
        normalized_count = len(leads)
        rejected_count   = raw_count - normalized_count

        duration_ms = int((time.monotonic() - start) * 1000)

        logger.info(
            "[IndiaMARTProvider] Complete: search_id=%s indiamart_actor_id=%s "
            "indiamart_input_mode=%s indiamart_query_count=%d "
            "indiamart_raw_items_count=%d indiamart_normalized_count=%d "
            "indiamart_rejected_count=%d indiamart_duration_ms=%d",
            search_id, actor_id, input_mode, query_count,
            raw_count, normalized_count, rejected_count, duration_ms,
        )

        return ProviderRunResult(
            source_type=APIFY_INDIAMART,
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
            "[IndiaMARTProvider] indiamart_error=%s actor_id=%s duration_ms=%d",
            reason, actor_id, duration_ms,
        )
        return ProviderRunResult(
            source_type=APIFY_INDIAMART,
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
            base = Path(__file__).resolve().parents[4] / "docs" / "source_samples"
            base.mkdir(parents=True, exist_ok=True)

            input_path = base / "indiamart_sample_input.json"
            with input_path.open("w", encoding="utf-8") as f:
                json.dump(
                    {"_note": "Auto-saved by IndiaMARTProvider in dev mode", **actor_input},
                    f, indent=2, ensure_ascii=False,
                )

            output_path = base / "indiamart_sample_output.json"
            with output_path.open("w", encoding="utf-8") as f:
                json.dump(
                    {
                        "_note": "Auto-saved by IndiaMARTProvider in dev mode",
                        "_saved_at": datetime.now(timezone.utc).isoformat(),
                        "_sample_count": len(sample_items),
                        "_observed_keys": list(sample_items[0].keys()) if sample_items else [],
                        "items": sample_items,
                    },
                    f, indent=2, ensure_ascii=False,
                )

            logger.info("[IndiaMARTProvider] Saved sample files to %s", base)
        except Exception as exc:
            logger.debug("[IndiaMARTProvider] Could not save sample files: %s", exc)
