"""
IndiaMART Actor Adapter (Phase 12 — Objective 8).

Maps Apify IndiaMART actor output → RawLeadNormalized.

Primary actor: thirdwatch/indiamart-supplier-scraper
Actor ID is configurable via APIFY_INDIAMART_ACTOR_ID in settings.

Use case: B2B supplier / manufacturer / wholesaler / distributor discovery in India.

Input/output schema status: NOT validated (APIFY_TOKEN missing).
See docs/source_samples/indiamart_sample_input.json for expected schema.

Extra fields preserved in normalized_payload:
  gstNumber, price, minOrderQuantity, turnover, employeeCount, yearOfEstablishment
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas.discovery_v2_schemas import RawLeadNormalized
from services.discovery.adapters.base_actor_adapter import ApifyActorAdapter
from services.discovery.normalization.raw_lead_normalizer import (
    normalize_phone,
    normalize_website,
    normalize_text,
)
from services.discovery.normalization.source_type import APIFY_INDIAMART

logger = logging.getLogger(__name__)

_DEFAULT_ACTOR_ID = "thirdwatch/indiamart-supplier-scraper"


class IndiaMARTActorAdapter(ApifyActorAdapter):
    """
    Adapter for the IndiaMART Apify actor.

    Use case: B2B supplier/manufacturer discovery in India.
    Preserves GST, product, and turnover data in normalized_payload.
    """

    @property
    def actor_id(self) -> str:
        try:
            from config.settings import get_settings
            return get_settings().APIFY_INDIAMART_ACTOR_ID or _DEFAULT_ACTOR_ID
        except Exception:
            return _DEFAULT_ACTOR_ID

    @property
    def source_type(self) -> str:
        return APIFY_INDIAMART

    @property
    def source_platform(self) -> str:
        return "IndiaMART"

    @property
    def base_confidence(self) -> int:
        return 72

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """
        Build IndiaMART actor input from business profile.

        See docs/source_samples/indiamart_sample_input.json for verified schema.
        """
        try:
            from config.settings import get_settings
            max_items = get_settings().APIFY_MAX_ITEMS_PER_SOURCE
        except Exception:
            max_items = 50

        location = (
            query_plan.get("target_location")
            or business_profile.get("target_location", "")
        )

        # Build the best search keyword from profile
        keywords = business_profile.get("suggested_keywords") or []
        industries = business_profile.get("target_industries") or []
        services = business_profile.get("services_offered") or business_profile.get("services") or []
        search_term = (
            (keywords[0] if keywords else None)
            or (industries[0] if industries else None)
            or (services[0] if services else "")
        )

        return {
            "query": search_term,
            "city": location,
            "maxItems": max_items,
        }

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one IndiaMART actor output item → RawLeadNormalized.

        Supplier/company names are found under many possible keys.
        Returns None if no company/supplier name can be resolved.
        """
        # ── Business name (required) ──────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            "company", "companyName", "supplierName", "sellerName",
            "businessName", "name",
        ])
        business_name = normalize_text(raw_name)
        if not business_name:
            logger.debug("[IndiaMART] Rejected item — no supplier/company name found")
            return None

        # ── Product / service ─────────────────────────────────────────────────
        product_or_service = normalize_text(self.get_first_present(item, [
            "productName", "product", "title", "itemName", "service",
        ]))
        products = self.get_list_field(item, [
            "products", "productList", "catalog", "items",
        ])

        # ── Category / industry ───────────────────────────────────────────────
        category = normalize_text(self.get_first_present(item, [
            "category", "productCategory", "industry",
        ]))

        # ── Location ─────────────────────────────────────────────────────────
        location = normalize_text(self.get_first_present(item, [
            "city", "location", "supplierLocation",
        ]))
        address = normalize_text(self.get_first_present(item, [
            "address", "supplierAddress",
        ]))

        # ── Contact ───────────────────────────────────────────────────────────
        raw_phone = self.get_first_present(item, [
            "phone", "mobile", "contact", "contactNumber", "phoneNumber",
        ])
        phone = normalize_phone(raw_phone)
        email = normalize_text(self.get_first_present(item, [
            "email", "emails",
        ]))
        raw_website = self.get_first_present(item, [
            "website", "companyWebsite",
        ])
        website = normalize_website(raw_website)
        source_url = self.get_first_present(item, [
            "url", "productUrl", "supplierUrl", "profileUrl", "indiamartUrl",
        ])

        # ── Verified / trust signals ──────────────────────────────────────────
        verified_raw = (
            item.get("verified")
            or item.get("isVerified")
            or item.get("trustSeal")
            or item.get("gstVerified")
        )
        verified = bool(verified_raw) if verified_raw is not None else None

        # ── Extra B2B fields preserved in normalized_payload ──────────────────
        normalized_payload: dict = {}
        if category:
            normalized_payload["category"] = category
        if product_or_service:
            normalized_payload["product_or_service"] = product_or_service
        if products:
            normalized_payload["products"] = products

        for extra_key in (
            "gstNumber", "gst", "price", "minOrderQuantity", "moq",
            "turnover", "employeeCount", "yearOfEstablishment",
        ):
            val = item.get(extra_key)
            if val is not None:
                normalized_payload[extra_key] = val

        if verified is not None:
            normalized_payload["verified"] = verified

        # ── Source confidence ─────────────────────────────────────────────────
        gst_boost = 5 if (item.get("gstNumber") or item.get("gst") or item.get("gstVerified")) else 0
        confidence = self.calculate_confidence(
            phone=phone,
            website=website,
            email=email,
            address=address,
            rating=None,
            verified=verified,
            extra_adjustments={
                "product_or_service": 10 if (product_or_service or products) else 0,
                "location":           5  if location else 0,
                "gst":                gst_boost,
            },
        )

        return RawLeadNormalized(
            search_id=search_id,
            business_name=business_name,
            source_type=APIFY_INDIAMART,
            source_platform=self.source_platform,
            category=category,
            location=location,
            address=address,
            phone=phone,
            email=email,
            website=website,
            source_url=source_url,
            external_source_id=self.get_first_present(item, ["id", "supplierId", "glId"]),
            verified=verified,
            product_or_service=product_or_service,
            products=products,
            raw_payload=dict(item),
            normalized_payload=normalized_payload,
            source_confidence=confidence,
        )
