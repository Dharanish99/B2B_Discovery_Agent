"""
Startup Enrichment Schema (Phase 17).

Defines the StartupEnrichment dataclass used across all startup discovery
sources (Tracxn, Startup India, Apify Tracxn, and website enrichment).

All fields are optional — startup records from different sources will have
varying completeness. Consumers must handle None gracefully for every field.

This structure is stored in:
  - raw_leads.startup_enrichment (JSONB)
  - qualified_leads.startup_enrichment (JSONB)
  - RawLeadNormalized.startup_enrichment (dict)

Usage:
    from services.startups.startup_schemas import StartupEnrichment, startup_enrichment_to_dict

    enrichment = StartupEnrichment(
        startup_name="Acme AI",
        sector="Artificial Intelligence",
        stage="Seed",
        dpiit_recognized=True,
    )
    payload = startup_enrichment_to_dict(enrichment)
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class StartupEnrichment:
    """
    Structured enrichment data for a startup lead.

    All fields are optional. Missing fields are None — never invented.
    Sources that do not provide a field leave it as None.

    Rules:
    - Do not claim dpiit_recognized=True without reliable source evidence.
    - Do not invent funding_rounds, investors, or founders.
    - stage values: Seed | Pre-Series A | Series A | Series B | Growth | IPO | Unknown
    - funding_status values: Bootstrapped | Funded | Self-funded | Unknown
    """

    # Identity
    startup_name:      Optional[str]        = None
    sector:            Optional[str]        = None
    industry:          Optional[str]        = None
    sub_sector:        Optional[str]        = None

    # Stage / Funding
    stage:             Optional[str]        = None    # Seed, Series A, etc.
    funding_status:    Optional[str]        = None    # Bootstrapped, Funded, etc.
    funding_rounds:    list                 = field(default_factory=list)
    total_funding:     Optional[str]        = None    # e.g. "$2M", "₹5 Crore"
    investors:         list[str]            = field(default_factory=list)

    # Team
    founders:          list[str]            = field(default_factory=list)
    founded_year:      Optional[int]        = None
    employee_range:    Optional[str]        = None    # e.g. "1-10", "11-50"

    # Location
    city:              Optional[str]        = None
    state:             Optional[str]        = None
    country:           Optional[str]        = None

    # Online presence
    website:           Optional[str]        = None
    linkedin_url:      Optional[str]        = None

    # Description
    description:       Optional[str]        = None
    business_model:    Optional[str]        = None    # B2B, B2C, B2B2C, SaaS, etc.

    # Government recognition
    dpiit_recognized:  Optional[bool]       = None    # True only if reliably confirmed
    cin:               Optional[str]        = None    # Company Identification Number
    dpiit_number:      Optional[str]        = None    # DPIIT recognition number

    # Source metadata
    source_profile_url: Optional[str]       = None    # URL to Tracxn/SI profile
    last_updated:       Optional[str]       = None    # ISO timestamp from source


def startup_enrichment_to_dict(enrichment: Optional[StartupEnrichment]) -> dict:
    """
    Convert a StartupEnrichment dataclass to a clean dict for JSON storage.

    Removes None values at the top level to keep JSONB payload minimal.
    Preserves empty lists (so frontend can distinguish "none found" from "not fetched").
    """
    if enrichment is None:
        return {}
    d = asdict(enrichment)
    # Remove None values — but keep empty lists
    return {k: v for k, v in d.items() if v is not None}


def startup_enrichment_from_dict(data: Optional[dict]) -> Optional[StartupEnrichment]:
    """
    Reconstruct a StartupEnrichment from a stored dict.
    Returns None if data is None or empty.
    """
    if not data:
        return None
    # Only pass known fields — ignore unknown keys from DB
    known_fields = {f.name for f in StartupEnrichment.__dataclass_fields__.values()}
    filtered = {k: v for k, v in data.items() if k in known_fields}
    return StartupEnrichment(**filtered)


def merge_startup_enrichments(base: dict, update: dict) -> dict:
    """
    Merge two startup_enrichment dicts.

    Rules:
    - Existing non-None values are preserved.
    - Lists are extended (deduplicated).
    - Newer scalar values overwrite None/empty existing values.
    - dpiit_recognized: True is sticky (once confirmed, stays confirmed).
    """
    result = dict(base)

    for key, new_val in update.items():
        existing = result.get(key)

        if existing is None or existing == "" or existing == [] or existing == {}:
            result[key] = new_val
        elif isinstance(existing, list) and isinstance(new_val, list):
            # Merge lists, deduplicate preserving order
            merged = list(existing)
            for item in new_val:
                if item not in merged:
                    merged.append(item)
            result[key] = merged
        elif key == "dpiit_recognized":
            # True is sticky
            result[key] = existing or new_val
        # Otherwise: keep existing non-empty value

    return result
