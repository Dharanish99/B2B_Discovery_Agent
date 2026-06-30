"""
Apify Tracxn Actor Adapter (Phase 17 — Objective 7, Experimental).

Normalizes items from the Apify Tracxn scraper actor
(fresh_cliff/tracxn-scraper-api) into RawLeadNormalized + StartupEnrichment.

EXPERIMENTAL ONLY — disabled by default via APIFY_TRACXN_ENABLED=false.
This is NOT the primary startup discovery source. Use only when official
Tracxn API access is unavailable and the experimental actor has been validated.

Actor: fresh_cliff/tracxn-scraper-api
Input schema: Not officially confirmed — defensive normalization only
Output schema: Based on observed community samples — may change without notice

Source metadata:
  source_type     = "apify_tracxn"
  source_platform = "Tracxn (via Apify)"
  base_confidence = 60  (lower than official API due to unofficial source)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from schemas.discovery_v2_schemas import RawLeadNormalized
from services.discovery.adapters.base_actor_adapter import ApifyActorAdapter
from services.discovery.normalization.raw_lead_normalizer import (
    normalize_business_name,
    normalize_email,
    normalize_location,
    normalize_phone,
    normalize_website,
    clean_empty_values,
)
from services.discovery.normalization.source_type import APIFY_TRACXN
from services.startups.startup_profile_normalizer import (
    normalize_startup_stage,
    normalize_funding_status,
    normalize_total_funding,
    normalize_founded_year,
    normalize_employee_range,
    normalize_sector,
    normalize_string_list,
    normalize_cin,
    normalize_dpiit_recognized,
)
from services.startups.startup_schemas import StartupEnrichment, startup_enrichment_to_dict

logger = logging.getLogger(__name__)


class ApifyTracxnActorAdapter(ApifyActorAdapter):
    """
    EXPERIMENTAL adapter for the Apify Tracxn scraper actor.

    This adapter is intentionally conservative:
    - base_confidence = 60 (lower than official Tracxn API at 82)
    - Logs EXPERIMENTAL_WARNING on every normalize call
    - Same normalization logic as TracxnAdapter, but labelled differently

    The actor schema is not officially documented. This adapter uses the
    same defensive multi-key strategy as TracxnAdapter.
    """

    @property
    def actor_id(self) -> str:
        from config.settings import get_settings
        settings = get_settings()
        return getattr(settings, "APIFY_TRACXN_ACTOR_ID", "fresh_cliff/tracxn-scraper-api")

    @property
    def source_type(self) -> str:
        return APIFY_TRACXN

    @property
    def source_platform(self) -> str:
        return "Tracxn (via Apify)"

    @property
    def base_confidence(self) -> int:
        return 60

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """
        Build Apify Tracxn actor input.

        Input schema based on community observations — verify against
        actual actor documentation before enabling.
        """
        queries = query_plan.get("queries", [])
        location = query_plan.get("target_location", "India")

        # Build keyword from queries and location
        search_queries = [f"{q}" for q in queries[:3]]

        return {
            "searchQueries": search_queries,
            "location": location,
            "maxItems": query_plan.get("desired_lead_count", 25),
        }

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one Apify Tracxn item → RawLeadNormalized.

        Returns None if business_name cannot be found.
        Never raises.
        """
        logger.debug(
            "[ApifyTracxnAdapter] EXPERIMENTAL: normalizing item keys=%s",
            list(item.keys())[:10],
        )
        try:
            return self._normalize(item, search_id)
        except Exception as exc:
            logger.warning("[ApifyTracxnAdapter] normalize_item error: %s", exc)
            return None

    def _normalize(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        # ── Required: business_name ───────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            "name", "companyName", "company_name", "startupName",
            "organizationName", "entityName", "title",
        ])
        business_name = normalize_business_name(raw_name)
        if not business_name:
            logger.debug("[ApifyTracxnAdapter] Rejected item — missing business_name")
            return None

        # ── Location ──────────────────────────────────────────────────────────
        city_raw = self.get_first_present(item, [
            "city", "location", "headquarters", "hqLocation", "hqCity",
        ])
        country_raw = self.get_first_present(item, ["country", "hqCountry"])
        state_raw = self.get_first_present(item, ["state", "hqState"])

        location_parts = [p for p in [city_raw, state_raw, country_raw] if p]
        location = normalize_location(", ".join(location_parts) if location_parts else None)

        # ── Contact ───────────────────────────────────────────────────────────
        website = normalize_website(self.get_first_present(item, [
            "website", "websiteUrl", "companyWebsite", "domain", "url",
        ]))
        email = normalize_email(self.get_first_present(item, ["email", "contactEmail"]))
        phone = normalize_phone(self.get_first_present(item, ["phone", "phoneNumber"]))

        # ── Category ─────────────────────────────────────────────────────────
        category = normalize_sector(self.get_first_present(item, [
            "sector", "industry", "categories", "vertical",
        ]))

        # ── Source URL ────────────────────────────────────────────────────────
        source_url = self.get_first_present(item, [
            "tracxnUrl", "profileUrl", "companyProfileUrl", "url",
        ])

        # ── External ID ───────────────────────────────────────────────────────
        external_id = self.get_first_present(item, [
            "id", "tracxnId", "companyId",
        ])

        # ── Startup enrichment ────────────────────────────────────────────────
        sector = normalize_sector(self.get_first_present(item, ["sector", "industry"]))
        stage = normalize_startup_stage(self.get_first_present(item, [
            "stage", "fundingStage", "companyStage",
        ]))
        funding_status = normalize_funding_status(self.get_first_present(item, [
            "fundingStatus", "isFunded",
        ]))
        total_funding = normalize_total_funding(self.get_first_present(item, [
            "totalFunding", "fundingAmount",
        ]))
        funding_rounds_raw = item.get("fundingRounds") or item.get("funding_rounds") or []
        funding_rounds = funding_rounds_raw if isinstance(funding_rounds_raw, list) else []

        founders = normalize_string_list(
            item.get("founders") or item.get("founderNames") or item.get("team")
        )
        investors = normalize_string_list(
            item.get("investors") or item.get("investorNames") or item.get("leadInvestors")
        )
        founded_year = normalize_founded_year(
            item.get("foundedYear") or item.get("foundingYear")
        )
        employee_range = normalize_employee_range(
            item.get("employeeRange") or item.get("employees")
        )
        description = self.get_first_present(item, [
            "description", "shortDescription", "overview", "summary",
        ])
        linkedin_url = self.get_first_present(item, ["linkedin", "linkedinUrl"])
        cin = normalize_cin(item.get("cin") or item.get("CIN"))
        dpiit_recognized = normalize_dpiit_recognized(
            item.get("dpiitRecognized") or item.get("dpiit_recognized")
        )

        enrichment = StartupEnrichment(
            startup_name=business_name,
            sector=sector,
            stage=stage,
            funding_status=funding_status,
            funding_rounds=funding_rounds,
            total_funding=total_funding,
            investors=investors,
            founders=founders,
            founded_year=founded_year,
            employee_range=employee_range,
            city=city_raw,
            state=state_raw,
            country=country_raw,
            website=website,
            linkedin_url=linkedin_url,
            description=description,
            dpiit_recognized=dpiit_recognized,
            cin=cin,
            source_profile_url=source_url,
            last_updated=datetime.now(timezone.utc).isoformat(),
        )
        enrichment_dict = startup_enrichment_to_dict(enrichment)

        # ── Confidence ────────────────────────────────────────────────────────
        confidence = self.calculate_confidence(
            phone=phone,
            website=website,
            email=email,
            address=location,
            rating=None,
            verified=None,
            extra_adjustments={
                "has_sector":     5 if sector else 0,
                "has_source_url": 5 if source_url else 0,
                "experimental_penalty": -5,  # Apify scraper is less reliable
            },
        )

        normalized_payload = clean_empty_values({
            "sector":         sector,
            "stage":          stage,
            "funding_status": funding_status,
            "total_funding":  total_funding,
            "founders":       founders or None,
            "investors":      investors or None,
            "founded_year":   founded_year,
            "description":    description,
        })

        return RawLeadNormalized(
            search_id=search_id,
            source_type=APIFY_TRACXN,
            source_platform="Tracxn (via Apify)",
            business_name=business_name,
            category=category,
            location=location,
            website=website,
            phone=phone,
            email=email,
            source_url=source_url,
            external_source_id=external_id,
            source_confidence=confidence,
            raw_payload=item,
            normalized_payload=normalized_payload,
            startup_enrichment=enrichment_dict,
            date_found=datetime.now(timezone.utc),
        )
