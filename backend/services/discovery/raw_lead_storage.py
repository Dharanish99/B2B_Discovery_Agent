"""
Raw lead storage service (DISC-006).

Provides:
  resolve_lead_fields()    — applies resolution rules to populate resolved_* fields
  batch_insert_raw_leads() — batch inserts with dedup and per-row error tolerance
  update_raw_leads_count() — updates searches.raw_leads_found counter
"""

import logging
from typing import Optional

from schemas.raw_lead_schemas import ConfidenceLevel, RawLeadCandidate
from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


# ── Resolution ────────────────────────────────────────────────────────────────

def resolve_lead_fields(candidate: RawLeadCandidate) -> RawLeadCandidate:
    """
    Populate resolved_* fields from API and AI data.

    Resolution rules:
    - resolved_name     = api_name ?? ai_fields.business_name
    - resolved_phone    = api_phone ONLY (never AI-invented — AC-3)
    - resolved_website  = api_website ?? (ai_fields doesn't carry website)
    - resolved_category = ai_fields.category ?? derived from search_query_used
    - resolved_address  = api_address ?? ai_fields.address
    - resolved_location = ai_fields.location ?? from target_location implicit
    - resolved_description = ai_fields.description
    - confidence_level  = HIGH if api_phone else MEDIUM if had_website_content else LOW
    """
    ai = candidate.ai_fields

    # Name
    candidate.resolved_name = candidate.api_name or (ai.business_name if ai else None)

    # Phone — SOURCE ONLY (never AI)
    candidate.resolved_phone = candidate.api_phone

    # Website — source only
    candidate.resolved_website = candidate.api_website

    # Category — from AI if available, else first token of search query
    if ai and ai.category:
        candidate.resolved_category = ai.category
    else:
        # Derive a rough category from the search query (first 3 words)
        words = candidate.search_query_used.split()[:3]
        candidate.resolved_category = " ".join(words) if words else None

    # Address
    candidate.resolved_address = candidate.api_address or (ai.address if ai else None)

    # Location
    candidate.resolved_location = (ai.location if ai else None)

    # Description — AI only
    candidate.resolved_description = (ai.description if ai else None)

    # Confidence
    if candidate.api_phone:
        candidate.confidence_level = ConfidenceLevel.HIGH
    elif candidate.had_website_content:
        candidate.confidence_level = ConfidenceLevel.MEDIUM
    elif ai and ai.confidence == ConfidenceLevel.MEDIUM:
        candidate.confidence_level = ConfidenceLevel.MEDIUM
    else:
        candidate.confidence_level = ConfidenceLevel.LOW

    return candidate


# ── Dedup check ───────────────────────────────────────────────────────────────

def _get_existing_source_urls(search_id: str) -> set[str]:
    """
    Return the set of source_urls already in raw_leads for this search_id.
    Used to skip double-inserts on retry.
    """
    client = get_supabase()
    try:
        result = (
            client.table("raw_leads")
            .select("source_url")
            .eq("search_id", search_id)
            .execute()
        )
        return {row["source_url"] for row in (result.data or []) if row.get("source_url")}
    except Exception as exc:
        logger.warning("[raw_lead_storage] Could not fetch existing URLs for dedup: %s", exc)
        return set()


# ── Batch insert ──────────────────────────────────────────────────────────────

def _build_row(search_id: str, candidate: RawLeadCandidate) -> dict:
    """Build the DB insert payload from a resolved candidate."""
    row: dict = {
        "search_id": search_id,
        "business_name": candidate.resolved_name or candidate.api_name or "Unknown",
        "source_url": candidate.source_url,
        "source_type": candidate.source_type.value,
        "search_query_used": candidate.search_query_used,
        "confidence_level": candidate.confidence_level.value,
        "date_found": candidate.date_found.isoformat(),
    }

    # Optional fields — only include if present (avoids overwriting DB defaults)
    if candidate.resolved_category:
        row["category"] = candidate.resolved_category
    if candidate.resolved_location:
        row["location"] = candidate.resolved_location
    if candidate.resolved_address:
        row["address"] = candidate.resolved_address
    if candidate.resolved_phone:
        row["phone"] = candidate.resolved_phone
    if candidate.resolved_website:
        row["website"] = candidate.resolved_website
    if candidate.resolved_description:
        row["description"] = candidate.resolved_description

    # raw_data_json for audit (includes API response + place_id)
    raw_json = candidate.raw_data_json or {}
    if candidate.api_place_id:
        raw_json["place_id"] = candidate.api_place_id
    if candidate.api_rating is not None:
        raw_json["rating"] = candidate.api_rating
    if raw_json:
        row["raw_data_json"] = raw_json

    return row


def batch_insert_raw_leads(
    search_id: str,
    candidates: list[RawLeadCandidate],
) -> int:
    """
    Insert all resolved candidates into raw_leads table.

    Returns count of successfully inserted records.
    Skips candidates that already exist (dedup by source_url).
    On individual insert failure: logs and continues — does not abort batch.
    """
    if not candidates:
        return 0

    client = get_supabase()
    existing_urls = _get_existing_source_urls(search_id)

    inserted = 0
    for candidate in candidates:
        if candidate.source_url in existing_urls:
            logger.debug(
                "[raw_lead_storage] Skipping duplicate source_url=%s", candidate.source_url
            )
            continue

        try:
            row = _build_row(search_id, candidate)
            client.table("raw_leads").insert(row).execute()
            existing_urls.add(candidate.source_url)  # Track locally to avoid re-inserts in same batch
            inserted += 1
        except Exception as exc:
            logger.warning(
                "[raw_lead_storage] Failed to insert candidate name=%r source_url=%r: %s",
                candidate.resolved_name,
                candidate.source_url,
                exc,
            )
            # Continue with next candidate — do not abort batch

    logger.info(
        "[raw_lead_storage] Inserted %d/%d candidates for search_id=%s",
        inserted, len(candidates), search_id,
    )
    return inserted


# ── Counter update ────────────────────────────────────────────────────────────

def update_raw_leads_count(search_id: str, count: int) -> None:
    """Update searches.raw_leads_found = count."""
    client = get_supabase()
    try:
        client.table("searches").update({"raw_leads_found": count}).eq("id", search_id).execute()
        logger.debug("[raw_lead_storage] Updated raw_leads_found=%d for search_id=%s", count, search_id)
    except Exception as exc:
        logger.error("[raw_lead_storage] Failed to update raw_leads_found for search_id=%s: %s", search_id, exc)
