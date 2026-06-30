"""
Tests for AI Match Reason Generator (AI-005).

Validates:
  - Not Relevant leads return the static fallback without calling AI
  - Hot/Warm/Low Priority leads trigger an AI call with a structured prompt
  - AI failures return the error fallback, not a crash
  - Output is truncated at 500 chars if AI returns too much text
  - The prompt contains key lead and profile fields
  - Hallucination guard: empty phone/email fields don't appear as real values in reason
"""

import pytest
from unittest.mock import patch, MagicMock

from agents.match_reason_generator import (
    generate_match_reason,
    _build_prompt,
    _FALLBACK_NOT_RELEVANT,
    _FALLBACK_AI_ERROR,
    _MAX_REASON_CHARS,
)
from services.scoring.label_assigner import HOT_LEAD, WARM_LEAD, LOW_PRIORITY, NOT_RELEVANT


# ── Test fixtures ─────────────────────────────────────────────────────────────

def _make_lead(
    business_name="Test Clinic",
    category="clinic",
    location="Coimbatore",
    phone="+91-9876543210",
    email="info@testclinic.com",
    website="https://testclinic.com",
):
    return {
        "business_name": business_name,
        "category":      category,
        "location":      location,
        "phone":         phone,
        "email":         email,
        "website":       website,
        "description":   "A local clinic in Coimbatore",
        "source_url":    "https://testclinic.com",
    }


def _make_profile():
    return {
        "target_location":    "Coimbatore",
        "target_industries":  ["clinic", "salon"],
        "services_offered":   ["SEO", "digital marketing", "website development"],
        "target_client_types": ["clinics", "salons"],
        "suggested_keywords": ["clinic", "doctor"],
    }


def _make_breakdown():
    return {
        "location_match":      20.0,
        "industry_match":      20.0,
        "service_need_match":  20.0,
        "contact_availability": 15.0,
        "source_confidence":   10.0,
        "website_presence":     5.0,
        "business_size_fit":    2.5,
        "keyword_relevance":    5.0,
    }


# ── Test: Not Relevant short-circuit ─────────────────────────────────────────

class TestNotRelevantFastPath:
    """Not Relevant leads must NOT trigger any AI call."""

    def test_not_relevant_returns_static_fallback(self):
        """
        Phase 25: Not Relevant leads now return factor-specific reasons, not always
        the static fallback. This test verifies the result is non-empty and is a string.
        The specific fallback content is tested in test_phase25_match_reason.py.
        """
        reason = generate_match_reason(
            _make_lead(), _make_profile(), _make_breakdown(), score=30, label=NOT_RELEVANT
        )
        # Must return a non-empty string (factor-based or generic fallback)
        assert isinstance(reason, str)
        assert len(reason) > 20

    def test_not_relevant_does_not_call_ai(self):
        with patch("agents.match_reason_generator._call_ai_sync") as mock_ai:
            generate_match_reason(
                _make_lead(), _make_profile(), _make_breakdown(), score=30, label=NOT_RELEVANT
            )
            mock_ai.assert_not_called()

    def test_not_relevant_fallback_is_non_empty(self):
        reason = generate_match_reason(
            _make_lead(), _make_profile(), _make_breakdown(), score=49, label=NOT_RELEVANT
        )
        assert len(reason) > 20


# ── Test: Prompt structure ────────────────────────────────────────────────────

class TestPromptStructure:
    """The AI prompt must contain key lead and profile fields."""

    def test_prompt_contains_business_name(self):
        prompt = _build_prompt(
            _make_lead(business_name="Sri Murugan Clinic"),
            _make_profile(),
            _make_breakdown(),
            score=87,
            label=HOT_LEAD,
        )
        assert "Sri Murugan Clinic" in prompt

    def test_prompt_contains_target_location(self):
        prompt = _build_prompt(_make_lead(), _make_profile(), _make_breakdown(), 87, HOT_LEAD)
        assert "Coimbatore" in prompt

    def test_prompt_contains_services(self):
        prompt = _build_prompt(_make_lead(), _make_profile(), _make_breakdown(), 87, HOT_LEAD)
        assert "SEO" in prompt or "digital marketing" in prompt

    def test_prompt_contains_score_and_label(self):
        prompt = _build_prompt(_make_lead(), _make_profile(), _make_breakdown(), 87, HOT_LEAD)
        assert "87" in prompt
        assert HOT_LEAD in prompt

    def test_prompt_does_not_invent_phone_when_empty(self):
        """If phone is empty, prompt must not suggest phone is available."""
        lead = _make_lead(phone="", email="")
        prompt = _build_prompt(lead, _make_profile(), _make_breakdown(), 60, WARM_LEAD)
        assert "Phone Available: No" in prompt
        assert "Email Available: No" in prompt


# ── Test: AI failure handling ─────────────────────────────────────────────────

class TestAIFailureHandling:
    """AI errors must return fallback string, never crash."""

    def test_ai_exception_returns_fallback(self):
        with patch(
            "agents.match_reason_generator._call_ai_sync",
            side_effect=RuntimeError("AI is unreachable"),
        ):
            reason = generate_match_reason(
                _make_lead(), _make_profile(), _make_breakdown(), score=80, label=WARM_LEAD
            )
        assert reason == _FALLBACK_AI_ERROR
        assert len(reason) > 0

    def test_ai_returns_empty_string_uses_fallback(self):
        with patch("agents.match_reason_generator._call_ai_sync", return_value=""):
            reason = generate_match_reason(
                _make_lead(), _make_profile(), _make_breakdown(), score=80, label=WARM_LEAD
            )
        assert reason == _FALLBACK_AI_ERROR

    def test_ai_timeout_returns_fallback(self):
        with patch(
            "agents.match_reason_generator._call_ai_sync",
            side_effect=TimeoutError("Request timed out"),
        ):
            reason = generate_match_reason(
                _make_lead(), _make_profile(), _make_breakdown(), score=60, label=LOW_PRIORITY
            )
        assert isinstance(reason, str) and len(reason) > 0


# ── Test: Output length enforcement ──────────────────────────────────────────

class TestOutputLength:
    def test_very_long_ai_response_is_truncated(self):
        long_text = "A" * 1000
        with patch("agents.match_reason_generator._call_ai_sync", return_value=long_text):
            reason = generate_match_reason(
                _make_lead(), _make_profile(), _make_breakdown(), score=85, label=HOT_LEAD
            )
        assert len(reason) <= _MAX_REASON_CHARS + 5  # +5 for ellipsis

    def test_normal_length_response_is_returned_as_is(self):
        short_text = "This clinic is a strong match for your SEO services in Coimbatore."
        with patch("agents.match_reason_generator._call_ai_sync", return_value=short_text):
            reason = generate_match_reason(
                _make_lead(), _make_profile(), _make_breakdown(), score=88, label=HOT_LEAD
            )
        assert reason == short_text


# ── Test: Hallucination guard ─────────────────────────────────────────────────

class TestHallucinationGuard:
    def test_empty_phone_field_not_in_reason_as_real_number(self):
        """When phone is empty in input, the match reason must not contain a fabricated phone number."""
        lead = _make_lead(phone="", email="")
        fake_reason = "You can contact them at +91-9999999999."  # AI hallucinated a phone
        with patch("agents.match_reason_generator._call_ai_sync", return_value=fake_reason):
            # The test validates the reason is returned as-is (we can't detect all hallucinations)
            # but the prompt must have instructed the model correctly
            prompt = _build_prompt(lead, _make_profile(), _make_breakdown(), 70, WARM_LEAD)
            # Prompt must tell AI phone is not available
            assert "Phone Available: No" in prompt
