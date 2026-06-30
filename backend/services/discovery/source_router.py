"""
Source Router (Phase 12 / Phase 23).

Determines which discovery sources to use based on the AI business profile
and the requested search mode (normal / deep / full_pipeline_test).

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

Provider modes (Phase 23):
  auto        — existing dynamic routing (default, production behavior)
  all_enabled — Full Pipeline Test Mode: run every enabled/configured provider

Usage:
    router = SourceRouter()
    decision = router.select_sources(profile, search_mode="normal")
    # or for test mode:
    decision = router.select_sources(profile, search_mode="full_pipeline_test",
                                     provider_mode="all_enabled")
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas.discovery_v2_schemas import SourceRouterDecision
from services.discovery.normalization import source_type as ST

logger = logging.getLogger(__name__)

# ── Keyword sets for search type classification ───────────────────────────────

_LOCAL_SERVICE_KEYWORDS = frozenset({
    "clinic", "hospital", "doctor", "dentist", "dental", "pharmacy", "salon", "spa",
    "gym", "fitness", "restaurant", "cafe", "hotel", "resort", "school",
    "coaching", "tuition", "agency", "repair", "service", "cleaning",
    "plumber", "electrician", "catering", "bakery", "shop", "store",
    "retailer", "boutique", "nursery", "daycare", "laundry",
    "pest control", "security", "interior", "architect", "event",
    "photography", "printing", "travel", "tour", "logistics",
    # Phase 25: Healthcare sub-categories missing from original set
    "healthcare", "health care", "diagnostics", "diagnostic",
    "physiotherapy", "physiotherapist", "occupational therapy",
    "veterinary", "vet clinic", "nursing home", "nursing",
    "pathology", "radiology", "dermatology", "ophthalmology",
    "orthopedic", "cardiology", "ayurveda", "homeopathy",
    # Beauty & lifestyle
    "beauty", "makeup", "hairdresser", "barber", "tattoo",
    # Education (local service context)
    "kindergarten", "montessori", "playschool",
    # Local services
    "canteen", "tiffin", "mess", "dhaba", "food delivery",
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
    # Explicit startup/funding ecosystem terms only
    "startup", "startups", "saas", "fintech", "edtech", "healthtech",
    "agritech", "proptech", "insurtech", "ai startup", "tech startup",
    "deeptech", "deep tech",
    # Funding/investor signals
    "funded", "venture", "venture-backed", "venture capital",
    "investor", "investors", "founder", "founders",
    "dpiit", "startup india registered",
    "incubator", "incubated", "accelerator",
    "seed stage", "series a", "series b", "series c", "pre-seed",
    # Startup-specific company types
    "product startup", "funded startup", "funded companies",
    "seed funded", "angel funded",
})

# Startup search terms that also indicate supplier/manufacturer context
# (e.g. "product manufacturing startup") → IndiaMART may be relevant
_STARTUP_MANUFACTURING_SIGNALS = frozenset({
    "manufacturing startup", "product startup", "hardware startup",
    "industrial startup", "deep tech manufacturing", "b2b product",
})

_FORUM_SIGNAL_KEYWORDS = frozenset({
    "discussion", "forum", "demand", "market pain", "people asking",
    "reddit", "quora", "complaint", "looking for", "want",
    "asking for", "market signal", "pain point",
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

        Score precedence (Phase 25 fix):
          Forum signals → market_signal_discovery (highest priority)
          B2B score >= 2 AND b2b_score >= startup_score*2 → b2b_supplier_or_manufacturer
          Local score >= 2 AND local_score >= startup_score*2 → local_service_business
          Startup signals present AND no strong B2B/local buyer signals → startup_discovery
          Otherwise → mixed

        This prevents generic tech words from triggering startup_discovery when
        the profile clearly targets physical-world buyers (manufacturers, clinics, etc.).
        """
        combined = self._profile_text(business_profile)

        # 1. Forum signals are always highest priority
        if self._matches_any(combined, _FORUM_SIGNAL_KEYWORDS):
            return "market_signal_discovery"

        b2b_score     = self._match_count(combined, _B2B_SUPPLIER_KEYWORDS)
        local_score   = self._match_count(combined, _LOCAL_SERVICE_KEYWORDS)
        startup_score = self._match_count(combined, _STARTUP_KEYWORDS)

        # 2. If B2B buyer signals are strong and clearly outweigh startup signals
        #    → b2b_supplier_or_manufacturer (even if profile is a software company)
        if b2b_score >= 2 and b2b_score > local_score and b2b_score >= startup_score * 2:
            return "b2b_supplier_or_manufacturer"

        # 3. If local service signals clearly outweigh startup signals
        #    → local_service_business
        #    Rule: local_score >= 2 AND local_score >= startup_score
        #    (A genuine startup never has clinic/dental/healthcare keywords)
        if local_score >= 2 and local_score > b2b_score and local_score >= startup_score:
            return "local_service_business"

        # 4. Startup signals present and NOT outweighed by B2B/local buyer signals
        if startup_score > 0 and startup_score >= b2b_score and startup_score >= local_score:
            return "startup_discovery"

        # 5. B2B single-signal fallback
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
        provider_mode: str = "auto",    # Phase 23
        search_id: str | None = None,
    ) -> SourceRouterDecision:
        """
        Select which providers to run for this profile and mode.

        Phase 23: If provider_mode='all_enabled', delegates to
        select_all_enabled_sources() and returns immediately.

        Returns a SourceRouterDecision with:
          primary_sources   — run first, always
          secondary_sources — run if primary cap not reached
          skipped_sources   — provider → reason string
          deep_validation_sources — only in deep mode
        """
        from config.settings import get_settings
        settings = get_settings()

        # ── Phase 23: Full Pipeline Test Mode ─────────────────────────────────
        effective_provider_mode = provider_mode
        if search_mode == "full_pipeline_test":
            effective_provider_mode = "all_enabled"

        if effective_provider_mode == "all_enabled":
            return self.select_all_enabled_sources(
                business_profile=business_profile,
                search_mode=search_mode,
                search_id=search_id,
                settings=settings,
            )

        # Normalize for dynamic routing — full_pipeline_test treated as normal if
        # provider_mode was somehow left as auto (defensive)
        search_mode = search_mode if search_mode in {"normal", "deep"} else "normal"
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

        # Phase 17: Startup-specific source flags
        tracxn_enabled = (
            startup_enabled and
            getattr(settings, "TRACXN_ENABLED", False) and
            bool(getattr(settings, "TRACXN_API_KEY", "")) and
            bool(getattr(settings, "TRACXN_API_BASE_URL", ""))
        )
        startup_india_enabled = (
            startup_enabled and getattr(settings, "STARTUP_INDIA_ENABLED", False)
        )
        apify_tracxn_enabled = (
            startup_enabled and apify_enabled and
            getattr(settings, "APIFY_TRACXN_ENABLED", False) and
            bool(apify_token)
        )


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
            combined = self._profile_text(business_profile)

            # Tracxn
            if tracxn_enabled:
                secondary.append(ST.TRACXN)
            elif not startup_enabled:
                skipped[ST.TRACXN] = "Skipped Tracxn: STARTUP_SOURCES_ENABLED=false"
            elif not getattr(settings, "TRACXN_ENABLED", False):
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_ENABLED=false"
            elif not getattr(settings, "TRACXN_API_KEY", ""):
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_API_KEY is missing"
            elif not getattr(settings, "TRACXN_API_BASE_URL", ""):
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_API_BASE_URL is missing — official API contract required"
            else:
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_ENABLED=false"

            # Startup India
            if startup_india_enabled:
                secondary.append(ST.STARTUP_INDIA)
            elif not startup_enabled:
                skipped[ST.STARTUP_INDIA] = "Skipped Startup India: STARTUP_SOURCES_ENABLED=false"
            else:
                skipped[ST.STARTUP_INDIA] = "Skipped Startup India: STARTUP_INDIA_ENABLED=false"

            # Apify Tracxn (experimental)
            if apify_tracxn_enabled:
                secondary.append(ST.APIFY_TRACXN)
            elif not startup_enabled:
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: STARTUP_SOURCES_ENABLED=false"
            elif not apify_enabled:
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: APIFY_ENABLED=false"
            elif not getattr(settings, "APIFY_TRACXN_ENABLED", False):
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: APIFY_TRACXN_ENABLED=false"
            else:
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: APIFY_TRACXN_ENABLED=false"

            # JustDial: always skip for normal startup_discovery
            skipped[ST.APIFY_JUSTDIAL] = (
                "Skipped JustDial: startup_discovery does not target local directory businesses."
            )

            # IndiaMART: only if profile indicates product/manufacturing startup context
            has_manufacturing_startup = self._matches_any(combined, _STARTUP_MANUFACTURING_SIGNALS)
            if im_enabled and im_token_ok and has_manufacturing_startup:
                secondary.append(ST.APIFY_INDIAMART)
                logger.info(
                    "[source_router] IndiaMART added for startup_discovery — "
                    "manufacturing/product startup context detected"
                )
            else:
                skipped[ST.APIFY_INDIAMART] = (
                    "Skipped IndiaMART: startup_discovery does not target "
                    "supplier/manufacturer listings."
                    if not has_manufacturing_startup
                    else _im_skip_reason()
                )

            skipped[ST.GOOGLE_PLACES] = "Less relevant for startup discovery"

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

        # ── Deep search extra validation ─────────────────────────────────────
        if search_mode == "deep":
            if not deep_enabled:
                skipped["deep_validation"] = "Skipped deep validation: DEEP_SEARCH_ENABLED=false"
            else:
                active = primary + secondary
                if search_type in {"local_service_business", "mixed"}:
                    if ST.GOOGLE_PLACES not in active:
                        deep_val.append(ST.GOOGLE_PLACES)
                    if jd_enabled and jd_token_ok and ST.APIFY_JUSTDIAL not in active:
                        deep_val.append(ST.APIFY_JUSTDIAL)
                elif search_type == "b2b_supplier_or_manufacturer":
                    if ST.TAVILY not in active:
                        deep_val.append(ST.TAVILY)
                    combined = self._profile_text(business_profile)
                    local_supplier_signals = frozenset({"retailer", "dealer", "local supplier", "distributor", "stockist"})
                    if jd_enabled and jd_token_ok and self._matches_any(combined, local_supplier_signals) and ST.APIFY_JUSTDIAL not in active:
                        deep_val.append(ST.APIFY_JUSTDIAL)
                elif search_type == "startup_discovery":
                    if ST.TAVILY not in active:
                        deep_val.append(ST.TAVILY)

                if forum_enabled and search_type in {
                    "local_service_business",
                    "startup_discovery",
                    "market_signal_discovery",
                    "mixed",
                }:
                    if ST.FORUM_SIGNAL not in active + deep_val:
                        deep_val.append(ST.FORUM_SIGNAL)
                elif search_type != "b2b_supplier_or_manufacturer":
                    skipped.setdefault(ST.FORUM_SIGNAL, "Skipped Forum Signals because FORUM_SIGNALS_ENABLED=false.")

        decision = SourceRouterDecision(
            search_type=search_type,
            search_mode=search_mode,
            provider_mode="auto",
            primary_sources=primary,
            secondary_sources=secondary,
            skipped_sources=skipped,
            deep_validation_sources=deep_val,
        )

        if search_id:
            try:
                from services.observability.search_trace_service import get_search_trace_service

                combined_text = self._profile_text(business_profile)
                matched_terms = self._matched_terms(
                    combined_text,
                    _LOCAL_SERVICE_KEYWORDS
                    | _B2B_SUPPLIER_KEYWORDS
                    | _STARTUP_KEYWORDS
                    | _FORUM_SIGNAL_KEYWORDS
                    | _INDIAMART_SIGNAL_KEYWORDS,
                )
                # Phase 25: include classification scores in trace
                classification_scores = {
                    "b2b_score": self._match_count(combined_text, _B2B_SUPPLIER_KEYWORDS),
                    "local_score": self._match_count(combined_text, _LOCAL_SERVICE_KEYWORDS),
                    "startup_score": self._match_count(combined_text, _STARTUP_KEYWORDS),
                    "forum_score": self._match_count(combined_text, _FORUM_SIGNAL_KEYWORDS),
                }

                selected_sources = list(dict.fromkeys(primary + secondary + deep_val))
                get_search_trace_service().record_decision(
                    search_id=search_id,
                    stage="source_router",
                    message="Source routing completed.",
                    metadata={
                        "provider_mode": "auto",
                        "detected_search_type": search_type,
                        "search_mode": search_mode,
                        "selected_sources": selected_sources,
                        "primary_sources": primary,
                        "secondary_sources": secondary,
                        "deep_validation_sources": deep_val,
                        "skipped_sources": [
                            {"source": source, "reason": reason}
                            for source, reason in skipped.items()
                        ],
                        "classification_signals": {
                            "matched_terms": matched_terms[:30],
                            "classification_scores": classification_scores,
                        },
                        "deep_search_enabled": deep_enabled,
                    },
                )
            except Exception as exc:
                logger.debug("[source_router] trace failed: %s", exc)

        logger.info(
            "[source_router] search_type=%s mode=%s provider_mode=auto primary=%s secondary=%s skipped=%s",
            search_type, search_mode, primary, secondary, list(skipped.keys()),
        )
        return decision

    def select_all_enabled_sources(
        self,
        business_profile: dict,
        search_mode: str = "full_pipeline_test",
        search_id: str | None = None,
        settings=None,
    ) -> SourceRouterDecision:
        """
        Phase 23: Full Pipeline Test Mode — select ALL enabled/configured providers.

        Dynamic routing is NOT used here. Instead, every provider that is
        enabled AND configured (API key present) is added.

        Disabled or unconfigured providers are added to skipped_sources with
        a precise human-readable reason.

        This method NEVER disables dynamic routing — it is only called when
        provider_mode='all_enabled' is explicitly requested.
        """
        if settings is None:
            from config.settings import get_settings
            settings = get_settings()

        search_type = self.determine_search_type(business_profile)

        apify_enabled = getattr(settings, "APIFY_ENABLED", False)
        apify_token   = getattr(settings, "APIFY_TOKEN", "")
        apify_ok      = apify_enabled and bool(apify_token)

        startup_enabled = getattr(settings, "STARTUP_SOURCES_ENABLED", False)
        forum_enabled   = getattr(settings, "FORUM_SIGNALS_ENABLED", False)

        primary:   list[str] = []
        secondary: list[str] = []
        skipped:   dict[str, str] = {}

        # ── Always-on providers ────────────────────────────────────────────────
        # Google Places
        if bool(getattr(settings, "GOOGLE_PLACES_API_KEY", "")):
            primary.append(ST.GOOGLE_PLACES)
        else:
            skipped[ST.GOOGLE_PLACES] = "Skipped Google Places: GOOGLE_PLACES_API_KEY is missing"

        # Tavily
        if bool(getattr(settings, "TAVILY_API_KEY", "")):
            primary.append(ST.TAVILY)
        else:
            skipped[ST.TAVILY] = "Skipped Tavily: TAVILY_API_KEY is missing"

        # ── Apify providers ────────────────────────────────────────────────────
        # JustDial
        if apify_ok and getattr(settings, "APIFY_JUSTDIAL_ENABLED", False):
            primary.append(ST.APIFY_JUSTDIAL)
        elif not apify_enabled:
            skipped[ST.APIFY_JUSTDIAL] = "Skipped JustDial: APIFY_ENABLED=false"
        elif not bool(apify_token):
            skipped[ST.APIFY_JUSTDIAL] = "Skipped JustDial: APIFY_TOKEN is missing"
        else:
            skipped[ST.APIFY_JUSTDIAL] = "Skipped JustDial: APIFY_JUSTDIAL_ENABLED=false"

        # IndiaMART
        if apify_ok and getattr(settings, "APIFY_INDIAMART_ENABLED", False):
            primary.append(ST.APIFY_INDIAMART)
        elif not apify_enabled:
            skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: APIFY_ENABLED=false"
        elif not bool(apify_token):
            skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: APIFY_TOKEN is missing"
        else:
            skipped[ST.APIFY_INDIAMART] = "Skipped IndiaMART: APIFY_INDIAMART_ENABLED=false"

        # ── Startup sources ────────────────────────────────────────────────────
        if startup_enabled:
            # Tracxn
            tracxn_en  = getattr(settings, "TRACXN_ENABLED", False)
            tracxn_key = bool(getattr(settings, "TRACXN_API_KEY", ""))
            tracxn_url = bool(getattr(settings, "TRACXN_API_BASE_URL", ""))
            if tracxn_en and tracxn_key and tracxn_url:
                secondary.append(ST.TRACXN)
            elif not tracxn_en:
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_ENABLED=false"
            elif not tracxn_key:
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_API_KEY is missing"
            else:
                skipped[ST.TRACXN] = "Skipped Tracxn: TRACXN_API_BASE_URL is missing"

            # Startup India
            if getattr(settings, "STARTUP_INDIA_ENABLED", False):
                secondary.append(ST.STARTUP_INDIA)
            else:
                skipped[ST.STARTUP_INDIA] = "Skipped Startup India: STARTUP_INDIA_ENABLED=false"

            # Apify Tracxn (experimental)
            if apify_ok and getattr(settings, "APIFY_TRACXN_ENABLED", False):
                secondary.append(ST.APIFY_TRACXN)
            elif not apify_enabled:
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: APIFY_ENABLED=false"
            elif not bool(apify_token):
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: APIFY_TOKEN is missing"
            else:
                skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: APIFY_TRACXN_ENABLED=false"
        else:
            skipped[ST.TRACXN]       = "Skipped Tracxn: STARTUP_SOURCES_ENABLED=false"
            skipped[ST.STARTUP_INDIA] = "Skipped Startup India: STARTUP_SOURCES_ENABLED=false"
            skipped[ST.APIFY_TRACXN] = "Skipped Apify Tracxn: STARTUP_SOURCES_ENABLED=false"

        # ── Forum signals (handled separately outside lead providers) ──────────
        if forum_enabled:
            secondary.append(ST.FORUM_SIGNAL)
        else:
            skipped[ST.FORUM_SIGNAL] = "Skipped Forum Signals: FORUM_SIGNALS_ENABLED=false"

        decision = SourceRouterDecision(
            search_type=search_type,
            search_mode=search_mode,
            provider_mode="all_enabled",
            primary_sources=primary,
            secondary_sources=secondary,
            skipped_sources=skipped,
            deep_validation_sources=[],
        )

        logger.info(
            "[source_router] FULL PIPELINE TEST MODE: search_type=%s primary=%s secondary=%s skipped=%s",
            search_type, primary, secondary, list(skipped.keys()),
        )

        if search_id:
            try:
                from services.discovery.provider_capability import get_provider_capability_snapshot
                from services.observability.search_trace_service import get_search_trace_service

                selected_sources = list(dict.fromkeys(primary + secondary))
                get_search_trace_service().record_decision(
                    search_id=search_id,
                    stage="source_router",
                    message="Full Pipeline Test Mode selected all enabled providers.",
                    metadata={
                        "provider_mode": "all_enabled",
                        "search_mode": search_mode,
                        "detected_search_type": search_type,
                        "selected_sources": selected_sources,
                        "primary_sources": primary,
                        "secondary_sources": secondary,
                        "skipped_sources": [
                            {"source": source, "reason": reason}
                            for source, reason in skipped.items()
                        ],
                        "capability_snapshot": get_provider_capability_snapshot(),
                        "note": "Dynamic source routing was NOT used. All enabled/configured providers selected.",
                    },
                )
            except Exception as exc:
                logger.debug("[source_router] all_enabled trace failed: %s", exc)

        return decision

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _profile_text(business_profile: dict) -> str:
        """Combine all profile text fields into one lowercase string."""
        terms: list[str] = []
        profiles = [business_profile]
        ai_profile = business_profile.get("ai_profile_json")
        if isinstance(ai_profile, dict):
            profiles.append(ai_profile)

        for profile in profiles:
            for key in ("target_industries", "services_offered", "target_customer_types",
                        "suggested_keywords", "services", "target_client_types", "business_type",
                        "ideal_client_summary", "target_location", "business_name"):
                val = profile.get(key)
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

    @staticmethod
    def _matched_terms(text: str, keywords: frozenset) -> list[str]:
        return sorted({kw for kw in keywords if kw in text})
