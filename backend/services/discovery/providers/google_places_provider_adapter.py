"""
Google Places Provider Adapter (Phase 12 — Objective 9).

Wraps the existing google_places_client.search_places() to plug into
the V2 provider architecture. Does NOT rewrite any Google Places logic —
only adapts the RawLeadCandidate output to RawLeadNormalized.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.normalization.source_type import GOOGLE_PLACES
from services.discovery.providers.base_provider import DiscoveryProvider

logger = logging.getLogger(__name__)


class GooglePlacesProviderAdapter(DiscoveryProvider):
    """
    V2 provider wrapper around the existing Google Places client.
    """

    source_type   = GOOGLE_PLACES
    provider_name = "google_places"

    def is_enabled(self) -> bool:
        try:
            from config.settings import get_settings
            return bool(get_settings().GOOGLE_PLACES_API_KEY)
        except Exception:
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        return True  # Google Places is broadly applicable

    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        start = time.monotonic()
        errors: list[str] = []
        leads: list[RawLeadNormalized] = []

        try:
            from config.settings import get_settings
            from services.discovery import google_places_client
            from services.discovery.exceptions import DiscoveryAuthError, DiscoveryRateLimitError

            settings   = get_settings()
            queries    = query_plan.get("queries", [])
            cap        = query_plan.get("desired_lead_count", 20) * 3
            consecutive_failures = 0

            for query in queries:
                if len(leads) >= cap:
                    break
                try:
                    candidates = google_places_client.search_places(query, settings)
                    for c in candidates:
                        leads.append(_candidate_to_normalized(c, search_id))
                    consecutive_failures = 0
                    time.sleep(settings.DISCOVERY_REQUEST_DELAY_SECONDS)
                except (DiscoveryAuthError, DiscoveryRateLimitError) as exc:
                    errors.append(str(exc))
                    break
                except Exception as exc:
                    consecutive_failures += 1
                    errors.append(f"query={query!r}: {exc}")
                    if consecutive_failures >= 3:
                        break

        except Exception as exc:
            errors.append(f"Google Places provider error: {exc}")

        duration_ms = int((time.monotonic() - start) * 1000)
        logger.info(
            "[google_places_provider] leads=%d errors=%d duration_ms=%d",
            len(leads), len(errors), duration_ms,
        )

        return ProviderRunResult(
            source_type=GOOGLE_PLACES,
            provider_name=self.provider_name,
            success=len(leads) > 0 or not errors,
            leads=leads,
            raw_count=len(leads),
            normalized_count=len(leads),
            duration_ms=duration_ms,
            errors=errors,
        )


def _candidate_to_normalized(candidate, search_id: str) -> RawLeadNormalized:
    """Convert an existing RawLeadCandidate → RawLeadNormalized."""
    from services.discovery.normalization.source_confidence_calculator import calculate_source_confidence

    lead_dict = {
        "search_id":     search_id,
        "business_name": candidate.resolved_name or candidate.api_name or "Unknown",
        "source_type":   GOOGLE_PLACES,
        "source_platform": "Google Places",
        "category":      candidate.resolved_category,
        "location":      candidate.resolved_location,
        "address":       candidate.resolved_address,
        "phone":         candidate.resolved_phone or candidate.api_phone,
        "website":       candidate.resolved_website or candidate.api_website,
        "source_url":    candidate.source_url,
        "external_source_id": candidate.api_place_id,
        "rating":        candidate.api_rating,
        "date_found":    candidate.date_found,
        "raw_payload":   candidate.raw_data_json or {},
        "normalized_payload": {
            "place_id": candidate.api_place_id,
            "had_website_content": candidate.had_website_content,
        },
    }

    # Calculate confidence
    conf_result = calculate_source_confidence(
        lead_dict,
        matched_sources=[GOOGLE_PLACES],
    )
    lead_dict["source_confidence"] = conf_result["score"]

    return RawLeadNormalized(**{k: v for k, v in lead_dict.items() if v is not None})
