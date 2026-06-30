"""
Forum Query Builder (Phase 18 — Objective 1).

Generates demand-intent search queries from a business profile.
Used by Forum Intelligence providers to search public platforms.

Rules:
  - Deduplicates queries.
  - Limits to FORUM_QUERY_LIMIT (default 5).
  - Uses human-like, intent-oriented phrasing.
  - Includes location only when useful.
  - Never includes private user data.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# ── Generic terms that produce noise in forum searches ────────────────────────
_GENERIC_TERMS = frozenset({
    "company", "companies", "business", "businesses", "services",
    "solution", "solutions", "provider", "providers", "vendor", "vendors",
    "management", "system", "platform", "tool", "tools", "software",
    "product", "products", "agency", "agencies", "consultant", "consultants",
})

# ── Industry → forum pain-point vocabulary ────────────────────────────────────
_INDUSTRY_VOCAB: dict[str, list[str]] = {
    "healthcare":  ["clinic", "hospital", "medical practice", "appointment booking"],
    "dental":      ["dental clinic", "dental practice"],
    "fintech":     ["payment", "invoicing", "billing", "financial workflow"],
    "edtech":      ["online learning", "student management", "LMS", "e-learning"],
    "saas":        ["SaaS tool", "cloud software", "subscription software"],
    "ecommerce":   ["online store", "product catalog", "inventory management"],
    "logistics":   ["shipping", "freight", "supply chain", "warehouse"],
    "manufacturing":["supplier", "manufacturer", "distributor", "wholesale"],
    "real estate": ["property management", "tenant management", "real estate CRM"],
    "hospitality": ["hotel management", "restaurant POS", "booking software"],
    "retail":      ["POS system", "retail software", "inventory"],
    "agriculture": ["agri inputs", "crop management", "farmer tools"],
}


def _clean(text: str) -> str:
    """Lowercase, strip, collapse spaces."""
    return re.sub(r"\s+", " ", text.lower().strip())


def _is_generic(term: str) -> bool:
    return _clean(term) in _GENERIC_TERMS


def _get_industry_hints(industries: list[str]) -> list[str]:
    """Return industry-specific vocabulary hints."""
    hints = []
    for ind in industries:
        key = _clean(ind)
        for vocab_key, vocab_terms in _INDUSTRY_VOCAB.items():
            if vocab_key in key or key in vocab_key:
                hints.extend(vocab_terms)
    return list(dict.fromkeys(hints))


def build_forum_queries(
    business_profile: dict,
    max_queries: Optional[int] = None,
) -> list[str]:
    """
    Generate demand-intent forum search queries from a business profile.

    Returns up to max_queries (default: FORUM_QUERY_LIMIT=5) unique strings.
    Never raises — returns [] on error.

    Args:
        business_profile: Profile dict with keys like target_location,
                          target_industries, services_offered, suggested_keywords,
                          ideal_client_summary.
        max_queries:      Override for FORUM_QUERY_LIMIT.

    Returns:
        list[str] of search queries suitable for forum/web search.
    """
    try:
        from config.settings import get_settings
        settings = get_settings()
        limit = max_queries or getattr(settings, "FORUM_QUERY_LIMIT", 5)
    except Exception:
        limit = max_queries or 5

    try:
        queries: list[str] = []

        location = (business_profile.get("target_location") or "").strip()
        industries = business_profile.get("target_industries") or []
        services   = business_profile.get("services_offered") or []
        keywords   = business_profile.get("suggested_keywords") or []
        ideal      = business_profile.get("ideal_client_summary") or ""

        # Normalize inputs
        if isinstance(industries, str):
            industries = [industries]
        if isinstance(services, str):
            services = [services]
        if isinstance(keywords, str):
            keywords = [keywords.strip()]

        # Pick primary service/product terms (skip generic ones)
        service_terms = [s for s in services if s and not _is_generic(s)][:3]
        industry_terms = [i for i in industries if i and not _is_generic(i)][:3]
        industry_hints = _get_industry_hints(industry_terms)

        loc = location or ""

        # ── Template 1: Service demand + location ─────────────────────────────
        for service in service_terms[:2]:
            q = f"looking for {service}"
            if loc:
                q += f" {loc}"
            queries.append(q)

        # ── Template 2: Recommendation requests ──────────────────────────────
        for service in service_terms[:1]:
            for industry in industry_terms[:1]:
                queries.append(f"best {service} for {industry}")
            if not industry_terms:
                q = f"recommend {service}"
                if loc:
                    q += f" {loc}"
                queries.append(q)

        # ── Template 3: Need/searching phrases ───────────────────────────────
        for service in service_terms[:2]:
            queries.append(f"need {service} provider")
            queries.append(f"searching for {service}")

        # ── Template 4: Industry pain points ─────────────────────────────────
        for hint in industry_hints[:2]:
            queries.append(f"need {hint} software")
            queries.append(f"recommend {hint} tool")

        # ── Template 5: Supplier/manufacturer demand ──────────────────────────
        manufacturing_keywords = {"manufacturer", "supplier", "distributor", "wholesale", "product"}
        is_manufacturing = any(
            any(mfg in _clean(term) for mfg in manufacturing_keywords)
            for term in (service_terms + industry_terms + keywords)
        )
        if is_manufacturing:
            for service in service_terms[:1]:
                queries.append(f"looking for {service} supplier")
                if loc:
                    queries.append(f"need {service} manufacturer {loc}")

        # ── Template 6: SaaS/startup demand ──────────────────────────────────
        saas_keywords = {"saas", "software", "platform", "app", "tool", "crm"}
        is_saas = any(
            any(sk in _clean(term) for sk in saas_keywords)
            for term in (service_terms + industry_terms + keywords)
        )
        if is_saas:
            for industry in industry_terms[:1]:
                queries.append(f"best software for {industry}")
                queries.append(f"alternative to {industry} tool")

        # ── Template 7: Keyword-based searches ───────────────────────────────
        for kw in keywords[:2]:
            if kw and not _is_generic(kw):
                q = f"recommend {kw}"
                if loc:
                    q += f" {loc}"
                queries.append(q)

        # ── Template 8: DPIIT / startup-specific ─────────────────────────────
        dpiit_terms = {"dpiit", "startup india", "recognized startup"}
        if any(any(dt in _clean(kw) for dt in dpiit_terms) for kw in keywords):
            queries.append("DPIIT recognized startup services")

        # ── Deduplicate and limit ─────────────────────────────────────────────
        seen: set[str] = set()
        unique: list[str] = []
        for q in queries:
            q = q.strip()
            if q and q.lower() not in seen:
                seen.add(q.lower())
                unique.append(q)
            if len(unique) >= limit:
                break

        logger.debug(
            "[forum_query_builder] Generated %d queries (limit=%d)", len(unique), limit
        )
        return unique

    except Exception as exc:
        logger.error("[forum_query_builder] Error building queries: %s", exc)
        return []
