"""
API-level tests for Phase 10 Ask AI routes.

  POST /api/v1/searches/{id}/ask
  GET  /api/v1/searches/{id}/summary

All DB + AI calls are mocked — no Supabase or Ollama required.
Auth is bypassed via FastAPI dependency override.
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from fastapi.testclient import TestClient
from uuid import UUID

from main import app
from middleware.auth import get_current_user

# ── Auth overrides ────────────────────────────────────────────────────────────

TEST_USER_ID  = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")

def _override_auth():
    return TEST_USER_ID

def _override_auth_other():
    return OTHER_USER_ID

# ── Fixtures ──────────────────────────────────────────────────────────────────

SEARCH_UUID = "11111111-1111-1111-1111-111111111111"

def _search_row(status="completed", ai_summary=None, qualified_leads=5):
    return {
        "id": SEARCH_UUID,
        "status": status,
        "user_id": str(TEST_USER_ID),
        "qualified_leads": qualified_leads,
        "hot_leads_count": 2,
        "warm_leads_count": 3,
        "raw_leads_found": 30,
        "duplicates_removed": 5,
        "ai_summary": ai_summary,
    }

MOCK_ASK_RESPONSE = {
    "answer": "Contact Clinic 1 first.",
    "search_id": SEARCH_UUID,
    "interaction_id": "inter-001",
}

MOCK_SUMMARY_RESPONSE = {
    "search_id": SEARCH_UUID,
    "summary": "Found 30 raw leads. 5 qualified. Clinics look strong. Contact top hot leads first.",
    "generated": True,
}


# ── POST /searches/{id}/ask ───────────────────────────────────────────────────

class TestAskAIEndpoint:

    def setup_method(self):
        app.dependency_overrides[get_current_user] = _override_auth
        self.client = TestClient(app)

    def teardown_method(self):
        app.dependency_overrides.clear()

    @patch("routes.ask_ai_routes.ask_ai", new_callable=AsyncMock)
    def test_valid_request_returns_200(self, mock_ask):
        """Valid auth + completed search + valid question → 200 with AskAIResponse."""
        from schemas.ask_ai_schemas import AskAIResponse
        mock_ask.return_value = AskAIResponse(**MOCK_ASK_RESPONSE)

        resp = self.client.post(
            f"/api/v1/searches/{SEARCH_UUID}/ask",
            json={"question": "Which leads should I contact first?"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert "interaction_id" in data
        assert data["search_id"] == SEARCH_UUID

    def test_no_auth_returns_401(self):
        """Request without auth token → 401."""
        app.dependency_overrides.clear()
        resp = TestClient(app).post(
            f"/api/v1/searches/{SEARCH_UUID}/ask",
            json={"question": "Test question"},
        )
        assert resp.status_code == 401

    def test_question_too_long_returns_400(self):
        """501-character question → 400 Bad Request (Pydantic validation)."""
        long_q = "A" * 501
        resp = self.client.post(
            f"/api/v1/searches/{SEARCH_UUID}/ask",
            json={"question": long_q},
        )
        assert resp.status_code == 422  # FastAPI/Pydantic returns 422 for field validation

    def test_question_exactly_500_chars_is_accepted(self):
        """500-character question is at the limit — must not be rejected."""
        # The Pydantic validator max_length=500 should pass this
        with patch("routes.ask_ai_routes.ask_ai", new_callable=AsyncMock) as mock_ask:
            from schemas.ask_ai_schemas import AskAIResponse
            mock_ask.return_value = AskAIResponse(**MOCK_ASK_RESPONSE)
            resp = self.client.post(
                f"/api/v1/searches/{SEARCH_UUID}/ask",
                json={"question": "A" * 500},
            )
        assert resp.status_code == 200

    @patch("routes.ask_ai_routes.ask_ai", new_callable=AsyncMock)
    def test_different_user_returns_403(self, mock_ask):
        """Search owned by another user → 403."""
        mock_ask.side_effect = ValueError("FORBIDDEN")

        resp = self.client.post(
            f"/api/v1/searches/{SEARCH_UUID}/ask",
            json={"question": "Test question"},
        )
        assert resp.status_code == 403

    @patch("routes.ask_ai_routes.ask_ai", new_callable=AsyncMock)
    def test_running_search_returns_409(self, mock_ask):
        """Search not completed → 409 Conflict."""
        mock_ask.side_effect = ValueError("NOT_COMPLETED")

        resp = self.client.post(
            f"/api/v1/searches/{SEARCH_UUID}/ask",
            json={"question": "Test question"},
        )
        assert resp.status_code == 409

    @patch("routes.ask_ai_routes.ask_ai", new_callable=AsyncMock)
    def test_empty_question_returns_422(self, mock_ask):
        """Empty string question → 422 (Pydantic min_length=1)."""
        resp = self.client.post(
            f"/api/v1/searches/{SEARCH_UUID}/ask",
            json={"question": ""},
        )
        assert resp.status_code == 422


# ── GET /searches/{id}/summary ────────────────────────────────────────────────

class TestSummaryEndpoint:

    def setup_method(self):
        app.dependency_overrides[get_current_user] = _override_auth
        self.client = TestClient(app)

    def teardown_method(self):
        app.dependency_overrides.clear()

    @patch("routes.ask_ai_routes.search_service.get_search_by_id")
    @patch("routes.ask_ai_routes.generate_report_summary")
    def test_no_cache_triggers_generation_returns_200(self, mock_gen, mock_get):
        """Cache miss → generate_report_summary is called → 200 generated=True."""
        mock_get.return_value = _search_row(ai_summary=None)
        mock_gen.return_value = "Generated summary text."

        resp = self.client.get(f"/api/v1/searches/{SEARCH_UUID}/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["generated"] is True
        assert data["summary"] == "Generated summary text."

    @patch("routes.ask_ai_routes.search_service.get_search_by_id")
    def test_cache_hit_returns_generated_false(self, mock_get):
        """Cached ai_summary → returns immediately with generated=False."""
        mock_get.return_value = _search_row(ai_summary="Cached summary.")

        resp = self.client.get(f"/api/v1/searches/{SEARCH_UUID}/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["generated"] is False
        assert data["summary"] == "Cached summary."

    @patch("routes.ask_ai_routes.search_service.get_search_by_id")
    def test_not_found_returns_404(self, mock_get):
        """Search not found → 404."""
        mock_get.return_value = None

        resp = self.client.get(f"/api/v1/searches/{SEARCH_UUID}/summary")
        assert resp.status_code == 404

    @patch("routes.ask_ai_routes.search_service.get_search_by_id")
    def test_running_search_returns_409(self, mock_get):
        """Search still running → 409."""
        mock_get.return_value = _search_row(status="running")

        resp = self.client.get(f"/api/v1/searches/{SEARCH_UUID}/summary")
        assert resp.status_code == 409

    def test_no_auth_returns_401(self):
        """Unauthenticated request → 401."""
        app.dependency_overrides.clear()
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/summary")
        assert resp.status_code == 401

    @patch("routes.ask_ai_routes.search_service.get_search_by_id")
    @patch("routes.ask_ai_routes.generate_report_summary")
    def test_cache_hit_does_not_call_generate(self, mock_gen, mock_get):
        """On cache hit, generate_report_summary must NOT be called."""
        mock_get.return_value = _search_row(ai_summary="Cached.")

        self.client.get(f"/api/v1/searches/{SEARCH_UUID}/summary")
        mock_gen.assert_not_called()
