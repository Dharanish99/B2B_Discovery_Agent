"""
Tests for search API routes (BE-005, BE-006).

Tests validate:
  - POST /api/v1/searches returns 201 + search_id + status:queued
  - POST with wrong profile owner returns 403
  - POST without auth returns 401
  - GET /api/v1/searches/{id}/status returns 200 with correct fields
  - GET with another user's search_id returns 404
  - GET with nonexistent ID returns 404
"""

import pytest
from uuid import uuid4
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient


# ── App import ────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    from main import app
    return TestClient(app)


# ── Auth mock helpers ─────────────────────────────────────────────────────────

TEST_USER_ID = uuid4()
OTHER_USER_ID = uuid4()
TEST_PROFILE_ID = uuid4()
TEST_SEARCH_ID = uuid4()


def _auth_override(user_id=None):
    """Returns a FastAPI dependency override that injects a user_id."""
    _uid = user_id or TEST_USER_ID
    async def _get_user():
        return _uid
    return _get_user


def _make_search_row(search_id=None, status="queued"):
    sid = search_id or TEST_SEARCH_ID
    return {
        "id": str(sid),
        "user_id": str(TEST_USER_ID),
        "business_profile_id": str(TEST_PROFILE_ID),
        "location": "Coimbatore",
        "status": status,
        "progress_stage": None,
        "raw_leads_found": 0,
        "qualified_leads": 0,
        "duplicates_removed": 0,
        "failure_reason": None,
        "queried_at": None,
        "completed_at": None,
        "generated_queries": None,
        "search_mode": "normal",
        "detected_search_type": None,
        "selected_sources": [],
        "skipped_sources": {},
        "source_router_decision": None,
        "created_at": "2026-06-03T05:00:00+00:00",
        "updated_at": "2026-06-03T05:00:00+00:00",
    }


# ── POST /api/v1/searches tests ───────────────────────────────────────────────

class TestCreateSearch:

    def test_create_search_returns_201_queued(self, client):
        """Valid authenticated request → 201 + search_id + status:queued."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        mock_row = _make_search_row()

        with (
            patch("routes.searches.search_service") as mock_svc,
            patch("routes.searches._get_queue") as mock_queue,
        ):
            mock_svc.create_search.return_value = mock_row
            mock_queue.return_value = MagicMock()

            resp = client.post(
                "/api/v1/searches/",
                json={"business_profile_id": str(TEST_PROFILE_ID)},
            )

        app.dependency_overrides.clear()

        assert resp.status_code == 201
        data = resp.json()
        assert "search_id" in data
        assert data["status"] == "queued"
        assert data["search_mode"] == "normal"

    def test_create_search_accepts_deep_mode(self, client):
        """Valid deep mode request is accepted and passed to service."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        mock_row = _make_search_row()
        mock_row["search_mode"] = "deep"

        with (
            patch("routes.searches.search_service") as mock_svc,
            patch("routes.searches._get_queue") as mock_queue,
        ):
            mock_svc.create_search.return_value = mock_row
            mock_queue.return_value = MagicMock()

            resp = client.post(
                "/api/v1/searches/",
                json={"business_profile_id": str(TEST_PROFILE_ID), "search_mode": "deep"},
            )

        app.dependency_overrides.clear()

        assert resp.status_code == 201
        assert resp.json()["search_mode"] == "deep"
        assert mock_svc.create_search.call_args.kwargs["search_mode"] == "deep"

    def test_create_search_invalid_search_mode_returns_422(self, client):
        """Invalid search_mode is rejected by request validation."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        with patch("routes.searches._get_queue") as mock_queue:
            mock_queue.return_value = MagicMock()
            resp = client.post(
                "/api/v1/searches/",
                json={"business_profile_id": str(TEST_PROFILE_ID), "search_mode": "everything"},
            )

        app.dependency_overrides.clear()
        assert resp.status_code == 422

    def test_create_search_wrong_profile_owner_returns_403(self, client):
        """Profile belongs to another user → 403."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        with (
            patch("routes.searches.search_service") as mock_svc,
            patch("routes.searches._get_queue") as mock_queue,
        ):
            mock_svc.create_search.side_effect = ValueError("Profile not found or not owned by user")
            mock_queue.return_value = MagicMock()

            resp = client.post(
                "/api/v1/searches/",
                json={"business_profile_id": str(uuid4())},
            )

        app.dependency_overrides.clear()
        assert resp.status_code == 403

    def test_create_search_no_auth_returns_401(self, client):
        """No Authorization header → 401."""
        resp = client.post(
            "/api/v1/searches/",
            json={"business_profile_id": str(TEST_PROFILE_ID)},
        )
        assert resp.status_code == 401

    def test_create_search_invalid_lead_count_returns_422(self, client):
        """desired_lead_count below minimum → 422 Unprocessable Entity."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        with patch("routes.searches._get_queue") as mock_queue:
            mock_queue.return_value = MagicMock()
            resp = client.post(
                "/api/v1/searches/",
                json={"business_profile_id": str(TEST_PROFILE_ID), "desired_lead_count": 0},
            )

        app.dependency_overrides.clear()
        assert resp.status_code == 422


# ── GET /api/v1/searches/{id}/status tests ────────────────────────────────────

class TestSearchStatus:

    def test_status_returns_200_with_fields(self, client):
        """Valid owned search → 200 with all required status fields."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        mock_row = _make_search_row(status="running")
        mock_row["progress_stage"] = "Generating search queries"

        with patch("routes.searches.search_service") as mock_svc:
            mock_svc.get_search_by_id.return_value = mock_row

            resp = client.get(f"/api/v1/searches/{TEST_SEARCH_ID}/status")

        app.dependency_overrides.clear()

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "running"
        assert data["current_stage"] == "Generating search queries"
        assert "raw_leads_found" in data
        assert "qualified_leads" in data
        assert "search_id" in data
        assert data["search_mode"] == "normal"

    def test_status_other_user_search_returns_404(self, client):
        """Search owned by another user → 404 (data isolation)."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        with patch("routes.searches.search_service") as mock_svc:
            mock_svc.get_search_by_id.return_value = None  # Not found for this user

            resp = client.get(f"/api/v1/searches/{uuid4()}/status")

        app.dependency_overrides.clear()
        assert resp.status_code == 404

    def test_status_nonexistent_search_returns_404(self, client):
        """Nonexistent search_id → 404."""
        from main import app
        from middleware.auth import get_current_user

        app.dependency_overrides[get_current_user] = _auth_override()

        with patch("routes.searches.search_service") as mock_svc:
            mock_svc.get_search_by_id.return_value = None

            resp = client.get(f"/api/v1/searches/{uuid4()}/status")

        app.dependency_overrides.clear()
        assert resp.status_code == 404

    def test_status_no_auth_returns_401(self, client):
        """No auth header → 401."""
        resp = client.get(f"/api/v1/searches/{TEST_SEARCH_ID}/status")
        assert resp.status_code == 401
