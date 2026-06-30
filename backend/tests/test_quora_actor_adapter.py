"""Tests for quora_actor_adapter.py (Phase 18)."""

import pytest
from services.forum.adapters.quora_actor_adapter import normalize_quora_item


class TestQuoraAdapterFieldMapping:
    def _item(self, **overrides):
        base = {
            "question": "What is the best CRM for dental clinics?",
            "answer": "I recommend looking at Salesforce Health Cloud or a specialized dental CRM.",
            "url": "https://quora.com/q/what-is-best-crm-dental",
            "author": "dr_prakash",
            "topics": ["Healthcare", "CRM", "Dentistry"],
            "date": "2026-01-01",
        }
        base.update(overrides)
        return base

    def test_maps_question_to_thread_title(self):
        result = normalize_quora_item(self._item())
        assert result is not None
        assert result["thread_title"] == "What is the best CRM for dental clinics?"

    def test_maps_questionTitle_variant(self):
        item = {"questionTitle": "How to find suppliers?", "answerText": "Try IndiaMART", "url": "https://x.com"}
        result = normalize_quora_item(item)
        assert result["thread_title"] == "How to find suppliers?"

    def test_maps_answer_to_text(self):
        result = normalize_quora_item(self._item())
        assert "dental" in (result.get("text") or "")

    def test_maps_answerText_variant(self):
        item = {"question": "Best tool?", "answerText": "Try X", "url": "https://x.com"}
        result = normalize_quora_item(item)
        assert result["text"] == "Try X"

    def test_platform_is_quora(self):
        result = normalize_quora_item(self._item())
        assert result["platform"] == "quora"

    def test_source_type_is_forum_signal(self):
        result = normalize_quora_item(self._item())
        assert result["source_type"] == "forum_signal"

    def test_excerpt_capped_at_500(self):
        item = self._item(answer="word " * 200)
        result = normalize_quora_item(item)
        assert len(result["text_excerpt"]) <= 501

    def test_rejects_empty_item(self):
        result = normalize_quora_item({})
        assert result is None

    def test_raw_payload_preserved(self):
        item = self._item()
        result = normalize_quora_item(item)
        assert result["raw_payload"] == item

    def test_topics_as_industry_hint(self):
        result = normalize_quora_item(self._item())
        industry = result.get("industry_mentioned") or ""
        assert "Healthcare" in industry or "CRM" in industry

    def test_author_label_not_stored_as_lead(self):
        result = normalize_quora_item(self._item())
        author = result.get("author_label")
        # Must be a plain string label, not a profile URL
        assert author is None or (isinstance(author, str) and "http" not in author)
