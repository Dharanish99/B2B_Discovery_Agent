"""
IndiaMART Provider — Phase 14 (updated Phase 26).

Dedicated provider class for IndiaMART via Apify. Replaces the generic
ApifyProvider(IndiaMARTActorAdapter) wiring from Phase 12.

Use case: B2B supplier / manufacturer / wholesaler / distributor / exporter
          discovery in India.

Phase 26 additions:
  - 6 new detailed trace events (input_built, actor_started, actor_completed,
    dataset_fetched, adapter_completed, zero_results_diagnostic)
  - Fixed query_count calculation (was reading wrong key)
  - Backup actor fallback support (APIFY_INDIAMART_BACKUP_ACTOR_ID)
  - Never logs APIFY_TOKEN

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

    Phase 26 trace events:
      indiamart_input_built, apify_actor_started, apify_actor_completed,
      apify_dataset_fetched, indiamart_adapter_completed,
      indiamart_zero_results_diagnostic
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

        Phase 26: Full trace visibility with 6 events:
          1. indiamart_input_built
          2. apify_actor_started
          3. apify_actor_completed
          4. apify_dataset_fetched
          5. indiamart_adapter_completed
          6. indiamart_zero_results_diagnostic (only on zero results)
        """
        start = time.monotonic()

        # ── Get trace service ─────────────────────────────────────────────────
        trace = None
        try:
            from services.observability.search_trace_service import get_search_trace_service
            trace = get_search_trace_service()
        except Exception:
            pass

        try:
            from config.settings import get_settings
            settings     = get_settings()
            token        = getattr(settings, "APIFY_TOKEN", "")
            timeout      = getattr(settings, "APIFY_INDIAMART_TIMEOUT_SECONDS", 180)
            retries      = getattr(settings, "APIFY_MAX_ACTOR_RETRIES", 2)
            limit        = getattr(settings, "APIFY_INDIAMART_MAX_ITEMS", 50)
            input_mode   = getattr(settings, "APIFY_INDIAMART_INPUT_MODE", "validated_queries")
            environment  = getattr(settings, "ENVIRONMENT", "development")
            backup_actor_id = getattr(settings, "APIFY_INDIAMART_BACKUP_ACTOR_ID", "")
            use_backup   = getattr(settings, "APIFY_INDIAMART_USE_BACKUP_ON_ZERO_RESULTS", False)
        except Exception as exc:
            return self._failed(start, f"Settings load error: {type(exc).__name__}")

        if not token:
            return self._failed(start, "APIFY_TOKEN not configured")

        # ── Build actor input ─────────────────────────────────────────────────
        try:
            actor_input = self._adapter.build_input(business_profile, query_plan)
        except Exception as exc:
            return self._failed(start, f"build_input error: {type(exc).__name__}: {exc}")

        actor_id = self._adapter.actor_id

        # Phase 26 fix: read "queries" key (what adapter sends), not "searchQueries"
        queries_list = (
            actor_input.get("queries")
            or actor_input.get("searchQueries")
            or [actor_input.get("query", "")]
        )
        query_count = len(queries_list) if isinstance(queries_list, list) else 1
        location    = actor_input.get("location", "")
        input_keys  = list(actor_input.keys())

        # ── Trace event 1: indiamart_input_built ─────────────────────────────
        if trace:
            try:
                trace.record_event(
                    search_id=search_id,
                    stage="provider_run",
                    event_type="indiamart_input_built",
                    status="info",
                    severity="info",
                    provider=self.provider_name,
                    source_type=APIFY_INDIAMART,
                    message="IndiaMART actor input built.",
                    metadata={
                        "actor_id":    actor_id,
                        "query_count": query_count,
                        # Sanitized: show queries but not token
                        "queries":     queries_list[:10] if isinstance(queries_list, list) else [str(queries_list)],
                        "location":    location,
                        "max_items":   limit,
                        "input_mode":  input_mode,
                        "input_keys":  input_keys,
                    },
                )
            except Exception:
                pass

        logger.info(
            "[IndiaMARTProvider] Starting run: search_id=%s actor_id=%s "
            "indiamart_input_mode=%s indiamart_query_count=%d location=%r queries=%s",
            search_id, actor_id, input_mode, query_count, location,
            str(queries_list[:3]),
        )

        # ── Run Apify actor ───────────────────────────────────────────────────
        client = ApifyClientWrapper(token=token, timeout_seconds=timeout, max_retries=retries)
        if not client.is_ready():
            return self._failed(start, "apify-client package not installed — run: pip install apify-client")

        # ── Trace event 2: apify_actor_started ───────────────────────────────
        if trace:
            try:
                trace.record_event(
                    search_id=search_id,
                    stage="provider_run",
                    event_type="apify_actor_started",
                    status="started",
                    severity="info",
                    provider=self.provider_name,
                    source_type=APIFY_INDIAMART,
                    message=f"Apify actor started: {actor_id}",
                    metadata={"actor_id": actor_id, "provider": "apify_indiamart"},
                )
            except Exception:
                pass

        actor_run_start = time.monotonic()
        run = None
        try:
            run = client.run_actor(actor_id=actor_id, actor_input=actor_input)
        except Exception as exc:
            return self._failed(
                start,
                f"Actor run error: {type(exc).__name__}",
                actor_id=actor_id,
                input_mode=input_mode,
                trace=trace,
                search_id=search_id,
            )

        actor_duration_ms = int((time.monotonic() - actor_run_start) * 1000)
        run_status   = run.get("status") if run else "no_run_object"
        run_id       = run.get("id") if run else None
        dataset_id   = run.get("defaultDatasetId") if run else None

        # ── Trace event 3: apify_actor_completed ─────────────────────────────
        if trace:
            try:
                trace.record_event(
                    search_id=search_id,
                    stage="provider_run",
                    event_type="apify_actor_completed",
                    status="completed",
                    severity="info",
                    provider=self.provider_name,
                    source_type=APIFY_INDIAMART,
                    message=f"Apify actor run finished: status={run_status}",
                    metadata={
                        "actor_id":          actor_id,
                        "run_id_present":    run_id is not None,
                        "status":            run_status,
                        "dataset_id_present": dataset_id is not None,
                        "duration_ms":       actor_duration_ms,
                    },
                )
            except Exception:
                pass

        if not run:
            return self._failed(
                start,
                "Actor run returned no result (None)",
                actor_id=actor_id,
                input_mode=input_mode,
                trace=trace,
                search_id=search_id,
            )

        if not dataset_id:
            logger.warning(
                "[IndiaMARTProvider] No defaultDatasetId in actor run response: actor_id=%s",
                actor_id,
            )
            return self._failed(
                start,
                "Actor run has no defaultDatasetId — actor may have failed before producing data",
                actor_id=actor_id,
                input_mode=input_mode,
                trace=trace,
                search_id=search_id,
            )

        # ── Fetch dataset items ───────────────────────────────────────────────
        raw_items = client.fetch_dataset_items(dataset_id, limit=limit)

        # ── Trace event 4: apify_dataset_fetched ─────────────────────────────
        if trace:
            try:
                trace.record_event(
                    search_id=search_id,
                    stage="provider_run",
                    event_type="apify_dataset_fetched",
                    status="completed",
                    severity="info",
                    provider=self.provider_name,
                    source_type=APIFY_INDIAMART,
                    message=f"Dataset fetch complete: {len(raw_items)} item(s) received.",
                    counts={"dataset_items": len(raw_items)},
                    metadata={"dataset_id_present": True, "actor_id": actor_id},
                )
            except Exception:
                pass

        raw_count = len(raw_items)

        # ── Save sample output in development mode ────────────────────────────
        if environment == "development" and raw_count > 0:
            self._save_sample(actor_input, raw_items[:3])

        # ── Log observed keys on first item for schema debugging ──────────────
        if raw_count > 0:
            logger.info(
                "[IndiaMARTProvider] Sample item keys (first item): %s",
                list(raw_items[0].keys())[:15],
            )

        # ── Normalize ─────────────────────────────────────────────────────────
        leads: list[RawLeadNormalized] = self._adapter.normalize_items(raw_items, search_id)
        normalized_count = len(leads)
        rejected_count   = raw_count - normalized_count

        # ── Trace event 5: indiamart_adapter_completed ────────────────────────
        if trace:
            try:
                trace.record_event(
                    search_id=search_id,
                    stage="provider_run",
                    event_type="indiamart_adapter_completed",
                    status="completed",
                    severity="info",
                    provider=self.provider_name,
                    source_type=APIFY_INDIAMART,
                    message="IndiaMART adapter normalization complete.",
                    counts={
                        "raw_items_received": raw_count,
                        "normalized":         normalized_count,
                        "rejected":           rejected_count,
                    },
                )
            except Exception:
                pass

        # ── Handle zero results — try backup actor if configured ──────────────
        if raw_count == 0:
            # Trace event 6: indiamart_zero_results_diagnostic
            if trace:
                try:
                    trace.record_event(
                        search_id=search_id,
                        stage="provider_run",
                        event_type="indiamart_zero_results_diagnostic",
                        status="warning",
                        severity="warning",
                        provider=self.provider_name,
                        source_type=APIFY_INDIAMART,
                        message=(
                            "IndiaMART actor returned zero dataset items. "
                            "Possible causes listed in metadata."
                        ),
                        metadata={
                            "actor_id":        actor_id,
                            "run_status":      run_status,
                            "query_count":     query_count,
                            "queries_sample":  queries_list[:3] if isinstance(queries_list, list) else [],
                            "location":        location,
                            "possible_causes": [
                                "actor_query_terms_are_seller_keywords_not_buyer_industries",
                                "actor_input_schema_mismatch",
                                "location_not_recognized_by_actor",
                                "actor_category_filter_too_narrow",
                                "apify_quota_exceeded_silently",
                                "actor_returned_empty_dataset_for_these_queries",
                            ],
                        },
                    )
                except Exception:
                    pass

            # Backup actor fallback
            if use_backup and backup_actor_id:
                logger.info(
                    "[IndiaMARTProvider] Primary actor returned 0 results. "
                    "Trying backup actor: %s", backup_actor_id,
                )
                if trace:
                    try:
                        trace.record_event(
                            search_id=search_id,
                            stage="provider_run",
                            event_type="indiamart_backup_actor_attempt",
                            status="info",
                            severity="info",
                            provider=self.provider_name,
                            source_type=APIFY_INDIAMART,
                            message=(
                                f"Primary IndiaMART actor returned zero results. "
                                f"Trying configured backup actor: {backup_actor_id}"
                            ),
                            metadata={
                                "primary_actor_id": actor_id,
                                "backup_actor_id":  backup_actor_id,
                            },
                        )
                    except Exception:
                        pass

                backup_run = None
                try:
                    backup_run = client.run_actor(
                        actor_id=backup_actor_id,
                        actor_input=actor_input,
                    )
                except Exception as backup_exc:
                    logger.warning(
                        "[IndiaMARTProvider] Backup actor failed: %s", backup_exc
                    )

                if backup_run:
                    backup_dataset_id = backup_run.get("defaultDatasetId")
                    if backup_dataset_id:
                        backup_items = client.fetch_dataset_items(backup_dataset_id, limit=limit)
                        if backup_items:
                            logger.info(
                                "[IndiaMARTProvider] Backup actor returned %d items.",
                                len(backup_items),
                            )
                            raw_items    = backup_items
                            raw_count    = len(backup_items)
                            leads        = self._adapter.normalize_items(backup_items, search_id)
                            normalized_count = len(leads)
                            rejected_count   = raw_count - normalized_count
                            actor_id     = backup_actor_id  # update for result metadata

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
                "location":    location,
            },
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _failed(
        self,
        start: float,
        reason: str,
        actor_id: str = "",
        input_mode: str = "",
        trace=None,
        search_id: str = "",
    ) -> ProviderRunResult:
        """Return a failed ProviderRunResult with the given reason."""
        duration_ms = int((time.monotonic() - start) * 1000)
        logger.warning(
            "[IndiaMARTProvider] indiamart_error=%s actor_id=%s duration_ms=%d",
            reason, actor_id, duration_ms,
        )
        if trace and search_id:
            try:
                trace.record_event(
                    search_id=search_id,
                    stage="provider_run",
                    event_type="indiamart_zero_results_diagnostic",
                    status="error",
                    severity="warning",
                    provider=self.provider_name,
                    source_type=APIFY_INDIAMART,
                    message=f"IndiaMART provider failed: {reason}",
                    metadata={
                        "actor_id":       actor_id,
                        "error_reason":   reason,
                        "possible_causes": [
                            "apify_client_not_installed",
                            "apify_token_not_configured",
                            "actor_id_not_found",
                            "actor_run_failed",
                            "dataset_id_missing",
                        ],
                    },
                )
            except Exception:
                pass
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
