"""
Startup India Provider (Phase 17 — Objective 5).

Uses Startup India data as a validation/context source for startup discovery.
NOT a primary lead generator unless company-level data is supplied.

Supported modes (set via STARTUP_INDIA_SOURCE_MODE):

  validation_only (default):
    - Does not generate leads
    - Logs sector/state validation context
    - Use when you only want DPIIT context, not new leads

  dataset_file:
    - Reads local CSV/JSON from STARTUP_INDIA_DATASET_PATH
    - If file has company-level rows (startup_name/company_name column), creates leads
    - If file has only aggregate data (counts), logs metadata and returns 0 leads

  api:
    - Only when STARTUP_INDIA_API_BASE_URL is configured
    - Skeleton — do NOT guess hidden/private Startup India portal APIs
    - Returns success=False with clear reason until official endpoint is confirmed

Safety rules:
  - Never scrape login-required Startup India pages
  - Never create leads from aggregate count data
  - Return 0 leads in validation_only mode (this is correct behavior, not an error)
  - Source confidence remains separate from fit_score

Returns:
  ProviderRunResult — always, never raises
"""

from __future__ import annotations

import csv
import io
import json
import logging
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.adapters.startup_india_adapter import StartupIndiaAdapter
from services.discovery.normalization.source_type import STARTUP_INDIA
from services.discovery.providers.base_provider import DiscoveryProvider

logger = logging.getLogger(__name__)

_STARTUP_INDIA_ELIGIBLE_TYPES = frozenset({"startup_discovery"})


class StartupIndiaProvider(DiscoveryProvider):
    """
    Startup India discovery/validation provider.

    In validation_only mode (default): returns 0 leads, logs context.
    In dataset_file mode: reads local file and creates company-level leads.
    In api mode: skeleton — requires official endpoint configuration.
    """

    source_type   = STARTUP_INDIA
    provider_name = "Startup India"

    def __init__(self) -> None:
        self._adapter = StartupIndiaAdapter()

    def is_enabled(self) -> bool:
        """True when STARTUP_SOURCES_ENABLED and STARTUP_INDIA_ENABLED are both true."""
        try:
            from config.settings import get_settings
            settings = get_settings()
            if not getattr(settings, "STARTUP_SOURCES_ENABLED", False):
                return False
            if not getattr(settings, "STARTUP_INDIA_ENABLED", False):
                return False
            return True
        except Exception as exc:
            logger.error("[StartupIndiaProvider] is_enabled() error: %s", exc)
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        """Startup India only supports startup_discovery searches."""
        try:
            from services.discovery.source_router import SourceRouter
            router = SourceRouter()
            search_type = router.determine_search_type(profile)
            return search_type in _STARTUP_INDIA_ELIGIBLE_TYPES
        except Exception:
            return False

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run Startup India discovery based on configured mode.
        Never raises — all failures return ProviderRunResult(success=False).
        """
        start = time.monotonic()

        try:
            from config.settings import get_settings
            settings   = get_settings()
            mode       = getattr(settings, "STARTUP_INDIA_SOURCE_MODE", "validation_only")
            max_results = getattr(settings, "STARTUP_INDIA_MAX_RESULTS", 50)
        except Exception as exc:
            return self._failed(start, f"Settings load error: {type(exc).__name__}")

        logger.info(
            "[StartupIndiaProvider] Starting: search_id=%s mode=%s",
            search_id, mode,
        )

        if mode == "validation_only":
            return self._validation_only_mode(start, search_id, business_profile, query_plan)
        elif mode == "dataset_file":
            return self._dataset_file_mode(start, search_id, business_profile, query_plan, max_results)
        elif mode == "api":
            return self._api_mode(start, search_id, business_profile, query_plan)
        else:
            return self._failed(
                start,
                f"Unknown STARTUP_INDIA_SOURCE_MODE: '{mode}'. "
                "Valid modes: validation_only | dataset_file | api"
            )

    # ── Mode implementations ──────────────────────────────────────────────────

    def _validation_only_mode(
        self,
        start: float,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        validation_only: No leads created. Log sector/state context.

        This is correct behavior — returning 0 leads in this mode is NOT an error.
        """
        duration_ms = int((time.monotonic() - start) * 1000)

        logger.info(
            "[StartupIndiaProvider] Mode=validation_only: providing context only, "
            "no leads generated (this is expected behavior). "
            "To generate leads, set STARTUP_INDIA_SOURCE_MODE=dataset_file "
            "and provide a STARTUP_INDIA_DATASET_PATH."
        )

        return ProviderRunResult(
            source_type=STARTUP_INDIA,
            provider_name=self.provider_name,
            success=True,  # success=True — 0 leads in validation_only is expected
            leads=[],
            raw_count=0,
            normalized_count=0,
            duration_ms=duration_ms,
            metadata={
                "mode":    "validation_only",
                "message": "Startup India used for validation/context only. No leads generated.",
            },
        )

    def _dataset_file_mode(
        self,
        start: float,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
        max_results: int,
    ) -> ProviderRunResult:
        """
        dataset_file: Read local CSV or JSON file and normalize company-level rows.
        Returns 0 leads if file has only aggregate data.
        """
        try:
            from config.settings import get_settings
            dataset_path = getattr(get_settings(), "STARTUP_INDIA_DATASET_PATH", "")
        except Exception as exc:
            return self._failed(start, f"Settings error: {exc}")

        if not dataset_path:
            return self._failed(
                start,
                "STARTUP_INDIA_DATASET_PATH is not configured. "
                "Set it to the absolute path of your CSV or JSON dataset file."
            )

        path = Path(dataset_path)
        if not path.exists():
            return self._failed(
                start,
                f"Dataset file not found: {dataset_path}. "
                "Check STARTUP_INDIA_DATASET_PATH is correct."
            )

        # Read the file
        try:
            suffix = path.suffix.lower()
            if suffix == ".json":
                raw_items = self._read_json(path)
            elif suffix in (".csv", ".tsv"):
                raw_items = self._read_csv(path)
            else:
                return self._failed(
                    start,
                    f"Unsupported dataset file format: {suffix}. "
                    "Use .csv or .json"
                )
        except Exception as exc:
            return self._failed(start, f"Error reading dataset file: {exc}")

        raw_count = len(raw_items)

        # Check if the dataset is aggregate-only (first 3 rows all aggregate)
        sample = raw_items[:3]
        if sample and all(self._adapter.is_aggregate_only(item) for item in sample):
            logger.info(
                "[StartupIndiaProvider] Dataset appears to be aggregate-only "
                "(no company-level rows in sample). No leads created. "
                "Storing as metadata context."
            )
            duration_ms = int((time.monotonic() - start) * 1000)
            return ProviderRunResult(
                source_type=STARTUP_INDIA,
                provider_name=self.provider_name,
                success=True,  # Aggregate data is valid — just not lead-generating
                leads=[],
                raw_count=raw_count,
                normalized_count=0,
                duration_ms=duration_ms,
                metadata={
                    "mode":       "dataset_file",
                    "file":       str(path.name),
                    "row_count":  raw_count,
                    "data_type":  "aggregate_only",
                    "message":    "Dataset contains only aggregate/summary data. No leads created.",
                },
            )

        # Normalize up to max_results items
        items_to_process = raw_items[:max_results]
        leads = self._adapter.normalize_items(items_to_process, search_id)
        duration_ms = int((time.monotonic() - start) * 1000)

        logger.info(
            "[StartupIndiaProvider] dataset_file: total_rows=%d processed=%d leads=%d duration_ms=%d",
            raw_count, len(items_to_process), len(leads), duration_ms,
        )

        return ProviderRunResult(
            source_type=STARTUP_INDIA,
            provider_name=self.provider_name,
            success=True,
            leads=leads,
            raw_count=raw_count,
            normalized_count=len(leads),
            duration_ms=duration_ms,
            metadata={
                "mode":      "dataset_file",
                "file":      str(path.name),
                "row_count": raw_count,
                "processed": len(items_to_process),
            },
        )

    def _api_mode(
        self,
        start: float,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        api mode: Skeleton — do NOT guess hidden Startup India portal APIs.
        Returns success=False until an official endpoint is confirmed.

        TODO: Implement when official Startup India API endpoint is confirmed.
        Do NOT reverse-engineer or scrape private/login-only pages.
        """
        try:
            from config.settings import get_settings
            api_base_url = getattr(get_settings(), "STARTUP_INDIA_API_BASE_URL", "")
        except Exception as exc:
            return self._failed(start, f"Settings error: {exc}")

        if not api_base_url:
            return self._failed(
                start,
                "STARTUP_INDIA_API_BASE_URL is not configured. "
                "Official Startup India API endpoint required before live enablement. "
                "Do NOT use this mode without an official, publicly documented API endpoint."
            )

        return self._failed(
            start,
            "Startup India API mode not yet implemented. "
            "Requires confirmed official API endpoint and auth scheme. "
            "Set STARTUP_INDIA_SOURCE_MODE=dataset_file to use a local dataset instead."
        )

    # ── File readers ──────────────────────────────────────────────────────────

    @staticmethod
    def _read_json(path: Path) -> list[dict]:
        """Read a JSON file. Supports both array and object-with-items format."""
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # Try common keys
            for key in ("data", "results", "startups", "companies", "items"):
                if isinstance(data.get(key), list):
                    return data[key]
            return [data]
        return []

    @staticmethod
    def _read_csv(path: Path) -> list[dict]:
        """Read a CSV file into a list of dicts."""
        with path.open("r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            return [dict(row) for row in reader]

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _failed(self, start: float, reason: str) -> ProviderRunResult:
        """Return a failed ProviderRunResult."""
        duration_ms = int((time.monotonic() - start) * 1000)
        logger.warning(
            "[StartupIndiaProvider] startup_india_error=%r duration_ms=%d",
            reason[:120], duration_ms,
        )
        return ProviderRunResult(
            source_type=STARTUP_INDIA,
            provider_name=self.provider_name,
            success=False,
            errors=[reason],
            duration_ms=duration_ms,
        )
