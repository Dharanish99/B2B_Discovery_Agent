"""
IndiaMART Actor Adapter — Phase 14 Hardened.

Maps Apify IndiaMART actor output → RawLeadNormalized.

Primary actor: thirdwatch/indiamart-supplier-scraper  (APIFY_INDIAMART_ACTOR_ID)
Backup actors: codingfrontend/indiamart-search-scraper
               natanielsantos/indiamart-scraper
               scrapeai/indiamart-product-scraper
               jungle_synthesizer/indiamart-scraper

Input/output schema status: validated with live token.
See docs/source_samples/indiamart_sample_input.json.

Use case: B2B supplier / manufacturer / wholesaler / distributor / exporter discovery in India.
NOT suitable for: clinics, salons, restaurants, gyms, schools, or local service businesses.

Phase 14 additions over Phase 12:
  - Validated actor input schema: queries / category / location / maxResultsPerQuery
  - build_indiamart_queries() helper: B2B-focused query generation
  - Extended field variant lists (20+ new keys)
  - List phone/products handling with normalized_payload preservation
  - Full GST/GSTIN/IEC/PAN/turnover/employee/legal fields in normalized_payload
  - IndiaMART-specific confidence: GST (+8), turnover (+5), employee count (+5)
  - Name-only confidence penalty (-10)
  - IndiaMART-specific settings (APIFY_INDIAMART_MAX_ITEMS, etc.)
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
from services.discovery.normalization.source_type import APIFY_INDIAMART

logger = logging.getLogger(__name__)

_DEFAULT_ACTOR_ID = "thirdwatch/indiamart-supplier-scraper"
_INDIAMART_SEARCH_BASE = "https://dir.indiamart.com/search.mp?ss="

# Keywords that are NOT IndiaMART-relevant (local services, non-B2B)
_NON_SUPPLIER_TERMS = frozenset({
    "clinic", "hospital", "doctor", "dentist", "pharmacy", "salon", "spa",
    "gym", "fitness", "restaurant", "cafe", "hotel", "resort", "school",
    "coaching", "repair", "cleaning", "catering", "bakery", "shop",
    "boutique", "nursery", "daycare", "laundry", "pest control", "security",
    "photography", "event", "travel", "tour", "digital marketing",
    "marketing agency", "advertising", "seo", "social media", "design",
    "interior design", "real estate", "property",
})

# Phase 26: Keywords that describe what a seller sells, not what their BUYERS do.
# These must never appear as IndiaMART search queries because they return competitors
# or software companies, not the manufacturing buyer companies we want to discover.
_SELLER_SOFTWARE_TERMS = frozenset({
    "cad software", "cam software", "cad cam", "cadcam",
    "2d drafting software", "3d modeling software", "3d cad",
    "cad tool", "cad platform", "cad solution",
    "design software", "engineering software", "manufacturing software",
    "erp software", "plm software", "bom software",
    "mold design software", "die design software", "sheet metal software",
    "cnc programming software", "cam programming",
    "solidworks", "autocad", "catia", "nx cad", "creo", "inventor",
    "design automation", "drawing automation",
    "saas", "software as a service", "cloud software",
    "app development", "web development", "digital transformation",
    "cadd", "cad training", "autocad training", "solidworks training",
    "design course", "engineering course",
    "reseller", "authorized reseller", "dealer", "distributor of software",
})


class IndiaMARTActorAdapter(ApifyActorAdapter):
    """
    Hardened adapter for IndiaMART Apify actors.

    Use case: B2B supplier/manufacturer/wholesaler/distributor discovery in India.
    Preserves GST, product, turnover, and employee data in normalized_payload.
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

    # ── Input building ────────────────────────────────────────────────────────

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """
        Build IndiaMART actor input from the business profile.

        Validated live actor input schema:
          {
            "queries": ["steel pipes"],
            "category": "all",
            "location": "",
            "maxResultsPerQuery": 25
          }

        Query generation: B2B-focused, filters non-supplier keywords.
        """
        try:
            from config.settings import get_settings
            s = get_settings()
            max_items   = getattr(s, "APIFY_INDIAMART_MAX_ITEMS", 25)
            input_mode  = "validated_queries"
        except Exception:
            max_items, input_mode = 25, "validated_queries"

        location = (
            query_plan.get("target_location")
            or business_profile.get("target_location", "")
            or ""
        ).strip()

        queries = self.build_indiamart_queries(business_profile)
        if not queries:
            queries = ["supplier"]

        logger.debug(
            "[IndiaMART] build_input: mode=%s location=%r queries=%s",
            input_mode, location, queries[:3],
        )

        return {
            "queries": queries[:5],
            "category": "all",
            "location": location,
            "maxResultsPerQuery": max_items,
        }

    def build_indiamart_queries(self, business_profile: dict) -> list[str]:
        """
        Phase 26 rewrite: Build B2B buyer-industry IndiaMART queries.

        Priority:
          1. target_client_types  — "CNC machining companies", "mold manufacturers"
          2. target_industries    — "CNC machining", "fabrication", "sheet metal"
          3. suggested_keywords   — only if they pass the buyer-term filter
          4. business_type        — last resort, also filtered

        For EACH candidate:
          - Reject if it matches _SELLER_SOFTWARE_TERMS (software/training/reseller terms)
          - Reject if it matches _NON_SUPPLIER_TERMS (local service terms)
          - Append target_location if not already present and location is known

        Result: up to 10 clean buyer-industry search queries.

        Example (CAD software profile):
          Good: ["CNC machining companies Coimbatore",
                 "mold manufacturers Coimbatore",
                 "sheet metal fabrication Coimbatore",
                 "precision engineering Coimbatore"]
          Bad (filtered): ["CAD software", "2D drafting software", "mold design software"]
        """
        location = str(business_profile.get("target_location") or "").strip()
        # Extract city portion only (e.g. "Coimbatore, Tamil Nadu" → "Coimbatore")
        city = location.split(",")[0].strip() if location else ""

        candidates: list[str] = []
        seen: set[str] = set()

        def _add_values(values):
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

        # Priority 1: target_client_types — closest to buyer company descriptions
        _add_values(business_profile.get("target_client_types"))
        # Priority 2: target_industries — raw industry names, work well on IndiaMART
        _add_values(business_profile.get("target_industries"))
        # Priority 3: suggested_keywords — AI-generated, often seller-biased; filtered
        _add_values(business_profile.get("suggested_keywords"))
        # Priority 4: services_offered / business_type — last resort
        _add_values(business_profile.get("services_offered"))
        _add_values(business_profile.get("services"))
        biz_type = business_profile.get("business_type", "")
        if biz_type:
            _add_values(biz_type)

        def _is_seller_term(s: str) -> bool:
            sl = s.lower()
            # Check against seller software terms (exact phrase or substring match)
            if any(term in sl for term in _SELLER_SOFTWARE_TERMS):
                return True
            # Check against non-supplier local-service terms
            if any(term in sl for term in _NON_SUPPLIER_TERMS):
                return True
            return False

        def _with_location(query: str) -> str:
            """Append city to query if not already present."""
            if city and city.lower() not in query.lower():
                return f"{query} {city}"
            return query

        # Filter and append location
        result: list[str] = []
        filtered_seller_count = 0
        for c in candidates:
            if _is_seller_term(c):
                filtered_seller_count += 1
                logger.debug(
                    "[IndiaMART] Rejected seller-term query: %r", c
                )
                continue
            result.append(_with_location(c))
            if len(result) >= 10:
                break

        if filtered_seller_count > 0:
            logger.info(
                "[IndiaMART] Filtered %d seller-term queries from IndiaMART query list",
                filtered_seller_count,
            )

        # Graceful fallback: if everything was filtered, use raw unfiltered candidates with location
        if not result and candidates:
            logger.warning(
                "[IndiaMART] All %d candidates were seller terms — using unfiltered fallback",
                len(candidates),
            )
            result = [_with_location(c) for c in candidates[:5]]

        # Ultimate fallback
        if not result:
            result = [_with_location("manufacturers")] if city else ["manufacturers"]

        logger.info(
            "[IndiaMART] build_indiamart_queries: %d queries generated (filtered_seller=%d): %s",
            len(result), filtered_seller_count, result[:3],
        )
        return result

    # ── Normalize one item ────────────────────────────────────────────────────

    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one IndiaMART actor output item → RawLeadNormalized.

        All known field name variants are attempted via get_first_present().
        Returns None if business_name cannot be resolved.
        Never raises.
        """
        try:
            return self._normalize_item_inner(item, search_id)
        except Exception as exc:
            logger.warning("[IndiaMART] normalize_item unexpected error: %s", exc)
            return None

    def _normalize_item_inner(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        # ── Business name (required) ──────────────────────────────────────────
        raw_name = self.get_first_present(item, [
            # thirdwatch/indiamart-supplier-scraper primary keys
            "company", "companyName", "supplierName", "sellerName",
            # Additional variants from other IndiaMART actors
            "businessName", "name", "supplier", "manufacturerName",
            "company_name", "seller_name", "manufacturer_name",
            "supplierName", "vendor_name", "vendorName",
            "title",  # some actors use title as company name
        ])
        business_name = normalize_text(raw_name)
        if not business_name:
            logger.debug(
                "[IndiaMART] Rejected item — no company name found. "
                "Available keys: %s", list(item.keys())[:12]
            )
            return None

        # ── Product / service ─────────────────────────────────────────────────
        product_or_service = normalize_text(self.get_first_present(item, [
            "productName", "product", "title", "itemName", "service",
            "productTitle", "listingTitle", "mainProduct",
        ]))
        products, products_list = self._extract_products(item)

        # ── Category / industry ───────────────────────────────────────────────
        category = normalize_text(self.get_first_present(item, [
            "category", "productCategory", "industry", "segment", "businessCategory",
            "supplierCategory", "businessType", "business_type",
        ]))

        # ── Location ─────────────────────────────────────────────────────────
        location = normalize_text(self.get_first_present(item, [
            "city", "location", "supplierLocation", "companyLocation",
            "sellerLocation", "locality", "district",
        ]))
        state = normalize_text(self.get_first_present(item, [
            "state", "province",
        ]))
        address = normalize_text(self.get_first_present(item, [
            "address", "supplierAddress", "companyAddress", "sellerAddress",
            "fullAddress", "registeredAddress", "officeAddress",
        ]))
        # Build richer location string if we have city + state
        if location and state and state.lower() not in location.lower():
            location = f"{location}, {state}"

        # ── Phone — list-aware ────────────────────────────────────────────────
        phone, phones_list = self._extract_phone(item)

        # ── Email — list-aware ────────────────────────────────────────────────
        email, emails_list = self._extract_email(item)

        # ── Website ───────────────────────────────────────────────────────────
        raw_website = self.get_first_present(item, [
            "website", "companyWebsite", "supplierWebsite", "sellerWebsite",
            "websiteUrl", "web", "company_website",
        ])
        website = normalize_website(raw_website)

        # ── Source URL ────────────────────────────────────────────────────────
        source_url = self.get_first_present(item, [
            "url", "productUrl", "supplierUrl", "profileUrl", "indiamartUrl",
            "listingUrl", "companyUrl", "company_url", "profile_url",
        ])

        # ── Description ───────────────────────────────────────────────────────
        description = normalize_text(self.get_first_present(item, [
            "description", "about", "summary", "companyDescription",
            "productDescription", "overview", "aboutUs",
        ]))

        # ── External ID ───────────────────────────────────────────────────────
        external_id = self.get_first_present(item, [
            "id", "supplierId", "glId",
        ])

        # ── Verified / trust signals ──────────────────────────────────────────
        verified_raw = (
            item.get("verified")
            or item.get("isVerified")
            or item.get("trustSeal")
            or item.get("gstVerified")
            or item.get("isGSTVerified")
            or item.get("verifiedSupplier")
        )
        verified: Optional[bool] = bool(verified_raw) if verified_raw is not None else None

        # ── Rating ────────────────────────────────────────────────────────────
        rating: Optional[float] = None
        raw_rating = self.get_first_present(item, [
            "rating", "ratings", "supplierRating", "averageRating",
        ])
        if raw_rating:
            try:
                rating = float(raw_rating)
            except (ValueError, TypeError):
                pass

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

        # ── B2B supplier fields → normalized_payload ──────────────────────────
        normalized_payload: dict = {}

        if category:
            normalized_payload["category"] = category
        if product_or_service:
            normalized_payload["product_or_service"] = product_or_service
        if products:
            normalized_payload["products"] = products
        if products_list and len(products_list) > 1:
            normalized_payload["products_list"] = products_list
        if phones_list and len(phones_list) > 1:
            normalized_payload["phones_list"] = phones_list
        if emails_list and len(emails_list) > 1:
            normalized_payload["emails_list"] = emails_list
        if verified is not None:
            normalized_payload["verified"] = verified
        if rating is not None:
            normalized_payload["rating"] = rating
        if review_count is not None:
            normalized_payload["review_count"] = review_count

        # All GST/supplier/B2B fields
        _B2B_PAYLOAD_KEYS = (
            "gstNumber", "gst", "gstin", "gstVerified", "trustSeal",
            "yearOfEstablishment", "establishmentYear",
            "turnover", "annualTurnover",
            "employeeCount", "numberOfEmployees",
            "legalStatus", "natureOfBusiness",
            "minOrderQuantity", "moq",
            "price", "priceRange",
            "exportPercentage", "iecCode", "panNumber",
        )
        for key in _B2B_PAYLOAD_KEYS:
            val = item.get(key)
            if val is not None:
                normalized_payload[key] = val

        # Name-only flag
        name_only = not any([phone, website, email, address, location, product_or_service, products])
        if name_only:
            normalized_payload["name_only"] = True

        # ── Source confidence ─────────────────────────────────────────────────
        has_gst = bool(
            item.get("gstNumber") or item.get("gstin") or item.get("gst")
            or item.get("gstVerified") or item.get("isGSTVerified")
        )
        has_turnover = bool(item.get("turnover") or item.get("annualTurnover"))
        has_employees = bool(item.get("employeeCount") or item.get("numberOfEmployees"))

        confidence = self.calculate_confidence(
            phone=phone,
            website=website,
            email=email,
            address=address,
            rating=rating,
            verified=verified,
            extra_adjustments={
                "product_or_service": 10 if (product_or_service or products) else 0,
                "location_present":   8  if location else 0,
                "gst_verified":       8  if has_gst else 0,
                "turnover_present":   5  if has_turnover else 0,
                "employee_count":     5  if has_employees else 0,
                "name_only_penalty": -10 if name_only else 0,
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
            external_source_id=external_id,
            verified=verified,
            rating=rating,
            review_count=review_count,
            product_or_service=product_or_service,
            products=products,
            raw_payload=dict(item),
            normalized_payload=normalized_payload,
            source_confidence=confidence,
        )

    # ── Phone / email / products helpers ──────────────────────────────────────

    def _extract_phone(self, item: dict) -> tuple[Optional[str], list[str]]:
        """Handle both scalar and list phone fields."""
        raw = self.get_first_present(item, [
            "phone", "mobile", "contact", "contactNumber", "phoneNumber", "mobileNumber",
        ])
        if raw:
            return normalize_phone(raw), [raw]

        for key in ("phones", "contactNumbers"):
            val = item.get(key)
            if isinstance(val, list) and val:
                phones_raw = [str(v).strip() for v in val if str(v).strip()]
                if phones_raw:
                    return normalize_phone(phones_raw[0]), phones_raw

        return None, []

    def _extract_email(self, item: dict) -> tuple[Optional[str], list[str]]:
        """Handle both scalar and list email fields."""
        raw = self.get_first_present(item, ["email", "emailAddress"])
        if raw:
            return normalize_email(raw), [raw]

        val = item.get("emails")
        if isinstance(val, list) and val:
            emails_raw = [str(v).strip() for v in val if str(v).strip()]
            if emails_raw:
                return normalize_email(emails_raw[0]), emails_raw

        return None, []

    def _extract_products(self, item: dict) -> tuple[Optional[list[str]], list[str]]:
        """Extract products list; return (first_few, full_list)."""
        for key in ("products", "productList", "catalog", "items", "relatedProducts", "productNames"):
            val = item.get(key)
            if isinstance(val, list) and val:
                products_raw = [str(v).strip() for v in val if str(v).strip()]
                if products_raw:
                    return products_raw[:5], products_raw
            elif isinstance(val, str) and val.strip():
                return [val.strip()], [val.strip()]
        return None, []
