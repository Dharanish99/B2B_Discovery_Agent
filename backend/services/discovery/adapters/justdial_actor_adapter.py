"""
JustDial Actor Adapter (Phase 12 — Objective 7).

Maps Apify JustDial actor output → RawLeadNormalized.

Primary actor: tugelbay/justdial-leads-extractor
Actor ID is configurable via APIFY_JUSTDIAL_ACTOR_ID in settings.

Input/output schema status: NOT validated (APIFY_TOKEN missing).
All key mappings are defensive — see docs/source_samples/justdial_sample_input.json

IMPORTANT: This adapter uses get_first_present() everywhere because
different JustDial actor versions use different field names.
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
from services.discovery.normalization.source_type import APIFY_JUSTDIAL

logger = logging.getLogger(__name__)

# Default actor ID — overridden by APIFY_JUSTDIAL_ACTOR_ID setting
_DEFAULT_ACTOR_ID = "tugelbay/justdial-leads-extractor"


class JustDialActorAdapter(ApifyActorAdapter):
    """
    Adapter for the JustDial Apify actor.

    Use case: local business discovery in India (city + category search).
    """

    @property
    def actor_id(self) -> str:
        try:
            from config.settings import get_settings
            return get_settings().APIFY_JUSTDIAL_ACTOR_ID or _DEFAULT_ACTOR_ID
        except Exception:
            return _DEFAULT_ACTOR_ID

    @property
    def source_type(self) -> str:
        return APIFY_JUSTDIAL

    @property
    def source_platform(self) -> str:
        return "JustDial"

    @property
    def base_confidence(self) -> int:
        return 70

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """
        Build JustDial actor input from business profile.

        Uses the most common JustDial actor input fields.
        See docs/source_samples/justdial_sample_input.json for verified schema.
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

        # Use the first suggested keyword or first target industry as the search term
        keywords = business_profile.get("suggested_keywords") or []
        industries = business_profile.get("target_industries") or []
        search_term = (keywords[0] if keywords else None) or (industries[0] if industries else "")

        search_mode = query_plan.get("search_mode", "normal")

        actor_input = {
            "city": location,
            "category": search_term,
            "maxItems": max_items,
            # includeDetails is expensive — only for deep search
            "includeDetails": search_mode == "deep",
        }

        logger.debug("[JustDial] actor_input=%s", {k: v for k, v in actor_input.items() if k != "apiKey"})
        return actor_input

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one JustDial actor output item → RawLeadNormalized.

        All known field name variants are attempted via get_first_present().
        Returns None if business_name cannot be found.
        """
        # ── Business name (required) ──────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            "name", "businessName", "business_name", "companyName", "title",
        ])
        business_name = normalize_text(raw_name)
        if not business_name:
            logger.debug("[JustDial] Rejected item — no business name found")
            return None

        # ── Optional fields ───────────────────────────────────────────────────
        category = normalize_text(self.get_first_present(item, [
            "category", "categories", "businessType", "type",
        ]))
        address = normalize_text(self.get_first_present(item, [
            "address", "fullAddress", "completeAddress",
        ]))
        location = normalize_text(self.get_first_present(item, [
            "city", "location", "locality", "area",
        ]))
        raw_phone = self.get_first_present(item, [
            "phone", "phoneNumber", "mobile", "contact", "contactNumber", "phones",
        ])
        phone = normalize_phone(raw_phone)
        email = normalize_text(self.get_first_present(item, [
            "email", "emails",
        ]))
        raw_website = self.get_first_present(item, [
            "website", "websiteUrl", "urlWebsite",
        ])
        website = normalize_website(raw_website)
        source_url = self.get_first_present(item, [
            "url", "listingUrl", "justdialUrl", "jdUrl", "pageUrl",
        ])

        # ── Rating / reviews / verified ───────────────────────────────────────
        rating = None
        raw_rating = self.get_first_present(item, ["rating", "ratings", "starRating"])
        if raw_rating:
            try:
                rating = float(raw_rating)
            except (ValueError, TypeError):
                pass

        review_count = None
        raw_reviews = self.get_first_present(item, ["reviewCount", "reviews", "ratingCount"])
        if raw_reviews:
            try:
                review_count = int(str(raw_reviews).replace(",", ""))
            except (ValueError, TypeError):
                pass

        verified_raw = item.get("verified") or item.get("isVerified")
        verified = bool(verified_raw) if verified_raw is not None else None

        # ── Source confidence ─────────────────────────────────────────────────
        confidence = self.calculate_confidence(
            phone=phone,
            website=website,
            email=email,
            address=address,
            rating=rating,
            verified=verified,
        )

        # ── Build normalized payload (extra fields for audit) ─────────────────
        normalized_payload: dict = {}
        if category:
            normalized_payload["category"] = category
        if rating is not None:
            normalized_payload["rating"] = rating
        if review_count is not None:
            normalized_payload["review_count"] = review_count
        if verified is not None:
            normalized_payload["verified"] = verified

        return RawLeadNormalized(
            search_id=search_id,
            business_name=business_name,
            source_type=APIFY_JUSTDIAL,
            source_platform=self.source_platform,
            category=category,
            location=location,
            address=address,
            phone=phone,
            email=email,
            website=website,
            source_url=source_url,
            external_source_id=self.get_first_present(item, ["id", "businessId", "jdId"]),
            rating=rating,
            review_count=review_count,
            verified=verified,
            raw_payload=dict(item),
            normalized_payload=normalized_payload,
            source_confidence=confidence,
        )
