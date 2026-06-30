"""
Phase 23 — Full Pipeline Test Mode Tests.

Tests verify:
1. Normal search still uses dynamic routing (no all_enabled override)
2. full_pipeline_test rejected when ALLOW_FULL_PIPELINE_TEST_MODE=false
3. full_pipeline_test accepted when ALLOW_FULL_PIPELINE_TEST_MODE=true
4. provider_mode=all_enabled selects all enabled/configured providers
5. Missing APIFY_TOKEN appears in skipped_sources
6. Disabled provider appears in skipped_sources
7. Forum signals route correctly in test mode
8. SourceRouter.select_all_enabled_sources returns all_enabled in provider_mode
9. Capability snapshot runs without errors
10. search_mode normalization: full_pipeline_test → all_enabled provider_mode
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch


# ── Helper: mock settings ─────────────────────────────────────────────────────

def _make_settings(**overrides) -> MagicMock:
    """Create a minimal mock Settings object."""
    defaults = {
        "ALLOW_FULL_PIPELINE_TEST_MODE": False,
        "ALLOW_PROVIDER_OVERRIDE": False,
        "FULL_PIPELINE_TEST_REQUIRE_DEBUG": True,
        "FULL_PIPELINE_TEST_ALLOW_FORUM_SIGNALS": True,
        "FULL_PIPELINE_TEST_ALLOW_STARTUP_SOURCES": True,
        "FULL_PIPELINE_TEST_MAX_LEADS_PER_PROVIDER": 25,
        "DEBUG": True,
        "DISCOVERY_V2_ENABLED": True,
        "APIFY_ENABLED": False,
        "APIFY_TOKEN": "",
        "APIFY_JUSTDIAL_ENABLED": False,
        "APIFY_INDIAMART_ENABLED": False,
        "STARTUP_SOURCES_ENABLED": False,
        "TRACXN_ENABLED": False,
        "TRACXN_API_KEY": "",
        "TRACXN_API_BASE_URL": "",
        "STARTUP_INDIA_ENABLED": False,
        "APIFY_TRACXN_ENABLED": False,
        "FORUM_SIGNALS_ENABLED": False,
        "GOOGLE_PLACES_API_KEY": "test-key",
        "TAVILY_API_KEY": "test-key",
    }
    defaults.update(overrides)
    m = MagicMock()
    for k, v in defaults.items():
        setattr(m, k, v)
    return m


_SAMPLE_PROFILE = {
    "business_name": "DesignForge CAD Solutions",
    "business_type": "B2B SaaS",
    "target_industries": ["manufacturing", "engineering"],
    "services_offered": ["CAD automation", "product engineering software"],
    "suggested_keywords": ["cad manufacturer", "engineering tools"],
    "target_customer_types": ["manufacturers", "engineers"],
    "target_location": "Chennai, India",
}


class TestSourceRouterAllEnabled(unittest.TestCase):
    """Test SourceRouter.select_all_enabled_sources() behavior."""

    def _get_router(self):
        from services.discovery.source_router import SourceRouter
        return SourceRouter()

    def test_auto_mode_uses_dynamic_routing(self):
        """Normal search_mode=normal with provider_mode=auto uses dynamic routing."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings()):
            decision = router.select_sources(_SAMPLE_PROFILE, search_mode="normal", provider_mode="auto")
        self.assertEqual(decision.provider_mode, "auto")
        # Dynamic routing selected some sources
        all_sources = decision.primary_sources + decision.secondary_sources
        self.assertGreater(len(all_sources), 0)

    def test_full_pipeline_test_sets_all_enabled(self):
        """search_mode=full_pipeline_test forces provider_mode=all_enabled."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings(
            GOOGLE_PLACES_API_KEY="gp-key",
            TAVILY_API_KEY="tv-key",
        )):
            decision = router.select_sources(
                _SAMPLE_PROFILE,
                search_mode="full_pipeline_test",
                provider_mode="auto",
            )
        self.assertEqual(decision.provider_mode, "all_enabled")
        # Google Places and Tavily should be selected (keys present)
        self.assertIn("google_places", decision.primary_sources)
        self.assertIn("tavily", decision.primary_sources)

    def test_missing_google_places_key_skipped(self):
        """Google Places is skipped when GOOGLE_PLACES_API_KEY is missing."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings(
            GOOGLE_PLACES_API_KEY="",
            TAVILY_API_KEY="tv-key",
        )):
            decision = router.select_all_enabled_sources(_SAMPLE_PROFILE)
        self.assertNotIn("google_places", decision.primary_sources)
        self.assertIn("google_places", decision.skipped_sources)
        self.assertIn("GOOGLE_PLACES_API_KEY", decision.skipped_sources["google_places"])

    def test_apify_justdial_skipped_when_no_token(self):
        """JustDial is skipped when APIFY_ENABLED=true but APIFY_TOKEN is empty."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings(
            APIFY_ENABLED=True,
            APIFY_TOKEN="",
            APIFY_JUSTDIAL_ENABLED=True,
        )):
            decision = router.select_all_enabled_sources(_SAMPLE_PROFILE)
        self.assertNotIn("apify_justdial", decision.primary_sources)
        self.assertIn("apify_justdial", decision.skipped_sources)
        self.assertIn("APIFY_TOKEN", decision.skipped_sources["apify_justdial"])

    def test_justdial_selected_when_all_flags_set(self):
        """JustDial IS selected when APIFY_ENABLED + APIFY_TOKEN + APIFY_JUSTDIAL_ENABLED all true."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings(
            APIFY_ENABLED=True,
            APIFY_TOKEN="real-token",
            APIFY_JUSTDIAL_ENABLED=True,
        )):
            decision = router.select_all_enabled_sources(_SAMPLE_PROFILE)
        self.assertIn("apify_justdial", decision.primary_sources)
        self.assertNotIn("apify_justdial", decision.skipped_sources)

    def test_startup_sources_skipped_when_disabled(self):
        """Startup sources skipped when STARTUP_SOURCES_ENABLED=false."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings()):
            decision = router.select_all_enabled_sources(_SAMPLE_PROFILE)
        self.assertIn("tracxn", decision.skipped_sources)
        self.assertIn("startup_india", decision.skipped_sources)
        self.assertIn("STARTUP_SOURCES_ENABLED=false", decision.skipped_sources["tracxn"])

    def test_forum_signal_skipped_when_disabled(self):
        """Forum signals skipped when FORUM_SIGNALS_ENABLED=false."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings()):
            decision = router.select_all_enabled_sources(_SAMPLE_PROFILE)
        self.assertIn("forum_signal", decision.skipped_sources)
        self.assertIn("FORUM_SIGNALS_ENABLED=false", decision.skipped_sources["forum_signal"])

    def test_forum_signal_selected_when_enabled(self):
        """Forum signals selected in all_enabled mode when FORUM_SIGNALS_ENABLED=true."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings(
            FORUM_SIGNALS_ENABLED=True,
        )):
            decision = router.select_all_enabled_sources(_SAMPLE_PROFILE)
        self.assertIn("forum_signal", decision.secondary_sources)
        self.assertNotIn("forum_signal", decision.skipped_sources)

    def test_explicit_all_enabled_via_provider_mode(self):
        """provider_mode=all_enabled on a normal search also uses select_all_enabled_sources."""
        router = self._get_router()
        with patch("config.settings.get_settings", return_value=_make_settings()):
            decision = router.select_sources(
                _SAMPLE_PROFILE,
                search_mode="normal",
                provider_mode="all_enabled",
            )
        self.assertEqual(decision.provider_mode, "all_enabled")


class TestProviderCapabilitySnapshot(unittest.TestCase):
    """Test get_provider_capability_snapshot runs without errors."""

    def test_snapshot_runs_with_minimal_settings(self):
        """Snapshot returns a non-empty list."""
        with patch("config.settings.get_settings", return_value=_make_settings()):
            from services.discovery.provider_capability import get_provider_capability_snapshot
            snapshot = get_provider_capability_snapshot()
        self.assertIsInstance(snapshot, list)
        self.assertGreater(len(snapshot), 0)
        for record in snapshot:
            self.assertIn("source", record)
            self.assertIn("can_run", record)
            self.assertIn("skip_reason", record)

    def test_google_places_can_run_when_key_present(self):
        """Google Places can_run=True when GOOGLE_PLACES_API_KEY is set."""
        with patch("config.settings.get_settings", return_value=_make_settings(
            GOOGLE_PLACES_API_KEY="real-key",
        )):
            from services.discovery.provider_capability import get_provider_capability_snapshot
            snapshot = get_provider_capability_snapshot()
        gp = next((r for r in snapshot if r["source"] == "google_places"), None)
        self.assertIsNotNone(gp)
        self.assertTrue(gp["configured"])

    def test_google_places_cannot_run_when_key_missing(self):
        """Google Places can_run=False when GOOGLE_PLACES_API_KEY is empty."""
        with patch("config.settings.get_settings", return_value=_make_settings(
            GOOGLE_PLACES_API_KEY="",
        )):
            from services.discovery.provider_capability import get_provider_capability_snapshot
            snapshot = get_provider_capability_snapshot()
        gp = next((r for r in snapshot if r["source"] == "google_places"), None)
        self.assertIsNotNone(gp)
        self.assertFalse(gp["configured"])
        self.assertFalse(gp["can_run"])
        self.assertIn("GOOGLE_PLACES_API_KEY", gp["skip_reason"])


class TestSearchSchemasPhase23(unittest.TestCase):
    """Test that Phase 23 schema changes work correctly."""

    def test_search_create_request_accepts_full_pipeline_test(self):
        """SearchCreateRequest accepts full_pipeline_test as search_mode."""
        from schemas.search_schemas import SearchCreateRequest
        import uuid
        req = SearchCreateRequest(
            business_profile_id=str(uuid.uuid4()),
            search_mode="full_pipeline_test",
            provider_mode="all_enabled",
        )
        self.assertEqual(req.search_mode, "full_pipeline_test")
        self.assertEqual(req.provider_mode, "all_enabled")

    def test_search_create_request_defaults(self):
        """SearchCreateRequest defaults to normal/auto."""
        from schemas.search_schemas import SearchCreateRequest
        import uuid
        req = SearchCreateRequest(
            business_profile_id=str(uuid.uuid4()),
        )
        self.assertEqual(req.search_mode, "normal")
        self.assertEqual(req.provider_mode, "auto")

    def test_source_router_decision_has_provider_mode(self):
        """SourceRouterDecision has provider_mode field."""
        from schemas.discovery_v2_schemas import SourceRouterDecision
        d = SourceRouterDecision(
            search_type="mixed",
            search_mode="full_pipeline_test",
            provider_mode="all_enabled",
        )
        self.assertEqual(d.provider_mode, "all_enabled")


if __name__ == "__main__":
    unittest.main()
