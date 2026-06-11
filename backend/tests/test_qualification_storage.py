"""
Tests for services/qualification/qualification_storage.py (QUAL-004).

These tests mock the Supabase client to validate query patterns,
update payloads, and idempotency logic without requiring a live DB.
"""

import os
import uuid
from unittest.mock import MagicMock, patch, call

import pytest

os.environ.setdefault("SUPABASE_URL", "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "placeholder-service-role-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "placeholder-anon-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "placeholder-jwt-secret")

from schemas.qualification_schemas import FilterReason, QualifiedLeadRecord


# ── Helper factories ──────────────────────────────────────────────────────────

def _make_lead_record(
    search_id: str = "search-001",
    name: str = "Test Business",
    source_url: str = "https://example.com",
    source_type: str = "google_places",
) -> QualifiedLeadRecord:
    return QualifiedLeadRecord(
        search_id          = search_id,
        raw_lead_id        = str(uuid.uuid4()),
        duplicate_group_id = str(uuid.uuid4()),
        merged_sources     = [source_type],
        business_name      = name,
        source_url         = source_url,
        source_type        = source_type,
        confidence_level   = "medium",
    )


def _mock_supabase() -> MagicMock:
    """Return a Supabase client mock with chainable query builder."""
    mock = MagicMock()
    # Make all chained calls return the mock itself, ending in .execute()
    mock.table.return_value = mock
    mock.select.return_value = mock
    mock.insert.return_value = mock
    mock.update.return_value = mock
    mock.delete.return_value = mock
    mock.eq.return_value = mock
    mock.neq.return_value = mock
    mock.single.return_value = mock
    mock.execute.return_value = MagicMock(data=[])
    return mock


# ── fetch_raw_leads_for_qualification ────────────────────────────────────────

class TestFetchRawLeadsForQualification:

    def test_queries_correct_filters(self):
        """Verify it filters on search_id + qualification_status='pending'."""
        mock_sb = _mock_supabase()
        mock_sb.execute.return_value = MagicMock(data=[
            {"id": "lead-1", "business_name": "Biz A", "qualification_status": "pending"},
            {"id": "lead-2", "business_name": "Biz B", "qualification_status": "pending"},
        ])

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            results = qualification_storage.fetch_raw_leads_for_qualification("search-001")

        assert len(results) == 2
        # Verify eq was called with search_id and pending status
        mock_sb.eq.assert_any_call("search_id", "search-001")
        mock_sb.eq.assert_any_call("qualification_status", "pending")

    def test_returns_empty_list_when_none(self):
        mock_sb = _mock_supabase()
        mock_sb.execute.return_value = MagicMock(data=[])

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            results = qualification_storage.fetch_raw_leads_for_qualification("search-999")

        assert results == []


# ── mark_leads_filtered ───────────────────────────────────────────────────────

class TestMarkLeadsFiltered:

    def test_updates_each_lead(self):
        mock_sb = _mock_supabase()
        filtered = [
            ("lead-id-1", FilterReason.JOB_POSTING),
            ("lead-id-2", FilterReason.TRAINING_INSTITUTE),
        ]

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.mark_leads_filtered(filtered)

        # Should call update twice (once per lead)
        assert mock_sb.update.call_count == 2

    def test_empty_list_no_db_calls(self):
        mock_sb = _mock_supabase()

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.mark_leads_filtered([])

        mock_sb.update.assert_not_called()

    def test_correct_payload_sent(self):
        mock_sb = _mock_supabase()

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.mark_leads_filtered([("lead-abc", FilterReason.NO_BUSINESS_NAME)])

        mock_sb.update.assert_called_once_with({
            "qualification_status": "filtered",
            "filter_reason": "no_business_name",
        })


# ── delete_existing_qualified_leads ──────────────────────────────────────────

class TestDeleteExistingQualifiedLeads:

    def test_deletes_by_search_id(self):
        mock_sb = _mock_supabase()

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.delete_existing_qualified_leads("search-001")

        mock_sb.table.assert_called_with("qualified_leads")
        mock_sb.delete.assert_called_once()
        mock_sb.eq.assert_any_call("search_id", "search-001")


# ── batch_insert_qualified_leads ──────────────────────────────────────────────

class TestBatchInsertQualifiedLeads:

    def test_returns_correct_count(self):
        mock_sb = _mock_supabase()
        leads = [_make_lead_record(name=f"Business {i}") for i in range(5)]

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            count = qualification_storage.batch_insert_qualified_leads(leads)

        assert count == 5
        assert mock_sb.insert.call_count == 5

    def test_empty_list_returns_zero(self):
        mock_sb = _mock_supabase()

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            count = qualification_storage.batch_insert_qualified_leads([])

        assert count == 0
        mock_sb.insert.assert_not_called()

    def test_phase8_fields_are_null_in_payload(self):
        """Verify Phase 8 scoring fields are explicitly null at insert time."""
        mock_sb = _mock_supabase()
        lead = _make_lead_record()
        inserted_payloads = []

        def capture_insert(payload):
            inserted_payloads.append(payload)
            return mock_sb

        mock_sb.insert.side_effect = capture_insert

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.batch_insert_qualified_leads([lead])

        assert len(inserted_payloads) == 1
        payload = inserted_payloads[0]
        assert payload["fit_score"] is None
        assert payload["label"] is None
        assert payload["match_reason"] is None
        assert payload["suggested_action"] is None
        assert payload["rank"] is None

    def test_one_failure_does_not_stop_others(self):
        """An insert failure on one lead should not abort the rest."""
        mock_sb = _mock_supabase()
        fail_count = 0

        def fail_once(payload):
            nonlocal fail_count
            fail_count += 1
            if fail_count == 2:
                raise Exception("Simulated DB error")
            return mock_sb

        mock_sb.insert.side_effect = fail_once
        leads = [_make_lead_record(name=f"Business {i}") for i in range(4)]

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            count = qualification_storage.batch_insert_qualified_leads(leads)

        assert count == 3  # 4 attempted, 1 failed


# ── update_search_qualification_counts ───────────────────────────────────────

class TestUpdateSearchQualificationCounts:

    def test_correct_fields_updated(self):
        mock_sb = _mock_supabase()
        updated_payloads = []

        def capture_update(payload):
            updated_payloads.append(payload)
            return mock_sb

        mock_sb.update.side_effect = capture_update

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.update_search_qualification_counts(
                search_id          = "search-001",
                qualified_count    = 12,
                duplicates_removed = 5,
            )

        assert len(updated_payloads) == 1
        payload = updated_payloads[0]
        assert payload["qualified_leads"] == 12
        assert payload["duplicates_removed"] == 5

    def test_eq_called_with_search_id(self):
        mock_sb = _mock_supabase()

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.update_search_qualification_counts("search-xyz", 0, 0)

        mock_sb.eq.assert_any_call("id", "search-xyz")


# ── Idempotency test ──────────────────────────────────────────────────────────

class TestIdempotency:

    def test_delete_before_insert_order(self):
        """Verify delete_existing is called before batch_insert in sequence."""
        call_order = []

        mock_sb = _mock_supabase()

        def track_delete():
            call_order.append("delete")
            return mock_sb

        def track_insert(payload):
            call_order.append("insert")
            return mock_sb

        mock_sb.delete.side_effect = track_delete
        mock_sb.insert.side_effect = track_insert

        with patch(
            "services.qualification.qualification_storage.get_supabase",
            return_value=mock_sb,
        ):
            from services.qualification import qualification_storage
            qualification_storage.delete_existing_qualified_leads("search-001")
            leads = [_make_lead_record()]
            qualification_storage.batch_insert_qualified_leads(leads)

        # delete must appear before insert
        assert call_order.index("delete") < call_order.index("insert")
