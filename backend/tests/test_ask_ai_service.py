"""
Unit tests for ask_ai_service.py (Phase 10).
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from uuid import UUID

from services.ai.ask_ai_service import (
    ask_ai,
    GUARDRAIL_REFUSAL,
    GRACEFUL_ERROR,
    ZERO_LEADS_ANSWER,
)
from schemas.ask_ai_schemas import AskAIResponse

SEARCH_UUID = UUID("44444444-4444-4444-4444-444444444444")
USER_UUID   = UUID("55555555-5555-5555-5555-555555555555")
QUESTION    = "Which leads should I contact first?"


def _completed_row(qualified_leads=5):
    return {"id": str(SEARCH_UUID), "status": "completed", "qualified_leads": qualified_leads}

def _running_row():
    return {"id": str(SEARCH_UUID), "status": "running", "qualified_leads": 0}


class TestAskAI:

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.log_interaction", return_value="inter-001")
    @patch("services.ai.ask_ai_service.get_ai_service")
    @patch("services.ai.ask_ai_service.build_context")
    @patch("services.ai.ask_ai_service.context_to_prompt_string", return_value="ctx text")
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_returns_ask_ai_response_on_success(
        self, mock_get, mock_ctx_str, mock_build, mock_get_ai, mock_log
    ):
        """Successful ask returns AskAIResponse with non-empty answer."""
        mock_get.return_value = _completed_row()
        mock_build.return_value = {}

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(return_value="Contact Clinic 1 first.")
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        result = await ask_ai(str(SEARCH_UUID), USER_UUID, QUESTION)

        assert isinstance(result, AskAIResponse)
        assert result.answer == "Contact Clinic 1 first."
        assert result.search_id == str(SEARCH_UUID)
        assert result.interaction_id == "inter-001"

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_raises_forbidden_when_not_owner(self, mock_get):
        """ask_ai must raise ValueError('FORBIDDEN') when search not found for user."""
        mock_get.return_value = None

        with pytest.raises(ValueError, match="FORBIDDEN"):
            await ask_ai(str(SEARCH_UUID), USER_UUID, QUESTION)

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_raises_not_completed_when_search_running(self, mock_get):
        """ask_ai must raise ValueError('NOT_COMPLETED') for non-completed searches."""
        mock_get.return_value = _running_row()

        with pytest.raises(ValueError, match="NOT_COMPLETED"):
            await ask_ai(str(SEARCH_UUID), USER_UUID, QUESTION)

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.log_interaction", return_value="inter-002")
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_zero_leads_returns_graceful_answer(self, mock_get, mock_log):
        """Zero-lead searches must return the ZERO_LEADS_ANSWER, not crash."""
        mock_get.return_value = _completed_row(qualified_leads=0)

        result = await ask_ai(str(SEARCH_UUID), USER_UUID, QUESTION)

        assert result.answer == ZERO_LEADS_ANSWER
        assert "new search" in result.answer.lower()

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.log_interaction", return_value="inter-003")
    @patch("services.ai.ask_ai_service.get_ai_service")
    @patch("services.ai.ask_ai_service.build_context")
    @patch("services.ai.ask_ai_service.context_to_prompt_string", return_value="ctx")
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_guardrail_refusal_passed_through_unchanged(
        self, mock_get, mock_ctx_str, mock_build, mock_get_ai, mock_log
    ):
        """The guardrail refusal phrase from the model is passed through as-is."""
        mock_get.return_value = _completed_row()
        mock_build.return_value = {}

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(return_value=GUARDRAIL_REFUSAL)
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        result = await ask_ai(str(SEARCH_UUID), USER_UUID, "What is the capital of France?")

        assert result.answer == GUARDRAIL_REFUSAL

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.log_interaction", return_value="inter-004")
    @patch("services.ai.ask_ai_service.get_ai_service")
    @patch("services.ai.ask_ai_service.build_context")
    @patch("services.ai.ask_ai_service.context_to_prompt_string", return_value="ctx")
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_on_ai_exception_returns_graceful_error_not_500(
        self, mock_get, mock_ctx_str, mock_build, mock_get_ai, mock_log
    ):
        """If AI call throws, return GRACEFUL_ERROR string — do not re-raise."""
        mock_get.return_value = _completed_row()
        mock_build.return_value = {}

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(side_effect=RuntimeError("Network error"))
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        result = await ask_ai(str(SEARCH_UUID), USER_UUID, QUESTION)

        assert result.answer == GRACEFUL_ERROR

    @pytest.mark.asyncio
    @patch("services.ai.ask_ai_service.log_interaction", return_value="inter-005")
    @patch("services.ai.ask_ai_service.get_ai_service")
    @patch("services.ai.ask_ai_service.build_context")
    @patch("services.ai.ask_ai_service.context_to_prompt_string", return_value="ctx")
    @patch("services.ai.ask_ai_service.search_service.get_search_by_id")
    async def test_logs_one_interaction_row_per_call(
        self, mock_get, mock_ctx_str, mock_build, mock_get_ai, mock_log
    ):
        """Every ask call must log exactly one ai_interactions row."""
        mock_get.return_value = _completed_row()
        mock_build.return_value = {}

        ai_mock = MagicMock()
        ai_mock.complete = AsyncMock(return_value="Answer text.")
        ai_mock._get_model_for_task.return_value = "llama3"
        mock_get_ai.return_value = ai_mock

        await ask_ai(str(SEARCH_UUID), USER_UUID, QUESTION)

        assert mock_log.call_count == 1
        call_kwargs = mock_log.call_args[1]
        assert call_kwargs["interaction_type"] == "ask_ai"
        assert call_kwargs["prompt"] == QUESTION
