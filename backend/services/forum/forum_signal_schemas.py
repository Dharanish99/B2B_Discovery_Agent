"""
Forum Signal Schemas (Phase 18).

Defines the canonical data structure for forum market signals.
Forum signals are NOT leads — they are market insight records stored
in the forum_signals table, never in qualified_leads.

Privacy rules:
  - author_label is optional and generic.
  - Never treat forum authors as sales leads.
  - Do not store personal profile URLs.
  - text_excerpt capped at 500 chars.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

# ── Allowed platform values ───────────────────────────────────────────────────
FORUM_PLATFORMS = frozenset({
    "reddit",
    "discourse",
    "quora",
    "tavily_forum",
    "unknown",
})

# ── Allowed sentiment values ──────────────────────────────────────────────────
SENTIMENT_LABELS = frozenset({"positive", "neutral", "negative", "mixed"})

# ── Allowed urgency values ────────────────────────────────────────────────────
URGENCY_LABELS = frozenset({"low", "medium", "high"})

# ── Text limits ───────────────────────────────────────────────────────────────
MAX_EXCERPT_CHARS = 500


@dataclass
class ForumSignalNormalized:
    """
    Canonical representation of a forum market signal.

    One instance represents one post/thread/question from a public forum.
    Used throughout Forum Intelligence V1.

    Forum signals MUST NOT be inserted into qualified_leads.
    """

    search_id:               str
    platform:                str           # reddit | discourse | quora | tavily_forum | unknown
    source_type:             str = "forum_signal"

    # ── Content fields ────────────────────────────────────────────────────────
    thread_title:            Optional[str] = None
    thread_url:              Optional[str] = None
    post_url:                Optional[str] = None
    posted_at:               Optional[datetime] = None

    # ── Privacy-safe author reference (generic label only, no profile URL) ────
    author_label:            Optional[str] = None

    # ── Extracted intelligence ────────────────────────────────────────────────
    location_mentioned:      Optional[str] = None
    industry_mentioned:      Optional[str] = None
    pain_point:              Optional[str] = None
    buying_intent_score:     int = 0       # 0-100; NOT fit_score
    sentiment_label:         Optional[str] = None   # positive|neutral|negative|mixed
    urgency_label:           Optional[str] = None   # low|medium|high
    extracted_keywords:      list[str] = field(default_factory=list)
    mentioned_companies:     list[str] = field(default_factory=list)
    suggested_search_queries: list[str] = field(default_factory=list)

    # ── Storage fields ────────────────────────────────────────────────────────
    raw_payload:             dict = field(default_factory=dict)
    text_excerpt:            Optional[str] = None   # max 500 chars
    confidence_level:        int = 0       # 0-100 data quality

    def to_db_row(self) -> dict:
        """Serialize to a dict suitable for Supabase insert."""
        return {
            "search_id":               self.search_id,
            "platform":                self.platform,
            "source_type":             self.source_type,
            "thread_title":            self.thread_title,
            "thread_url":              self.thread_url,
            "post_url":                self.post_url,
            "posted_at":               self.posted_at.isoformat() if self.posted_at else None,
            "author_label":            self.author_label,
            "location_mentioned":      self.location_mentioned,
            "industry_mentioned":      self.industry_mentioned,
            "pain_point":              self.pain_point,
            "buying_intent_score":     self.buying_intent_score,
            "sentiment_label":         self.sentiment_label,
            "urgency_label":           self.urgency_label,
            "extracted_keywords":      self.extracted_keywords,
            "mentioned_companies":     self.mentioned_companies,
            "suggested_search_queries": self.suggested_search_queries,
            "raw_payload":             self.raw_payload,
            "text_excerpt":            self.text_excerpt,
            "confidence_level":        self.confidence_level,
        }


def _normalize_text_excerpt(text: Optional[str]) -> Optional[str]:
    """Truncate text to MAX_EXCERPT_CHARS. Returns None unchanged."""
    if not text:
        return None
    text = text.strip()
    if len(text) > MAX_EXCERPT_CHARS:
        return text[:MAX_EXCERPT_CHARS] + "…"
    return text


def _normalize_platform(platform: str) -> str:
    """Normalize platform string to allowed values."""
    p = (platform or "").lower().strip()
    return p if p in FORUM_PLATFORMS else "unknown"


def _normalize_buying_intent_score(score: int) -> int:
    """Clamp score to 0-100."""
    return max(0, min(100, int(score)))
