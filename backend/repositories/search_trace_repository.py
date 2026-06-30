"""Persistence for structured search trace events."""

from __future__ import annotations

import logging
from typing import Any

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


def create_event(event: dict[str, Any]) -> dict[str, Any] | None:
    result = get_supabase().table("search_trace_events").insert(event).execute()
    rows = result.data or []
    return rows[0] if rows else None


def bulk_create_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not events:
        return []
    result = get_supabase().table("search_trace_events").insert(events).execute()
    return result.data or []


def count_events(search_id: str) -> int:
    result = (
        get_supabase()
        .table("search_trace_events")
        .select("id", count="exact")
        .eq("search_id", search_id)
        .execute()
    )
    return int(result.count or 0)


def get_next_event_index(search_id: str) -> int:
    result = (
        get_supabase()
        .table("search_trace_events")
        .select("event_index")
        .eq("search_id", search_id)
        .order("event_index", desc=True)
        .limit(1)
        .execute()
    )
    rows = result.data or []
    if not rows:
        return 1
    return int(rows[0].get("event_index") or 0) + 1


def get_events_for_search(
    search_id: str,
    user_id: str | None = None,
    *,
    stage: str | None = None,
    severity: str | None = None,
    provider: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch trace events, optionally enforcing ownership through searches."""
    if user_id is not None and not _search_belongs_to_user(search_id, user_id):
        return [], -1

    query = (
        get_supabase()
        .table("search_trace_events")
        .select("*", count="exact")
        .eq("search_id", search_id)
    )
    if stage:
        query = query.eq("stage", stage)
    if severity:
        query = query.eq("severity", severity)
    if provider:
        query = query.eq("provider", provider)

    result = (
        query.order("event_index")
        .range(offset, offset + limit - 1)
        .execute()
    )
    return result.data or [], int(result.count or 0)


def get_trace_summary(search_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    if user_id is not None and not _search_belongs_to_user(search_id, user_id):
        return None
    result = (
        get_supabase()
        .table("searches")
        .select("trace_summary")
        .eq("id", search_id)
        .limit(1)
        .execute()
    )
    rows = result.data or []
    if not rows:
        return None
    return rows[0].get("trace_summary") or {}


def update_trace_summary(search_id: str, summary: dict[str, Any], last_event: str | None, event_count: int) -> None:
    get_supabase().table("searches").update({
        "trace_summary": summary,
        "last_trace_event": last_event,
        "trace_event_count": event_count,
    }).eq("id", search_id).execute()


def delete_events_for_search(search_id: str) -> None:
    get_supabase().table("search_trace_events").delete().eq("search_id", search_id).execute()


def _search_belongs_to_user(search_id: str, user_id: str) -> bool:
    result = (
        get_supabase()
        .table("searches")
        .select("id,user_id")
        .eq("id", search_id)
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )
    return bool(result.data)
