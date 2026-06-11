"""
Provider Registry (Phase 12 — Objective 4).

Maintains the map of source_type → DiscoveryProvider instance.
Providers are registered at import time. The registry resolves a
SourceRouterDecision into a list of ready-to-run provider instances,
checking feature flags and config availability for each.

Usage:
    registry = ProviderRegistry()
    providers = registry.get_providers_for_decision(decision)
    for provider in providers:
        result = provider.discover(search_id, profile, query_plan)
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas.discovery_v2_schemas import SourceRouterDecision
from services.discovery.providers.base_provider import DiscoveryProvider

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """
    Registry of all available DiscoveryProvider instances.

    Call register() to add a provider. Call get_providers_for_decision()
    to obtain the subset of providers that should run for a given router decision.

    The registry is fault-tolerant — a provider that fails to instantiate or
    returns is_enabled()=False is silently skipped with a log message.
    """

    def __init__(self) -> None:
        self._providers: dict[str, DiscoveryProvider] = {}

    def register(self, provider: DiscoveryProvider) -> None:
        """Register a provider by its source_type."""
        self._providers[provider.source_type] = provider
        logger.debug(
            "[provider_registry] Registered provider: %s (source_type=%s)",
            provider.provider_name, provider.source_type,
        )

    def get_provider(self, source_type: str) -> Optional[DiscoveryProvider]:
        """Return a registered provider by source_type, or None."""
        return self._providers.get(source_type)

    def get_providers_for_decision(
        self,
        decision: SourceRouterDecision,
        business_profile: dict,
    ) -> list[DiscoveryProvider]:
        """
        Resolve a SourceRouterDecision into a list of enabled providers.

        Only providers that:
        1. Are registered
        2. Return is_enabled() = True
        3. Return supports(profile) = True
        are included.

        Primary sources come before secondary sources in the returned list.
        """
        selected: list[DiscoveryProvider] = []
        skipped_log: list[str] = []

        all_sources = decision.primary_sources + decision.secondary_sources

        for source_type in all_sources:
            provider = self._providers.get(source_type)

            if provider is None:
                logger.debug(
                    "[provider_registry] No provider registered for source_type=%s — skipping",
                    source_type,
                )
                skipped_log.append(f"{source_type}=not_registered")
                continue

            try:
                if not provider.is_enabled():
                    logger.info(
                        "[provider_registry] Provider %s is disabled — skipping",
                        source_type,
                    )
                    skipped_log.append(f"{source_type}=disabled")
                    continue

                if not provider.supports(business_profile, decision.search_mode):
                    logger.info(
                        "[provider_registry] Provider %s does not support this profile — skipping",
                        source_type,
                    )
                    skipped_log.append(f"{source_type}=not_supported")
                    continue

                selected.append(provider)
                logger.info(
                    "[provider_registry] Selected provider: %s (source_type=%s)",
                    provider.provider_name, source_type,
                )

            except Exception as exc:
                logger.error(
                    "[provider_registry] Error checking provider %s: %s — skipping",
                    source_type, exc,
                )
                skipped_log.append(f"{source_type}=error:{type(exc).__name__}")

        logger.info(
            "[provider_registry] Selected %d providers: %s  Skipped: %s",
            len(selected),
            [p.source_type for p in selected],
            skipped_log,
        )
        return selected

    def list_registered(self) -> list[str]:
        """Return all registered source_type strings."""
        return list(self._providers.keys())


def build_default_registry() -> ProviderRegistry:
    """
    Build and return the default provider registry with all built-in providers.

    Providers that fail to import (e.g., apify-client not installed) are
    skipped gracefully so the system continues with remaining providers.
    """
    registry = ProviderRegistry()

    # ── Google Places (always registered — uses existing client) ──────────────
    try:
        from services.discovery.providers.google_places_provider_adapter import GooglePlacesProviderAdapter
        registry.register(GooglePlacesProviderAdapter())
    except Exception as exc:
        logger.error("[provider_registry] Failed to register GooglePlaces: %s", exc)

    # ── Tavily (always registered — uses existing client) ─────────────────────
    try:
        from services.discovery.providers.tavily_provider_adapter import TavilyProviderAdapter
        registry.register(TavilyProviderAdapter())
    except Exception as exc:
        logger.error("[provider_registry] Failed to register Tavily: %s", exc)

    # ── Apify JustDial ────────────────────────────────────────────────────────
    try:
        from services.discovery.providers.apify_provider import ApifyProvider
        from services.discovery.adapters.justdial_actor_adapter import JustDialActorAdapter
        from services.discovery.normalization.source_type import APIFY_JUSTDIAL
        registry.register(ApifyProvider(adapter=JustDialActorAdapter(), source_type_override=APIFY_JUSTDIAL))
    except Exception as exc:
        logger.warning("[provider_registry] JustDial provider not registered: %s", exc)

    # ── Apify IndiaMART ───────────────────────────────────────────────────────
    try:
        from services.discovery.providers.apify_provider import ApifyProvider
        from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter
        from services.discovery.normalization.source_type import APIFY_INDIAMART
        registry.register(ApifyProvider(adapter=IndiaMARTActorAdapter(), source_type_override=APIFY_INDIAMART))
    except Exception as exc:
        logger.warning("[provider_registry] IndiaMART provider not registered: %s", exc)

    # ── Startup stub ──────────────────────────────────────────────────────────
    try:
        from services.discovery.adapters.startup_source_stub_adapter import StartupSourceStubAdapter
        from services.discovery.normalization.source_type import STARTUP_INDIA
        registry.register(ApifyProvider(adapter=StartupSourceStubAdapter(), source_type_override=STARTUP_INDIA))
    except Exception:
        pass  # Stub — not critical

    # ── Forum signal stub ─────────────────────────────────────────────────────
    try:
        from services.discovery.adapters.forum_signal_stub_adapter import ForumSignalStubAdapter
        from services.discovery.normalization.source_type import FORUM_SIGNAL
        registry.register(ApifyProvider(adapter=ForumSignalStubAdapter(), source_type_override=FORUM_SIGNAL))
    except Exception:
        pass  # Stub — not critical

    logger.info(
        "[provider_registry] Default registry built: %s",
        registry.list_registered(),
    )
    return registry
