"""
Tests for enrichment_extractor (Phase 6 — AI-004 deepened).
AI service is always mocked — no real Ollama/provider calls.

Critical invariants:
  - EnrichedLeadFields has NO phone attribute (schema-level enforcement)
  - EnrichedLeadFields has NO email attribute
  - services_offered capped at 6 items, each ≤ 40 chars
  - social_links values must start with 'http' or be null
  - enriched_description capped at 250 chars
  - Any AI failure → fallback, never raises
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from schemas.enrichment_schemas import EnrichedLeadFields


def _extract(ai_json: str, source_name="Test Biz"):
    from services.ai.enrichment_extractor import extract_enriched_fields

    mock_ai = MagicMock()
    mock_ai.complete = AsyncMock(return_value=ai_json)

    with patch("services.ai_service.get_ai_service", return_value=mock_ai):
        return extract_enriched_fields(
            source_name     = source_name,
            source_website  = "https://testbiz.com",
            target_location = "Coimbatore",
            combined_text   = "We are an accounting firm in Coimbatore.",
        )


class TestValidateOutput:
    """Tests for output validation (no AI mocking needed)."""

    def test_valid_json_with_services_parsed_correctly(self):
        from services.ai.enrichment_extractor import _validate_output

        raw = '''{
            "business_name": "ABC Accounting",
            "category": "Accounting Firm",
            "enriched_description": "Full-service accounting firm in Coimbatore.",
            "services_offered": ["GST Filing", "Payroll", "Audit"],
            "confidence": "high"
        }'''
        result = _validate_output(raw, "ABC Accounting")
        assert isinstance(result, EnrichedLeadFields)
        assert result.business_name == "ABC Accounting"
        assert "GST Filing" in result.services_offered
        assert result.confidence == "high"

    def test_services_capped_at_6_items(self):
        from services.ai.enrichment_extractor import _validate_output

        services_10 = [f"Service {i}" for i in range(10)]
        raw = f'{{"business_name": "Test", "services_offered": {services_10}, "confidence": "medium"}}'
        result = _validate_output(raw, "Test")
        assert len(result.services_offered) <= 6

    def test_service_string_truncated_to_40_chars(self):
        from services.ai.enrichment_extractor import _validate_output

        long_service = "A" * 60
        raw = f'{{"services_offered": ["{long_service}"], "confidence": "low"}}'
        result = _validate_output(raw, "Test")
        for svc in result.services_offered:
            assert len(svc) <= 40

    def test_social_links_non_http_value_set_to_null(self):
        from services.ai.enrichment_extractor import _validate_output

        raw = '''{
            "social_links": {"facebook": "facebook.com/abc", "instagram": null},
            "confidence": "low"
        }'''
        result = _validate_output(raw, "Test")
        # facebook.com/abc doesn't start with http → should be null
        assert result.social_links is None or result.social_links.facebook is None

    def test_valid_social_links_stored(self):
        from services.ai.enrichment_extractor import _validate_output

        raw = '''{
            "social_links": {"instagram": "https://www.instagram.com/mybiz"},
            "confidence": "medium"
        }'''
        result = _validate_output(raw, "Test")
        assert result.social_links is not None
        assert result.social_links.instagram == "https://www.instagram.com/mybiz"

    def test_enriched_description_truncated_to_250_chars(self):
        from services.ai.enrichment_extractor import _validate_output

        long_desc = "X" * 300
        raw = f'{{"enriched_description": "{long_desc}", "confidence": "high"}}'
        result = _validate_output(raw, "Test")
        assert len(result.enriched_description) <= 250

    def test_malformed_json_returns_fallback(self):
        from services.ai.enrichment_extractor import _validate_output

        result = _validate_output("This is not JSON at all.", "Fallback Biz")
        assert isinstance(result, EnrichedLeadFields)
        assert result.business_name == "Fallback Biz"
        assert result.confidence == "low"

    def test_markdown_fenced_json_parsed(self):
        from services.ai.enrichment_extractor import _validate_output

        raw = '```json\n{"business_name": "Fenced Biz", "confidence": "medium"}\n```'
        result = _validate_output(raw, "Fenced Biz")
        assert result.business_name == "Fenced Biz"
        assert result.confidence == "medium"

    def test_unknown_confidence_defaults_to_low(self):
        from services.ai.enrichment_extractor import _validate_output

        raw = '{"business_name": "Test", "confidence": "very-high"}'
        result = _validate_output(raw, "Test")
        assert result.confidence == "low"


class TestPhoneEmailAbsent:
    """Schema-level invariant: phone and email must never be in EnrichedLeadFields."""

    def test_phone_not_in_schema(self):
        fields = EnrichedLeadFields()
        assert not hasattr(fields, "phone"), "phone must not be a field in EnrichedLeadFields"

    def test_email_not_in_schema(self):
        fields = EnrichedLeadFields()
        assert not hasattr(fields, "email"), "email must not be a field in EnrichedLeadFields"

    def test_ai_response_with_phone_field_phone_absent(self):
        result = _extract(
            '{"business_name": "Test", "phone": "+91 9876543210", "confidence": "high"}'
        )
        assert not hasattr(result, "phone")

    def test_ai_response_with_email_field_email_absent(self):
        result = _extract(
            '{"business_name": "Test", "email": "info@test.com", "confidence": "high"}'
        )
        assert not hasattr(result, "email")


class TestExtractFunction:
    """Integration tests for the public extract_enriched_fields() function."""

    def test_valid_response_returns_enriched_fields(self):
        result = _extract('''{
            "business_name": "Digital Marketing Co",
            "category": "Digital Marketing",
            "enriched_description": "We help SMEs in Coimbatore grow online.",
            "services_offered": ["SEO", "PPC", "Social Media"],
            "confidence": "high"
        }''')
        assert isinstance(result, EnrichedLeadFields)
        assert result.business_name == "Digital Marketing Co"
        assert len(result.services_offered) == 3
        assert result.confidence == "high"

    def test_ai_unreachable_returns_fallback(self):
        from services.ai.enrichment_extractor import extract_enriched_fields

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(side_effect=ConnectionError("Ollama down"))

        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            result = extract_enriched_fields(
                source_name     = "Fallback Corp",
                source_website  = "https://fallback.com",
                target_location = "Coimbatore",
                combined_text   = "Content",
            )

        assert isinstance(result, EnrichedLeadFields)
        assert result.confidence == "low"

    def test_never_raises_on_any_failure(self):
        from services.ai.enrichment_extractor import extract_enriched_fields

        mock_ai = MagicMock()
        mock_ai.complete = AsyncMock(side_effect=RuntimeError("total crash"))

        with patch("services.ai_service.get_ai_service", return_value=mock_ai):
            result = extract_enriched_fields(
                source_name="Any", source_website="https://x.com",
                target_location="Coimbatore", combined_text="content"
            )

        assert result is not None
        assert isinstance(result, EnrichedLeadFields)
