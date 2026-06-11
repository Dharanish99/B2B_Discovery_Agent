"""
Unit tests for services/export/export_service.py (Phase 11).

All DB calls are mocked — no Supabase connection required.
"""

import pytest
from unittest.mock import MagicMock, patch, call
from uuid import UUID
from fastapi import HTTPException

from services.export.export_service import prepare_export_data, _transform_lead, MAX_EXPORT_LEADS

SEARCH_UUID = "11111111-1111-1111-1111-111111111111"
USER_UUID   = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_UUID  = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")


def _make_lead(
    rank=1,
    label="Hot Lead",
    confidence_level=0.85,
    date_found="2026-06-05T12:00:00+05:30",
    phone="9876543210",
    email=None,
):
    return {
        "id": "lead-001",
        "search_id": SEARCH_UUID,
        "rank": rank,
        "business_name": "Clinic ABC",
        "category": "Healthcare",
        "location": "Coimbatore",
        "address": "123 Main St",
        "phone": phone,
        "email": email,
        "website": "https://clinic.com",
        "source_url": "https://source.com",
        "source_type": "google_places",
        "fit_score": 90,
        "label": label,
        "match_reason": "Strong match.",
        "suggested_action": "Call now.",
        "confidence_level": confidence_level,
        "date_found": date_found,
    }


# ── _transform_lead ────────────────────────────────────────────────────────────

class TestTransformLead:

    def test_confidence_level_085_becomes_85_percent(self):
        out = _transform_lead(_make_lead(confidence_level=0.85))
        assert out["confidence_level"] == "85%"

    def test_confidence_level_none_becomes_empty_string(self):
        out = _transform_lead(_make_lead(confidence_level=None))
        assert out["confidence_level"] == ""

    def test_confidence_level_1_becomes_100_percent(self):
        out = _transform_lead(_make_lead(confidence_level=1.0))
        assert out["confidence_level"] == "100%"

    def test_date_found_iso_becomes_yyyy_mm_dd(self):
        out = _transform_lead(_make_lead(date_found="2026-06-05T12:00:00+05:30"))
        assert out["date_found"] == "2026-06-05"

    def test_date_found_none_becomes_empty_string(self):
        out = _transform_lead(_make_lead(date_found=None))
        assert out["date_found"] == ""

    def test_other_fields_are_preserved(self):
        lead = _make_lead(phone="9876543210", email=None)
        out = _transform_lead(lead)
        assert out["phone"] == "9876543210"
        assert out["email"] is None  # Excel builder handles None → empty cell


# ── prepare_export_data ────────────────────────────────────────────────────────

class TestPrepareExportData:

    def _setup_mocks(
        self,
        mock_get_leads,
        mock_supabase,
        leads=None,
        total=3,
        status="completed",
    ):
        """Helper to configure standard mock responses."""
        if leads is None:
            leads = [_make_lead(rank=i) for i in range(1, total + 1)]

        # get_leads_for_search returns (leads, total) for limit=1 and limit=500 calls
        mock_get_leads.side_effect = [
            (leads[:1], total),  # first call (limit=1 probe)
            (leads, total),      # second call (limit=500 full fetch)
        ]

        # Supabase status check
        status_resp = MagicMock()
        status_resp.data = {"status": status}
        mock_supabase.return_value.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = status_resp

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_returns_leads_with_rank_starting_at_1(self, mock_leads, mock_sub):
        leads = [_make_lead(rank=i) for i in range(1, 4)]
        self._setup_mocks(mock_leads, mock_sub, leads=leads, total=3)

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert result_leads[0]["rank"] == 1

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_raises_403_when_different_user(self, mock_leads, mock_sub):
        mock_leads.side_effect = ValueError("does not belong to user")

        with pytest.raises(HTTPException) as exc_info:
            prepare_export_data(SEARCH_UUID, OTHER_UUID)
        assert exc_info.value.status_code == 403

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_raises_409_when_search_not_completed(self, mock_leads, mock_sub):
        leads = [_make_lead()]
        mock_leads.side_effect = [(leads[:1], 1), (leads, 1)]

        status_resp = MagicMock()
        status_resp.data = {"status": "running"}
        mock_sub.return_value.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = status_resp

        with pytest.raises(HTTPException) as exc_info:
            prepare_export_data(SEARCH_UUID, USER_UUID)
        assert exc_info.value.status_code == 409

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_raises_400_when_lead_count_exceeds_limit(self, mock_leads, mock_sub):
        over_limit = MAX_EXPORT_LEADS + 1
        mock_leads.side_effect = [([], over_limit)]  # probe returns over-limit count

        status_resp = MagicMock()
        status_resp.data = {"status": "completed"}
        mock_sub.return_value.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = status_resp

        with pytest.raises(HTTPException) as exc_info:
            prepare_export_data(SEARCH_UUID, USER_UUID)
        assert exc_info.value.status_code == 400
        assert "too many leads" in exc_info.value.detail

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_label_filter_passed_to_repository(self, mock_leads, mock_sub):
        hot_lead = _make_lead(label="Hot Lead")
        self._setup_mocks(mock_leads, mock_sub, leads=[hot_lead], total=1)

        prepare_export_data(SEARCH_UUID, USER_UUID, label_filter="Hot Lead")

        # Both calls should have label_filter="Hot Lead"
        for call_args in mock_leads.call_args_list:
            kwargs = call_args[1]
            assert kwargs.get("label_filter") == "Hot Lead"

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_confidence_transformed_to_percent_string(self, mock_leads, mock_sub):
        leads = [_make_lead(confidence_level=0.72)]
        self._setup_mocks(mock_leads, mock_sub, leads=leads, total=1)

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert result_leads[0]["confidence_level"] == "72%"

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_confidence_none_becomes_empty_string(self, mock_leads, mock_sub):
        leads = [_make_lead(confidence_level=None)]
        self._setup_mocks(mock_leads, mock_sub, leads=leads, total=1)

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert result_leads[0]["confidence_level"] == ""

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_date_found_formatted_as_yyyy_mm_dd(self, mock_leads, mock_sub):
        leads = [_make_lead(date_found="2026-06-05T08:30:00+05:30")]
        self._setup_mocks(mock_leads, mock_sub, leads=leads, total=1)

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert result_leads[0]["date_found"] == "2026-06-05"

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_date_found_none_becomes_empty_string(self, mock_leads, mock_sub):
        leads = [_make_lead(date_found=None)]
        self._setup_mocks(mock_leads, mock_sub, leads=leads, total=1)

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert result_leads[0]["date_found"] == ""

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_zero_leads_returns_empty_list(self, mock_leads, mock_sub):
        mock_leads.side_effect = [([], 0)]

        status_resp = MagicMock()
        status_resp.data = {"status": "completed"}
        mock_sub.return_value.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = status_resp

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert result_leads == []

    @patch("services.export.export_service.get_supabase")
    @patch("services.export.export_service.get_leads_for_search")
    def test_exactly_500_leads_succeeds(self, mock_leads, mock_sub):
        leads = [_make_lead(rank=i) for i in range(1, MAX_EXPORT_LEADS + 1)]
        mock_leads.side_effect = [
            (leads[:1], MAX_EXPORT_LEADS),
            (leads, MAX_EXPORT_LEADS),
        ]
        status_resp = MagicMock()
        status_resp.data = {"status": "completed"}
        mock_sub.return_value.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = status_resp

        result_leads, _ = prepare_export_data(SEARCH_UUID, USER_UUID)
        assert len(result_leads) == MAX_EXPORT_LEADS
