"""
Startup source stub adapter (Phase 12).

This is a placeholder for future Tracxn / Startup India integration.
It returns empty results and logs a clear message.

Do NOT enable STARTUP_SOURCES_ENABLED until this adapter is fully implemented
with real Tracxn or Startup India data ingestion.
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas.discovery_v2_schemas import RawLeadNormalized
from services.discovery.adapters.base_actor_adapter import ApifyActorAdapter
from services.discovery.normalization.source_type import STARTUP_INDIA

logger = logging.getLogger(__name__)


class StartupSourceStubAdapter(ApifyActorAdapter):
    """
    Stub adapter for startup sources (Tracxn, Startup India DPIIT).

    Returns empty list — not yet implemented.
    """

    @property
    def actor_id(self) -> str:
        return "stub/startup-source-not-implemented"

    @property
    def source_type(self) -> str:
        return STARTUP_INDIA

    @property
    def source_platform(self) -> str:
        return "StartupIndia"

    def build_input(self, business_profile: dict, query_plan: dict) -> dict:
        return {}

    def normalize_item(self, item: dict, search_id: str) -> Optional[RawLeadNormalized]:
        return None

    def normalize_items(self, items: list[dict], search_id: str) -> list[RawLeadNormalized]:
        logger.info(
            "[StartupSourceStub] Startup source integration not yet implemented. "
            "Enable after Tracxn/StartupIndia actor schema is validated."
        )
        return []
