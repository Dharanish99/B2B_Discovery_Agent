"""Structured per-search trace service."""

from __future__ import annotations

import logging
import time
from typing import Any

from config.settings import get_settings
from repositories import search_trace_repository as repo
from services.observability.redaction import (
    redact_sensitive_data,
    safe_metadata,
    sanitize_error_message,
)

logger = logging.getLogger(__name__)

_EVENT_INDEX_CACHE: dict[str, int] = {}


class SearchTraceService:
    """Best-effort trace recorder. Public methods never raise."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def enabled(self) -> bool:
        return bool(getattr(self.settings, "SEARCH_TRACE_ENABLED", True))

    def start_search(self, search_id: str, metadata: dict | None = None) -> None:
        self.record_event(
            search_id=search_id,
            stage="search_lifecycle",
            event_type="started",
            status="started",
            severity="info",
            message="Search worker started.",
            metadata=metadata or {},
        )

    def complete_search(self, search_id: str, metadata: dict | None = None, duration_ms: int | None = None) -> None:
        self.record_event(
            search_id=search_id,
            stage="search_lifecycle",
            event_type="completed",
            status="completed",
            severity="info",
            message="Search completed.",
            metadata=metadata or {},
            duration_ms=duration_ms,
        )
        self.build_trace_summary(search_id)

    def record_decision(self, search_id: str, stage: str, message: str, metadata: dict | None = None) -> None:
        self.record_event(
            search_id=search_id,
            stage=stage,
            event_type="decision",
            status="completed",
            severity="info",
            message=message,
            metadata=metadata or {},
        )

    def record_provider_started(
        self,
        search_id: str,
        provider: str,
        source_type: str,
        metadata: dict | None = None,
    ) -> None:
        self.record_event(
            search_id=search_id,
            stage="provider_run",
            event_type="started",
            status="started",
            severity="info",
            message="Provider started.",
            provider=provider,
            source_type=source_type,
            metadata=metadata or {},
        )

    def record_provider_completed(
        self,
        search_id: str,
        provider: str,
        source_type: str,
        counts: dict | None = None,
        metadata: dict | None = None,
        duration_ms: int | None = None,
    ) -> None:
        event_type = "zero_results" if not (counts or {}).get("raw_items") and not (counts or {}).get("normalized") else "completed"
        self.record_event(
            search_id=search_id,
            stage="provider_run",
            event_type=event_type,
            status="success" if event_type == "completed" else "completed",
            severity="info" if event_type == "completed" else "warning",
            message="Provider completed." if event_type == "completed" else "Provider completed but returned zero results.",
            provider=provider,
            source_type=source_type,
            counts=counts or {},
            metadata=metadata or {},
            duration_ms=duration_ms,
        )

    def record_provider_skipped(
        self,
        search_id: str,
        provider: str,
        source_type: str,
        reason: str,
        status: str = "skipped",
    ) -> None:
        self.record_event(
            search_id=search_id,
            stage="provider_run",
            event_type="disabled" if status == "disabled" else "skipped",
            status=status,
            severity="warning",
            message="Provider skipped.",
            provider=provider,
            source_type=source_type,
            metadata={"reason": reason},
        )

    def record_provider_failed(
        self,
        search_id: str,
        provider: str,
        source_type: str,
        error: Any,
        metadata: dict | None = None,
    ) -> None:
        self.record_event(
            search_id=search_id,
            stage="provider_run",
            event_type="failed",
            status="partial",
            severity="warning",
            message="Provider failed gracefully. Search will continue with remaining providers.",
            provider=provider,
            source_type=source_type,
            metadata=metadata or {},
            error_code=type(error).__name__,
            error_message=sanitize_error_message(error),
        )

    def record_counts(self, search_id: str, stage: str, message: str, counts: dict, metadata: dict | None = None) -> None:
        self.record_event(
            search_id=search_id,
            stage=stage,
            event_type="metric",
            status="completed",
            severity="info",
            message=message,
            counts=counts,
            metadata=metadata or {},
        )

    def record_warning(self, search_id: str, stage: str, message: str, metadata: dict | None = None) -> None:
        self.record_event(
            search_id=search_id,
            stage=stage,
            event_type="warning",
            status="warning",
            severity="warning",
            message=message,
            metadata=metadata or {},
        )

    def record_error(self, search_id: str, stage: str, message: str, error: Any, metadata: dict | None = None) -> None:
        self.record_event(
            search_id=search_id,
            stage=stage,
            event_type="failed",
            status="failed",
            severity="error",
            message=message,
            metadata=metadata or {},
            error_code=type(error).__name__,
            error_message=sanitize_error_message(error),
        )

    def record_event(
        self,
        *,
        search_id: str,
        stage: str,
        event_type: str,
        status: str,
        severity: str,
        message: str,
        provider: str | None = None,
        source_type: str | None = None,
        duration_ms: int | None = None,
        counts: dict | None = None,
        metadata: dict | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if not self.enabled:
            return

        try:
            max_events = int(getattr(self.settings, "SEARCH_TRACE_MAX_EVENTS_PER_SEARCH", 500))
            current_count = repo.count_events(search_id) if getattr(self.settings, "SEARCH_TRACE_STORE_DB", True) else 0
            if getattr(self.settings, "SEARCH_TRACE_STORE_DB", True) and current_count >= max_events:
                self._console(search_id, stage, severity, "Trace event limit reached; dropping event.")
                return

            event_index = self._next_index(search_id)
            event = {
                "search_id": search_id,
                "event_index": event_index,
                "stage": stage,
                "event_type": event_type,
                "status": status,
                "severity": severity,
                "message": str(message)[:500],
                "provider": provider,
                "source_type": source_type,
                "duration_ms": duration_ms,
                "counts": safe_metadata(counts or {}),
                "metadata": safe_metadata(metadata or {}),
                "error_code": error_code,
                "error_message": sanitize_error_message(error_message) if error_message else None,
            }

            if getattr(self.settings, "SEARCH_TRACE_STORE_DB", True):
                repo.create_event(event)
                repo.update_trace_summary(search_id, {}, event["message"], current_count + 1)

            self._console(search_id, stage, severity, event["message"], event)
        except Exception as exc:
            logger.warning("[search_trace] Trace write failed for search_id=%s: %s", search_id, exc)

    def build_trace_summary(self, search_id: str) -> dict[str, Any]:
        if not self.enabled:
            return {}
        try:
            events, total = repo.get_events_for_search(search_id, limit=500, offset=0)
            summary = _build_summary_from_events(events)
            repo.update_trace_summary(
                search_id,
                redact_sensitive_data(summary),
                events[-1]["message"] if events else None,
                total,
            )
            return summary
        except Exception as exc:
            logger.warning("[search_trace] Could not build trace summary for search_id=%s: %s", search_id, exc)
            return {}

    def get_events_for_search(self, search_id: str, user_id: str | None = None, **filters) -> tuple[list[dict], int]:
        if not self.enabled:
            return [], 0
        try:
            return repo.get_events_for_search(search_id, user_id, **filters)
        except Exception as exc:
            logger.warning("[search_trace] Could not fetch events for search_id=%s: %s", search_id, exc)
            return [], 0

    def _next_index(self, search_id: str) -> int:
        if search_id not in _EVENT_INDEX_CACHE:
            _EVENT_INDEX_CACHE[search_id] = repo.get_next_event_index(search_id)
        idx = _EVENT_INDEX_CACHE[search_id]
        _EVENT_INDEX_CACHE[search_id] += 1
        return idx

    def _console(self, search_id: str, stage: str, severity: str, message: str, event: dict | None = None) -> None:
        if not getattr(self.settings, "SEARCH_TRACE_LOG_CONSOLE", True):
            return
        log = getattr(logger, "warning" if severity == "warning" else "error" if severity in {"error", "critical"} else "info")
        log("[trace] search_id=%s stage=%s %s", search_id, stage, message)


def get_search_trace_service() -> SearchTraceService:
    return SearchTraceService()


def _build_summary_from_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "search_type": None,
        "search_mode": None,
        "selected_sources": [],
        "skipped_sources": [],
        "provider_results": {},
        "enrichment": {},
        "scoring": {},
        "main_warnings": [],
    }

    for event in events:
        stage = event.get("stage")
        event_type = event.get("event_type")
        provider = event.get("provider")
        source_type = event.get("source_type")
        metadata = event.get("metadata") or {}
        counts = event.get("counts") or {}

        if stage == "source_router":
            summary["search_type"] = metadata.get("detected_search_type") or metadata.get("search_type") or summary["search_type"]
            summary["search_mode"] = metadata.get("search_mode") or summary["search_mode"]
            selected = metadata.get("selected_sources") or []
            if selected:
                summary["selected_sources"] = selected
            skipped = metadata.get("skipped_sources") or []
            if isinstance(skipped, dict):
                skipped = [{"source": k, "reason": v} for k, v in skipped.items()]
            if skipped:
                summary["skipped_sources"] = skipped

        if stage in {"provider_run", "provider_registry"}:
            key = source_type or provider
            if key:
                result = summary["provider_results"].setdefault(key, {})
                result["provider"] = provider
                result["status"] = event.get("status")
                if counts:
                    result.update(counts)
                if metadata.get("reason"):
                    result["reason"] = metadata.get("reason")
                if event.get("error_message"):
                    result["error_message"] = event.get("error_message")

        if stage in {"enrichment", "website_enrichment", "playwright_fetch", "directory_enrichment"}:
            summary["enrichment"].update(counts)
            summary["enrichment"].update({k: v for k, v in metadata.items() if isinstance(v, (int, float, bool, str))})

        if stage == "scoring":
            summary["scoring"].update(counts)
            summary["scoring"].update(metadata)

        if event.get("severity") in {"warning", "error", "critical"}:
            msg = event.get("message")
            if msg and msg not in summary["main_warnings"]:
                summary["main_warnings"].append(msg)

        if event_type in {"disabled", "skipped"} and source_type:
            reason = metadata.get("reason") or event.get("message")
            item = {"source": source_type, "reason": reason}
            if item not in summary["skipped_sources"]:
                summary["skipped_sources"].append(item)

    if summary["scoring"].get("not_relevant") and summary["scoring"].get("total_scored"):
        if summary["scoring"]["not_relevant"] == summary["scoring"]["total_scored"]:
            warning = "All leads were labelled Not Relevant."
            if warning not in summary["main_warnings"]:
                summary["main_warnings"].append(warning)

    return summary
