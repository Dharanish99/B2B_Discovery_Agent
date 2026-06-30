"""
Cross-Source Matcher (Phase 12 — Objective 11).

Detects when the same real-world business appears from multiple discovery
sources and merges them into a single canonical lead.

Raw leads are NEVER deleted — they remain as audit trail.
Only the canonical merged lead moves forward to qualification.

Matching signals (in priority order):
  1. Exact GSTIN match (IndiaMART)         → strong match (Phase 14)
  2. Exact normalized phone match          → strong match
  3. Exact website domain match            → strong match
  4. Name similarity >= 0.88 + same city  → strong match
  5. Name similarity >= 0.78 + address similarity >= 0.70 → probable match

Uses difflib.SequenceMatcher — no heavy fuzzy library required.
Thresholds are conservative to avoid false merges.

Usage:
    results = match_leads(leads)
    # Each CrossSourceMatchResult has one canonical lead and its matched_leads
"""

from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher
from typing import Optional
from urllib.parse import urlparse

from schemas.discovery_v2_schemas import CrossSourceMatchResult, RawLeadNormalized

logger = logging.getLogger(__name__)

# ── Thresholds ────────────────────────────────────────────────────────────────
_NAME_STRONG_THRESHOLD    = 0.88  # name similarity + same city → strong match
_NAME_PROBABLE_THRESHOLD  = 0.78  # name similarity + address similarity → probable
_ADDRESS_THRESHOLD        = 0.70  # address similarity for probable match


def _normalize_for_match(text: Optional[str]) -> str:
    """Lowercase, strip punctuation/spaces — for comparison only."""
    if not text:
        return ""
    s = text.lower()
    s = re.sub(r"[^\w\s]", "", s)   # remove punctuation
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _extract_domain(website: Optional[str]) -> Optional[str]:
    """Extract bare domain (no www, no path) from a website URL."""
    if not website:
        return None
    try:
        parsed = urlparse(website if "://" in website else "https://" + website)
        domain = parsed.netloc.lower()
        if domain.startswith("www."):
            domain = domain[4:]
        return domain if "." in domain else None
    except Exception:
        return None


def _normalize_phone(phone: Optional[str]) -> Optional[str]:
    """Extract only digits from a phone number for comparison."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    # Use last 10 digits for matching (handles +91 prefix differences)
    return digits[-10:] if len(digits) >= 10 else digits if digits else None


def _extract_gstin(lead: RawLeadNormalized) -> Optional[str]:
    """
    Extract and normalize GSTIN from lead's normalized_payload.
    GSTIN is a 15-character alphanumeric unique supplier identifier.
    Returns None if not present or format is invalid.
    """
    payload = lead.normalized_payload or {}
    for key in ("gstin", "gstNumber", "gst"):
        val = payload.get(key)
        if isinstance(val, str):
            cleaned = re.sub(r"\s+", "", val).upper()
            if len(cleaned) >= 15:  # GSTIN is exactly 15 chars
                return cleaned
    return None


def _extract_cin(lead: RawLeadNormalized) -> Optional[str]:
    """
    Extract and normalize CIN (Company Identification Number) from startup_enrichment
    or normalized_payload. CIN is a 21-character alphanumeric identifier.
    Returns None if not present or format is invalid. (Phase 17)
    """
    for container in (lead.startup_enrichment, lead.normalized_payload or {}):
        val = container.get("cin") if container else None
        if val and isinstance(val, str):
            cleaned = re.sub(r"\s+", "", val).upper()
            if len(cleaned) >= 15:  # CIN starts with L/U + 5 digits + 2 letters...
                return cleaned
    return None


def _extract_dpiit_number(lead: RawLeadNormalized) -> Optional[str]:
    """
    Extract DPIIT recognition number from startup_enrichment.
    Used as a strong match signal for startup leads. (Phase 17)
    """
    enrichment = lead.startup_enrichment or {}
    for key in ("dpiit_number", "recognitionNumber", "dpiit_recognition_number"):
        val = enrichment.get(key)
        if val and isinstance(val, str) and val.strip():
            return val.strip().upper()
    return None


def _similarity(a: str, b: str) -> float:
    """Compute SequenceMatcher ratio between two strings."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _pick_canonical(leads: list[RawLeadNormalized]) -> RawLeadNormalized:
    """
    Pick the best canonical lead from a group of matched leads.

    Priority: highest source_confidence → most complete fields.
    Merges phone/email/website from across the group into the canonical.
    """
    # Sort by source_confidence descending
    sorted_leads = sorted(leads, key=lambda l: l.source_confidence, reverse=True)
    canonical = sorted_leads[0].model_copy(deep=True)

    # Merge missing fields from lower-confidence sources
    for other in sorted_leads[1:]:
        if not canonical.phone and other.phone:
            canonical.phone = other.phone
        if not canonical.email and other.email:
            canonical.email = other.email
        if not canonical.website and other.website:
            canonical.website = other.website
        if not canonical.address and other.address:
            canonical.address = other.address
        if not canonical.location and other.location:
            canonical.location = other.location
        if canonical.rating is None and other.rating is not None:
            canonical.rating = other.rating
        # Phase 14: Preserve IndiaMART product/supplier fields in canonical lead
        if not canonical.product_or_service and other.product_or_service:
            canonical.product_or_service = other.product_or_service
        if not canonical.products and other.products:
            canonical.products = other.products
        # Merge normalized_payload: IndiaMART fields supplement other sources
        if other.normalized_payload:
            merged_payload = dict(other.normalized_payload)
            if canonical.normalized_payload:
                # canonical takes priority; other only fills missing keys
                merged_payload.update(canonical.normalized_payload)
            canonical.normalized_payload = merged_payload
        # Phase 17: Merge startup_enrichment fields
        if other.startup_enrichment:
            from services.startups.startup_schemas import merge_startup_enrichments
            canonical.startup_enrichment = merge_startup_enrichments(
                canonical.startup_enrichment or {},
                other.startup_enrichment,
            )

    return canonical


def _detect_conflicts(leads: list[RawLeadNormalized]) -> list[str]:
    """
    Detect data conflicts across a group of matched leads.

    Returns a list of human-readable conflict strings.
    """
    conflicts: list[str] = []

    phones = {_normalize_phone(l.phone) for l in leads if l.phone}
    if len(phones) > 1:
        conflicts.append("conflicting_phone")

    domains = {_extract_domain(l.website) for l in leads if l.website}
    if len(domains) > 1:
        conflicts.append("conflicting_website")

    locations = {_normalize_for_match(l.location) for l in leads if l.location}
    if len(locations) > 1:
        conflicts.append("conflicting_location")

    return conflicts


def match_leads(
    leads: list[RawLeadNormalized],
) -> list[CrossSourceMatchResult]:
    """
    Group raw leads from multiple sources into canonical merged leads.

    Algorithm:
      1. Build match groups using phone, domain, and name+city signals.
      2. Union-find approach: merge groups that share members.
      3. For each group, pick the canonical lead and detect conflicts.
      4. Singleton leads (no match found) become their own CrossSourceMatchResult.

    Args:
        leads: All normalized leads from all providers for one search.

    Returns:
        list[CrossSourceMatchResult] — one entry per canonical lead.
        Total canonical lead count <= raw lead count.
    """
    if not leads:
        return []

    n = len(leads)
    # Union-Find parent array
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py

    # ── Build index structures ────────────────────────────────────────────────
    phone_index:  dict[str, list[int]] = {}
    domain_index: dict[str, list[int]] = {}
    gstin_index:  dict[str, list[int]] = {}  # Phase 14: IndiaMART GSTIN index
    cin_index:    dict[str, list[int]] = {}  # Phase 17: Startup CIN index
    dpiit_index:  dict[str, list[int]] = {}  # Phase 17: DPIIT recognition number index

    for i, lead in enumerate(leads):
        phone_key = _normalize_phone(lead.phone)
        if phone_key:
            phone_index.setdefault(phone_key, []).append(i)

        domain_key = _extract_domain(lead.website)
        if domain_key:
            domain_index.setdefault(domain_key, []).append(i)

        gstin_key = _extract_gstin(lead)  # Phase 14
        if gstin_key:
            gstin_index.setdefault(gstin_key, []).append(i)

        cin_key = _extract_cin(lead)  # Phase 17: startup CIN
        if cin_key:
            cin_index.setdefault(cin_key, []).append(i)

        dpiit_key = _extract_dpiit_number(lead)  # Phase 17: DPIIT recognition number
        if dpiit_key:
            dpiit_index.setdefault(dpiit_key, []).append(i)

    # ── GSTIN matches (strongest — unique supplier identifier) ────────────────
    for indices in gstin_index.values():
        if len(indices) > 1:
            for j in range(1, len(indices)):
                union(indices[0], indices[j])
                logger.debug(
                    "[cross_source_matcher] GSTIN match: '%s' ↔ '%s'",
                    leads[indices[0]].business_name,
                    leads[indices[j]].business_name,
                )

    # ── CIN matches (Phase 17 — unique company identifier for startups) ────────
    for indices in cin_index.values():
        if len(indices) > 1:
            for j in range(1, len(indices)):
                union(indices[0], indices[j])
                logger.debug(
                    "[cross_source_matcher] CIN match: '%s' ↔ '%s'",
                    leads[indices[0]].business_name,
                    leads[indices[j]].business_name,
                )

    # ── DPIIT recognition number matches (Phase 17) ────────────────────────────
    for indices in dpiit_index.values():
        if len(indices) > 1:
            for j in range(1, len(indices)):
                union(indices[0], indices[j])
                logger.debug(
                    "[cross_source_matcher] DPIIT match: '%s' ↔ '%s'",
                    leads[indices[0]].business_name,
                    leads[indices[j]].business_name,
                )

    # ── Phone matches (strong) ────────────────────────────────────────────────
    for indices in phone_index.values():
        if len(indices) > 1:
            for j in range(1, len(indices)):
                union(indices[0], indices[j])
                logger.debug(
                    "[cross_source_matcher] Phone match: '%s' ↔ '%s'",
                    leads[indices[0]].business_name,
                    leads[indices[j]].business_name,
                )

    # ── Domain matches (strong) ───────────────────────────────────────────────
    for indices in domain_index.values():
        if len(indices) > 1:
            for j in range(1, len(indices)):
                union(indices[0], indices[j])
                logger.debug(
                    "[cross_source_matcher] Domain match: '%s' ↔ '%s'",
                    leads[indices[0]].business_name,
                    leads[indices[j]].business_name,
                )

    # ── Name + city / address similarity ─────────────────────────────────────
    # O(n²) — acceptable for typical discovery batch sizes (< 200 leads)
    for i in range(n):
        for j in range(i + 1, n):
            if find(i) == find(j):
                continue  # already merged

            name_i = _normalize_for_match(leads[i].business_name)
            name_j = _normalize_for_match(leads[j].business_name)
            name_sim = _similarity(name_i, name_j)

            if name_sim >= _NAME_STRONG_THRESHOLD:
                city_i = _normalize_for_match(leads[i].location)
                city_j = _normalize_for_match(leads[j].location)
                if city_i and city_j and city_i == city_j:
                    union(i, j)
                    logger.debug(
                        "[cross_source_matcher] Name+city match (%.2f): '%s' ↔ '%s' in %s",
                        name_sim, leads[i].business_name, leads[j].business_name, city_i,
                    )
                    continue

            if name_sim >= _NAME_PROBABLE_THRESHOLD:
                addr_i = _normalize_for_match(leads[i].address)
                addr_j = _normalize_for_match(leads[j].address)
                if addr_i and addr_j:
                    addr_sim = _similarity(addr_i, addr_j)
                    if addr_sim >= _ADDRESS_THRESHOLD:
                        union(i, j)
                        logger.debug(
                            "[cross_source_matcher] Name+address match (n=%.2f a=%.2f): '%s' ↔ '%s'",
                            name_sim, addr_sim,
                            leads[i].business_name, leads[j].business_name,
                        )

    # ── Build groups from union-find ──────────────────────────────────────────
    groups: dict[int, list[int]] = {}
    for i in range(n):
        root = find(i)
        groups.setdefault(root, []).append(i)

    # ── Build CrossSourceMatchResult for each group ───────────────────────────
    results: list[CrossSourceMatchResult] = []

    for root, indices in groups.items():
        group_leads = [leads[i] for i in indices]
        canonical = _pick_canonical(group_leads)
        sources_found = list({l.source_type for l in group_leads})
        conflicts = _detect_conflicts(group_leads) if len(group_leads) > 1 else []

        # Detect match signals for logging
        match_signals: list[str] = []
        if len(group_leads) > 1:
            phones  = {_normalize_phone(l.phone) for l in group_leads if l.phone}
            domains = {_extract_domain(l.website) for l in group_leads if l.website}
            gstins  = {_extract_gstin(l) for l in group_leads if _extract_gstin(l)}
            if len(gstins) == 1:
                match_signals.append("same_gstin")
            if len(phones) == 1:
                match_signals.append("same_phone")
            if len(domains) == 1:
                match_signals.append("same_domain")
            if not match_signals:
                match_signals.append("name_similarity")

        # Confidence boost for multi-source
        confidence_boost = 0
        if len(sources_found) >= 2:
            confidence_boost = 10
        if len(sources_found) >= 3:
            confidence_boost = 15
        if "same_gstin" in match_signals:
            confidence_boost += 10   # GSTIN is unique — strongest trust signal
        if "same_phone" in match_signals:
            confidence_boost += 5
        if "same_domain" in match_signals:
            confidence_boost += 5


        results.append(CrossSourceMatchResult(
            canonical_lead=canonical,
            matched_leads=group_leads[1:] if len(group_leads) > 1 else [],
            sources_found=sources_found,
            merged_raw_lead_ids=[],  # populated after DB inserts
            confidence_boost=confidence_boost,
            conflicts=conflicts,
            match_signals=match_signals,
        ))

    merged_count = sum(1 for r in results if r.matched_leads)
    logger.info(
        "[cross_source_matcher] %d raw leads → %d canonical leads (%d merged groups)",
        n, len(results), merged_count,
    )
    return results
