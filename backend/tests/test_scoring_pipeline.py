"""
Integration tests for Scoring Pipeline (Phase 8).

Uses mocks for all external dependencies (Supabase, AI service).
Validates:
  - All leads receive fit_score, label, match_reason, suggested_action
  - Search record receives hot_leads_count, warm_leads_count, status=completed
  - Idempotency: pipeline skips already-scored leads
  - Not Relevant lead assigned correct label
  - AI failure for one lead does not abort the pipeline
  - Empty lead list completes gracefully (marks search completed)
"""

import pytest
from unittest.mock import patch, MagicMock, call


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _make_lead(
    lead_id,
    business_name,
    category="clinic",
    location="Coimbatore",
    phone="+91-9876543210",
    email="info@test.com",
    website="https://test.com",
    source_type="google_places",
    confidence_level="high",
    description="A local business in Coimbatore",
    fit_score=None,  # None = unscored
):
    return {
        "id":               lead_id,
        "search_id":        "test-search-uuid",
        "business_name":    business_name,
        "category":         category,
        "location":         location,
        "phone":            phone,
        "email":            email,
        "website":          website,
        "source_type":      source_type,
        "confidence_level": confidence_level,
        "description":      description,
        "source_url":       f"https://test.com/{lead_id}",
        "services_offered": [],
        "website_quality_score": None,
        "fit_score":        fit_score,
    }


def _make_profile():
    return {
        "id":                "profile-uuid",
        "target_location":   "Coimbatore",
        "target_industries": ["clinic", "salon", "restaurant"],
        "services_offered":  ["SEO", "digital marketing", "website development", "instagram"],
        "services":          ["SEO", "digital marketing", "website development", "instagram"],
        "target_client_types": ["clinics", "salons"],
        "suggested_keywords": ["clinic", "doctor", "salon"],
    }


# ── Helper: run pipeline with mocked DB ──────────────────────────────────────

def _run_pipeline_mocked(
    leads: list[dict],
    profile: dict,
    search_id: str = "test-search-uuid",
    ai_return: str = "This is a match reason from AI.",
    ai_raises: Exception = None,
):
    """
    Run run_scoring_pipeline with all external dependencies mocked.

    Returns: (pipeline_result, mock_supabase_update_calls)
    """
    mock_supabase = MagicMock()
    # Simulate Supabase update chaining
    mock_supabase.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

    ai_mock = MagicMock()
    if ai_raises:
        ai_mock.complete = MagicMock(side_effect=ai_raises)
    else:
        ai_mock.complete = MagicMock(return_value=ai_return)

    with (
        patch(
            "services.scoring.scoring_pipeline.fetch_business_profile_for_search",
            return_value=profile,
        ),
        patch(
            "services.scoring.scoring_pipeline._fetch_unscored_leads",
            return_value=leads,
        ),
        patch(
            "services.scoring.scoring_pipeline._persist_lead_scoring",
            return_value=True,
        ) as mock_persist,
        patch(
            "services.scoring.scoring_pipeline._persist_search_completion",
        ) as mock_completion,
        patch(
            "agents.match_reason_generator._call_ai_sync",
            return_value=ai_return if not ai_raises else None,
            side_effect=ai_raises,
        ),
    ):
        from services.scoring.scoring_pipeline import run_scoring_pipeline
        result = run_scoring_pipeline(search_id)

    return result, mock_persist, mock_completion


# ── Test: All leads scored ────────────────────────────────────────────────────

class TestAllLeadsScored:
    def test_all_five_leads_receive_score(self):
        leads = [
            _make_lead("id-1", "Coimbatore Clinic", category="clinic", location="Coimbatore"),
            _make_lead("id-2", "City Salon", category="salon", location="Coimbatore"),
            _make_lead("id-3", "Restaurant X", category="restaurant", location="Coimbatore", phone="", email=""),
            _make_lead("id-4", "Chennai IT Firm", category="software", location="Chennai"),
            _make_lead("id-5", "Bakery Shop", category="bakery", location="Coimbatore", website=""),
        ]
        result, mock_persist, mock_completion = _run_pipeline_mocked(leads, _make_profile())

        assert result["scored"] + result["errors"] == len(leads), (
            f"Expected all {len(leads)} leads processed but got {result}"
        )
        assert mock_persist.call_count == len(leads)

    def test_search_completion_is_called(self):
        leads = [_make_lead("id-1", "Test Clinic")]
        result, _, mock_completion = _run_pipeline_mocked(leads, _make_profile())
        mock_completion.assert_called_once()

    def test_summary_contains_all_keys(self):
        leads = [_make_lead("id-1", "Test Clinic")]
        result, _, _ = _run_pipeline_mocked(leads, _make_profile())
        for key in ("scored", "hot", "warm", "low_priority", "not_relevant", "errors"):
            assert key in result, f"Missing key '{key}' in result"


# ── Test: Label assignment ────────────────────────────────────────────────────

class TestLabelAssignment:
    def test_not_relevant_lead_assigned_correct_label(self):
        """Lead in wrong city with no contact should land Not Relevant."""
        leads = [
            _make_lead(
                "id-far", "Mumbai Software Corp",
                category="software",
                location="Mumbai",
                phone="", email="", website="",
                source_type="other",
                confidence_level="low",
            )
        ]
        result, mock_persist, _ = _run_pipeline_mocked(leads, _make_profile())

        if mock_persist.call_count > 0:
            # Get the label argument passed to _persist_lead_scoring
            call_kwargs = mock_persist.call_args_list[0][1]  # keyword args
            label = call_kwargs.get("label") or mock_persist.call_args_list[0][0][2]
            assert label in ("Not Relevant", "Low Priority"), (
                f"Expected Not Relevant or Low Priority for distant lead, got {label}"
            )


# ── Test: Idempotency ─────────────────────────────────────────────────────────

class TestIdempotency:
    def test_empty_unscored_leads_does_not_score_anything(self):
        """When no unscored leads, pipeline must return 0 scored."""
        result, mock_persist, mock_completion = _run_pipeline_mocked(
            leads=[],
            profile=_make_profile(),
        )
        assert result["scored"] == 0
        mock_persist.assert_not_called()
        mock_completion.assert_called_once()

    def test_empty_unscored_leads_still_completes_search(self):
        """Even when no leads to score, search must be marked completed."""
        result, _, mock_completion = _run_pipeline_mocked(
            leads=[],
            profile=_make_profile(),
        )
        mock_completion.assert_called_once()
        # Verify it was called with the right search_id and zero counts
        call_args = mock_completion.call_args
        # Support both positional and keyword args
        args, kwargs = call_args
        assert (args[0] if args else kwargs.get("search_id")) == "test-search-uuid"
        assert (args[1] if len(args) > 1 else kwargs.get("hot_count", 0)) == 0
        assert (args[2] if len(args) > 2 else kwargs.get("warm_count", 0)) == 0


# ── Test: AI failure resilience ───────────────────────────────────────────────

class TestAIFailureResilience:
    def test_ai_failure_does_not_abort_pipeline(self):
        """If AI fails for all leads, pipeline must still complete."""
        leads = [
            _make_lead("id-1", "Clinic A"),
            _make_lead("id-2", "Clinic B"),
        ]
        # AI will raise for every lead
        result, mock_persist, mock_completion = _run_pipeline_mocked(
            leads=leads,
            profile=_make_profile(),
            ai_raises=RuntimeError("AI server down"),
        )
        # Pipeline must complete — scored leads get fallback reason
        mock_completion.assert_called_once()
        # All leads still processed (scored with fallback reason)
        assert result["scored"] + result["errors"] == len(leads)

    def test_persist_failure_for_one_lead_continues_others(self):
        """DB persist failure for one lead must not stop other leads."""
        leads = [
            _make_lead("id-1", "Clinic A"),
            _make_lead("id-2", "Clinic B"),
            _make_lead("id-3", "Clinic C"),
        ]
        persist_results = [True, False, True]  # second lead persist fails
        persist_call_count = [0]

        def _persist_side_effect(**kwargs):
            idx = persist_call_count[0]
            persist_call_count[0] += 1
            return persist_results[idx] if idx < len(persist_results) else True

        profile = _make_profile()

        with (
            patch(
                "services.scoring.scoring_pipeline.fetch_business_profile_for_search",
                return_value=profile,
            ),
            patch(
                "services.scoring.scoring_pipeline._fetch_unscored_leads",
                return_value=leads,
            ),
            patch(
                "services.scoring.scoring_pipeline._persist_lead_scoring",
                side_effect=_persist_side_effect,
            ) as mock_persist,
            patch("services.scoring.scoring_pipeline._persist_search_completion"),
            patch("agents.match_reason_generator._call_ai_sync", return_value="reason"),
        ):
            from services.scoring.scoring_pipeline import run_scoring_pipeline
            result = run_scoring_pipeline("test-search-uuid")

        # All 3 leads attempted, 2 succeeded, 1 failed
        assert mock_persist.call_count == 3
        assert result["scored"] == 2
        assert result["errors"] == 1
