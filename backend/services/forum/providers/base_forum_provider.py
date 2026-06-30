"""
Base Forum Provider (Phase 18 — Objective 2).

Abstract base class for all forum intelligence providers.
Every provider must implement:
  - is_enabled() → bool
  - supports(business_profile) → bool
  - search(search_id, business_profile, queries) → list[ForumSignalNormalized]

Failure contract:
  - search() must never raise — return [] on any error.
  - Errors must be logged at WARNING level.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from services.forum.forum_signal_schemas import ForumSignalNormalized

logger = logging.getLogger(__name__)


class ForumProvider(ABC):
    """Abstract base class for all forum intelligence providers."""

    platform: str = "unknown"
    provider_name: str = "base_forum_provider"

    @abstractmethod
    def is_enabled(self) -> bool:
        """
        Return True if this provider should be run.
        Must check: FORUM_SIGNALS_ENABLED + platform flag + required config.
        """
        ...

    def supports(self, business_profile: dict) -> bool:
        """
        Return True if this provider is relevant for the given business profile.
        Default: True for all profiles. Override for specialized sources.
        """
        return True

    @abstractmethod
    def search(
        self,
        search_id: str,
        business_profile: dict,
        queries: list[str],
    ) -> "list[ForumSignalNormalized]":
        """
        Run the forum search and return normalized signals.

        MUST:
          - Return [] (not raise) on any error.
          - Log warnings on failure.
          - Never insert into qualified_leads.
          - Respect FORUM_MAX_ITEMS_PER_SOURCE limit.
        """
        ...

    def _skip_reason(self, reason: str) -> "list[ForumSignalNormalized]":
        """Log a skip reason and return empty list."""
        logger.info(
            "[%s] Skipped: %s",
            self.provider_name, reason
        )
        return []

    def _error_return(self, exc: Exception) -> "list[ForumSignalNormalized]":
        """Log an error and return empty list. Never re-raises."""
        logger.warning(
            "[%s] Provider error (returning []): %s: %s",
            self.provider_name, type(exc).__name__, str(exc)[:200]
        )
        return []
