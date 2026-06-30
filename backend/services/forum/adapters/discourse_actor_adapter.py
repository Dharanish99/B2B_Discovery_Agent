"""
Discourse Actor Adapter (Phase 18 — Objective 6).

Normalizes raw Apify Discourse actor output.
Actor: automation-lab/discourse-scraper

Privacy rules:
  - author_label masked to username only (no profile URL).
  - HTML stripped from 'cooked' field.
  - text_excerpt max 500 chars.
  - platform="discourse".
  - source_type="forum_signal".
  - Reject if no title and no text.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from services.forum.adapters.reddit_actor_adapter import _parse_date, _extract_location_hint

logger = logging.getLogger(__name__)

_MAX_EXCERPT = 500

# HTML tag pattern for stripping cooked content
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HTML_ENTITY_RE = re.compile(r"&(?:amp|lt|gt|quot|nbsp|#\d+);")


def _strip_html(text: str) -> str:
    """Remove HTML tags and decode common entities."""
    if not text:
        return ""
    text = _HTML_TAG_RE.sub(" ", text)
    text = _HTML_ENTITY_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_discourse_item(raw: dict) -> Optional[dict]:
    """
    Normalize a raw Discourse actor item to a flat dict.

    Args:
        raw: Raw dict from Apify Discourse actor dataset.

    Returns:
        Flat dict with canonical keys, or None if item should be rejected.
    """
    try:
        # ── Title ──────────────────────────────────────────────────────────────
        thread_title = (
            raw.get("title") or
            raw.get("topicTitle") or
            raw.get("threadTitle") or
            ""
        ).strip()

        # ── URL ────────────────────────────────────────────────────────────────
        thread_url = (
            raw.get("url") or
            raw.get("topicUrl") or
            ""
        ).strip()
        post_url = (
            raw.get("postUrl") or
            thread_url
        ).strip()

        # ── Text — strip HTML from 'cooked' ───────────────────────────────────
        cooked_html = raw.get("cooked") or ""
        raw_text    = (
            raw.get("text") or
            raw.get("raw") or
            raw.get("content") or
            raw.get("excerpt") or
            ""
        )
        text = _strip_html(cooked_html) if cooked_html else raw_text.strip()

        # Reject: no title and no text
        if not thread_title and not text:
            logger.debug("[discourse_adapter] Rejected: no title and no text")
            return None

        # ── Text excerpt ───────────────────────────────────────────────────────
        full_text = " ".join(filter(None, [thread_title, text]))
        excerpt = full_text[:_MAX_EXCERPT] + "…" if len(full_text) > _MAX_EXCERPT else full_text

        # ── Posted at ─────────────────────────────────────────────────────────
        posted_at = _parse_date(
            raw.get("createdAt") or
            raw.get("created_at") or
            raw.get("date")
        )

        # ── Author (masked to username) ────────────────────────────────────────
        raw_author = (
            raw.get("username") or
            raw.get("author") or
            raw.get("user") or
            ""
        ).strip()
        author_label = raw_author[:20] if raw_author else None

        # ── Category ──────────────────────────────────────────────────────────
        category = (
            raw.get("category") or
            raw.get("forumCategory") or
            ""
        ).strip()

        return {
            "platform":          "discourse",
            "source_type":       "forum_signal",
            "thread_title":      thread_title or None,
            "thread_url":        thread_url or None,
            "post_url":          post_url or None,
            "posted_at":         posted_at,
            "author_label":      author_label,
            "text_excerpt":      excerpt or None,
            "text":              text or None,
            "location_mentioned": _extract_location_hint(full_text),
            "industry_mentioned": category or None,
            "raw_payload":       raw,
        }

    except Exception as exc:
        logger.warning("[discourse_adapter] Error normalizing item: %s", exc)
        return None
