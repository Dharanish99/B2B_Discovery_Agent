"""
Lead Service Layer (Phase 9).

Thin business logic layer between routes and the DB repository.
Responsibilities:
  - Call leads_repository functions
  - Normalise optional fields (ensure nulls, not missing keys)
  - Format factor_breakdown (JSONB dict → clean Python dict)
  - Enforce limit cap (max 200)

Does NOT make AI calls. Does NOT write to the DB.
"""

import logging
from typing import Optional
from uuid import UUID

from database.leads_repository import get_leads_for_search, get_lead_by_id

logger = logging.getLogger(__name__)

MAX_LIMIT = 200


def _normalise_lead(lead: dict) -> dict:
    """
    Ensure all optional fields are present as keys (None rather than missing).
    Converts factor_breakdown from raw JSONB to a clean dict.
    """
    optional_fields = [
        "category", "location", "address", "phone", "email", "website",
        "source_type", "match_reason", "suggested_action",
        "confidence_level", "date_found", "description",
        "duplicate_group_id", "factor_breakdown",
        "services_offered", "social_links", "website_quality_score",
        "source_platform", "source_confidence", "sources_found",
        "merged_from_raw_lead_ids", "data_conflicts", "enrichment_summary",
        "enrichment_status", "enrichment_errors", "enrichment_evidence",
        "startup_enrichment", "startup_source_confidence", "startup_stage",
        "startup_sector", "startup_funding_status", "startup_founders",
        "startup_investors", "startup_founded_year", "dpiit_recognized",
    ]
    for field in optional_fields:
        if field not in lead:
            lead[field] = None

    # factor_breakdown: Supabase returns JSONB as dict already; ensure dict or None
    fb = lead.get("factor_breakdown")
    if fb is not None and not isinstance(fb, dict):
        try:
            import json
            lead["factor_breakdown"] = json.loads(fb)
        except Exception:
            lead["factor_breakdown"] = None

    for field in [
        "sources_found", "merged_from_raw_lead_ids", "data_conflicts",
        "startup_founders", "startup_investors",
    ]:
        value = lead.get(field)
        if value is None:
            lead[field] = []
        elif not isinstance(value, list):
            try:
                import json
                parsed = json.loads(value) if isinstance(value, str) else value
                lead[field] = parsed if isinstance(parsed, list) else []
            except Exception:
                lead[field] = []

    for field in ["enrichment_evidence", "startup_enrichment"]:
        value = lead.get(field)
        if value is not None and not isinstance(value, dict):
            try:
                import json
                parsed = json.loads(value) if isinstance(value, str) else value
                lead[field] = parsed if isinstance(parsed, dict) else None
            except Exception:
                lead[field] = None

    return lead


def fetch_leads_for_search(
    search_id: str,
    user_id: UUID,
    label_filter: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """
    Fetch and normalise the ranked lead list for a search.

    Caps limit at MAX_LIMIT (200). Returns (leads, total).
    Propagates ValueError for ownership failures (caller returns 403/404).
    """
    limit = min(limit, MAX_LIMIT)
    offset = max(offset, 0)

    leads, total = get_leads_for_search(
        search_id=search_id,
        user_id=user_id,
        label_filter=label_filter,
        limit=limit,
        offset=offset,
    )

    normalised = [_normalise_lead(lead) for lead in leads]
    logger.debug(
        "[lead_service] fetch_leads_for_search: search_id=%s returned=%d total=%d",
        search_id, len(normalised), total,
    )
    return normalised, total


def fetch_lead_by_id(lead_id: str, user_id: UUID) -> Optional[dict]:
    """
    Fetch and normalise a single lead record.
    Returns None if not found.
    Propagates ValueError for ownership failures.
    """
    lead = get_lead_by_id(lead_id=lead_id, user_id=user_id)
    if lead is None:
        return None

    lead = _normalise_lead(lead)
    logger.debug("[lead_service] fetch_lead_by_id: lead_id=%s", lead_id)
    return lead
