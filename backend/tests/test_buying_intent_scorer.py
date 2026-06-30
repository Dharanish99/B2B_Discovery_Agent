"""Tests for buying_intent_scorer.py (Phase 18)."""

import pytest
from datetime import datetime, timezone, timedelta
from services.forum.forum_signal_schemas import ForumSignalNormalized
from services.forum.buying_intent_scorer import score_buying_intent


PROFILE = {
    "services_offered": ["CRM software", "website development"],
    "target_industries": ["healthcare", "dental"],
    "target_location": "Coimbatore",
    "suggested_keywords": ["clinic CRM", "dental software"],
}


def _signal(
    title="",
    excerpt="",
    pain_point=None,
    urgency="low",
    location=None,
    industry=None,
    posted_at=None,
    score_in_raw=None,
):
    raw = {}
    if score_in_raw is not None:
        raw["score"] = score_in_raw
    return ForumSignalNormalized(
        search_id="test-001",
        platform="reddit",
        thread_title=title,
        text_excerpt=excerpt,
        pain_point=pain_point,
        urgency_label=urgency,
        location_mentioned=location,
        industry_mentioned=industry,
        posted_at=posted_at,
        raw_payload=raw,
        extracted_keywords=[],
    )


class TestBuyingIntentScoreRanges:
    def test_score_is_integer(self):
        result = score_buying_intent(_signal(title="What is CRM?"), PROFILE)
        assert isinstance(result["score"], int)

    def test_score_always_0_to_100(self):
        for title in ["", "generic", "I need a CRM for my clinic urgently!", "terrible scam"]:
            result = score_buying_intent(_signal(title=title), PROFILE)
            assert 0 <= result["score"] <= 100

    def test_label_is_low_medium_or_high(self):
        result = score_buying_intent(_signal(title="need software"), PROFILE)
        assert result["label"] in ("low", "medium", "high")

    def test_breakdown_dict_present(self):
        result = score_buying_intent(_signal(title="need CRM"), PROFILE)
        assert isinstance(result["breakdown"], dict)


class TestHighIntentSignals:
    def test_direct_need_phrase_scores_high(self):
        signal = _signal(
            title="I need a CRM for my clinic",
            excerpt="Looking for clinic software in Coimbatore urgently",
            pain_point="need CRM for clinic",
            urgency="high",
            location="Coimbatore",
            industry="healthcare",
        )
        result = score_buying_intent(signal, PROFILE)
        assert result["score"] >= 50
        assert result["label"] in ("medium", "high")

    def test_location_match_boosts_score(self):
        signal_with_loc = _signal(
            title="Looking for developer",
            excerpt="need developer Coimbatore",
            location="Coimbatore",
        )
        signal_without_loc = _signal(
            title="Looking for developer",
            excerpt="need developer",
        )
        score_with = score_buying_intent(signal_with_loc, PROFILE)["score"]
        score_without = score_buying_intent(signal_without_loc, PROFILE)["score"]
        assert score_with >= score_without

    def test_urgency_high_boosts_score(self):
        urgent = _signal(title="Need CRM", urgency="high")
        not_urgent = _signal(title="Need CRM", urgency="low")
        assert score_buying_intent(urgent, PROFILE)["score"] >= score_buying_intent(not_urgent, PROFILE)["score"]

    def test_recent_post_boosts_score(self):
        recent = _signal(title="Need CRM", posted_at=datetime.now(timezone.utc) - timedelta(days=10))
        old = _signal(title="Need CRM", posted_at=datetime.now(timezone.utc) - timedelta(days=200))
        assert score_buying_intent(recent, PROFILE)["score"] >= score_buying_intent(old, PROFILE)["score"]


class TestLowIntentSignals:
    def test_informational_question_scores_low(self):
        signal = _signal(title="What is the history of CRM software?", excerpt="explain how CRM works")
        result = score_buying_intent(signal, PROFILE)
        assert result["score"] <= 40
        assert result["label"] in ("low", "medium")

    def test_generic_post_no_demand_scores_low(self):
        signal = _signal(title="Hello world", excerpt="The sky is blue")
        result = score_buying_intent(signal, PROFILE)
        assert result["label"] == "low"

    def test_empty_signal_scores_low(self):
        signal = _signal()
        result = score_buying_intent(signal, PROFILE)
        assert result["score"] <= 20

    def test_engagement_boosts_score(self):
        engaged = _signal(title="Need CRM", score_in_raw=10)
        not_engaged = _signal(title="Need CRM")
        assert score_buying_intent(engaged, PROFILE)["score"] >= score_buying_intent(not_engaged, PROFILE)["score"]
