"""Tests for forum_signal_normalizer.py (Phase 18)."""

import pytest
from services.forum.forum_signal_normalizer import normalize_forum_signal
from services.forum.forum_signal_schemas import ForumSignalNormalized


SEARCH_ID = "test-search-001"
PROFILE = {
    "services_offered": ["CRM software"],
    "target_industries": ["healthcare"],
    "target_location": "Coimbatore",
}

def _raw(**overrides):
    base = {
        "platform": "reddit",
        "source_type": "forum_signal",
        "thread_title": "Need CRM for dental clinic",
        "text_excerpt": "Looking for affordable CRM for a dental clinic in Coimbatore.",
        "thread_url": "https://reddit.com/r/india/comments/abc",
        "raw_payload": {"title": "Need CRM", "body": "..."},
    }
    base.update(overrides)
    return base


class TestForumSignalNormalizerOutput:
    def test_returns_forum_signal_normalized(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert isinstance(result, ForumSignalNormalized)

    def test_platform_set_correctly(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert result.platform == "reddit"

    def test_source_type_is_forum_signal(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert result.source_type == "forum_signal"

    def test_search_id_propagated(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert result.search_id == SEARCH_ID

    def test_text_excerpt_capped_at_500(self):
        raw = _raw(text_excerpt="word " * 200)
        result = normalize_forum_signal(raw, SEARCH_ID, "reddit", PROFILE)
        assert len(result.text_excerpt) <= 501

    def test_buying_intent_score_is_integer_0_to_100(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert 0 <= result.buying_intent_score <= 100

    def test_confidence_level_is_set(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert 0 <= result.confidence_level <= 100

    def test_suggested_queries_generated(self):
        result = normalize_forum_signal(_raw(), SEARCH_ID, "reddit", PROFILE)
        assert isinstance(result.suggested_search_queries, list)

    def test_rejects_empty_item(self):
        raw = {"platform": "reddit", "source_type": "forum_signal", "raw_payload": {}}
        result = normalize_forum_signal(raw, SEARCH_ID, "reddit", PROFILE)
        assert result is None

    def test_raw_payload_stored_when_store_true(self):
        raw = _raw()
        result = normalize_forum_signal(raw, SEARCH_ID, "reddit", PROFILE, store_raw_payload=True)
        assert result.raw_payload  # non-empty

    def test_raw_payload_empty_when_store_false(self):
        raw = _raw()
        result = normalize_forum_signal(raw, SEARCH_ID, "reddit", PROFILE, store_raw_payload=False)
        assert result.raw_payload == {}

    def test_author_label_not_treated_as_lead(self):
        raw = _raw(author_label="user_abc")
        result = normalize_forum_signal(raw, SEARCH_ID, "reddit", PROFILE)
        # author_label is a plain string label — not a URL, not a full name
        al = result.author_label
        assert al is None or (isinstance(al, str) and len(al) <= 30)

    def test_discourse_platform_normalized(self):
        raw = _raw(platform="discourse")
        result = normalize_forum_signal(raw, SEARCH_ID, "discourse", PROFILE)
        assert result.platform == "discourse"
