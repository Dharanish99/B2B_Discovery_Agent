"""
Tests for search worker job skeleton (DISC-001).

Tests validate:
  - Stage constants are correctly defined
  - sync_update_search_status calls are made in the right order
  - Failure path: exception → status=failed, failure_reason stored, no crash
  - Successful path: status moves queued → running → completed
  - completed_at is set after successful completion
  - Worker survives failures and does not re-raise exceptions
"""

import pytest
from unittest.mock import MagicMock, patch, call
from datetime import datetime, timezone


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_search_data(location="Coimbatore"):
    return {
        "id": "test-search-uuid",
        "location": location,
        "desired_lead_count": 20,
        "search_mode": "normal",
        "business_profiles": {
            "business_type": "Accounting Firm",
            "services_offered": ["GST Filing"],
            "target_industries": ["Retail"],
            "target_customer_types": ["SME"],
            "suggested_keywords": ["accountant"],
            "excluded_keywords": [],
            "target_location": location,
        },
    }


# ── Stage constant tests ──────────────────────────────────────────────────────

class TestPipelineStageConstants:
    """Pipeline stage strings must be stable — the frontend depends on them."""

    def test_stage_count_is_six(self):
        from workers.search_job import PIPELINE_STAGES
        assert len(PIPELINE_STAGES) == 6

    def test_stage_labels(self):
        from workers.search_job import PIPELINE_STAGES
        expected = [
            "Generating search queries",
            "Searching public sources",
            "Extracting business data",
            "Removing duplicates",
            "Ranking leads",
            "Preparing report",
        ]
        assert PIPELINE_STAGES == expected

    def test_todo_comments_exist(self):
        """Verify the remaining phase TODO hook comments are present in the source file."""
        import inspect
        from workers import search_job
        source = inspect.getsource(search_job)
        # Phases 5, 6, 7, and 8 are now implemented
        assert "# TODO: Phase 5" not in source, "Phase 5 stub should have been replaced"
        assert "# TODO: Phase 6" not in source, "Phase 6 stub should have been replaced"
        assert "# TODO: Phase 7" not in source, "Phase 7 stub should have been replaced"
        assert "# TODO: Phase 8" not in source, "Phase 8 stub should have been replaced"
        # Phase 10 stub must remain
        assert "# TODO: Phase 10" in source



# ── Job execution tests ───────────────────────────────────────────────────────

class TestRunSearchJob:
    """Tests for the main run_search_job orchestration function."""

    def _run_with_mocks(self, search_data=None, queries=None, raw_leads_count=2, enriched_count=1):
        """Helper: run the job with all external services mocked."""
        if search_data is None:
            search_data = _make_search_data()
        if queries is None:
            queries = ["query one in Coimbatore", "query two in Coimbatore"]

        mock_service = MagicMock()
        mock_service.sync_get_search_with_profile.return_value = search_data
        mock_service.sync_update_search_status = MagicMock()

        with (
            patch("workers.search_job.search_service", mock_service),
            patch(
                "workers.search_job.generate_search_queries",
                return_value=queries,
            ),
            patch(
                "services.discovery.discovery_engine.run",
                return_value=raw_leads_count,
            ),
            patch(
                "services.discovery.enrichment_engine.run",
                return_value=enriched_count,
            ),
            patch(
                "services.qualification.qualification_engine.run",
                return_value=5,  # stub: 5 qualified leads
            ),
            patch(
                "services.scoring.run_scoring_pipeline",
                return_value={"scored": 5, "hot": 2, "warm": 2, "low_priority": 1, "not_relevant": 0, "errors": 0},
            ),
        ):
            from workers.search_job import run_search_job
            run_search_job("test-search-uuid")

        return mock_service

    def test_job_marks_running_first(self):
        mock_svc = self._run_with_mocks()
        first_call = mock_svc.sync_update_search_status.call_args_list[0]
        assert first_call.kwargs.get("status") == "running"

    def test_job_marks_completed_at_end(self):
        mock_svc = self._run_with_mocks()
        calls = mock_svc.sync_update_search_status.call_args_list
        terminal = [c for c in calls if c.kwargs.get("status") == "completed"]
        assert len(terminal) == 1

    def test_completed_at_is_set(self):
        mock_svc = self._run_with_mocks()
        calls = mock_svc.sync_update_search_status.call_args_list
        terminal = [c for c in calls if c.kwargs.get("status") == "completed"]
        assert terminal[0].kwargs.get("completed_at") is not None

    def test_generated_queries_saved(self):
        mock_svc = self._run_with_mocks(queries=["q1 Coimbatore", "q2 Coimbatore"])
        calls = mock_svc.sync_update_search_status.call_args_list
        # The call that saves generated_queries
        query_call = next(
            (c for c in calls if c.kwargs.get("generated_queries") is not None),
            None
        )
        assert query_call is not None
        assert "q1 Coimbatore" in query_call.kwargs["generated_queries"]

    def test_current_stage_updates_through_pipeline(self):
        mock_svc = self._run_with_mocks()
        stage_updates = [
            c.kwargs.get("current_stage")
            for c in mock_svc.sync_update_search_status.call_args_list
            if c.kwargs.get("current_stage") is not None
        ]
        from workers.search_job import PIPELINE_STAGES
        # At least the first 3 stages should be visited in order
        for stage in PIPELINE_STAGES[:3]:
            assert stage in stage_updates, f"Stage '{stage}' was never set"

    def test_search_not_found_marks_failed(self):
        mock_service = MagicMock()
        mock_service.sync_get_search_with_profile.return_value = None
        mock_service.sync_update_search_status = MagicMock()

        with (
            patch("workers.search_job.search_service", mock_service),
            patch("workers.search_job.generate_search_queries", return_value=[]),
        ):
            from workers.search_job import run_search_job
            run_search_job("nonexistent-uuid")  # Must NOT raise

        failed_calls = [
            c for c in mock_service.sync_update_search_status.call_args_list
            if c.kwargs.get("status") == "failed"
        ]
        assert len(failed_calls) >= 1
        assert failed_calls[0].kwargs.get("failure_reason") is not None

    def test_exception_in_stage_marks_failed(self):
        """Worker must survive an exception in mid-pipeline and mark failed."""
        mock_service = MagicMock()
        mock_service.sync_get_search_with_profile.return_value = _make_search_data()
        mock_service.sync_update_search_status = MagicMock()

        with (
            patch("workers.search_job.search_service", mock_service),
            patch(
                "workers.search_job.generate_search_queries",
                side_effect=RuntimeError("Simulated stage 1 crash"),
            ),
        ):
            from workers.search_job import run_search_job
            run_search_job("test-search-uuid")  # Must NOT raise

        failed_calls = [
            c for c in mock_service.sync_update_search_status.call_args_list
            if c.kwargs.get("status") == "failed"
        ]
        assert len(failed_calls) >= 1
        assert "Simulated stage 1 crash" in (failed_calls[0].kwargs.get("failure_reason") or "")

    def test_worker_does_not_raise_on_failure(self):
        """run_search_job must NEVER raise — worker process survives all failures."""
        mock_service = MagicMock()
        mock_service.sync_get_search_with_profile.side_effect = Exception("DB totally gone")
        mock_service.sync_update_search_status = MagicMock()

        with patch("workers.search_job.search_service", mock_service):
            from workers.search_job import run_search_job
            # Should not raise
            run_search_job("any-uuid")

    def test_worker_passes_search_mode_to_discovery_v2(self):
        """Stored search_mode must reach Discovery V2."""
        search_data = _make_search_data()
        search_data["search_mode"] = "deep"

        mock_service = MagicMock()
        mock_service.sync_get_search_with_profile.return_value = search_data
        mock_service.sync_update_search_status = MagicMock()

        mock_settings = MagicMock()
        mock_settings.DISCOVERY_V2_ENABLED = True
        mock_settings.FORUM_SIGNALS_ENABLED = False

        with (
            patch("workers.search_job.search_service", mock_service),
            patch("workers.search_job.get_settings", return_value=mock_settings),
            patch("workers.search_job.generate_search_queries", return_value=["q1"]),
            patch("services.discovery.discovery_orchestrator_v2.run_discovery_v2", return_value=3) as mock_v2,
            patch("services.enrichment.enrichment_orchestrator_v2.run_enrichment_v2", return_value=2),
            patch("services.qualification.qualification_engine.run", return_value=2),
            patch(
                "services.scoring.run_scoring_pipeline",
                return_value={"scored": 2, "hot": 1, "warm": 1, "low_priority": 0, "not_relevant": 0, "errors": 0},
            ),
            patch("services.ai.report_summary_service.generate_report_summary", return_value="summary"),
        ):
            from workers.search_job import run_search_job
            run_search_job("test-search-uuid")

        assert mock_v2.call_args.kwargs["search_mode"] == "deep"
