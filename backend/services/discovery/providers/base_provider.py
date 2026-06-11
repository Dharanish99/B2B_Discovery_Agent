"""
Base DiscoveryProvider interface (Phase 12).

All V2 providers must subclass DiscoveryProvider and implement the three
abstract methods. The provider registry uses this interface to run providers
uniformly without knowing their internal details.
"""

from __future__ import annotations

import abc
import logging

from schemas.discovery_v2_schemas import ProviderRunResult

logger = logging.getLogger(__name__)


class DiscoveryProvider(abc.ABC):
    """
    Abstract base class for all V2 discovery providers.

    Every provider — whether it wraps Google Places, Tavily, Apify JustDial,
    or a stub — must implement these three methods so the orchestrator can
    run all providers uniformly.

    Provider implementations MUST:
    - Never raise from discover() — catch internally and return success=False
    - Always return ProviderRunResult (even on failure)
    - Never log API tokens or credentials
    - Return normalized leads in list[RawLeadNormalized]
    """

    # Subclasses must declare these at class level
    source_type:   str = "unknown"
    provider_name: str = "base_provider"

    @abc.abstractmethod
    def is_enabled(self) -> bool:
        """
        Return True if this provider is enabled via feature flags and config.

        Called by the registry before adding a provider to the run set.
        A disabled provider is skipped with a log message, never raises.
        """
        ...

    @abc.abstractmethod
    def supports(self, profile: dict, search_mode: str) -> bool:
        """
        Return True if this provider is appropriate for the given business
        profile and search mode.

        Args:
            profile:     The business profile dict (ai_profile_json or raw profile).
            search_mode: "normal" or "deep"

        Used by the source router to filter providers beyond the flag check.
        """
        ...

    @abc.abstractmethod
    def discover(
        self,
        search_id: str,
        business_profile: dict,
        query_plan: dict,
    ) -> ProviderRunResult:
        """
        Run discovery and return normalized leads.

        Args:
            search_id:        UUID string of the current search.
            business_profile: Full business profile dict (ai_profile_json).
            query_plan:       Dict with keys like 'queries', 'target_location',
                              'desired_lead_count', 'search_mode'.

        Returns:
            ProviderRunResult — always returned, never raises.
            On failure: success=False, errors populated, leads=[].
        """
        ...
