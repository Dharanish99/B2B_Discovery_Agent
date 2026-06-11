"""
Google Places Text Search client using the NEW Places API (v1) (DISC-002).

Replaces the legacy maps.googleapis.com endpoints (which are blocked with
REQUEST_DENIED for new GCP projects) with the current Places API (New):

  POST https://places.googleapis.com/v1/places:searchText
  GET  https://places.googleapis.com/v1/places/{id}

Key differences from the legacy API:
  - Authentication: `X-Goog-Api-Key` header (same key, different transport)
  - Field masks: `X-Goog-FieldMask` header controls which fields to return
  - Response format: `places[]` array instead of `results[]`
  - Place details: single GET endpoint instead of a separate call

All network errors are caught and handled — never raises unless the API
returns REQUEST_DENIED (DiscoveryAuthError) or RESOURCE_EXHAUSTED /
RATE_LIMIT (DiscoveryRateLimitError).
"""

import logging
import time
from datetime import datetime, timezone
from typing import Optional

import requests

from config.settings import Settings
from schemas.raw_lead_schemas import ConfidenceLevel, RawLeadCandidate, SourceType
from services.discovery.exceptions import DiscoveryAuthError, DiscoveryRateLimitError

logger = logging.getLogger(__name__)

# ── Places API (New) endpoints ─────────────────────────────────────────────────
_SEARCH_TEXT_URL = "https://places.googleapis.com/v1/places:searchText"
_PLACE_DETAIL_URL = "https://places.googleapis.com/v1/places/{place_id}"
_REQUEST_TIMEOUT = 10  # seconds

# Fields to request in Text Search response
_SEARCH_FIELD_MASK = (
    "places.id,"
    "places.displayName,"
    "places.formattedAddress,"
    "places.nationalPhoneNumber,"
    "places.websiteUri,"
    "places.rating,"
    "places.googleMapsUri"
)


def _places_source_url(place_id: str) -> str:
    return f"https://www.google.com/maps/place/?q=place_id:{place_id}"


def _make_headers(api_key: str, field_mask: str) -> dict:
    """Build the common headers required by the Places API (New)."""
    return {
        "Content-Type":     "application/json",
        "X-Goog-Api-Key":   api_key,
        "X-Goog-FieldMask": field_mask,
    }


def search_places(
    query: str,
    settings: Settings,
    max_results: Optional[int] = None,
) -> list[RawLeadCandidate]:
    """
    Search the Places API (New) using Text Search for the given query.

    Returns a deduplicated (by place_id) list of RawLeadCandidate.
    Raises DiscoveryRateLimitError or DiscoveryAuthError on those specific
    API status codes — the engine facade catches and handles them.
    """
    api_key = settings.GOOGLE_PLACES_API_KEY
    if not api_key:
        logger.warning("[places] GOOGLE_PLACES_API_KEY is empty — skipping source")
        raise DiscoveryAuthError("GOOGLE_PLACES_API_KEY is not configured.")

    cap = max_results or settings.GOOGLE_PLACES_MAX_RESULTS_PER_QUERY
    delay = settings.DISCOVERY_REQUEST_DELAY_SECONDS

    # ── Text Search ───────────────────────────────────────────────────────────
    payload = {
        "textQuery":    query,
        "languageCode": "en",
        "regionCode":   "IN",
        "maxResultCount": min(cap, 20),  # API max is 20
    }

    try:
        resp = requests.post(
            _SEARCH_TEXT_URL,
            json=payload,
            headers=_make_headers(api_key, _SEARCH_FIELD_MASK),
            timeout=_REQUEST_TIMEOUT,
        )
    except requests.exceptions.Timeout:
        logger.warning("[places] Text Search timed out for query=%r", query)
        return []
    except requests.exceptions.RequestException as exc:
        logger.warning("[places] Text Search network error for query=%r: %s", query, exc)
        return []

    # ── Error handling ────────────────────────────────────────────────────────
    if resp.status_code == 403:
        body = resp.json()
        err_msg = body.get("error", {}).get("message", "Permission denied")
        logger.error("[places] 403 PERMISSION_DENIED — check GOOGLE_PLACES_API_KEY: %s", err_msg)
        raise DiscoveryAuthError(f"Google Places: REQUEST_DENIED — {err_msg}")

    if resp.status_code == 429:
        logger.error("[places] 429 RESOURCE_EXHAUSTED — rate limit hit")
        raise DiscoveryRateLimitError("Google Places: OVER_QUERY_LIMIT")

    if resp.status_code != 200:
        logger.warning("[places] HTTP %d for query=%r — body: %s", resp.status_code, query, resp.text[:200])
        return []

    body = resp.json()
    places = body.get("places", [])

    if not places:
        logger.info("[places] ZERO_RESULTS for query=%r", query)
        return []

    # ── Build candidates ──────────────────────────────────────────────────────
    candidates: list[RawLeadCandidate] = []
    seen_place_ids: set[str] = set()

    for place in places[:cap]:
        place_id = place.get("id", "")

        if place_id and place_id in seen_place_ids:
            continue
        if place_id:
            seen_place_ids.add(place_id)

        source_url = _places_source_url(place_id) if place_id else place.get("googleMapsUri", "")
        if not source_url:
            logger.debug("[places] Skipping result with no place_id or maps URI")
            continue

        # Extract fields from the combined search response
        # (Places API New returns all requested fields in the search response — no separate Details call needed)
        name    = place.get("displayName", {}).get("text") if isinstance(place.get("displayName"), dict) else place.get("displayName")
        address = place.get("formattedAddress")
        phone   = place.get("nationalPhoneNumber")
        website = place.get("websiteUri")
        rating  = place.get("rating")

        time.sleep(delay)  # Respect rate limit between candidates

        candidate = RawLeadCandidate(
            source_type=SourceType.GOOGLE_PLACES,
            source_url=source_url,
            search_query_used=query,
            date_found=datetime.now(timezone.utc),
            api_name=name,
            api_address=address,
            api_phone=phone,
            api_website=website,
            api_place_id=place_id,
            api_rating=float(rating) if rating is not None else None,
            raw_data_json={"place": place},
        )
        candidates.append(candidate)

    logger.info("[places] query=%r → %d candidates", query, len(candidates))
    return candidates
