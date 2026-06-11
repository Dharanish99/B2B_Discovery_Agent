"""
Tests for AI lead extractor (AI-004).
AI service is mocked — no real Ollama/provider calls.

Critical invariants tested:
  - phone and email are NEVER in AIExtractedFields (schema-level enforcement)
  - Malformed/empty AI output → fallback, no exception
  - confidence values mapped correctly
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from schemas.raw_lead_schemas import AIExtractedFields, ConfidenceLevel
from services.ai.lead_extractor import LeadExtractionInput, _validate_extraction_output


def _make_input(
    source_name="ABC Accounting",
    source_address="123 Main St",
    website_content=None,
    query="accountant in Coimbatore",
    location="Coimbatore",
):
    return LeadExtractionInput(
        source_name=source_name,
        source_address=source_address,
        source_website="https://abc.com",
        website_content=website_content,
        search_query=query,
        target_location=location,
    )


class TestValidateExtractionOutput:
    """Tests for the output validation function (no AI calls)."""

    def test_valid_json_maps_correctly(self):
        inp = _make_input()
        raw = '{"business_name": "ABC Accounting", "category": "Accounting Firm", "description": "GST experts", "location": "Coimbatore", "address": "123 Main St", "confidence": "high"}'
        result = _validate_extraction_output(raw, inp)

        assert isinstance(result, AIExtractedFields)
        assert result.business_name == "ABC Accounting"
        assert result.category == "Accounting Firm"
        assert result.confidence == ConfidenceLevel.HIGH

    def test_ai_response_with_phone_field_phone_absent_from_result(self):
        """Phone in AI JSON is silently dropped — not in AIExtractedFields schema."""
        inp = _make_input()
        raw = '{"business_name": "Test", "category": "Retail", "phone": "+91 9876543210", "confidence": "high"}'
        result = _validate_extraction_output(raw, inp)

        assert isinstance(result, AIExtractedFields)
        # AIExtractedFields has no phone attribute at all
        assert not hasattr(result, "phone")

    def test_ai_response_with_email_field_email_absent_from_result(self):
        """Email in AI JSON is silently dropped."""
        inp = _make_input()
        raw = '{"business_name": "Test", "email": "info@test.com", "confidence": "medium"}'
        result = _validate_extraction_output(raw, inp)

        assert not hasattr(result, "email")

    def test_malformed_json_returns_fallback(self):
        """Non-JSON AI output → fallback with source_name."""
        inp = _make_input()
        result = _validate_extraction_output("Here is a business in Coimbatore...", inp)

        assert isinstance(result, AIExtractedFields)
        assert result.business_name == "ABC Accounting"  # Falls back to source_name
        assert result.confidence == ConfidenceLevel.LOW

    def test_empty_string_returns_fallback(self):
        inp = _make_input()
        result = _validate_extraction_output("", inp)

        assert isinstance(result, AIExtractedFields)
        assert result.confidence == ConfidenceLevel.LOW

    def test_confidence_high_maps_correctly(self):
        inp = _make_input()
        raw = '{"business_name": "Test", "confidence": "high"}'
        result = _validate_extraction_output(raw, inp)
        assert result.confidence == ConfidenceLevel.HIGH

    def test_confidence_medium_maps_correctly(self):
        inp = _make_input()
        raw = '{"business_name": "Test", "confidence": "medium"}'
        result = _validate_extraction_output(raw, inp)
        assert result.confidence == ConfidenceLevel.MEDIUM

    def test_unknown_confidence_defaults_to_low(self):
        inp = _make_input()
        raw = '{"business_name": "Test", "confidence": "super-high"}'
        result = _validate_extraction_output(raw, inp)
        assert result.confidence == ConfidenceLevel.LOW

    def test_markdown_fenced_json_parsed_correctly(self):
        inp = _make_input()
        raw = '```json\n{"business_name": "Fenced Biz", "category": "Tech", "confidence": "medium"}\n```'
        result = _validate_extraction_output(raw, inp)
        assert result.business_name == "Fenced Biz"
        assert result.confidence == ConfidenceLevel.MEDIUM

    def test_description_truncated_to_150_chars(self):
        inp = _make_input()
        long_desc = "A" * 200
        raw = f'{{"business_name": "Test", "description": "{long_desc}", "confidence": "low"}}'
        result = _validate_extraction_output(raw, inp)
        assert len(result.description) <= 150


class TestExtractFunction:
    """Tests for the public extract() function with mocked AI service."""

    def test_with_mocked_ai_returns_valid_fields(self):
        from services.ai.lead_extractor import extract

        ai_response = '{"business_name": "Digital Coimbatore", "category": "Digital Marketing", "confidence": "high"}'

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(return_value=ai_response)

        # Patch where it is CALLED (inside _call_ai_sync via lazy import)
        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            inp = _make_input()
            result = extract(inp)

        assert isinstance(result, AIExtractedFields)
        assert result.business_name == "Digital Coimbatore"
        assert result.confidence == ConfidenceLevel.HIGH

    def test_ai_provider_unreachable_returns_fallback(self):
        from services.ai.lead_extractor import extract

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(side_effect=ConnectionError("Ollama unreachable"))

        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            inp = _make_input(source_name="Fallback Biz")
            result = extract(inp)

        # Should not raise — fallback used
        assert isinstance(result, AIExtractedFields)
        assert result.business_name == "Fallback Biz"
        assert result.confidence == ConfidenceLevel.LOW

    def test_result_never_has_phone_attribute(self):
        """Absolute invariant: AIExtractedFields schema never carries phone."""
        from services.ai.lead_extractor import extract

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(
            return_value='{"business_name": "Test", "phone": "+91 123", "confidence": "high"}'
        )

        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            result = extract(_make_input())

        assert not hasattr(result, "phone")

    def test_result_never_has_email_attribute(self):
        from services.ai.lead_extractor import extract

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(
            return_value='{"business_name": "Test", "email": "test@example.com", "confidence": "high"}'
        )

        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            result = extract(_make_input())

        assert not hasattr(result, "email")

    def test_exception_in_ai_does_not_raise(self):
        """extract() must never raise — always return AIExtractedFields."""
        from services.ai.lead_extractor import extract

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(side_effect=RuntimeError("total failure"))

        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            result = extract(_make_input(source_name="Safe Fallback"))

        assert isinstance(result, AIExtractedFields)
        assert result is not None
