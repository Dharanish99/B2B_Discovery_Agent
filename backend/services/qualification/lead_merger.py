"""
Lead Merger (QUAL-003).

Selects the canonical lead from a duplicate group and merges the best
available fields from all group members into a single QualifiedLeadRecord.

Merge rules follow a strict field-by-field priority policy (see docstrings).
No AI calls — pure field merging. ADR-004.

The merge always:
  - Preserves business_name from the canonical lead (never overwritten)
  - Carries forward the best non-null phone from any group member
  - Takes the longest non-null address (more detail = better)
  - Takes the longest non-null description
  - Takes the maximum website_quality_score
  - Takes the highest confidence_level
  - Unions services_offered (deduplicated, capped at 10)
  - Merges social_links (first non-null per platform wins)
  - Records earliest date_found across all members
"""

from __future__ import annotations

import logging
import re
import string

from schemas.qualification_schemas import DuplicateGroup, QualifiedLeadRecord

logger = logging.getLogger(__name__)

_CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}
_SOURCE_RANK     = {"google_places": 3, "tavily": 2, "public_web": 1}


# ── Canonical selection ───────────────────────────────────────────────────────

def select_canonical(group: DuplicateGroup, leads_by_id: dict[str, dict]) -> dict:
    """
    Return the canonical lead dict for the group.
    Uses canonical_id already pre-computed by the duplicate detector.
    """
    return leads_by_id[group.canonical_id]


# ── Field merge helpers ────────────────────────────────────────────────────────

def _best_non_null(*values):
    """Return the first non-null, non-empty value from the arguments."""
    for v in values:
        if v is not None and v != "":
            return v
    return None


def _longest(*values: str | None) -> str | None:
    """Return the longest non-null string."""
    candidates = [v for v in values if v]
    if not candidates:
        return None
    return max(candidates, key=len)


def _max_score(*values: int | None) -> int | None:
    """Return the maximum non-null integer."""
    candidates = [v for v in values if v is not None]
    return max(candidates) if candidates else None


def _highest_confidence(*values: str | None) -> str:
    """Return the highest confidence level across the provided values."""
    best_rank = 0
    best_conf = "low"
    for v in values:
        rank = _CONFIDENCE_RANK.get(v or "low", 1)
        if rank > best_rank:
            best_rank = rank
            best_conf = v or "low"
    return best_conf


def _merge_services(groups_of_services: list[list[str]]) -> list[str]:
    """
    Union all services, deduplicate case-insensitively, cap at 10.
    Canonical casing is taken from the first occurrence of each normalised service.
    """
    seen_norm: dict[str, str] = {}  # norm → original casing
    for services in groups_of_services:
        for svc in (services or []):
            norm = svc.lower().strip()
            if norm and norm not in seen_norm:
                seen_norm[norm] = svc.strip()
    return list(seen_norm.values())[:10]


def _merge_social_links(maps: list[dict | None]) -> dict | None:
    """
    Merge multiple social_links maps. First non-null value per platform wins.
    Returns None if no social data.
    """
    merged: dict = {}
    for m in maps:
        if not m:
            continue
        for platform, url in m.items():
            if url and platform not in merged:
                merged[platform] = url
    return merged if merged else None


def _earliest_date(*dates: str | None) -> str | None:
    """Return the lexicographically smallest ISO-format date string (earliest)."""
    candidates = [d for d in dates if d]
    return min(candidates) if candidates else None


# ── Main merge function ───────────────────────────────────────────────────────

def merge_group(
    group: DuplicateGroup,
    leads_by_id: dict[str, dict],
) -> QualifiedLeadRecord:
    """
    Merge all members of a duplicate group into one QualifiedLeadRecord.

    Args:
        group:        DuplicateGroup from duplicate_detector.
        leads_by_id:  Dict mapping raw_lead_id → lead dict.

    Returns:
        QualifiedLeadRecord ready for DB insert (search_id is set by caller).
    """
    members = [leads_by_id[mid] for mid in group.member_ids if mid in leads_by_id]
    canonical = leads_by_id.get(group.canonical_id) or (members[0] if members else {})

    # ── business_name: always from canonical, never overwritten ───────────────
    business_name = canonical.get("business_name") or ""

    # ── phone: first non-null across all members ──────────────────────────────
    phone = _best_non_null(*[m.get("phone") for m in members])

    # ── email: first non-null across all members ──────────────────────────────
    email = _best_non_null(*[m.get("email") for m in members])

    # ── website: canonical first, then google_places member, then any ─────────
    website = canonical.get("website")
    if not website:
        # Try to find a google_places member with a website
        for m in members:
            if m.get("source_type") == "google_places" and m.get("website"):
                website = m["website"]
                break
    if not website:
        website = _best_non_null(*[m.get("website") for m in members])

    # ── address: longest across all members ───────────────────────────────────
    address = _longest(*[m.get("address") for m in members])

    # ── description: longest non-null from description or enriched_description ─
    all_descriptions = (
        [m.get("description") for m in members] +
        [m.get("enriched_description") for m in members]
    )
    description = _longest(*all_descriptions)

    # ── category: canonical first, then first non-null from any member ─────────
    category = canonical.get("category") or _best_non_null(*[m.get("category") for m in members])

    # ── location: canonical first, then first non-null ─────────────────────────
    location = (
        canonical.get("resolved_location") or
        canonical.get("location") or
        _best_non_null(*[m.get("resolved_location") or m.get("location") for m in members])
    )

    # ── services_offered: union, deduplicated, capped at 10 ───────────────────
    all_service_lists = [
        m.get("services_offered") or [] for m in members
    ]
    services_offered = _merge_services(all_service_lists)

    # ── social_links: merge all maps ──────────────────────────────────────────
    all_social_maps = [m.get("social_links") for m in members]
    social_links = _merge_social_links(all_social_maps)

    # ── website_quality_score: maximum across all members ─────────────────────
    website_quality_score = _max_score(*[m.get("website_quality_score") for m in members])

    # ── confidence_level: highest across all members ───────────────────────────
    confidence_level = _highest_confidence(*[m.get("confidence_level") for m in members])

    # ── merged_sources: deduplicated sorted list of source_types ──────────────
    merged_sources = sorted({m.get("source_type", "unknown") for m in members if m.get("source_type")})

    # ── date_found: earliest across all members ───────────────────────────────
    date_found = _earliest_date(*[m.get("date_found") for m in members])

    return QualifiedLeadRecord(
        search_id             = "",            # set by orchestrator
        raw_lead_id           = group.canonical_id,
        duplicate_group_id    = group.group_id,
        merged_sources        = merged_sources,
        business_name         = business_name,
        category              = category,
        location              = location,
        address               = address,
        phone                 = phone,
        email                 = email,
        website               = website,
        description           = description,
        source_url            = canonical.get("source_url") or "",
        source_type           = canonical.get("source_type") or "unknown",
        confidence_level      = confidence_level,
        services_offered      = services_offered,
        social_links          = social_links,
        website_quality_score = website_quality_score,
        date_found            = date_found,
    )
