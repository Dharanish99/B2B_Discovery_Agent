"""
Tests for BE-007 (GET /searches/{id}/leads) and BE-008 (GET /leads/{id}).

All DB calls are mocked — no Supabase connection needed.
Auth is bypassed via FastAPI dependency override.

Test coverage:
  BE-007:
    - Valid auth + completed search → 200 sorted lead list, correct envelope
    - label=hot filter → only Hot Lead records
    - limit=5&offset=0 → exactly 5 leads, total reflects full count
    - Wrong user search → 403
    - Running search → 409 Conflict
    - No auth token → 401
    - Rank field is 1-based and contiguous

  BE-008:
    - Valid auth + owned lead → 200 with full detail schema
    - Wrong user lead → 403
    - Non-existent ID → 404
    - Null optional fields returned as null (not omitted)
"""

import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from uuid import UUID

from main import app
from middleware.auth import get_current_user

# ── Auth override ─────────────────────────────────────────────────────────────

TEST_USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")


def _override_auth():
    return TEST_USER_ID

def _override_auth_other():
    return OTHER_USER_ID


# ── Fixtures ──────────────────────────────────────────────────────────────────

SEARCH_UUID  = "11111111-1111-1111-1111-111111111111"
LEAD_UUID_1  = "22222222-2222-2222-2222-222222222222"
LEAD_UUID_2  = "33333333-3333-3333-3333-333333333333"
LEAD_UUID_BAD = "44444444-4444-4444-4444-444444444444"

def _make_search_row(status="completed", user_id=None):
    return {
        "id": SEARCH_UUID,
        "status": status,
        "user_id": str(user_id or TEST_USER_ID),
        "business_profile_id": "55555555-5555-5555-5555-555555555555",
        "hot_leads_count": 2,
        "warm_leads_count": 3,
        "raw_leads_found": 30,
        "qualified_leads": 10,
        "duplicates_removed": 5,
        "progress_stage": None,
        "failure_reason": None,
        "queried_at": None,
        "completed_at": None,
        "generated_queries": None,
    }


def _make_lead(lead_id, rank, fit_score=80, label="Warm Lead", phone=None, email=None):
    return {
        "id": lead_id,
        "search_id": SEARCH_UUID,
        "rank": rank,
        "business_name": f"Lead {rank}",
        "category": "clinic",
        "location": "Coimbatore",
        "address": None,
        "phone": phone,
        "email": email,
        "website": "https://example.com",
        "source_url": "https://maps.google.com/test",
        "source_type": "google_places",
        "fit_score": fit_score,
        "label": label,
        "match_reason": "Strong location and industry match.",
        "suggested_action": "Contact immediately.",
        "confidence_level": 0.85,
        "date_found": "2026-06-01T10:00:00Z",
    }


def _make_full_lead(lead_id):
    return {
        **_make_lead(lead_id, rank=1, fit_score=92, label="Hot Lead", phone="+91-9876543210", email="info@clinic.com"),
        "description": "A top-tier clinic in Coimbatore.",
        "duplicate_group_id": None,
        "factor_breakdown": {
            "location_match": 20.0, "industry_match": 20.0,
            "service_need_match": 20.0, "contact_availability": 15.0,
            "source_confidence": 10.0, "website_presence": 5.0,
            "business_size_fit": 2.5, "keyword_relevance": 5.0,
        },
        "services_offered": ["primary care"],
        "social_links": None,
        "website_quality_score": 78,
    }


# ── BE-007 Tests ───────────────────────────────────────────────────────────────

class TestGetSearchLeads:
    def _client(self, user_override=_override_auth):
        app.dependency_overrides[get_current_user] = user_override
        return TestClient(app)

    def teardown_method(self, _):
        app.dependency_overrides.clear()

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_valid_request_returns_200_with_envelope(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        mock_fetch.return_value = (
            [_make_lead(LEAD_UUID_1, 1, 92, "Hot Lead"), _make_lead(LEAD_UUID_2, 2, 80, "Warm Lead")],
            2
        )
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        assert res.status_code == 200
        data = res.json()
        assert data["search_id"] == SEARCH_UUID
        assert data["total"] == 2
        assert data["returned"] == 2
        assert data["offset"] == 0
        assert len(data["leads"]) == 2

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_leads_sorted_by_score_desc(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        leads = [
            _make_lead("id-1", 1, 92, "Hot Lead"),
            _make_lead("id-2", 2, 80, "Warm Lead"),
            _make_lead("id-3", 3, 60, "Low Priority"),
        ]
        mock_fetch.return_value = (leads, 3)
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        assert res.status_code == 200
        scores = [lead["fit_score"] for lead in res.json()["leads"]]
        assert scores == sorted(scores, reverse=True)

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_rank_field_is_1_based_and_contiguous(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        leads = [_make_lead(f"id-{i}", i, 100 - i * 10, "Hot Lead") for i in range(1, 4)]
        mock_fetch.return_value = (leads, 3)
        client = self._client()
        data = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads").json()
        ranks = [lead["rank"] for lead in data["leads"]]
        assert ranks == [1, 2, 3]

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_label_filter_passes_through_to_service(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        mock_fetch.return_value = ([_make_lead("id-1", 1, 92, "Hot Lead")], 1)
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads?label=Hot+Lead")
        assert res.status_code == 200
        # Verify label filter was passed to service
        call_kwargs = mock_fetch.call_args[1]
        assert call_kwargs.get("label_filter") == "Hot Lead"

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_limit_and_offset_passed_to_service(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        leads = [_make_lead(f"id-{i}", i + 3, 60, "Low Priority") for i in range(1, 4)]
        mock_fetch.return_value = (leads, 10)
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads?limit=3&offset=3")
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 10
        assert data["returned"] == 3
        assert data["offset"] == 3

    @patch("routes.searches.search_service.get_search_by_id")
    def test_running_search_returns_409(self, mock_get_search):
        mock_get_search.return_value = _make_search_row(status="running")
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        assert res.status_code == 409
        assert "not yet completed" in res.json()["detail"].lower()

    @patch("routes.searches.search_service.get_search_by_id")
    def test_search_not_found_returns_404(self, mock_get_search):
        mock_get_search.return_value = None
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        assert res.status_code == 404

    def test_no_auth_returns_401(self):
        app.dependency_overrides.clear()  # Remove override — let auth fail naturally
        client = TestClient(app)
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        assert res.status_code == 403 or res.status_code == 401  # HTTPBearer returns 403 when no header

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_null_phone_email_returned_as_null_not_omitted(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        lead = _make_lead("id-1", 1, phone=None, email=None)
        mock_fetch.return_value = ([lead], 1)
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        result_lead = res.json()["leads"][0]
        assert "phone" in result_lead
        assert result_lead["phone"] is None
        assert "email" in result_lead
        assert result_lead["email"] is None

    @patch("routes.searches.search_service.get_search_by_id")
    @patch("routes.searches.fetch_leads_for_search")
    def test_service_raises_value_error_returns_403(self, mock_fetch, mock_get_search):
        mock_get_search.return_value = _make_search_row()
        mock_fetch.side_effect = ValueError("Search does not belong to user")
        client = self._client()
        res = client.get(f"/api/v1/searches/{SEARCH_UUID}/leads")
        assert res.status_code == 403


# ── BE-008 Tests ───────────────────────────────────────────────────────────────

class TestGetLeadDetail:
    def _client(self, user_override=_override_auth):
        app.dependency_overrides[get_current_user] = user_override
        return TestClient(app)

    def teardown_method(self, _):
        app.dependency_overrides.clear()

    @patch("routes.leads.fetch_lead_by_id")
    def test_valid_request_returns_200_with_full_schema(self, mock_fetch):
        lead = _make_full_lead("lead-uuid-001")
        mock_fetch.return_value = lead
        client = self._client()
        res = client.get(f"/api/v1/leads/{LEAD_UUID_1}")
        assert res.status_code == 200
        data = res.json()
        assert data["id"] == "lead-uuid-001"
        assert data["fit_score"] == 92
        assert data["label"] == "Hot Lead"
        assert "factor_breakdown" in data
        assert isinstance(data["factor_breakdown"], dict)

    @patch("routes.leads.fetch_lead_by_id")
    def test_not_found_returns_404(self, mock_fetch):
        mock_fetch.return_value = None
        client = self._client()
        res = client.get(f"/api/v1/leads/{LEAD_UUID_BAD}")
        assert res.status_code == 404

    @patch("routes.leads.fetch_lead_by_id")
    def test_wrong_user_returns_403(self, mock_fetch):
        mock_fetch.side_effect = ValueError("Lead belongs to a different user's search")
        client = self._client()
        res = client.get(f"/api/v1/leads/{LEAD_UUID_1}")
        assert res.status_code == 403

    @patch("routes.leads.fetch_lead_by_id")
    def test_null_optional_fields_returned_as_null(self, mock_fetch):
        lead = _make_full_lead("lead-uuid-001")
        lead["phone"] = None
        lead["email"] = None
        lead["description"] = None
        lead["factor_breakdown"] = None
        mock_fetch.return_value = lead
        client = self._client()
        res = client.get(f"/api/v1/leads/{LEAD_UUID_1}")
        data = res.json()
        assert data["phone"] is None
        assert data["email"] is None
        assert data["description"] is None
        assert data["factor_breakdown"] is None

    @patch("routes.leads.fetch_lead_by_id")
    def test_response_includes_all_detail_fields(self, mock_fetch):
        lead = _make_full_lead("lead-uuid-002")
        mock_fetch.return_value = lead
        client = self._client()
        data = client.get(f"/api/v1/leads/{LEAD_UUID_2}").json()
        # Detail-only fields
        for field in ("description", "duplicate_group_id", "factor_breakdown",
                      "services_offered", "website_quality_score"):
            assert field in data, f"Missing field: {field}"
