"""Tests for reddit_actor_adapter.py (Phase 18)."""

import pytest
from services.forum.adapters.reddit_actor_adapter import normalize_reddit_item


SEARCH_ID = "test-search-001"

def _item(**overrides):
    base = {
        "title": "Looking for website developer in Coimbatore",
        "body": "Need someone who can build a responsive clinic website.",
        "url": "https://reddit.com/r/india/comments/abc123",
        "author": "user_abc",
        "subreddit": "india",
        "score": 5,
        "createdAt": "2026-01-01T10:00:00Z",
    }
    base.update(overrides)
    return base


class TestRedditAdapterFieldMapping:
    def test_maps_title(self):
        result = normalize_reddit_item(_item())
        assert result is not None
        assert result["thread_title"] == "Looking for website developer in Coimbatore"

    def test_maps_postTitle_variant(self):
        item = {"postTitle": "Need CRM for clinic", "url": "https://reddit.com/r/foo"}
        result = normalize_reddit_item(item)
        assert result is not None
        assert result["thread_title"] == "Need CRM for clinic"

    def test_maps_body_to_text(self):
        result = normalize_reddit_item(_item())
        assert result is not None
        assert "clinic" in (result.get("text") or "")

    def test_maps_selftext_variant(self):
        item = {"title": "Need developer", "selftext": "Looking for Django dev", "url": "https://x.com"}
        result = normalize_reddit_item(item)
        assert result["text"] == "Looking for Django dev"

    def test_maps_url(self):
        result = normalize_reddit_item(_item())
        assert result["thread_url"] == "https://reddit.com/r/india/comments/abc123"

    def test_maps_permalink_variant(self):
        item = {"title": "Hello", "body": "text", "permalink": "https://permalink.com"}
        result = normalize_reddit_item(item)
        assert result["thread_url"] == "https://permalink.com"

    def test_excerpt_capped_at_500(self):
        long_text = "x" * 600
        item = {"title": "Question", "body": long_text, "url": "https://x.com"}
        result = normalize_reddit_item(item)
        assert len(result["text_excerpt"]) <= 501  # 500 + "…"

    def test_platform_is_reddit(self):
        result = normalize_reddit_item(_item())
        assert result["platform"] == "reddit"

    def test_source_type_is_forum_signal(self):
        result = normalize_reddit_item(_item())
        assert result["source_type"] == "forum_signal"

    def test_rejects_item_without_title_and_text(self):
        result = normalize_reddit_item({"url": "https://x.com"})
        assert result is None

    def test_raw_payload_preserved(self):
        item = _item()
        result = normalize_reddit_item(item)
        assert result["raw_payload"] == item

    def test_author_label_is_not_lead(self):
        # author_label must be a string label, NOT a profile URL
        result = normalize_reddit_item(_item())
        author = result.get("author_label")
        assert author is None or (isinstance(author, str) and "http" not in author)

    def test_handles_unix_timestamp(self):
        import time
        item = _item(createdAt=None, created_utc=int(time.time()))
        result = normalize_reddit_item(item)
        assert result is not None
        assert result["posted_at"] is not None
