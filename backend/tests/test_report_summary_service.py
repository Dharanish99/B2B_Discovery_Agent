"""
Unit tests for report_summary_service.py (Phase 10).

All external calls (DB, AI) are mocked.
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock

from services.ai.report_summary_service import (
    generate_report_summary,
    FALLBACK_SUMMARY,
)

SEARCH_UUID = "22222222-2222-2222-2222-222222222222"
USER_UUID   = "33333333-3333-3333-3333-333333333333"


class TestGenerateReportSummary:

    @patch("services.ai.report_summary_service.log_interaction")
    @patch("services.ai.report_summary_service.search_service.set_ai_summary")
    @patch("services.ai.report_summary_service.search_service.get_ai_summary")
    def test_returns_cached_summary_without_calling_ai(
        self, mock_get, mock_set, mock_log
    ):
        """If ai_summary already set, return it immediately. AI must not be called."""
        mock_get.return_value = "Existing cached summary."

        result = generate_report_summary(SEARCH_UUID, USER_UUID)

        assert result == "Existing cached summary."
        mock_set.assert_not_called()
        mock_log.assert_not_called()

    @patch("services.ai.report_summary_service.log_interaction")
    @patch("services.ai.report_summary_service.build_context")
    @patch("services.ai.report_summary_service.context_to_prompt_string")
    @patch("services.ai.report_summary_service.search_service.set_ai_summary")
    @patch("services.ai.report_summary_service.search_service.get_ai_summary")
    @patch("services.ai.report_summary_service.get_ai_service")
    def test_on_success_persists_summary(
        self, mock_get_ai, mock_get_sum, mock_set_sum, mock_ctx_str, mock_build, mock_log
    ):
        """On successful AI call, summary must be stored via set_ai_summary."""
        mock_get_sum.return_value = None  # no cache
        mock_build.return_value = {}
        mock_ctx_str.return_value = "context text"

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(return_value="Generated AI summary.")
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        result = generate_report_summary(SEARCH_UUID, USER_UUID)

        assert result == "Generated AI summary."
        mock_set_sum.assert_called_once_with(SEARCH_UUID, "Generated AI summary.")

    @patch("services.ai.report_summary_service.log_interaction")
    @patch("services.ai.report_summary_service.build_context")
    @patch("services.ai.report_summary_service.context_to_prompt_string")
    @patch("services.ai.report_summary_service.search_service.set_ai_summary")
    @patch("services.ai.report_summary_service.search_service.get_ai_summary")
    @patch("services.ai.report_summary_service.get_ai_service")
    def test_on_ai_exception_stores_fallback_and_does_not_raise(
        self, mock_get_ai, mock_get_sum, mock_set_sum, mock_ctx_str, mock_build, mock_log
    ):
        """On AI exception, persist fallback string and return it — do not raise."""
        mock_get_sum.return_value = None
        mock_build.return_value = {}
        mock_ctx_str.return_value = "context"

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(side_effect=RuntimeError("AI provider down"))
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        result = generate_report_summary(SEARCH_UUID, USER_UUID)

        assert result == FALLBACK_SUMMARY
        mock_set_sum.assert_called_once_with(SEARCH_UUID, FALLBACK_SUMMARY)

    @patch("services.ai.report_summary_service.log_interaction")
    @patch("services.ai.report_summary_service.build_context")
    @patch("services.ai.report_summary_service.context_to_prompt_string")
    @patch("services.ai.report_summary_service.search_service.set_ai_summary")
    @patch("services.ai.report_summary_service.search_service.get_ai_summary")
    @patch("services.ai.report_summary_service.get_ai_service")
    def test_logs_one_interaction_row_per_generation(
        self, mock_get_ai, mock_get_sum, mock_set_sum, mock_ctx_str, mock_build, mock_log
    ):
        """One ai_interactions row is logged per generation (not on cache hit)."""
        mock_get_sum.return_value = None
        mock_build.return_value = {}
        mock_ctx_str.return_value = "ctx"

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(return_value="Summary text.")
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        generate_report_summary(SEARCH_UUID, USER_UUID)

        assert mock_log.call_count == 1
        call_kwargs = mock_log.call_args[1]
        assert call_kwargs["interaction_type"] == "report_summary"

    @patch("services.ai.report_summary_service.log_interaction")
    @patch("services.ai.report_summary_service.search_service.get_ai_summary")
    def test_no_log_on_cache_hit(self, mock_get_sum, mock_log):
        """Cache hit must not produce an ai_interactions log row."""
        mock_get_sum.return_value = "Already cached."
        generate_report_summary(SEARCH_UUID, USER_UUID)
        mock_log.assert_not_called()
