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
from services.discovery.normalization import source_type as ST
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
        search_id: str | None = None,
        force_run: bool = False,
    ) -> list[DiscoveryProvider]:
        """
        Resolve a SourceRouterDecision into a list of enabled providers.

        Only providers that:
        1. Are registered
        2. Return is_enabled() = True
        3. Return supports(profile) = True  ← bypassed when force_run=True (Full Pipeline Test Mode)
        are included.

        Primary sources come before secondary sources in the returned list.

        Args:
            force_run: If True, bypasses the supports(profile) check. Used in
                       Full Pipeline Test Mode so all enabled/configured providers
                       run regardless of profile-based eligibility filters.
        """
        selected: list[DiscoveryProvider] = []
        skipped_log: list[str] = []
        trace = None
        if search_id:
            try:
                from services.observability.search_trace_service import get_search_trace_service
                trace = get_search_trace_service()
            except Exception:
                trace = None

        all_sources = decision.primary_sources + decision.secondary_sources

        for source_type in all_sources:
            if source_type in ST.NON_LEAD_SOURCES:
                skipped_log.append(f"{source_type}=non_lead_source")
                if trace:
                    trace.record_provider_skipped(
                        search_id, source_type, source_type, "Non-lead source; handled outside lead provider registry."
                    )
                continue

            provider = self._providers.get(source_type)

            if provider is None:
                logger.debug(
                    "[provider_registry] No provider registered for source_type=%s — skipping",
                    source_type,
                )
                decision.skipped_sources[source_type] = f"Skipped {source_type}: provider is not registered."
                skipped_log.append(f"{source_type}=not_registered")
                if trace:
                    trace.record_provider_skipped(
                        search_id, source_type, source_type, decision.skipped_sources[source_type]
                    )
                continue

            try:
                if not provider.is_enabled():
                    logger.info(
                        "[provider_registry] Provider %s is disabled — skipping",
                        source_type,
                    )
                    decision.skipped_sources[source_type] = f"Skipped {source_type}: provider is disabled."
                    skipped_log.append(f"{source_type}=disabled")
                    if trace:
                        trace.record_provider_skipped(
                            search_id, provider.provider_name, source_type, decision.skipped_sources[source_type], status="disabled"
                        )
                    continue

                if force_run:
                    # Phase 23/25: Full Pipeline Test Mode bypasses supports() check.
                    # The provider is enabled and configured — run it regardless of
                    # profile-based eligibility. Failure is still handled gracefully.
                    if trace:
                        trace.record_event(
                            search_id=search_id,
                            stage="provider_registry",
                            event_type="info",
                            status="success",
                            severity="info",
                            message=f"Provider support check bypassed because Full Pipeline Test Mode is active: {provider.provider_name}.",
                            provider=provider.provider_name,
                            source_type=source_type,
                        )
                    logger.info(
                        "[provider_registry] force_run=True: bypassing supports() for %s",
                        provider.provider_name,
                    )
                elif not provider.supports(business_profile, decision.search_mode):
                    logger.info(
                        "[provider_registry] Provider %s does not support this profile — skipping",
                        source_type,
                    )
                    decision.skipped_sources[source_type] = f"Skipped {source_type}: provider does not support this profile."
                    skipped_log.append(f"{source_type}=not_supported")
                    if trace:
                        trace.record_provider_skipped(
                            search_id, provider.provider_name, source_type, decision.skipped_sources[source_type]
                        )
                    continue

                selected.append(provider)
                if trace:
                    trace.record_event(
                        search_id=search_id,
                        stage="provider_registry",
                        event_type="decision",
                        status="success",
                        severity="info",
                        message=f"Selected provider: {provider.provider_name}.",
                        provider=provider.provider_name,
                        source_type=source_type,
                    )
                logger.info(
                    "[provider_registry] Selected provider: %s (source_type=%s)",
                    provider.provider_name, source_type,
                )

            except Exception as exc:
                logger.error(
                    "[provider_registry] Error checking provider %s: %s — skipping",
                    source_type, exc,
                )
                decision.skipped_sources[source_type] = f"Skipped {source_type}: provider check failed with {type(exc).__name__}."
                skipped_log.append(f"{source_type}=error:{type(exc).__name__}")
                if trace:
                    trace.record_provider_failed(
                        search_id, source_type, source_type, exc, metadata={"phase": "provider_registry"}
                    )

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

    # ── JustDial (Phase 13 — dedicated provider) ─────────────────────────────────
    try:
        from services.discovery.providers.justdial_provider import JustDialProvider
        registry.register(JustDialProvider())
    except Exception as exc:
        logger.warning("[provider_registry] JustDial provider not registered: %s", exc)

    # ── IndiaMART (Phase 14 — dedicated provider) ────────────────────────────────
    try:
        from services.discovery.providers.indiamart_provider import IndiaMARTProvider
        registry.register(IndiaMARTProvider())
    except Exception as exc:
        logger.warning("[provider_registry] IndiaMART provider not registered: %s", exc)

    # ── Phase 17: Startup Discovery providers ────────────────────────────────
    # Tracxn official source (skeleton — requires API contract + credentials)
    try:
        from services.discovery.providers.tracxn_provider import TracxnProvider
        registry.register(TracxnProvider())
    except Exception as exc:
        logger.warning("[provider_registry] Tracxn provider not registered: %s", exc)

    # Startup India (validation_only by default, dataset_file/api modes available)
    try:
        from services.discovery.providers.startup_india_provider import StartupIndiaProvider
        registry.register(StartupIndiaProvider())
    except Exception as exc:
        logger.warning("[provider_registry] StartupIndia provider not registered: %s", exc)

    # Apify Tracxn (experimental — disabled by default)
    try:
        from services.discovery.providers.apify_tracxn_provider import ApifyTracxnProvider
        registry.register(ApifyTracxnProvider())
    except Exception as exc:
        logger.warning("[provider_registry] ApifyTracxn provider not registered: %s", exc)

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
