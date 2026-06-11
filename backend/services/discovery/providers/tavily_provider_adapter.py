"""
Tavily Provider Adapter (Phase 12 — Objective 9).

Wraps the existing tavily_client.search_tavily() to plug into
the V2 provider architecture. Does NOT rewrite any Tavily logic —
only adapts the RawLeadCandidate output to RawLeadNormalized.
"""

from __future__ import annotations

import logging
import time

from schemas.discovery_v2_schemas import ProviderRunResult, RawLeadNormalized
from services.discovery.normalization.source_type import TAVILY
from services.discovery.providers.base_provider import DiscoveryProvider

logger = logging.getLogger(__name__)


class TavilyProviderAdapter(DiscoveryProvider):
    """
    V2 provider wrapper around the existing Tavily client.
    """

    source_type   = TAVILY
    provider_name = "tavily"

    def is_enabled(self) -> bool:
        try:
            from config.settings import get_settings
            return bool(get_settings().TAVILY_API_KEY)
        except Exception:
            return False

    def supports(self, profile: dict, search_mode: str) -> bool:
        return True  # Tavily is broadly applicable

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
            from services.discovery import tavily_client
            from services.discovery.exceptions import DiscoveryAuthError, DiscoveryRateLimitError

            settings = get_settings()
            queries  = query_plan.get("queries", [])
            cap      = query_plan.get("desired_lead_count", 20) * 3

            for query in queries:
                if len(leads) >= cap:
                    break
                try:
                    candidates = tavily_client.search_tavily(query, settings)
                    for c in candidates:
                        leads.append(_candidate_to_normalized(c, search_id))
                    time.sleep(settings.DISCOVERY_REQUEST_DELAY_SECONDS)
                except (DiscoveryAuthError, DiscoveryRateLimitError) as exc:
                    errors.append(str(exc))
                    break
                except Exception as exc:
                    errors.append(f"query={query!r}: {exc}")

        except Exception as exc:
            errors.append(f"Tavily provider error: {exc}")

        duration_ms = int((time.monotonic() - start) * 1000)
        logger.info(
            "[tavily_provider] leads=%d errors=%d duration_ms=%d",
            len(leads), len(errors), duration_ms,
        )

        return ProviderRunResult(
            source_type=TAVILY,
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
        "search_id":      search_id,
        "business_name":  candidate.api_name or "Unknown",
        "source_type":    TAVILY,
        "source_platform": "Tavily",
        "website":        candidate.api_website,
        "source_url":     candidate.source_url,
        "date_found":     candidate.date_found,
        "raw_payload":    candidate.raw_data_json or {},
        "normalized_payload": {
            "search_query": candidate.search_query_used,
        },
    }

    conf_result = calculate_source_confidence(
        lead_dict,
        matched_sources=[TAVILY],
    )
    lead_dict["source_confidence"] = conf_result["score"]

    return RawLeadNormalized(**{k: v for k, v in lead_dict.items() if v is not None})
