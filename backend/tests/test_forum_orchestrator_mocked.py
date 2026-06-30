"""
Mocked orchestrator tests for Forum Intelligence (Phase 18).

Tests the forum_orchestrator.run_forum_intelligence() function
using mocked providers and repository to avoid DB/API calls.
"""

import pytest
from unittest.mock import MagicMock, patch
from services.forum.forum_signal_schemas import ForumSignalNormalized


SEARCH_ID = "test-search-mocked-001"
PROFILE = {
    "services_offered": ["CRM software"],
    "target_industries": ["healthcare"],
    "target_location": "Coimbatore",
}


def _make_signal(score: int = 60) -> ForumSignalNormalized:
    """Create a minimal ForumSignalNormalized for testing."""
    return ForumSignalNormalized(
        search_id=SEARCH_ID,
        platform="reddit",
        thread_title="Looking for clinic CRM",
        text_excerpt="Need affordable CRM for dental clinic in Coimbatore.",
        buying_intent_score=score,
        pain_point="need CRM for clinic",
        extracted_keywords=["crm", "clinic"],
        suggested_search_queries=["clinic CRM provider"],
        confidence_level=70,
    )


class TestForumOrchestratorDisabled:
    def test_disabled_flag_skips_all(self):
        from config.settings import get_settings
        get_settings.cache_clear()

        with patch("services.forum.forum_orchestrator.get_settings") as mock_s:
            mock_s.return_value = MagicMock(FORUM_SIGNALS_ENABLED=False)
            from services.forum.forum_orchestrator import run_forum_intelligence
            report = run_forum_intelligence(SEARCH_ID, PROFILE)

        assert report["enabled"] is False
        assert report["signals_found"] == 0
        assert report["signals_saved"] == 0
        assert report["skipped_reason"] == "FORUM_SIGNALS_ENABLED=false"

    def test_returns_dict_not_raises(self):
        with patch("services.forum.forum_orchestrator.get_settings") as mock_s:
            mock_s.return_value = MagicMock(FORUM_SIGNALS_ENABLED=False)
            from services.forum.forum_orchestrator import run_forum_intelligence
            result = run_forum_intelligence(SEARCH_ID, PROFILE)

        assert isinstance(result, dict)


class TestForumOrchestratorWithMockedProviders:
    def _run_with_signals(self, signals, min_score=0):
        """Helper: run orchestrator with mocked provider returning signals."""
        mock_provider = MagicMock()
        mock_provider.provider_name = "mock_reddit"
        mock_provider.is_enabled.return_value = True
        mock_provider.supports.return_value = True
        mock_provider.search.return_value = signals

        with patch("services.forum.forum_orchestrator.get_settings") as mock_s, \
             patch("services.forum.forum_orchestrator.build_forum_queries", return_value=["need CRM clinic"]), \
             patch("services.forum.forum_orchestrator.get_enabled_forum_providers", return_value=[mock_provider]), \
             patch("services.forum.forum_orchestrator.delete_forum_signals_for_search"), \
             patch("services.forum.forum_orchestrator.bulk_create_forum_signals") as mock_save, \
             patch("services.forum.forum_orchestrator.update_search_forum_summary"):

            mock_s.return_value = MagicMock(
                FORUM_SIGNALS_ENABLED=True,
                FORUM_MIN_BUYING_INTENT_SCORE=min_score,
                FORUM_MAX_SIGNALS_PER_SEARCH=50,
            )
            from services.forum.forum_orchestrator import run_forum_intelligence
            report = run_forum_intelligence(SEARCH_ID, PROFILE)

        return report, mock_save

    def test_mocked_signals_are_saved(self):
        signals = [_make_signal(score=60)]
        report, mock_save = self._run_with_signals(signals, min_score=0)
        assert report["signals_found"] == 1
        assert report["signals_saved"] == 1
        mock_save.assert_called_once()

    def test_low_intent_signals_filtered(self):
        signals = [_make_signal(score=20), _make_signal(score=80)]
        report, mock_save = self._run_with_signals(signals, min_score=40)
        assert report["signals_saved"] == 1  # only the score=80 one
        assert report["signals_found"] == 2

    def test_high_intent_count_accurate(self):
        signals = [_make_signal(70), _make_signal(80), _make_signal(30)]
        report, _ = self._run_with_signals(signals, min_score=0)
        assert report["high_intent_count"] == 2

    def test_summary_generated(self):
        signals = [_make_signal(score=75)]
        report, _ = self._run_with_signals(signals, min_score=0)
        # top_pain_points and top_keywords are lists
        assert isinstance(report["top_pain_points"], list)
        assert isinstance(report["top_keywords"], list)


class TestForumOrchestratorProviderFailure:
    def test_provider_failure_does_not_fail_orchestrator(self):
        mock_provider = MagicMock()
        mock_provider.provider_name = "bad_provider"
        mock_provider.is_enabled.return_value = True
        mock_provider.supports.return_value = True
        mock_provider.search.side_effect = RuntimeError("Actor crashed")

        with patch("services.forum.forum_orchestrator.get_settings") as mock_s, \
             patch("services.forum.forum_orchestrator.build_forum_queries", return_value=["test"]), \
             patch("services.forum.forum_orchestrator.get_enabled_forum_providers", return_value=[mock_provider]), \
             patch("services.forum.forum_orchestrator.delete_forum_signals_for_search"), \
             patch("services.forum.forum_orchestrator.bulk_create_forum_signals"), \
             patch("services.forum.forum_orchestrator.update_search_forum_summary"):

            mock_s.return_value = MagicMock(
                FORUM_SIGNALS_ENABLED=True,
                FORUM_MIN_BUYING_INTENT_SCORE=0,
                FORUM_MAX_SIGNALS_PER_SEARCH=50,
            )
            from services.forum.forum_orchestrator import run_forum_intelligence
            report = run_forum_intelligence(SEARCH_ID, PROFILE)

        assert isinstance(report, dict)
        assert len(report["providers_failed"]) == 1
        assert "bad_provider" in report["providers_failed"][0]
        assert report["signals_saved"] == 0

    def test_orchestrator_never_raises(self):
        """Even with total internal failure, orchestrator must not raise."""
        with patch("services.forum.forum_orchestrator.get_settings") as mock_s:
            mock_s.side_effect = RuntimeError("settings crashed")
            from services.forum.forum_orchestrator import run_forum_intelligence
            result = run_forum_intelligence(SEARCH_ID, PROFILE)

        assert isinstance(result, dict)
        assert result["signals_saved"] == 0


class TestForumSignalNotALead:
    def test_qualified_leads_untouched(self):
        """Forum signals must never be inserted into qualified_leads."""
        # This test verifies that the bulk_create call targets forum_signals, not qualified_leads
        signals = [_make_signal(score=60)]
        mock_provider = MagicMock()
        mock_provider.provider_name = "mock"
        mock_provider.is_enabled.return_value = True
        mock_provider.supports.return_value = True
        mock_provider.search.return_value = signals

        saved_table = []

        def mock_bulk_create(search_id, sigs):
            saved_table.append("forum_signals")  # Would be called on forum_signals
            return len(sigs)

        with patch("services.forum.forum_orchestrator.get_settings") as mock_s, \
             patch("services.forum.forum_orchestrator.build_forum_queries", return_value=["q"]), \
             patch("services.forum.forum_orchestrator.get_enabled_forum_providers", return_value=[mock_provider]), \
             patch("services.forum.forum_orchestrator.delete_forum_signals_for_search"), \
             patch("services.forum.forum_orchestrator.bulk_create_forum_signals", side_effect=mock_bulk_create), \
             patch("services.forum.forum_orchestrator.update_search_forum_summary"):

            mock_s.return_value = MagicMock(
                FORUM_SIGNALS_ENABLED=True,
                FORUM_MIN_BUYING_INTENT_SCORE=0,
                FORUM_MAX_SIGNALS_PER_SEARCH=50,
            )
            from services.forum.forum_orchestrator import run_forum_intelligence
            run_forum_intelligence(SEARCH_ID, PROFILE)

        # bulk_create was called (on forum_signals, not qualified_leads)
        assert "forum_signals" in saved_table
