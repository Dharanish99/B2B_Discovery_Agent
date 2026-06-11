"""
Tests for AI search query generator (AI-003).

Tests validate:
  - Valid profile input produces a list of strings
  - Malformed AI output triggers fallback, no exception
  - Empty profile fields trigger fallback, no exception
  - Output is always list[str], never None or empty
  - Excluded keywords don't appear in queries (fallback path)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def _make_profile(
    business_type="Accounting Firm",
    services=None,
    industries=None,
    customers=None,
    keywords=None,
    excluded=None,
    location="Coimbatore",
):
    return {
        "business_type": business_type,
        "services_offered": services or ["GST Filing", "Payroll"],
        "target_industries": industries or ["Retail", "Manufacturing"],
        "target_customer_types": customers or ["SME", "Retailer"],
        "suggested_keywords": keywords or ["accountant", "tax consultant"],
        "excluded_keywords": excluded or ["jobs", "training"],
        "target_location": location,
    }


class TestQueryGeneratorFallback:
    """Tests for the rule-based fallback path (no AI involved)."""

    def test_fallback_returns_list_of_strings(self):
        from services.ai.query_generator import _generate_fallback_queries
        profile = _make_profile()
        result = _generate_fallback_queries(profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 1
        assert all(isinstance(q, str) for q in result)

    def test_fallback_is_never_empty(self):
        from services.ai.query_generator import _generate_fallback_queries
        # Even with all empty fields, fallback must return something
        result = _generate_fallback_queries({}, "Chennai")
        assert isinstance(result, list)
        assert len(result) >= 1

    def test_fallback_contains_location(self):
        from services.ai.query_generator import _generate_fallback_queries
        profile = _make_profile()
        result = _generate_fallback_queries(profile, "Coimbatore")
        assert any("Coimbatore" in q for q in result)

    def test_fallback_excluded_keywords_not_in_queries(self):
        from services.ai.query_generator import _generate_fallback_queries
        profile = _make_profile(
            industries=["Manufacturing"],
            excluded=["jobs", "training"],
        )
        result = _generate_fallback_queries(profile, "Coimbatore")
        for query in result:
            assert "jobs" not in query.lower()
            assert "training" not in query.lower()


class TestQueryOutputValidation:
    """Tests for the output validation function."""

    def test_valid_json_array_parses_correctly(self):
        from services.ai.query_generator import _validate_query_output
        profile = _make_profile()
        raw = '["accountant in Coimbatore", "GST filing Coimbatore", "tax consultant near me"]'
        result = _validate_query_output(raw, profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 2
        assert all(isinstance(q, str) for q in result)

    def test_json_with_markdown_fences_parses_correctly(self):
        from services.ai.query_generator import _validate_query_output
        profile = _make_profile()
        raw = '```json\n["query one Coimbatore", "query two Coimbatore"]\n```'
        result = _validate_query_output(raw, profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 2

    def test_malformed_json_returns_fallback(self):
        from services.ai.query_generator import _validate_query_output
        profile = _make_profile()
        raw = "Here are some queries for your business in Coimbatore. They are..."
        result = _validate_query_output(raw, profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 1

    def test_broken_json_returns_fallback(self):
        from services.ai.query_generator import _validate_query_output
        profile = _make_profile()
        raw = '{"queries": ["not an array"]}'  # Object instead of array
        result = _validate_query_output(raw, profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 1

    def test_too_few_valid_queries_returns_fallback(self):
        from services.ai.query_generator import _validate_query_output
        profile = _make_profile()
        raw = '["x"]'  # Only 1 item — below MIN_QUERY_COUNT
        result = _validate_query_output(raw, profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 1

    def test_empty_string_returns_fallback(self):
        from services.ai.query_generator import _validate_query_output
        profile = _make_profile()
        result = _validate_query_output("", profile, "Coimbatore")
        assert isinstance(result, list)
        assert len(result) >= 1


class TestGenerateSearchQueriesPublic:
    """Tests for the public generate_search_queries function."""

    def test_with_mocked_ai_returns_valid_list(self):
        """AI returns valid JSON → result is list of strings."""
        ai_response = '["accountant Coimbatore", "GST filing Coimbatore", "payroll SME Coimbatore"]'

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(return_value=ai_response)

        with patch("services.ai.query_generator.get_ai_service", return_value=mock_ai):
            from services.ai.query_generator import generate_search_queries
            profile = _make_profile()
            result = generate_search_queries(profile, "Coimbatore", desired_lead_count=20)

        assert isinstance(result, list)
        assert len(result) >= 2
        assert all(isinstance(q, str) for q in result)

    def test_ai_error_returns_fallback_no_exception(self):
        """AI raises exception → fallback returned, no crash."""
        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(side_effect=ConnectionError("Ollama unreachable"))

        with patch("services.ai.query_generator.get_ai_service", return_value=mock_ai):
            from services.ai.query_generator import generate_search_queries
            profile = _make_profile()
            result = generate_search_queries(profile, "Coimbatore")

        assert isinstance(result, list)
        assert len(result) >= 1

    def test_result_is_never_none(self):
        """Output must always be a list, never None."""
        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(side_effect=RuntimeError("unexpected"))

        with patch("services.ai.query_generator.get_ai_service", return_value=mock_ai):
            from services.ai.query_generator import generate_search_queries
            result = generate_search_queries({}, "Chennai")

        assert result is not None
        assert isinstance(result, list)
