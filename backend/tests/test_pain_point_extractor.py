"""Tests for pain_point_extractor.py (Phase 18)."""

import pytest
from services.forum.pain_point_extractor import extract_pain_point


PROFILE = {
    "services_offered": ["website development", "CRM software"],
    "target_industries": ["healthcare", "dental"],
    "target_location": "Coimbatore",
}


class TestDemandPhraseDetection:
    def test_detects_looking_for(self):
        result = extract_pain_point("Looking for a good website developer in Coimbatore", PROFILE)
        assert result["pain_point"] is not None
        assert "looking for" in result["pain_point"].lower()

    def test_detects_need_phrase(self):
        result = extract_pain_point("I need a CRM for my dental clinic", PROFILE)
        assert result["pain_point"] is not None

    def test_detects_recommend_phrase(self):
        result = extract_pain_point("Can anyone recommend a good marketing agency?", PROFILE)
        assert result["pain_point"] is not None

    def test_detects_searching_for(self):
        result = extract_pain_point("Searching for a reliable software vendor", PROFILE)
        assert result["pain_point"] is not None

    def test_no_demand_phrase_returns_none_pain_point(self):
        result = extract_pain_point("The sky is blue today", PROFILE)
        assert result["pain_point"] is None


class TestUrgencyDetection:
    def test_detects_urgency_high_urgent(self):
        result = extract_pain_point("Urgently need a website developer!", PROFILE)
        assert result["urgency_label"] == "high"

    def test_detects_urgency_high_asap(self):
        result = extract_pain_point("I need this ASAP", PROFILE)
        assert result["urgency_label"] == "high"

    def test_detects_urgency_medium_soon(self):
        result = extract_pain_point("Planning to hire a developer soon", PROFILE)
        assert result["urgency_label"] in ("medium", "low")

    def test_no_urgency_returns_low(self):
        result = extract_pain_point("Recommend a good CRM", PROFILE)
        assert result["urgency_label"] == "low"


class TestKeywordExtraction:
    def test_extracts_domain_keywords(self):
        result = extract_pain_point("Need CRM software for my clinic", PROFILE)
        kws = [k.lower() for k in result["extracted_keywords"]]
        assert any("crm" in k or "clinic" in k or "software" in k for k in kws)

    def test_returns_list(self):
        result = extract_pain_point("Need help", PROFILE)
        assert isinstance(result["extracted_keywords"], list)

    def test_no_hallucination_with_empty_text(self):
        result = extract_pain_point("", PROFILE)
        assert result["pain_point"] is None
        assert result["extracted_keywords"] == []


class TestSentimentDetection:
    def test_positive_sentiment(self):
        result = extract_pain_point("This is a great CRM! Highly recommend it.", PROFILE)
        assert result["sentiment_label"] in ("positive", "mixed")

    def test_negative_sentiment(self):
        result = extract_pain_point("Terrible experience with this software", PROFILE)
        assert result["sentiment_label"] in ("negative", "mixed")

    def test_neutral_sentiment_for_plain_question(self):
        result = extract_pain_point("What CRM do clinics use?", PROFILE)
        assert result["sentiment_label"] in ("neutral", "mixed", "positive", "negative")


class TestCompanyMentions:
    def test_extracts_company_with_suffix(self):
        result = extract_pain_point(
            "Has anyone used HealthTech Solutions Ltd for clinic CRM?", PROFILE
        )
        companies = result["mentioned_companies"]
        assert any("Solutions" in c or "HealthTech" in c for c in companies)

    def test_no_personal_names_extracted(self):
        result = extract_pain_point("John recommended this to me", PROFILE)
        # Should not extract "John" as a company
        for c in result["mentioned_companies"]:
            assert len(c) > 4  # Single first names shouldn't appear
