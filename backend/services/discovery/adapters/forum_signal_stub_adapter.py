"""
Forum signal stub adapter (Phase 12).

Placeholder for future Reddit / Quora signal extraction.
Returns empty results — forum signals must NOT become qualified leads directly.

Do NOT enable FORUM_SIGNALS_ENABLED until:
1. A forum_signals table schema is approved.
2. A proper ForumSignal record creation flow is implemented.
3. Signal extraction AI is tested.
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas.discovery_v2_schemas import RawLeadNormalized
from services.discovery.adapters.base_actor_adapter import ApifyActorAdapter
from services.discovery.normalization.source_type import FORUM_SIGNAL

logger = logging.getLogger(__name__)


class ForumSignalStubAdapter(ApifyActorAdapter):
    """
    Stub adapter for forum signal sources (Reddit, Quora).

    Returns empty list — not yet implemented.
    Forum signals must NOT be converted to qualified leads.
    """

    @property
    def actor_id(self) -> str:
        return "stub/forum-signal-not-implemented"

    @property
    def source_type(self) -> str:
        return FORUM_SIGNAL

    @property
    def source_platform(self) -> str:
        return "ForumSignal"

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        return {}

    def normalize_item(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        return None

    def normalize_items(self, items: list[dict], search_id: str) -> list[RawLeadNormalized]:
        logger.info(
            "[ForumSignalStub] Forum signal integration not yet implemented. "
            "Enable after forum_signals table and signal extraction are ready."
        )
        return []
