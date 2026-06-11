"""
Source Router (Phase 12 — Objective 3).

Determines which discovery sources to use based on the AI business profile
and the requested search mode (normal / deep).

The router is purely logic-based — it does NOT call any external APIs.
It reads the profile's target_industries, services_offered, and
target_customer_types to classify the search type, then maps that type
to a prioritized list of providers.

Search types:
  local_service_business         — clinics, restaurants, gyms, agencies, etc.
  b2b_supplier_or_manufacturer   — manufacturers, exporters, wholesalers, etc.
  startup_discovery              — SaaS, fintech, funded startups, etc.
  market_signal_discovery        — forum/discussion signals (stub phase)
  mixed                          — default fallback

Usage:
    router = SourceRouter()
    decision = router.select_sources(profile, search_mode="normal")
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas.discovery_v2_schemas import SourceRouterDecision
from services.discovery.normalization import source_type as ST

logger = logging.getLogger(__name__)

# ── Keyword sets for search type classification ───────────────────────────────

_LOCAL_SERVICE_KEYWORDS = frozenset({
    "clinic", "hospital", "doctor", "dentist", "pharmacy", "salon", "spa",
    "gym", "fitness", "restaurant", "cafe", "hotel", "resort", "school",
    "coaching", "tuition", "agency", "repair", "service", "cleaning",
    "plumber", "electrician", "catering", "bakery", "shop", "store",
    "retailer", "retailer", "boutique", "nursery", "daycare", "laundry",
    "pest control", "security", "interior", "architect", "event",
    "photography", "printing", "travel", "tour", "logistics",
})

_B2B_SUPPLIER_KEYWORDS = frozenset({
    "manufacturer", "manufacturing", "supplier", "supply", "exporter",
    "export", "wholesaler", "wholesale", "distributor", "distribution",
    "trader", "trading", "importer", "import", "factory", "plant",
    "industrial", "industry", "machinery", "equipment", "raw material",
    "packaging", "textile", "fabric", "chemical", "polymer", "steel",
    "metal", "hardware", "component", "spare part", "oem", "vendor",
    "b2b", "bulk", "commodity", "agriculture", "food processing",
    "pharmaceutical", "pharma", "engineering", "fabrication",
})

_STARTUP_KEYWORDS = frozenset({
    "startup", "saas", "software", "fintech", "edtech", "healthtech",
    "agritech", "proptech", "insurtech", "ai startup", "tech startup",
    "funded", "venture", "investor", "founder", "dpiit", "incubator",
    "accelerator", "seed", "series a", "series b", "mvp", "product",
    "platform", "app", "mobile app", "web app", "api", "cloud",
})

_FORUM_SIGNAL_KEYWORDS = frozenset({
    "discussion", "forum", "demand", "market pain", "people asking",
    "reddit", "quora", "complaint", "need", "looking for", "want",
})

# Supplier-like terms that trigger IndiaMART in mixed mode
_INDIAMART_SIGNAL_KEYWORDS = frozenset({
    "supplier", "manufacturer", "exporter", "wholesaler", "distributor",
    "vendor", "product", "industrial", "machinery", "equipment", "factory",
    "packaging", "textile", "chemical", "bulk", "oem",
})


class SourceRouter:
    """
    Decides which discovery sources to run for a given search.

    The router uses rule-based classification — no ML, no AI call.
    It reads profile terms and maps them to source sets via keyword matching.
    """

    def determine_search_type(self, business_profile: dict) -> str:
        """
        Classify the business profile into one of five search types.

        Reads from: target_industries, services_offered, target_customer_types,
                    suggested_keywords (all from ai_profile_json or raw profile).
        """
        # Gather all searchable text from the profile (lowercased)
        terms: list[str] = []

        for key in ("target_industries", "services_offered", "target_customer_types",
                    "suggested_keywords", "services", "target_client_types"):
            val = business_profile.get(key)
            if isinstance(val, list):
                terms.extend(str(v).lower() for v in val)
            elif isinstance(val, str):
                terms.append(val.lower())

        # Also include business_type if present (from ai_profile_json)
        biz_type = str(business_profile.get("business_type", "")).lower()
        if biz_type:
            terms.append(biz_type)

        combined = " ".join(terms)

        # Check in priority order
        if self._matches_any(combined, _FORUM_SIGNAL_KEYWORDS):
            return "market_signal_discovery"

        if self._matches_any(combined, _STARTUP_KEYWORDS):
            return "startup_discovery"

        b2b_score   = self._match_count(combined, _B2B_SUPPLIER_KEYWORDS)
        local_score = self._match_count(combined, _LOCAL_SERVICE_KEYWORDS)

        if b2b_score > local_score and b2b_score >= 2:
            return "b2b_supplier_or_manufacturer"

        if local_score > 0:
            return "local_service_business"

        if b2b_score > 0:
            return "b2b_supplier_or_manufacturer"

        return "mixed"

    def select_sources(
        self,
        business_profile: dict,
        search_mode: str = "normal",
    ) -> SourceRouterDecision:
        """
        Select which providers to run for this profile and mode.

        Returns a SourceRouterDecision with:
          primary_sources   — run first, always
          secondary_sources — run if primary cap not reached
          skipped_sources   — provider → reason string
          deep_validation_sources — only in deep mode
        """
        from config.settings import get_settings
        settings = get_settings()

        search_type = self.determine_search_type(business_profile)
        apify_enabled = getattr(settings, "APIFY_ENABLED", False)
        jd_enabled    = apify_enabled and getattr(settings, "APIFY_JUSTDIAL_ENABLED", False)
        im_enabled    = apify_enabled and getattr(settings, "APIFY_INDIAMART_ENABLED", False)
        deep_enabled  = getattr(settings, "DEEP_SEARCH_ENABLED", False)
        forum_enabled = getattr(settings, "FORUM_SIGNALS_ENABLED", False)
        startup_enabled = getattr(settings, "STARTUP_SOURCES_ENABLED", False)

        # Phase 13: check token availability for specific skip reasons
        apify_token = getattr(settings, "APIFY_TOKEN", "")
        jd_token_ok = bool(apify_token)
        im_token_ok = jd_token_ok  # same token for all Apify providers

        # Precise JustDial skip reason
        def _jd_skip_reason() -> str:
            if not apify_enabled:
                return "Skipped JustDial: APIFY_ENABLED=false"
            if not jd_token_ok:
                return "Skipped JustDial: APIFY_TOKEN is missing"
            return "Skipped JustDial: APIFY_JUSTDIAL_ENABLED=false"

        # Precise IndiaMART skip reason (Phase 14)
        def _im_skip_reason() -> str:
            if not apify_enabled:
                return "Skipped IndiaMART: APIFY_ENABLED=false"
            if not im_token_ok:
                return "Skipped IndiaMART: APIFY_TOKEN is missing"
            return "Skipped IndiaMART: APIFY_INDIAMART_ENABLED=false"

        primary:   list[str] = []
        secondary: list[str] = []
        skipped:   dict[str, str] = {}
        deep_val:  list[str] = []

        # ── Route by search type ──────────────────────────────────────────────

        if search_type == "local_service_business":
            primary = [ST.GOOGLE_PLACES, ST.TAVILY]
            if jd_enabled and jd_token_ok:
                primary.append(ST.APIFY_JUSTDIAL)
            else:
                skipped[ST.APIFY_JUSTDIAL] = _jd_skip_reason()
            skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: search type is local_service_business — not supplier discovery"

        elif search_type == "b2b_supplier_or_manufacturer":
            primary = [ST.GOOGLE_PLACES, ST.TAVILY]
            if im_enabled and im_token_ok:
                primary.append(ST.APIFY_INDIAMART)
            else:
                skipped[ST.APIFY_INDIAMART] = _im_skip_reason()
            # JustDial secondary only for local supplier/distributor/retailer signals
            combined = self._profile_text(business_profile)
            local_supplier_signals = frozenset({"retailer", "dealer", "local supplier", "distributor", "stockist"})
            has_local_signal = self._matches_any(combined, local_supplier_signals)
            if jd_enabled and jd_token_ok and has_local_signal:
                secondary.append(ST.APIFY_JUSTDIAL)
            else:
                skipped[ST.APIFY_JUSTDIAL] = (
                    "Skipped JustDial: manufacturer/supplier profile — IndiaMART more appropriate"
                    if (apify_enabled and jd_token_ok)
                    else _jd_skip_reason()
                )

        elif search_type == "startup_discovery":
            primary = [ST.TAVILY]
            if startup_enabled:
                secondary = [ST.STARTUP_INDIA, ST.TRACXN]
            else:
                skipped[ST.STARTUP_INDIA] = "STARTUP_SOURCES_ENABLED=false"
                skipped[ST.TRACXN]        = "STARTUP_SOURCES_ENABLED=false"
            skipped[ST.GOOGLE_PLACES]   = "Less relevant for startup discovery"
            skipped[ST.APIFY_JUSTDIAL]  = "Skipped JustDial: search type is startup_discovery — not lead directory"
            skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: search type is startup_discovery"

        elif search_type == "market_signal_discovery":
            primary = [ST.TAVILY]
            if forum_enabled:
                secondary = [ST.FORUM_SIGNAL]
            else:
                skipped[ST.FORUM_SIGNAL] = "FORUM_SIGNALS_ENABLED=false"
            skipped[ST.GOOGLE_PLACES]   = "Less relevant for market signal discovery"
            skipped[ST.APIFY_JUSTDIAL]  = "Skipped JustDial: market_signal_discovery mode — not lead directory"
            skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: search type is market_signal_discovery — not supplier discovery"

        else:  # mixed
            primary = [ST.GOOGLE_PLACES, ST.TAVILY]
            if jd_enabled and jd_token_ok:
                primary.append(ST.APIFY_JUSTDIAL)
            else:
                skipped[ST.APIFY_JUSTDIAL] = _jd_skip_reason()
            # IndiaMART only if supplier terms present
            combined = self._profile_text(business_profile)
            if im_enabled and im_token_ok and self._matches_any(combined, _INDIAMART_SIGNAL_KEYWORDS):
                primary.append(ST.APIFY_INDIAMART)
            elif im_enabled and im_token_ok:
                skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: target profile does not indicate supplier/manufacturer/product discovery"
            else:
                skipped[ST.APIFY_INDIAMART] = _im_skip_reason()

        # ── Deep search extra sources ─────────────────────────────────────────
        if search_mode == "deep" and deep_enabled:
            if ST.GOOGLE_PLACES not in primary + secondary:
                deep_val.append(ST.GOOGLE_PLACES)
            if jd_enabled and ST.APIFY_JUSTDIAL not in primary + secondary:
                deep_val.append(ST.APIFY_JUSTDIAL)

        decision = SourceRouterDecision(
            search_type=search_type,
            search_mode=search_mode,
            primary_sources=primary,
            secondary_sources=secondary,
            skipped_sources=skipped,
            deep_validation_sources=deep_val,
        )

        logger.info(
            "[source_router] search_type=%s mode=%s primary=%s secondary=%s skipped=%s",
            search_type, search_mode, primary, secondary, list(skipped.keys()),
        )
        return decision

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _profile_text(business_profile: dict) -> str:
        """Combine all profile text fields into one lowercase string."""
        terms: list[str] = []
        for key in ("target_industries", "services_offered", "target_customer_types",
                    "suggested_keywords", "services", "target_client_types", "business_type"):
            val = business_profile.get(key)
            if isinstance(val, list):
                terms.extend(str(v).lower() for v in val)
            elif isinstance(val, str):
                terms.append(val.lower())
        return " ".join(terms)

    @staticmethod
    def _matches_any(text: str, keywords: frozenset) -> bool:
        return any(kw in text for kw in keywords)

    @staticmethod
    def _match_count(text: str, keywords: frozenset) -> int:
        return sum(1 for kw in keywords if kw in text)
