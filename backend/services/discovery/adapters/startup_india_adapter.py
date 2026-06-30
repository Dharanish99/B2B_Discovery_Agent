"""
Startup India Adapter (Phase 17 — Objective 6).

Normalizes Startup India dataset/API records into RawLeadNormalized +
StartupEnrichment. Handles three data modes:

  1. Company-level rows (dataset_file or API with per-company data):
     → Creates RawLeadNormalized with dpiit_recognized if available

  2. Aggregate-only data (state/sector count summaries):
     → Returns None — no fake leads created, data logged as context only

  3. Mixed datasets:
     → Skips rows without a company/startup name

Critical rules:
  - Never create a lead from aggregate-only data (counts, totals)
  - Never claim dpiit_recognized=True without a recognition number or
    explicit True value from the source
  - Never invent founding year, founders, or investors

Source metadata:
  source_type     = "startup_india"
  source_platform = "Startup India"
  base_confidence = 75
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
from services.discovery.normalization.source_type import STARTUP_INDIA
from services.startups.startup_profile_normalizer import (
    normalize_startup_stage,
    normalize_sector,
    normalize_string_list,
    normalize_cin,
    normalize_dpiit_recognized,
    normalize_founded_year,
)
from services.startups.startup_schemas import StartupEnrichment, startup_enrichment_to_dict

logger = logging.getLogger(__name__)

# Keys that indicate aggregate-only data (not company-level)
_AGGREGATE_ONLY_KEYS = frozenset({
    "total_startups", "totalStartups", "count", "recognized_startups",
    "recognizedStartups", "totalCount", "stateTotal", "sectorCount",
    "startupCount",
})

# Keys that indicate a company-level record
_COMPANY_KEYS = frozenset({
    "startup_name", "startupName", "company_name", "companyName",
    "name", "entityName",
})


class StartupIndiaAdapter(ApifyActorAdapter):
    """
    Adapter for Startup India dataset/API records.

    Handles both company-level and aggregate-only data gracefully.
    Returns None for aggregate-only records to prevent fake leads.
    """

    @property
    def actor_id(self) -> str:
        return "startup_india/dataset"  # Not an Apify actor

    @property
    def source_type(self) -> str:
        return STARTUP_INDIA

    @property
    def source_platform(self) -> str:
        return "Startup India"

    @property
    def base_confidence(self) -> int:
        return 75

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """Build Startup India query input."""
        return {
            "queries": query_plan.get("queries", [])[:3],
            "location": query_plan.get("target_location", ""),
        }

    def is_aggregate_only(self, item: dict) -> bool:
        """
        Return True if this item is aggregate/summary data (not a company record).
        Aggregate data must NOT create fake leads.
        """
        # Has aggregate-only keys but no company name
        has_aggregate = any(k in item for k in _AGGREGATE_ONLY_KEYS)
        has_company = any(k in item for k in _COMPANY_KEYS)
        return has_aggregate and not has_company

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one Startup India item → RawLeadNormalized.

        Returns None if:
        - Item is aggregate-only data (no company name)
        - business_name cannot be found
        Never raises.
        """
        try:
            return self._normalize(item, search_id)
        except Exception as exc:
            logger.warning("[StartupIndiaAdapter] normalize_item error: %s", exc)
            return None

    def _normalize(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        # ── Guard: aggregate-only data ─────────────────────────────────────────
        if self.is_aggregate_only(item):
            logger.debug(
                "[StartupIndiaAdapter] Skipping aggregate-only record. "
                "Keys: %s. No lead created.",
                list(item.keys())[:5],
            )
            return None

        # ── Required: business_name ───────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            "startup_name", "startupName", "company_name", "companyName",
            "name", "entityName", "brandName",
        ])
        business_name = normalize_business_name(raw_name)
        if not business_name:
            logger.debug("[StartupIndiaAdapter] Rejected — missing company/startup name")
            return None

        # ── Location ──────────────────────────────────────────────────────────
        city_raw = self.get_first_present(item, ["city", "hqCity", "registeredCity"])
        state_raw = self.get_first_present(item, ["state", "stateName", "registeredState"])
        location_parts = [p for p in [city_raw, state_raw] if p]
        location = normalize_location(", ".join(location_parts) if location_parts else None)

        # ── Contact ───────────────────────────────────────────────────────────
        website = normalize_website(self.get_first_present(item, [
            "website", "websiteUrl", "url",
        ]))
        email = normalize_email(self.get_first_present(item, [
            "email", "contactEmail",
        ]))
        phone = normalize_phone(self.get_first_present(item, [
            "phone", "phoneNumber", "mobile",
        ]))

        # ── Sector / Category ─────────────────────────────────────────────────
        sector_raw = self.get_first_present(item, [
            "sector", "industry", "focusIndustry", "focusSector", "sectorName",
        ])
        category = normalize_sector(sector_raw)

        # ── Source URL ────────────────────────────────────────────────────────
        source_url = self.get_first_present(item, [
            "profileUrl", "startupIndiaUrl", "url",
        ])

        # ── External ID ───────────────────────────────────────────────────────
        external_id = self.get_first_present(item, [
            "id", "startupId", "entityId", "recognition_number", "recognitionNumber",
        ])

        # ── CIN / DPIIT ───────────────────────────────────────────────────────
        cin = normalize_cin(item.get("cin") or item.get("CIN"))
        dpiit_raw = (
            item.get("dpiitRecognized") or item.get("dpiit_recognized") or
            item.get("is_dpiit_recognized") or item.get("isDpiitRecognized")
        )
        # Also check for recognition number as proof
        recognition_number = self.get_first_present(item, [
            "recognitionNumber", "certificateNumber", "dpiit_number",
        ])
        if recognition_number and dpiit_raw is None:
            dpiit_raw = True  # Has number → recognized

        dpiit_recognized = normalize_dpiit_recognized(dpiit_raw)

        # ── Startup enrichment ────────────────────────────────────────────────
        stage = normalize_startup_stage(self.get_first_present(item, [
            "stage", "fundingStage",
        ]))
        founded_year = normalize_founded_year(
            item.get("incorporationDate") or item.get("founded_year") or
            item.get("registrationDate")
        )
        description = self.get_first_present(item, [
            "description", "overview", "services", "servicesProvided",
        ])
        founders = normalize_string_list(
            item.get("founders") or item.get("promoters")
        )

        enrichment = StartupEnrichment(
            startup_name=business_name,
            sector=normalize_sector(sector_raw),
            city=city_raw,
            state=state_raw,
            country=item.get("country", "India"),
            website=website,
            stage=stage,
            founded_year=founded_year,
            description=description,
            founders=founders,
            dpiit_recognized=dpiit_recognized,
            cin=cin,
            dpiit_number=recognition_number,
            source_profile_url=source_url,
            last_updated=datetime.now(timezone.utc).isoformat(),
        )
        enrichment_dict = startup_enrichment_to_dict(enrichment)

        # ── Confidence ────────────────────────────────────────────────────────
        dpiit_boost = 8 if dpiit_recognized else 0
        confidence = self.calculate_confidence(
            phone=phone,
            website=website,
            email=email,
            address=location,
            rating=None,
            verified=None,
            extra_adjustments={
                "dpiit_boost": dpiit_boost,
                "has_cin":     5 if cin else 0,
                "has_recognition_number": 5 if recognition_number else 0,
            },
        )

        # ── Normalized payload ────────────────────────────────────────────────
        normalized_payload = clean_empty_values({
            "sector":               category,
            "state":                state_raw,
            "dpiit_recognized":     dpiit_recognized,
            "recognition_number":   recognition_number,
            "cin":                  cin,
            "stage":                stage,
            "founded_year":         founded_year,
            "description":          description,
        })

        return RawLeadNormalized(
            search_id=search_id,
            source_type=STARTUP_INDIA,
            source_platform="Startup India",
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
