"""
Startup Query Builder (Phase 17 — Objective 2).

Generates startup-ecosystem-specific search queries from a business profile.
Used by StartupIndiaProvider, TracxnProvider, and the discovery orchestrator
when search_type == "startup_discovery".

Rules:
  - At most 5 queries (default, configurable)
  - Deduplicated
  - Include location when available
  - Use startup ecosystem terminology (startup, SaaS, fintech, etc.)
  - Avoid generic terms like "companies", "businesses"
  - Never include private/personal data from the profile

Usage:
    from services.startups.startup_query_builder import build_startup_queries

    queries = build_startup_queries(business_profile)
    # → ["AI startups in Bengaluru", "SaaS startups in Bengaluru", ...]
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Startup-specific terminology mapping ──────────────────────────────────────

# Maps broad sector terms to startup-friendly search terms
_SECTOR_TO_STARTUP_TERM: dict[str, str] = {
    "artificial intelligence": "AI startup",
    "machine learning":        "AI startup",
    "ai":                      "AI startup",
    "financial technology":    "fintech startup",
    "fintech":                 "fintech startup",
    "banking":                 "fintech startup",
    "payment":                 "fintech startup",
    "education technology":    "edtech startup",
    "edtech":                  "edtech startup",
    "elearning":               "edtech startup",
    "health technology":       "healthtech startup",
    "healthtech":              "healthtech startup",
    "medtech":                 "healthtech startup",
    "healthcare":              "healthtech startup",
    "agriculture technology":  "agritech startup",
    "agritech":                "agritech startup",
    "agtech":                  "agritech startup",
    "real estate technology":  "proptech startup",
    "proptech":                "proptech startup",
    "insurance technology":    "insurtech startup",
    "insurtech":               "insurtech startup",
    "deep technology":         "deeptech startup",
    "deeptech":                "deeptech startup",
    "logistics":               "logistics startup",
    "supply chain":            "supply chain startup",
    "e-commerce":              "D2C startup",
    "ecommerce":               "D2C startup",
    "d2c":                     "D2C startup",
    "saas":                    "SaaS startup",
    "software":                "SaaS startup",
    "platform":                "SaaS startup",
    "cybersecurity":           "cybersecurity startup",
    "climate":                 "climate tech startup",
    "cleantech":               "cleantech startup",
    "green energy":            "cleantech startup",
    "gaming":                  "gaming startup",
    "media":                   "media tech startup",
    "hr tech":                 "HR tech startup",
    "hrtech":                  "HR tech startup",
    "legal tech":              "legaltech startup",
    "legaltech":               "legaltech startup",
    "food tech":               "foodtech startup",
    "foodtech":                "foodtech startup",
    "space":                   "space tech startup",
    "blockchain":              "web3 startup",
    "web3":                    "web3 startup",
    "drone":                   "drone startup",
    "robotics":                "robotics startup",
    "iot":                     "IoT startup",
}

# Stage-related terms that should generate DPIIT-focused queries
_DPIIT_TERMS = frozenset({
    "dpiit", "startup india", "recognized startup", "government recognized",
    "incubated", "accelerator",
})

# Funding stage terms that generate stage-specific queries
_FUNDING_STAGE_TERMS = frozenset({
    "seed", "series a", "pre-seed", "early stage", "venture", "funded",
})

# Generic terms to avoid in startup queries
_GENERIC_TERMS = frozenset({
    "company", "companies", "business", "businesses", "firm", "firms",
    "enterprise", "enterprises", "organization", "organisations",
    "service", "services", "solution", "solutions",
})


def build_startup_queries(
    business_profile: dict,
    max_queries: int = 5,
) -> list[str]:
    """
    Build startup-specific search queries from a business profile.

    Args:
        business_profile: Profile dict (ai_profile_json or raw profile).
                          Reads: target_industries, suggested_keywords,
                          services_offered, target_location, ideal_client_summary.
        max_queries:      Maximum number of queries to return (default 5).

    Returns:
        List of deduplicated, startup-friendly query strings.
    """
    location = _extract_location(business_profile)
    sectors = _extract_sectors(business_profile)
    keywords = _extract_keywords(business_profile)
    has_dpiit = any(t in " ".join(keywords).lower() for t in _DPIIT_TERMS)
    has_funded_stage = any(t in " ".join(keywords).lower() for t in _FUNDING_STAGE_TERMS)

    queries: list[str] = []

    # ── Primary queries: sector-based ─────────────────────────────────────────
    for sector in sectors[:3]:
        term = _sector_to_startup_term(sector)
        if term:
            if location:
                q = f"{term}s in {location}"
            else:
                q = f"{term}s in India"
            _add_query(queries, q)

    # ── DPIIT query ───────────────────────────────────────────────────────────
    if has_dpiit and sectors:
        sector_term = _sector_to_startup_term(sectors[0]) or "tech"
        if location:
            q = f"DPIIT recognized {sector_term}s in {location}"
        else:
            q = f"DPIIT recognized {sector_term}s in India"
        _add_query(queries, q)

    # ── Funded stage query ────────────────────────────────────────────────────
    if has_funded_stage and sectors:
        sector_term = _sector_to_startup_term(sectors[0]) or "tech"
        stage = _extract_stage(keywords)
        if location:
            q = f"{stage} {sector_term}s in {location}"
        else:
            q = f"{stage} {sector_term}s in India"
        _add_query(queries, q)

    # ── Keyword-based queries ─────────────────────────────────────────────────
    for kw in keywords:
        if len(queries) >= max_queries:
            break
        kw_lower = kw.lower()
        if kw_lower in _GENERIC_TERMS:
            continue
        if any(kw_lower in q.lower() for q in queries):
            continue
        term = _sector_to_startup_term(kw_lower) or (kw.strip() + " startup")
        if location:
            q = f"{term}s in {location}"
        else:
            q = f"{term}s in India"
        _add_query(queries, q)

    # ── Fallback query ────────────────────────────────────────────────────────
    if not queries:
        if location:
            queries.append(f"tech startups in {location}")
        else:
            queries.append("tech startups in India")

    result = queries[:max_queries]

    logger.info(
        "[startup_query_builder] Generated %d queries: %s",
        len(result), result,
    )
    return result


# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_location(profile: dict) -> Optional[str]:
    """Extract location from profile."""
    for key in ("target_location", "location", "city", "city_or_region"):
        val = profile.get(key)
        if val and isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _extract_sectors(profile: dict) -> list[str]:
    """Extract sector/industry terms from profile."""
    sectors: list[str] = []
    for key in ("target_industries", "industries", "sector", "sectors",
                "services_offered", "services"):
        val = profile.get(key)
        if isinstance(val, list):
            for v in val:
                s = str(v).strip()
                if s and s not in sectors:
                    sectors.append(s)
        elif isinstance(val, str) and val.strip():
            if val.strip() not in sectors:
                sectors.append(val.strip())
    return sectors


def _extract_keywords(profile: dict) -> list[str]:
    """Extract keywords from profile."""
    keywords: list[str] = []
    for key in ("suggested_keywords", "keywords", "target_customer_types",
                "target_client_types", "ideal_client_summary"):
        val = profile.get(key)
        if isinstance(val, list):
            for v in val:
                s = str(v).strip()
                if s and s not in keywords:
                    keywords.append(s)
        elif isinstance(val, str) and val.strip():
            if val.strip() not in keywords:
                keywords.append(val.strip())
    return keywords


def _sector_to_startup_term(text: str) -> Optional[str]:
    """Map a sector/keyword to a startup-friendly term."""
    text_lower = text.lower()
    for key, term in _SECTOR_TO_STARTUP_TERM.items():
        if key in text_lower:
            return term
    return None


def _extract_stage(keywords: list[str]) -> str:
    """Extract a funding stage term from keywords."""
    for kw in keywords:
        kw_lower = kw.lower()
        if "seed" in kw_lower:
            return "seed stage"
        if "series a" in kw_lower:
            return "Series A"
        if "early" in kw_lower:
            return "early stage"
        if "funded" in kw_lower:
            return "funded"
    return "seed stage"


def _add_query(queries: list[str], q: str) -> None:
    """Add query if not a duplicate (case-insensitive)."""
    q = q.strip()
    if not q:
        return
    q_lower = q.lower()
    if not any(existing.lower() == q_lower for existing in queries):
        queries.append(q)
