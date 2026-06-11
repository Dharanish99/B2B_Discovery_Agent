"""
Unit tests for result_context_builder.py (Phase 10).

All DB calls are mocked — no Supabase connection required.
"""

import pytest
from unittest.mock import MagicMock, patch

from services.ai.result_context_builder import (
    build_context,
    context_to_prompt_string,
    _trunc,
)

# ── Fixtures ──────────────────────────────────────────────────────────────────

SEARCH_UUID = "11111111-1111-1111-1111-111111111111"

def _make_search_row(qualified_leads=5):
    return {
        "id": SEARCH_UUID,
        "location": "Coimbatore",
        "raw_leads_found": 50,
        "qualified_leads": qualified_leads,
        "duplicates_removed": 10,
        "hot_leads_count": 3,
        "warm_leads_count": 7,
        "business_profile_id": "aaaa-bbbb",
        "business_profiles": {
            "business_name": "TechServe Coimbatore",
            "business_type": "IT Services",
            "services_offered": "Web development, SEO",
            "target_customer_types": "SMBs",
            "target_industries": ["healthcare", "retail"],
            "target_location": "Coimbatore",
            "ideal_client_summary": "Small clinics needing digital presence",
        },
    }

def _make_lead(rank, business_name="Test Clinic", category="Clinic", score=80, phone="9876", email=None, website="https://x.com"):
    return {
        "business_name": business_name,
        "category": category,
        "location": "Coimbatore",
        "fit_score": score,
        "label": "Hot Lead" if score >= 80 else "Warm Lead",
        "match_reason": "Good match.",
        "phone": phone,
        "email": email,
        "website": website,
    }

def _make_leads(n=3):
    return [_make_lead(i, f"Business {i}", score=90 - i * 5) for i in range(1, n + 1)]


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestBuildContext:

    @patch("services.ai.result_context_builder.get_supabase")
    def test_returns_correct_structure_with_all_keys(self, mock_get_supabase):
        """Context must contain business_profile, search_summary, top_leads."""
        client = MagicMock()
        mock_get_supabase.return_value = client

        # Mock search query
        search_resp = MagicMock()
        search_resp.data = _make_search_row()

        # Mock leads query
        leads_resp = MagicMock()
        leads_resp.data = _make_leads(3)

        # Chain the mock calls
        client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = search_resp
        client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = leads_resp

        ctx = build_context(SEARCH_UUID)

        assert "business_profile" in ctx
        assert "search_summary" in ctx
        assert "top_leads" in ctx

    @patch("services.ai.result_context_builder.get_supabase")
    def test_top_leads_capped_at_20(self, mock_get_supabase):
        """Even when 25 leads exist in DB, context must include at most 20."""
        client = MagicMock()
        mock_get_supabase.return_value = client

        search_resp = MagicMock()
        search_resp.data = _make_search_row(qualified_leads=25)

        leads_resp = MagicMock()
        leads_resp.data = _make_leads(20)  # Supabase enforces LIMIT 20

        client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = search_resp
        client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = leads_resp

        ctx = build_context(SEARCH_UUID)
        assert len(ctx["top_leads"]) <= 20

    @patch("services.ai.result_context_builder.get_supabase")
    def test_long_fields_are_truncated(self, mock_get_supabase):
        """Fields exceeding 500 chars must be truncated with ellipsis."""
        client = MagicMock()
        mock_get_supabase.return_value = client

        long_text = "A" * 600
        search_row = _make_search_row()
        search_row["business_profiles"]["ideal_client_summary"] = long_text
        search_row["business_profiles"]["services_offered"] = long_text

        search_resp = MagicMock()
        search_resp.data = search_row
        leads_resp = MagicMock()
        leads_resp.data = []

        client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = search_resp
        client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = leads_resp

        ctx = build_context(SEARCH_UUID)
        summary = ctx["business_profile"].get("ideal_client_summary", "")
        assert len(summary) <= 501  # 500 chars + "…"
        assert summary.endswith("…")

    @patch("services.ai.result_context_builder.get_supabase")
    def test_has_phone_email_website_are_booleans(self, mock_get_supabase):
        """Contact flags must be bool, not raw field values."""
        client = MagicMock()
        mock_get_supabase.return_value = client

        lead = _make_lead(1, phone="9876543210", email=None, website="https://x.com")

        search_resp = MagicMock()
        search_resp.data = _make_search_row()
        leads_resp = MagicMock()
        leads_resp.data = [lead]

        client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = search_resp
        client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = leads_resp

        ctx = build_context(SEARCH_UUID)
        l = ctx["top_leads"][0]
        assert l["has_phone"] is True
        assert l["has_email"] is False
        assert l["has_website"] is True
        assert isinstance(l["has_phone"], bool)

    @patch("services.ai.result_context_builder.get_supabase")
    def test_zero_leads_returns_empty_list_not_error(self, mock_get_supabase):
        """A search with zero qualified leads must return an empty top_leads list."""
        client = MagicMock()
        mock_get_supabase.return_value = client

        search_resp = MagicMock()
        search_resp.data = _make_search_row(qualified_leads=0)
        leads_resp = MagicMock()
        leads_resp.data = []

        client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = search_resp
        client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = leads_resp

        ctx = build_context(SEARCH_UUID)
        assert ctx["top_leads"] == []

    @patch("services.ai.result_context_builder.get_supabase")
    def test_missing_search_returns_empty_context(self, mock_get_supabase):
        """When search is not found, returns empty context dict without raising."""
        client = MagicMock()
        mock_get_supabase.return_value = client

        search_resp = MagicMock()
        search_resp.data = None
        client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = search_resp

        ctx = build_context(SEARCH_UUID)
        assert ctx["top_leads"] == []
        assert ctx["search_summary"]["raw_leads_found"] == 0


class TestContextToPromptString:

    def _sample_ctx(self, n_leads=2):
        leads = [
            {
                "rank": i,
                "business_name": f"Clinic {i}",
                "category": "Healthcare",
                "location": "Coimbatore",
                "fit_score": 90 - i * 5,
                "label": "Hot Lead",
                "match_reason": "Good match",
                "has_phone": True,
                "has_email": False,
                "has_website": True,
            }
            for i in range(1, n_leads + 1)
        ]
        return {
            "business_profile": {
                "business_name": "TechServe",
                "business_type": "IT Services",
                "services_offered": "Web development",
                "target_customers": "SMBs",
                "target_location": "Coimbatore",
                "target_industries": "healthcare",
                "ideal_client_summary": "Clinics needing digital presence",
            },
            "search_summary": {
                "location": "Coimbatore",
                "raw_leads_found": 50,
                "qualified_leads": 10,
                "duplicates_removed": 5,
                "hot_leads_count": 3,
                "warm_leads_count": 4,
            },
            "top_leads": leads,
        }

    def test_produces_non_empty_string(self):
        ctx = self._sample_ctx()
        result = context_to_prompt_string(ctx)
        assert isinstance(result, str)
        assert len(result) > 50

    def test_contains_business_name(self):
        ctx = self._sample_ctx()
        result = context_to_prompt_string(ctx)
        assert "TechServe" in result

    def test_contains_lead_names(self):
        ctx = self._sample_ctx(n_leads=2)
        result = context_to_prompt_string(ctx)
        assert "Clinic 1" in result
        assert "Clinic 2" in result

    def test_empty_leads_produces_message(self):
        ctx = self._sample_ctx(n_leads=0)
        result = context_to_prompt_string(ctx)
        assert "No qualified leads" in result


class TestTruncHelper:

    def test_short_string_unchanged(self):
        s = "Hello"
        assert _trunc(s) == s

    def test_long_string_truncated_with_ellipsis(self):
        s = "A" * 600
        result = _trunc(s)
        assert len(result) <= 501
        assert result.endswith("…")

    def test_none_returns_none(self):
        assert _trunc(None) is None
