"""
Directory Enrichment Service (Phase 12 — Objective 15).

Reads lead_source_records for a given raw_lead and extracts
useful directory-specific fields (rating, review_count, verified,
product fields, GST fields) from normalized_payload/raw_payload.

Does NOT call Apify again — only reads existing stored evidence.
Updates the raw_lead row with enriched directory data.
"""

from __future__ import annotations

import logging
from typing import Optional

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


def enrich_lead_from_directory_records(raw_lead_id: str) -> bool:
    """
    Read lead_source_records for this lead and enrich the raw_lead row.

    Extracts:
      - rating, review_count, verified (from directory payloads)
      - product_or_service, products (from IndiaMART payloads)
      - gst fields (from IndiaMART normalized_payload)

    Returns True if any enrichment data was applied.
    """
    client = get_supabase()

    try:
        records_result = (
            client.table("lead_source_records")
            .select("*")
            .eq("raw_lead_id", raw_lead_id)
            .execute()
        )
        records = records_result.data or []
    except Exception as exc:
        logger.warning(
            "[directory_enrichment] Failed to fetch source records for lead %s: %s",
            raw_lead_id, exc,
        )
        return False

    if not records:
        return False

    # Aggregate enrichment data from all source records
    update_payload: dict = {}

    for record in records:
        normalized = record.get("normalized_payload") or {}
        raw        = record.get("raw_payload") or {}

        # Rating — take highest
        for key in ("rating", "ratings", "starRating"):
            val = normalized.get(key) or raw.get(key)
            if val is not None:
                try:
                    new_rating = float(val)
                    existing   = update_payload.get("rating") or 0.0
                    update_payload["rating"] = max(existing, new_rating)
                except (ValueError, TypeError):
                    pass

        # Review count — take highest
        for key in ("review_count", "reviewCount", "reviews"):
            val = normalized.get(key) or raw.get(key)
            if val is not None:
                try:
                    new_count = int(str(val).replace(",", ""))
                    existing  = update_payload.get("review_count") or 0
                    update_payload["review_count"] = max(existing, new_count)
                except (ValueError, TypeError):
                    pass

        # Verified — True if any source says verified
        if normalized.get("verified") or raw.get("verified") or raw.get("isVerified") or raw.get("trustSeal"):
            update_payload["verified"] = True

        # Product/service (IndiaMART-specific)
        if not update_payload.get("product_or_service"):
            product = normalized.get("product_or_service") or raw.get("productName") or raw.get("product")
            if product:
                update_payload["product_or_service"] = str(product)[:500]

    if not update_payload:
        return False

    # Apply enrichment update to raw_leads
    try:
        client.table("raw_leads").update(update_payload).eq("id", raw_lead_id).execute()
        logger.debug(
            "[directory_enrichment] Enriched lead %s with %s",
            raw_lead_id, list(update_payload.keys()),
        )
        return True
    except Exception as exc:
        logger.warning(
            "[directory_enrichment] Failed to update lead %s: %s", raw_lead_id, exc
        )
        return False


def enrich_search_leads_from_directory(search_id: str, max_leads: int = 100) -> int:
    """
    Run directory enrichment for all raw leads in a search.

    Returns count of successfully enriched leads.
    """
    client = get_supabase()

    try:
        result = (
            client.table("raw_leads")
            .select("id")
            .eq("search_id", search_id)
            .limit(max_leads)
            .execute()
        )
        lead_ids = [row["id"] for row in (result.data or [])]
    except Exception as exc:
        logger.error("[directory_enrichment] Failed to fetch leads for search %s: %s", search_id, exc)
        return 0

    enriched = 0
    for raw_lead_id in lead_ids:
        if enrich_lead_from_directory_records(str(raw_lead_id)):
            enriched += 1

    logger.info(
        "[directory_enrichment] Enriched %d/%d leads for search_id=%s",
        enriched, len(lead_ids), search_id,
    )
    return enriched
