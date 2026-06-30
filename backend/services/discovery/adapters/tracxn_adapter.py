"""
Tracxn Adapter (Phase 17 — Objective 4).

Normalizes Tracxn-style company/startup records into RawLeadNormalized +
StartupEnrichment. Used by TracxnProvider (official API) and any future
data feed that returns Tracxn-format records.

Defensive mapping strategy:
  - Try multiple field name variants (camelCase, snake_case, display variants)
  - business_name is the only required field
  - All startup-specific fields go into startup_enrichment dict
  - raw_payload always preserved
  - Never raises — returns None on rejection

Source metadata:
  source_type     = "tracxn"
  source_platform = "Tracxn"
  base_confidence = 82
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
from services.discovery.normalization.source_type import TRACXN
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


class TracxnAdapter(ApifyActorAdapter):
    """
    Adapter for Tracxn-format company/startup records.

    Works with:
    - Official Tracxn API responses (when configured)
    - Mock/test data in Tracxn-compatible format

    NOTE: This adapter does NOT know the official Tracxn API endpoint.
    The TracxnProvider is responsible for fetching data. This adapter
    only normalizes the response items.
    """

    @property
    def actor_id(self) -> str:
        return "tracxn/official-api"  # Placeholder — not an Apify actor

    @property
    def source_type(self) -> str:
        return TRACXN

    @property
    def source_platform(self) -> str:
        return "Tracxn"

    @property
    def base_confidence(self) -> int:
        return 82

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """Build Tracxn API input — depends on official API contract."""
        # TODO: fill in when official Tracxn API contract is confirmed
        queries = query_plan.get("queries", [])
        location = query_plan.get("target_location", "")
        return {
            "_note": "Tracxn official API contract required before live enablement.",
            "queries": queries[:3],
            "location": location,
        }

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one Tracxn item → RawLeadNormalized.

        Returns None if business_name cannot be found.
        Never raises.
        """
        try:
            return self._normalize(item, search_id)
        except Exception as exc:
            logger.warning("[TracxnAdapter] normalize_item error: %s", exc)
            return None

    def _normalize(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        # ── Required: business_name ───────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            "name", "companyName", "company_name", "startupName",
            "organizationName", "entityName", "title",
        ])
        business_name = normalize_business_name(raw_name)
        if not business_name:
            logger.debug("[TracxnAdapter] Rejected item — missing business_name")
            return None

        # ── Core location ─────────────────────────────────────────────────────
        location_raw = self.get_first_present(item, [
            "city", "location", "headquarters", "hqLocation", "hqCity",
            "headquartersLocation", "cityCountry",
        ])
        country_raw = self.get_first_present(item, ["country", "countryCode", "hqCountry"])
        state_raw = self.get_first_present(item, ["state", "hqState", "region"])

        # Build location string: "City, Country"
        location_parts = []
        if location_raw:
            location_parts.append(location_raw.strip())
        if state_raw and state_raw not in (location_raw or ""):
            location_parts.append(state_raw.strip())
        if country_raw and country_raw not in (location_raw or ""):
            location_parts.append(country_raw.strip())
        location = normalize_location(", ".join(location_parts) if location_parts else None)

        # ── Core contact ──────────────────────────────────────────────────────
        website = normalize_website(self.get_first_present(item, [
            "website", "websiteUrl", "companyWebsite", "domain", "url", "homepageUrl",
        ]))
        email = normalize_email(self.get_first_present(item, [
            "email", "contactEmail", "emailAddress",
        ]))
        phone = normalize_phone(self.get_first_present(item, [
            "phone", "phoneNumber", "contactPhone",
        ]))

        # ── Category / sector ─────────────────────────────────────────────────
        category_raw = self.get_first_present(item, [
            "sector", "industry", "subSector", "sub_sector",
            "categories", "businessModel", "verticals",
        ])
        category = normalize_sector(category_raw)

        # ── Source URL ────────────────────────────────────────────────────────
        source_url = self.get_first_present(item, [
            "tracxnUrl", "profileUrl", "companyProfileUrl", "tracxnProfileUrl",
            "url", "sourceUrl",
        ])

        # ── External ID ───────────────────────────────────────────────────────
        external_id = self.get_first_present(item, [
            "id", "tracxnId", "companyId", "entityId",
        ])

        # ── Startup enrichment ────────────────────────────────────────────────
        # Sector
        sector = normalize_sector(self.get_first_present(item, [
            "sector", "industry", "primarySector",
        ]))
        sub_sector = normalize_sector(self.get_first_present(item, [
            "subSector", "sub_sector", "secondarySector", "vertical",
        ]))

        # Stage / Funding
        stage = normalize_startup_stage(self.get_first_present(item, [
            "stage", "fundingStage", "companyStage", "latestStage",
        ]))
        funding_status = normalize_funding_status(self.get_first_present(item, [
            "fundingStatus", "funding_status", "isFunded",
        ]))
        total_funding = normalize_total_funding(self.get_first_present(item, [
            "totalFunding", "fundingAmount", "totalFundingAmount",
        ]))
        funding_rounds_raw = item.get("fundingRounds") or item.get("funding_rounds") or []
        funding_rounds = funding_rounds_raw if isinstance(funding_rounds_raw, list) else []

        # People
        founders = normalize_string_list(
            item.get("founders") or item.get("founderNames") or item.get("team")
        )
        investors = normalize_string_list(
            item.get("investors") or item.get("investorNames") or
            item.get("leadInvestors") or item.get("backers")
        )

        # Company details
        founded_year = normalize_founded_year(
            item.get("foundedYear") or item.get("foundingYear") or item.get("yearFounded")
        )
        employee_range = normalize_employee_range(
            item.get("employeeRange") or item.get("employees") or item.get("employeeCount")
        )
        description = self.get_first_present(item, [
            "description", "shortDescription", "overview", "summary", "tagline",
        ])
        business_model = self.get_first_present(item, [
            "businessModel", "business_model", "model",
        ])
        linkedin_url = self.get_first_present(item, [
            "linkedin", "linkedinUrl", "linkedInUrl",
        ])

        # CIN / DPIIT
        cin = normalize_cin(item.get("cin") or item.get("CIN"))
        dpiit_recognized = normalize_dpiit_recognized(
            item.get("dpiitRecognized") or item.get("dpiit_recognized")
        )
        dpiit_number = self.get_first_present(item, [
            "dpiitNumber", "recognitionNumber", "dpiit_number",
        ])

        enrichment = StartupEnrichment(
            startup_name=business_name,
            sector=sector,
            industry=normalize_sector(item.get("industry")),
            sub_sector=sub_sector,
            stage=stage,
            funding_status=funding_status,
            funding_rounds=funding_rounds,
            total_funding=total_funding,
            investors=investors,
            founders=founders,
            founded_year=founded_year,
            employee_range=employee_range,
            city=location_raw,
            state=state_raw,
            country=country_raw,
            website=website,
            linkedin_url=linkedin_url,
            description=description,
            business_model=business_model,
            dpiit_recognized=dpiit_recognized,
            cin=cin,
            dpiit_number=dpiit_number,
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
                "tracxn_base":     2,   # extra 2 over default base_confidence calc
                "has_sector":      5 if sector else 0,
                "has_founders":    5 if founders else 0,
                "has_funding":     5 if (stage or funding_status) else 0,
                "has_source_url":  5 if source_url else 0,
            },
        )

        # ── Normalized payload ────────────────────────────────────────────────
        normalized_payload = clean_empty_values({
            "sector":         sector,
            "stage":          stage,
            "funding_status": funding_status,
            "total_funding":  total_funding,
            "founders":       founders or None,
            "investors":      investors or None,
            "founded_year":   founded_year,
            "employee_range": employee_range,
            "description":    description,
            "cin":            cin,
            "dpiit_recognized": dpiit_recognized,
        })

        return RawLeadNormalized(
            search_id=search_id,
            source_type=TRACXN,
            source_platform="Tracxn",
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
