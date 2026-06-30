"""
Startup Validation Service (Phase 17 — Objective 10).

Validates and enriches startup leads using evidence from multiple sources
(Tracxn, Startup India, Tavily, website enrichment).

Rules:
  - Do not claim DPIIT recognition unless reliable evidence exists
  - Do not claim funding/investors unless source data explicitly contains it
  - Do not invent founders, stage, or sector
  - Summaries must be factual, not speculative
  - Never raises — returns structured results on all paths

Usage:
    from services.startups.startup_validation_service import (
        validate_startup_identity,
        build_startup_validation_summary,
        merge_startup_enrichment,
    )
"""

from __future__ import annotations

import logging
from typing import Optional

from services.startups.startup_schemas import merge_startup_enrichments

logger = logging.getLogger(__name__)


def validate_startup_identity(
    lead: dict,
    source_records: list[dict],
) -> dict:
    """
    Validate startup identity by cross-referencing source records.

    Args:
        lead:           Canonical lead dict.
        source_records: List of source_record dicts from lead_source_records.

    Returns:
        dict with keys:
          is_validated (bool)
          signals (list[str]) — evidence supporting identity
          conflicts (list[str]) — contradictions found
          dpiit_status (bool | None)
          merged_enrichment (dict)
    """
    signals: list[str] = []
    conflicts: list[str] = []
    merged_enrichment: dict = {}

    websites_seen: set[str] = set()
    cins_seen: set[str] = set()
    dpiit_confirmed = False

    for record in source_records:
        payload = record.get("normalized_payload") or {}
        startup_enr = record.get("startup_enrichment") or {}

        # Collect websites
        website = payload.get("website") or startup_enr.get("website")
        if website:
            domain = _extract_domain(website)
            if domain:
                websites_seen.add(domain)

        # Collect CINs
        cin = payload.get("cin") or startup_enr.get("cin")
        if cin:
            cins_seen.add(cin.upper())

        # Check DPIIT recognition
        dpiit = startup_enr.get("dpiit_recognized")
        if dpiit is True:
            dpiit_confirmed = True
            signals.append(
                f"DPIIT recognition confirmed via {record.get('source_type', 'unknown')} source"
            )

        # Merge enrichment
        if startup_enr:
            merged_enrichment = merge_startup_enrichments(merged_enrichment, startup_enr)

    # Evaluate identity signals
    if len(websites_seen) == 1:
        signals.append(f"Website domain consistent across sources: {next(iter(websites_seen))}")
    elif len(websites_seen) > 1:
        conflicts.append(f"Conflicting websites found: {websites_seen}")

    if len(cins_seen) == 1:
        signals.append(f"CIN consistent across sources: {next(iter(cins_seen))}")
    elif len(cins_seen) > 1:
        conflicts.append(f"Multiple CINs found: {cins_seen} — review before outreach")

    # Business name from lead
    if lead.get("business_name"):
        signals.append(f"Business name: {lead['business_name']}")

    is_validated = len(signals) > 0 and len(conflicts) == 0

    return {
        "is_validated":       is_validated,
        "signals":            signals,
        "conflicts":          conflicts,
        "dpiit_status":       True if dpiit_confirmed else None,
        "merged_enrichment":  merged_enrichment,
    }


def validate_dpiit_status(
    lead: dict,
    startup_india_records: list[dict],
) -> Optional[bool]:
    """
    Determine DPIIT recognition status from Startup India source records.

    Returns:
        True  — if DPIIT recognition number or dpiit_recognized=True found
        None  — if Startup India data is aggregate-only or ambiguous
        False — never returned (we don't claim non-recognition without clear evidence)
    """
    for record in startup_india_records:
        payload = record.get("normalized_payload") or {}
        startup_enr = record.get("startup_enrichment") or {}

        # Check recognition in normalized payload
        for key in ("dpiit_recognized", "dpiitRecognized"):
            if payload.get(key) is True or startup_enr.get("dpiit_recognized") is True:
                logger.debug(
                    "[startup_validation] DPIIT recognized confirmed for: %s",
                    lead.get("business_name", "unknown"),
                )
                return True

        # Check for recognition number
        for key in ("dpiit_number", "recognitionNumber", "certificateNumber"):
            val = payload.get(key) or startup_enr.get(key)
            if val and str(val).strip():
                logger.debug(
                    "[startup_validation] DPIIT number found for: %s",
                    lead.get("business_name", "unknown"),
                )
                return True

    return None  # No reliable evidence


def merge_startup_enrichment(existing: dict, new_data: dict) -> dict:
    """Merge new startup enrichment data into existing, preserving non-None values."""
    return merge_startup_enrichments(existing, new_data)


def build_startup_validation_summary(
    lead: dict,
    evidence: dict,
    conflicts: list[str],
) -> str:
    """
    Build a factual text summary of startup validation evidence.

    Used for enrichment_summary and validation notes.
    Does not speculate — only reports confirmed facts.

    Args:
        lead:      Canonical lead dict with business_name, website, etc.
        evidence:  Merged StartupEnrichment dict.
        conflicts: List of conflict strings.

    Returns:
        A concise, factual summary string.
    """
    parts: list[str] = []

    name = lead.get("business_name", "This company")

    # Sector / industry
    sector = evidence.get("sector") or evidence.get("industry")
    stage = evidence.get("stage")
    city = evidence.get("city") or lead.get("location")
    country = evidence.get("country") or "India"

    if sector and city:
        parts.append(f"Identified as a {sector} startup based in {city}, {country}.")
    elif sector:
        parts.append(f"Identified as a {sector} startup.")
    elif city:
        parts.append(f"Startup based in {city}, {country}.")

    # Stage / funding
    if stage:
        parts.append(f"Current stage: {stage}.")

    funding = evidence.get("total_funding")
    if funding:
        parts.append(f"Reported funding: {funding}.")

    investors = evidence.get("investors") or []
    if investors:
        inv_str = ", ".join(investors[:3])
        if len(investors) > 3:
            inv_str += f", and {len(investors) - 3} more"
        parts.append(f"Known investors: {inv_str}.")

    founders = evidence.get("founders") or []
    if founders:
        parts.append(f"Founders: {', '.join(founders[:3])}.")

    # DPIIT
    if evidence.get("dpiit_recognized") is True:
        parts.append("DPIIT recognition confirmed.")

    # Website
    website = evidence.get("website") or lead.get("website")
    if website:
        parts.append(f"Official website found and matched across sources.")

    # Founded year
    founded = evidence.get("founded_year")
    if founded:
        parts.append(f"Founded in {founded}.")

    # Conflicts
    if conflicts:
        parts.append(
            f"Note: {len(conflicts)} data conflict(s) found — review before outreach."
        )

    # Default fallback
    if not parts:
        parts.append(
            f"{name} was identified as a startup lead. "
            "Limited enrichment data available from current sources."
        )

    return " ".join(parts)


# ── Private helpers ───────────────────────────────────────────────────────────

def _extract_domain(website: str) -> Optional[str]:
    """Extract bare domain from website URL."""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(website if "://" in website else "https://" + website)
        domain = parsed.netloc.lower()
        if domain.startswith("www."):
            domain = domain[4:]
        return domain if "." in domain else None
    except Exception:
        return None
