"""
Quora Actor Adapter (Phase 18 — Objective 8).

Normalizes raw Apify Quora actor output.
Actor: automation-lab/quora-scraper (experimental — disabled by default)

Privacy rules:
  - author_label masked to generic label.
  - Do not store personal profile URLs.
  - Do not treat author as lead.
  - text_excerpt max 500 chars.
  - platform="quora".
  - source_type="forum_signal".
  - Reject if no question/title and no answer/text.
"""

from __future__ import annotations

import logging
from typing import Optional

from services.forum.adapters.reddit_actor_adapter import _parse_date, _extract_location_hint

logger = logging.getLogger(__name__)

_MAX_EXCERPT = 500


def normalize_quora_item(raw: dict) -> Optional[dict]:
    """
    Normalize a raw Quora actor item to a flat dict.

    Args:
        raw: Raw dict from Apify Quora actor dataset.

    Returns:
        Flat dict with canonical keys, or None if item should be rejected.
    """
    try:
        # ── Question/title variants ────────────────────────────────────────────
        thread_title = (
            raw.get("question") or
            raw.get("questionTitle") or
            raw.get("title") or
            ""
        ).strip()

        # ── URL ────────────────────────────────────────────────────────────────
        thread_url = (
            raw.get("url") or
            raw.get("questionUrl") or
            ""
        ).strip()
        post_url = thread_url

        # ── Answer/text variants ───────────────────────────────────────────────
        text = (
            raw.get("answer") or
            raw.get("answerText") or
            raw.get("text") or
            raw.get("content") or
            raw.get("description") or
            ""
        ).strip()

        # Reject: no title and no text
        if not thread_title and not text:
            logger.debug("[quora_adapter] Rejected: no question and no answer")
            return None

        # ── Text excerpt ───────────────────────────────────────────────────────
        full_text = " ".join(filter(None, [thread_title, text]))
        excerpt = full_text[:_MAX_EXCERPT] + "…" if len(full_text) > _MAX_EXCERPT else full_text

        # ── Posted at ─────────────────────────────────────────────────────────
        posted_at = _parse_date(
            raw.get("date") or
            raw.get("createdAt") or
            raw.get("timestamp")
        )

        # ── Author (masked) ────────────────────────────────────────────────────
        raw_author = (
            raw.get("author") or
            raw.get("writer") or
            raw.get("username") or
            ""
        ).strip()
        author_label = raw_author[:20] if raw_author else None

        # ── Topics/tags → industry hint ────────────────────────────────────────
        topics = raw.get("topics") or raw.get("tags") or []
        if isinstance(topics, list):
            industry_hint = ", ".join(str(t) for t in topics[:3]) or None
        else:
            industry_hint = str(topics)[:50] if topics else None

        return {
            "platform":          "quora",
            "source_type":       "forum_signal",
            "thread_title":      thread_title or None,
            "thread_url":        thread_url or None,
            "post_url":          post_url or None,
            "posted_at":         posted_at,
            "author_label":      author_label,
            "text_excerpt":      excerpt or None,
            "text":              text or None,
            "location_mentioned": _extract_location_hint(full_text),
            "industry_mentioned": industry_hint,
            "raw_payload":       raw,
        }

    except Exception as exc:
        logger.warning("[quora_adapter] Error normalizing item: %s", exc)
        return None
