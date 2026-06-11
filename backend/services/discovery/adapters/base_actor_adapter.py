"""
Base Actor Adapter for Apify Actors (Phase 12 — Objective 6).

Defines the contract that every Apify actor adapter must follow.
Adapters are responsible for:
  1. Building the actor input dict from the business profile
  2. Normalizing each raw actor output item → RawLeadNormalized
  3. Never crashing — return None from normalize_item() to skip an item

Subclasses implement:
  actor_id         — Apify actor ID (configurable from settings)
  source_type      — e.g. "apify_justdial"
  source_platform  — e.g. "JustDial"
  build_input()    — construct actor-specific input dict
  normalize_item() — map one actor output item → RawLeadNormalized or None
"""

from __future__ import annotations

import abc
import logging
from typing import Any, Optional

from schemas.discovery_v2_schemas import RawLeadNormalized
from services.discovery.normalization.raw_lead_normalizer import (
    normalize_text,
    normalize_phone,
    normalize_email,
    normalize_website,
)

logger = logging.getLogger(__name__)


class ApifyActorAdapter(abc.ABC):
    """
    Abstract adapter for one Apify actor.

    Each actor has a unique input/output schema, so each gets its own
    adapter subclass that handles the mapping defensively.
    """

    @property
    @abc.abstractmethod
    def actor_id(self) -> str:
        """Apify actor ID, e.g. 'tugelbay/justdial-leads-extractor'."""
        ...

    @property
    @abc.abstractmethod
    def source_type(self) -> str:
        """Internal source_type constant."""
        ...

    @property
    @abc.abstractmethod
    def source_platform(self) -> str:
        """Human-readable platform name, e.g. 'JustDial'."""
        ...

    @property
    def base_confidence(self) -> int:
        """Base source_confidence score before field adjustments."""
        return 60

    @abc.abstractmethod
    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        """
        Build the actor input dict for this specific actor.

        Must be implemented defensively — use only fields that are likely
        to exist in the actor's input schema. Document verified input keys
        in docs/source_samples/
        """
        ...

    @abc.abstractmethod
    def normalize_item(
        self,
        item: dict,
        search_id: str,
    ) -> Optional[RawLeadNormalized]:
        """
        Map one raw actor output item → RawLeadNormalized.

        Returns None if the item should be rejected (e.g. missing business_name).
        Never raises — catch internally and return None.
        """
        ...

    def normalize_items(
        self,
        items: list[dict],
        search_id: str,
    ) -> list[RawLeadNormalized]:
        """
        Normalize all items from an actor run. Skips None results.

        Returns only valid, non-None normalized leads.
        """
        results: list[RawLeadNormalized] = []
        for i, item in enumerate(items):
            try:
                lead = self.normalize_item(item, search_id)
                if lead is not None:
                    results.append(lead)
            except Exception as exc:
                logger.warning(
                    "[%s] normalize_item failed for item %d: %s",
                    self.source_platform, i, exc,
                )
        logger.info(
            "[%s] Normalized %d/%d items",
            self.source_platform, len(results), len(items),
        )
        return results

    # ── Shared helpers ────────────────────────────────────────────────────────

    @staticmethod
    def get_first_present(item: dict, keys: list[str]) -> Optional[str]:
        """
        Return the value of the first key found in `item`, or None.

        Converts to string, strips whitespace, returns None for empty strings.
        This is the primary defense against unknown actor output schemas.
        """
        for key in keys:
            val = item.get(key)
            if val is None:
                continue
            # Handle list values (some actors return phone as list)
            if isinstance(val, list):
                if val:
                    val = val[0]
                else:
                    continue
            s = str(val).strip()
            if s:
                return s
        return None

    @staticmethod
    def get_list_field(item: dict, keys: list[str]) -> Optional[list[str]]:
        """
        Return a list field from the item, trying multiple key names.
        Flattens single-string values into [string].
        Returns None if not found.
        """
        for key in keys:
            val = item.get(key)
            if val is None:
                continue
            if isinstance(val, list) and val:
                return [str(v).strip() for v in val if str(v).strip()]
            if isinstance(val, str) and val.strip():
                return [val.strip()]
        return None

    def calculate_confidence(
        self,
        phone: Optional[str],
        website: Optional[str],
        email: Optional[str],
        address: Optional[str],
        rating: Optional[float],
        verified: Optional[bool],
        extra_adjustments: Optional[dict[str, int]] = None,
    ) -> int:
        """
        Calculate final source_confidence from base + field presence adjustments.
        Subclasses can override or pass extra_adjustments for adapter-specific rules.
        """
        score = self.base_confidence
        if phone:
            score += 10
        if website:
            score += 10
        if email:
            score += 8
        if address:
            score += 5
        if rating is not None:
            score += 5
        if verified:
            score += 5
        if extra_adjustments:
            for reason, delta in extra_adjustments.items():
                score += delta
        return min(max(score, 0), 95)
