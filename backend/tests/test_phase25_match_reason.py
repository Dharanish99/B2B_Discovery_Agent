"""
Phase 25 Tests — Match Reason Generator Not-Relevant Factor-Based Fallback.

Validates:
1. Not Relevant leads now get factor-specific reasons, not a single static string
2. Each major disqualification pattern produces a distinct message
3. All returned reasons are non-empty and > 30 chars
4. No AI call is made for Not Relevant leads (unchanged from before)
5. The generic fallback is still returned if no factor patterns match
"""

import pytest
from unittest.mock import patch

from agents.match_reason_generator import (
    generate_match_reason,
    _build_not_relevant_reason,
    _FALLBACK_NOT_RELEVANT,
    _FALLBACK_AI_ERROR,
)
from services.scoring.label_assigner import NOT_RELEVANT, WARM_LEAD, HOT_LEAD


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _make_lead(
    business_name="Test Business",
    category="manufacturer",
    location="Mumbai",
    phone="",
    email="",
    website="",
):
    return {
        "id": "test-lead-001",
        "business_name": business_name,
        "category": category,
        "location": location,
        "phone": phone,
        "email": email,
        "website": website,
        "description": "A manufacturer in Mumbai",
        "source_url": "https://example.com",
    }


def _make_profile():
    return {
        "target_location": "Coimbatore",
        "target_industries": ["manufacturing", "cnc machining"],
        "services_offered": ["CAD software", "3D modeling"],
        "target_customer_types": ["CNC machining companies", "fabrication workshops"],
    }


# ── Test: Not Relevant factor patterns ───────────────────────────────────────

class TestNotRelevantFactorBasedReasons:
    """Each disqualification pattern produces a distinct, factual message."""

    def test_wrong_location_reason_mentions_lead_location(self):
        """Location mismatch → message should mention the lead's city."""
        fb = {
            "location_match": 0.0,
            "industry_match": 20.0,
            "service_need_match": 20.0,
            "contact_availability": 0.0,
            "source_confidence": 10.0,
            "website_presence": 0.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        reason = _build_not_relevant_reason(_make_lead(location="Mumbai"), fb)
        assert "Mumbai" in reason, f"Location mismatch reason must mention 'Mumbai'. Got: {reason}"
        assert len(reason) > 30

    def test_location_ok_but_no_industry_or_service_match(self):
        """Location OK + no industry + no service → category mismatch message."""
        fb = {
            "location_match": 20.0,
            "industry_match": 0.0,
            "service_need_match": 0.0,
            "contact_availability": 10.0,
            "source_confidence": 10.0,
            "website_presence": 5.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        reason = _build_not_relevant_reason(_make_lead(category="restaurant"), fb)
        # Should mention category or industry mismatch
        assert "category" in reason.lower() or "industry" in reason.lower(), (
            f"Should mention category/industry mismatch. Got: {reason}"
        )
        assert len(reason) > 30

    def test_industry_match_but_no_service_need(self):
        """Industry matches but service need doesn't → specific message."""
        fb = {
            "location_match": 20.0,
            "industry_match": 15.0,
            "service_need_match": 0.0,
            "contact_availability": 10.0,
            "source_confidence": 10.0,
            "website_presence": 5.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        reason = _build_not_relevant_reason(_make_lead(), fb)
        assert "industry" in reason.lower() or "sector" in reason.lower(), (
            f"Should mention industry relevance. Got: {reason}"
        )
        assert len(reason) > 30

    def test_service_match_but_no_industry(self):
        """Service overlap but wrong industry → specific message."""
        fb = {
            "location_match": 20.0,
            "industry_match": 0.0,
            "service_need_match": 10.0,
            "contact_availability": 10.0,
            "source_confidence": 10.0,
            "website_presence": 5.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        reason = _build_not_relevant_reason(_make_lead(category="distributor"), fb)
        assert "service" in reason.lower() or "industry" in reason.lower(), (
            f"Should mention service/industry. Got: {reason}"
        )
        assert len(reason) > 30

    def test_no_contact_but_location_ok(self):
        """Location OK but contact missing → contact-specific message."""
        fb = {
            "location_match": 20.0,
            "industry_match": 0.0,
            "service_need_match": 0.0,
            "contact_availability": 0.0,
            "source_confidence": 5.0,
            "website_presence": 0.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        reason = _build_not_relevant_reason(_make_lead(), fb)
        assert len(reason) > 20

    def test_keyword_relevance_but_low_overall(self):
        """Keyword signals present but overall score low → keyword mention."""
        fb = {
            "location_match": 0.0,
            "industry_match": 0.0,
            "service_need_match": 0.0,
            "contact_availability": 0.0,
            "source_confidence": 0.0,
            "website_presence": 0.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 5.0,
        }
        reason = _build_not_relevant_reason(_make_lead(location=""), fb)
        assert "keyword" in reason.lower() or "partial" in reason.lower(), (
            f"Should mention keyword signals. Got: {reason}"
        )


# ── Test: All Not Relevant reasons are unique ─────────────────────────────────

class TestNotRelevantReasonsAreUnique:
    """Different leads with different factor profiles get different reasons."""

    def test_location_mismatch_and_no_contact_give_different_reasons(self):
        fb_location = {
            "location_match": 0.0,
            "industry_match": 20.0,
            "service_need_match": 20.0,
            "contact_availability": 10.0,
            "source_confidence": 10.0,
            "website_presence": 5.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        fb_no_contact = {
            "location_match": 20.0,
            "industry_match": 0.0,
            "service_need_match": 0.0,
            "contact_availability": 0.0,
            "source_confidence": 5.0,
            "website_presence": 0.0,
            "business_size_fit": 0.0,
            "keyword_relevance": 0.0,
        }
        reason_loc  = _build_not_relevant_reason(_make_lead(location="Mumbai"), fb_location)
        reason_nc   = _build_not_relevant_reason(_make_lead(location="Coimbatore"), fb_no_contact)

        assert reason_loc != reason_nc, (
            "Different factor profiles must produce different reasons. Both got:\n"
            f"  1: {reason_loc}\n"
            f"  2: {reason_nc}"
        )
        # Also verify they differ from the static fallback
        assert reason_loc != _FALLBACK_NOT_RELEVANT
        assert reason_nc != _FALLBACK_NOT_RELEVANT


# ── Test: Not Relevant still doesn't call AI ─────────────────────────────────

class TestNotRelevantDoesNotCallAI:
    """AI is never called for Not Relevant leads (unchanged from before Phase 25)."""

    def test_not_relevant_does_not_call_ai_sync(self):
        fb = {"location_match": 0.0, "industry_match": 0.0, "service_need_match": 0.0,
              "contact_availability": 0.0, "source_confidence": 0.0, "website_presence": 0.0,
              "business_size_fit": 0.0, "keyword_relevance": 0.0}
        with patch("agents.match_reason_generator._call_ai_sync") as mock_ai:
            generate_match_reason(
                _make_lead(), _make_profile(), fb, score=35, label=NOT_RELEVANT
            )
            mock_ai.assert_not_called()

    def test_not_relevant_still_returns_non_empty_string(self):
        fb = {"location_match": 20.0, "industry_match": 0.0, "service_need_match": 0.0,
              "contact_availability": 0.0, "source_confidence": 5.0, "website_presence": 0.0,
              "business_size_fit": 0.0, "keyword_relevance": 0.0}
        reason = generate_match_reason(
            _make_lead(), _make_profile(), fb, score=45, label=NOT_RELEVANT
        )
        assert isinstance(reason, str)
        assert len(reason) > 20

    def test_hot_lead_still_calls_ai(self):
        fb = {"location_match": 20.0, "industry_match": 20.0, "service_need_match": 20.0,
              "contact_availability": 15.0, "source_confidence": 10.0, "website_presence": 5.0,
              "business_size_fit": 2.5, "keyword_relevance": 5.0}
        with patch("agents.match_reason_generator._call_ai_sync", return_value="Strong match because of X.") as mock_ai:
            reason = generate_match_reason(
                _make_lead(phone="+91-9876543210", email="a@b.com", website="https://a.com"),
                _make_profile(), fb, score=87, label=HOT_LEAD
            )
            mock_ai.assert_called_once()
            assert reason == "Strong match because of X."


# ── Test: Generic fallback still works ───────────────────────────────────────

class TestGenericFallback:
    """If all factors are 0 and location is empty, generic fallback is used."""

    def test_all_zero_factors_no_location_uses_generic_fallback(self):
        fb = {"location_match": 0.0, "industry_match": 0.0, "service_need_match": 0.0,
              "contact_availability": 0.0, "source_confidence": 0.0, "website_presence": 0.0,
              "business_size_fit": 0.0, "keyword_relevance": 0.0}
        reason = _build_not_relevant_reason(_make_lead(location=""), fb)
        # Should return the generic fallback since no pattern matches
        assert reason == _FALLBACK_NOT_RELEVANT

    def test_empty_factor_breakdown_uses_generic_fallback(self):
        reason = _build_not_relevant_reason(_make_lead(location=""), {})
        assert reason == _FALLBACK_NOT_RELEVANT
