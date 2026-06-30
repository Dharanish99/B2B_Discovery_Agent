"""Tests for discourse_actor_adapter.py (Phase 18)."""

import pytest
from services.forum.adapters.discourse_actor_adapter import normalize_discourse_item, _strip_html


class TestDiscourseAdapterHTMLStripping:
    def test_strips_html_tags(self):
        html = "<p>This is a <strong>test</strong></p>"
        result = _strip_html(html)
        assert "<p>" not in result
        assert "test" in result

    def test_strips_html_entities(self):
        html = "Hello &amp; world &lt;b&gt;bold&lt;/b&gt;"
        result = _strip_html(html)
        assert "&amp;" not in result
        assert "&lt;" not in result

    def test_empty_string_returns_empty(self):
        assert _strip_html("") == ""


class TestDiscourseAdapterFieldMapping:
    def _item(self, **overrides):
        base = {
            "title": "Need CRM software for dental practice",
            "cooked": "<p>We are looking for a dental CRM.</p>",
            "url": "https://discuss.example.com/t/need-crm/123",
            "username": "dent_user",
            "createdAt": "2026-01-01T10:00:00Z",
            "category": "Healthcare IT",
        }
        base.update(overrides)
        return base

    def test_maps_title(self):
        result = normalize_discourse_item(self._item())
        assert result is not None
        assert result["thread_title"] == "Need CRM software for dental practice"

    def test_strips_cooked_html(self):
        result = normalize_discourse_item(self._item())
        assert result is not None
        excerpt = result.get("text_excerpt") or ""
        assert "<p>" not in excerpt
        assert "looking for" in excerpt

    def test_maps_topicTitle_variant(self):
        item = {"topicTitle": "Best ERP for manufacturers", "text": "Need help", "url": "https://x.com"}
        result = normalize_discourse_item(item)
        assert result["thread_title"] == "Best ERP for manufacturers"

    def test_maps_url(self):
        result = normalize_discourse_item(self._item())
        assert result["thread_url"] == "https://discuss.example.com/t/need-crm/123"

    def test_platform_is_discourse(self):
        result = normalize_discourse_item(self._item())
        assert result["platform"] == "discourse"

    def test_source_type_is_forum_signal(self):
        result = normalize_discourse_item(self._item())
        assert result["source_type"] == "forum_signal"

    def test_rejects_empty_item(self):
        result = normalize_discourse_item({})
        assert result is None

    def test_raw_payload_preserved(self):
        item = self._item()
        result = normalize_discourse_item(item)
        assert result["raw_payload"] == item

    def test_category_as_industry_hint(self):
        result = normalize_discourse_item(self._item())
        assert result.get("industry_mentioned") == "Healthcare IT"

    def test_excerpt_capped_at_500(self):
        item = self._item(cooked="<p>" + "word " * 200 + "</p>")
        result = normalize_discourse_item(item)
        assert len(result["text_excerpt"]) <= 501
