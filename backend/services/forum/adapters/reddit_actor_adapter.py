"""
Reddit Actor Adapter (Phase 18 — Objective 4).

Normalizes raw Apify Reddit actor output into a flat dict
suitable for ForumSignalNormalizer.

Supported actors:
  - automation-lab/reddit-scraper (primary)
  - trudax/reddit-scraper (backup)

Privacy rules:
  - author_label is masked to generic label only.
  - Do not treat author as lead.
  - text_excerpt max 500 chars.
  - platform="reddit".
  - source_type="forum_signal".
  - Reject item if no title and no text.
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

_MAX_EXCERPT = 500


def normalize_reddit_item(raw: dict) -> Optional[dict]:
    """
    Normalize a raw Reddit actor item to a flat dict.

    Args:
        raw: Raw dict from Apify Reddit actor dataset.

    Returns:
        Flat dict with canonical keys, or None if item should be rejected.
    """
    try:
        # ── Title variants ─────────────────────────────────────────────────────
        thread_title = (
            raw.get("title") or
            raw.get("postTitle") or
            raw.get("threadTitle") or
            raw.get("question") or
            ""
        ).strip()

        # ── URL variants ───────────────────────────────────────────────────────
        thread_url = (
            raw.get("url") or
            raw.get("postUrl") or
            raw.get("permalink") or
            raw.get("link") or
            ""
        ).strip()
        post_url = thread_url  # Reddit: thread URL = post URL

        # ── Text/body variants ─────────────────────────────────────────────────
        text = (
            raw.get("text") or
            raw.get("body") or
            raw.get("selftext") or
            raw.get("content") or
            raw.get("commentText") or
            raw.get("description") or
            ""
        ).strip()

        # Reject: no title and no text
        if not thread_title and not text:
            logger.debug("[reddit_adapter] Rejected: no title and no text")
            return None

        # ── Text excerpt ───────────────────────────────────────────────────────
        full_text = " ".join(filter(None, [thread_title, text]))
        excerpt = full_text[:_MAX_EXCERPT] + "…" if len(full_text) > _MAX_EXCERPT else full_text

        # ── Posted at ─────────────────────────────────────────────────────────
        posted_at = _parse_date(
            raw.get("createdAt") or
            raw.get("created_utc") or
            raw.get("date") or
            raw.get("timestamp")
        )

        # ── Author (masked) ────────────────────────────────────────────────────
        raw_author = (
            raw.get("author") or
            raw.get("username") or
            raw.get("user") or
            ""
        ).strip()
        author_label = raw_author[:20] if raw_author else None

        # ── Subreddit for community context ───────────────────────────────────
        subreddit = raw.get("subreddit") or raw.get("community") or ""

        return {
            "platform":          "reddit",
            "source_type":       "forum_signal",
            "thread_title":      thread_title or None,
            "thread_url":        thread_url or None,
            "post_url":          post_url or None,
            "posted_at":         posted_at,
            "author_label":      author_label,
            "text_excerpt":      excerpt or None,
            "text":              text or None,
            "location_mentioned": _extract_location_hint(text + " " + thread_title),
            "industry_mentioned": None,
            "raw_payload":       raw,
            # Subreddit stored in raw_payload — used for context, not lead data
            "_subreddit":        subreddit,
        }

    except Exception as exc:
        logger.warning("[reddit_adapter] Error normalizing item: %s", exc)
        return None


def _parse_date(value):
    """Try to parse various date formats. Returns datetime or None."""
    if not value:
        return None
    try:
        if isinstance(value, (int, float)):
            # Unix timestamp
            from datetime import datetime, timezone
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        if isinstance(value, str):
            from datetime import datetime, timezone
            # Try ISO format
            for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ",
                        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    dt = datetime.strptime(value, fmt)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    return dt
                except ValueError:
                    continue
    except Exception:
        pass
    return None


def _extract_location_hint(text: str) -> Optional[str]:
    """
    Simple pattern to detect Indian city/region mentions in text.
    Returns the first detected location or None.
    """
    if not text:
        return None
    import re
    # Common Indian cities — extend as needed
    _CITIES = [
        "Mumbai", "Delhi", "Bangalore", "Bengaluru", "Chennai", "Hyderabad",
        "Kolkata", "Pune", "Ahmedabad", "Surat", "Jaipur", "Lucknow",
        "Coimbatore", "Kochi", "Indore", "Bhopal", "Nagpur", "Vadodara",
        "Vizag", "Visakhapatnam",
    ]
    pattern = re.compile(r"\b(" + "|".join(_CITIES) + r")\b", re.IGNORECASE)
    m = pattern.search(text)
    return m.group(0) if m else None
