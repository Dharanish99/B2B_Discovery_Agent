"""
JustDial Actor Adapter — Phase 13 Hardened.

Maps Apify JustDial actor output → RawLeadNormalized.

Primary actor: tugelbay/justdial-leads-extractor  (APIFY_JUSTDIAL_ACTOR_ID)
Backup actors: thirdwatch/justdial-business-scraper
               codingfrontend/justdial-business-lead-extractor

Input/output schema status: NOT validated with live token.
See docs/source_samples/justdial_sample_input.json.

Phase 13 additions over Phase 12:
  - 3 configurable input modes: category_city / search_queries / start_urls
  - Multi-keyword query generation from full profile
  - Extended field variant lists (storeName, listingName, subCategory, etc.)
  - List phone/email handling — extract first + preserve full list
  - working_hours support → normalized_payload
  - photos count → normalized_payload
  - Name-only confidence penalty (-10)
  - working_hours confidence boost (+5)
  - JustDial-specific settings read (APIFY_JUSTDIAL_MAX_ITEMS, etc.)
"""

from __future__ import annotations

import logging
import urllib.parse
from typing import Optional

from schemas.discovery_v2_schemas import RawLeadNormalized
from services.discovery.adapters.base_actor_adapter import ApifyActorAdapter
from services.discovery.normalization.raw_lead_normalizer import (
    normalize_email,
    normalize_phone,
    normalize_text,
    normalize_website,
)
from services.discovery.normalization.source_type import APIFY_JUSTDIAL

logger = logging.getLogger(__name__)

_DEFAULT_ACTOR_ID = "tugelbay/justdial-leads-extractor"

# ── JustDial URL builder for start_urls mode ──────────────────────────────────
_JD_BASE = "https://www.justdial.com"

def _build_justdial_url(category: str, city: str) -> str:
    """Build a JustDial search URL for start_urls input mode."""
    city_slug     = city.strip().replace(" ", "-").title()
    category_slug = "-".join(w.capitalize() for w in category.strip().split())
    return f"{_JD_BASE}/{city_slug}/{category_slug}"


class JustDialActorAdapter(ApifyActorAdapter):
    """
    Hardened adapter for JustDial Apify actors.

    Use case: local business discovery in India.
    Supports configurable input modes for actor schema flexibility.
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

    # ── Input building ────────────────────────────────────────────────────────

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """
        Build JustDial actor input from the business profile.

        Reads APIFY_JUSTDIAL_INPUT_MODE to determine the input structure:
          - category_city    → {category, city, maxItems, includeDetails}
          - search_queries   → {searchQueries: [...], maxItems, includeDetails}
          - start_urls       → {startUrls: [{url: ...}], maxItems}

        Multi-keyword: builds query candidates from the full profile,
        not just the first keyword.
        """
        try:
            from config.settings import get_settings
            s = get_settings()
            max_items    = s.APIFY_JUSTDIAL_MAX_ITEMS
            detail_mode  = s.APIFY_JUSTDIAL_DETAIL_MODE
            input_mode   = (s.APIFY_JUSTDIAL_INPUT_MODE or "category_city").lower().strip()
        except Exception:
            max_items, detail_mode, input_mode = 50, False, "category_city"

        search_mode = query_plan.get("search_mode", "normal")
        location = (
            query_plan.get("target_location")
            or business_profile.get("target_location", "")
            or ""
        ).strip()

        # Force detail mode only for deep search AND if setting allows
        include_details = detail_mode and (search_mode == "deep")

        # Build ordered query candidate list
        candidates = self._build_query_candidates(business_profile)
        if not candidates:
            candidates = ["local businesses"]

        logger.debug(
            "[JustDial] build_input: mode=%s location=%r candidates=%s",
            input_mode, location, candidates[:3],
        )

        if input_mode == "search_queries":
            queries = [
                f"{c} in {location}" if location else c
                for c in candidates[:5]
            ]
            return {
                "searchQueries": queries,
                "maxItems": max_items,
                "includeDetails": include_details,
            }

        if input_mode == "start_urls":
            if not location:
                # Fall back to category_city if no location
                logger.warning("[JustDial] start_urls mode requires location — falling back to category_city")
                input_mode = "category_city"
            else:
                urls = [
                    {"url": _build_justdial_url(c, location)}
                    for c in candidates[:3]
                ]
                return {
                    "startUrls": urls,
                    "maxItems": max_items,
                }

        # Default: category_city
        return {
            "city": location,
            "category": candidates[0] if candidates else "",
            "maxItems": max_items,
            "includeDetails": include_details,
        }

    def _build_query_candidates(self, business_profile: dict) -> list[str]:
        """
        Build an ordered list of query candidates from the business profile.

        Priority: suggested_keywords → target_industries → services_offered → business_type
        De-duplicates and filters empty strings.
        """
        candidates: list[str] = []
        seen: set[str] = set()

        def _add(values):
            if isinstance(values, list):
                for v in values:
                    s = str(v).strip()
                    if s and s.lower() not in seen:
                        candidates.append(s)
                        seen.add(s.lower())
            elif isinstance(values, str) and values.strip():
                s = values.strip()
                if s.lower() not in seen:
                    candidates.append(s)
                    seen.add(s.lower())

        _add(business_profile.get("suggested_keywords"))
        _add(business_profile.get("target_industries"))
        _add(business_profile.get("services_offered"))
        _add(business_profile.get("services"))
        biz_type = business_profile.get("business_type", "")
        if biz_type:
            _add(biz_type)

        return candidates

    # ── Normalize one item ────────────────────────────────────────────────────

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one JustDial actor output item → RawLeadNormalized.

        All known field name variants are attempted via get_first_present().
        Returns None if business_name cannot be resolved.
        Never raises.
        """
        try:
            return self._normalize_item_inner(item, search_id)
        except Exception as exc:
            logger.warning("[JustDial] normalize_item unexpected error: %s", exc)
            return None

    def _normalize_item_inner(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        # ── Business name (required) ──────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            "name", "businessName", "business_name", "companyName", "title",
            "storeName", "listingName",
        ])
        business_name = normalize_text(raw_name)
        if not business_name:
            logger.debug("[JustDial] Rejected item — no business name. Keys: %s", list(item.keys())[:8])
            return None

        # ── Category ─────────────────────────────────────────────────────────
        category = normalize_text(self.get_first_present(item, [
            "category", "categories", "businessType", "type",
            "subCategory", "tags",
        ]))

        # ── Address / Location ────────────────────────────────────────────────
        address = normalize_text(self.get_first_present(item, [
            "address", "fullAddress", "completeAddress", "formattedAddress",
        ]))
        location = normalize_text(self.get_first_present(item, [
            "city", "location", "locality", "area", "region",
        ]))

        # ── Phone — list-aware ────────────────────────────────────────────────
        phone, phones_list = self._extract_phone(item)

        # ── Email — list-aware ────────────────────────────────────────────────
        email, emails_list = self._extract_email(item)

        # ── Website ───────────────────────────────────────────────────────────
        raw_website = self.get_first_present(item, [
            "website", "websiteUrl", "urlWebsite", "officialWebsite",
        ])
        website = normalize_website(raw_website)

        # ── Source URL ────────────────────────────────────────────────────────
        source_url = self.get_first_present(item, [
            "url", "listingUrl", "justdialUrl", "jdUrl", "pageUrl", "profileUrl",
        ])

        # ── Rating ────────────────────────────────────────────────────────────
        rating: Optional[float] = None
        raw_rating = self.get_first_present(item, [
            "rating", "ratings", "starRating", "averageRating",
        ])
        if raw_rating:
            try:
                rating = float(raw_rating)
            except (ValueError, TypeError):
                pass  # invalid rating strings are silently ignored

        # ── Review count ──────────────────────────────────────────────────────
        review_count: Optional[int] = None
        raw_reviews = self.get_first_present(item, [
            "reviewCount", "reviews", "ratingCount", "numberOfReviews",
        ])
        if raw_reviews:
            try:
                review_count = int(str(raw_reviews).replace(",", ""))
            except (ValueError, TypeError):
                pass

        # ── Verified ──────────────────────────────────────────────────────────
        verified_raw = (
            item.get("verified")
            or item.get("isVerified")
            or item.get("jdVerified")
            or item.get("claimed")
        )
        verified: Optional[bool] = bool(verified_raw) if verified_raw is not None else None

        # ── Working hours ─────────────────────────────────────────────────────
        working_hours = self.get_first_present(item, [
            "workingHours", "hours", "timings",
        ])
        if working_hours:
            working_hours = str(working_hours).strip() or None

        # ── Photos ────────────────────────────────────────────────────────────
        photos_raw = None
        for photos_key in ("photos", "imageUrls", "images"):
            val = item.get(photos_key)
            if isinstance(val, list) and val:
                photos_raw = val
                break
        photos_count = len(photos_raw) if photos_raw else 0

        # ── External ID ───────────────────────────────────────────────────────
        external_id = self.get_first_present(item, [
            "id", "businessId", "jdId", "listingId",
        ])

        # ── Tags list ─────────────────────────────────────────────────────────
        tags = self.get_list_field(item, ["tags", "keywords", "specializations"])

        # ── Source confidence (item-level) ────────────────────────────────────
        name_only = not any([phone, website, email, address])
        confidence = self.calculate_confidence(
            phone=phone,
            website=website,
            email=email,
            address=address,
            rating=rating,
            verified=verified,
            extra_adjustments={
                "working_hours": 5 if working_hours else 0,
                "review_count":  5 if review_count else 0,
                "name_only_penalty": -10 if name_only else 0,
            },
        )

        # ── normalized_payload — all extra fields for audit ───────────────────
        normalized_payload: dict = {}
        if category:
            normalized_payload["category"] = category
        if rating is not None:
            normalized_payload["rating"] = rating
        if review_count is not None:
            normalized_payload["review_count"] = review_count
        if verified is not None:
            normalized_payload["verified"] = verified
        if working_hours:
            normalized_payload["working_hours"] = working_hours
        if photos_count:
            normalized_payload["photos_count"] = photos_count
        if phones_list and len(phones_list) > 1:
            normalized_payload["phones_list"] = phones_list
        if emails_list and len(emails_list) > 1:
            normalized_payload["emails_list"] = emails_list
        if tags:
            normalized_payload["tags"] = tags
        if name_only:
            normalized_payload["name_only"] = True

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
            external_source_id=external_id,
            rating=rating,
            review_count=review_count,
            verified=verified,
            tags=tags,
            raw_payload=dict(item),
            normalized_payload=normalized_payload,
            source_confidence=confidence,
        )

    # ── Phone / email helpers ─────────────────────────────────────────────────

    def _extract_phone(self, item: dict) -> tuple[Optional[str], list[str]]:
        """
        Extract phone from item. Handles both string and list fields.

        Returns (normalized_first_phone, all_phone_strings_list).
        """
        # First try scalar fields
        raw = self.get_first_present(item, [
            "phone", "phoneNumber", "mobile", "contact",
            "contactNumber", "mobileNumber",
        ])
        if raw:
            phone = normalize_phone(raw)
            return phone, [raw] if raw else []

        # Try list fields
        for key in ("phones", "phoneNumbers"):
            val = item.get(key)
            if isinstance(val, list) and val:
                phones_raw = [str(v).strip() for v in val if str(v).strip()]
                if phones_raw:
                    phone = normalize_phone(phones_raw[0])
                    return phone, phones_raw

        return None, []

    def _extract_email(self, item: dict) -> tuple[Optional[str], list[str]]:
        """
        Extract email from item. Handles both string and list fields.

        Returns (normalized_first_email, all_email_strings_list).
        """
        raw = self.get_first_present(item, [
            "email", "emailAddress",
        ])
        if raw:
            email = normalize_email(raw)
            return email, [raw] if raw else []

        val = item.get("emails")
        if isinstance(val, list) and val:
            emails_raw = [str(v).strip() for v in val if str(v).strip()]
            if emails_raw:
                email = normalize_email(emails_raw[0])
                return email, emails_raw

        return None, []
