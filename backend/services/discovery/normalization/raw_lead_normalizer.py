"""
Raw Lead Normalizer (Phase 12 — Objective 10).

Provides pure normalization functions used by all actor adapters and
provider adapters. These functions are intentionally simple — they clean
and sanitize values without making business logic decisions.

Rules:
  - Empty string → None
  - None → None (pass-through)
  - Whitespace is stripped
  - Website gets https:// scheme if missing
  - Phone: remove obvious non-digit chars but preserve country codes
  - Do NOT over-normalize Indian phone numbers
  - business_name required for a lead to be valid
  - source_type required
  - raw_payload always preserved
"""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlparse


# ── Text normalization ─────────────────────────────────────────────────────────

def normalize_text(value: Optional[str]) -> Optional[str]:
    """Strip whitespace, convert empty string to None."""
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return None
    s = str(value).strip()
    return s if s else None


def normalize_business_name(value: Optional[str]) -> Optional[str]:
    """Normalize business name — strip, deduplicate spaces, title case if all-caps."""
    cleaned = normalize_text(value)
    if not cleaned:
        return None
    # Collapse multiple spaces
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    # Convert ALL CAPS to title case (but preserve mixed case)
    if cleaned == cleaned.upper() and len(cleaned) > 3:
        cleaned = cleaned.title()
    return cleaned


def normalize_location(value: Optional[str]) -> Optional[str]:
    """Normalize location string — strip, title case if all-caps."""
    cleaned = normalize_text(value)
    if not cleaned:
        return None
    if cleaned == cleaned.upper() and len(cleaned) > 2:
        cleaned = cleaned.title()
    return cleaned


# ── Phone normalization ───────────────────────────────────────────────────────

# Pattern: remove characters that are clearly noise (not digits, +, -, space, parens)
_PHONE_NOISE_RE = re.compile(r"[^\d+\-\s()]")

def normalize_phone(value: Optional[str]) -> Optional[str]:
    """
    Light-touch phone normalization.

    - Strips obvious noise chars
    - Preserves +91 country code
    - Does NOT reformat — Indian phone formats vary widely
    - Returns None for empty or very-short results
    """
    cleaned = normalize_text(value)
    if not cleaned:
        return None

    # Remove non-phone chars (keep digits, +, -, space, parens)
    cleaned = _PHONE_NOISE_RE.sub("", cleaned)
    cleaned = cleaned.strip()

    # Must have at least 7 digits to be a valid phone
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7:
        return None

    return cleaned if cleaned else None


# ── Email normalization ───────────────────────────────────────────────────────

def normalize_email(value: Optional[str]) -> Optional[str]:
    """Lowercase, strip, validate basic email pattern."""
    cleaned = normalize_text(value)
    if not cleaned:
        return None
    cleaned = cleaned.lower()
    # Basic email sanity check
    if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
        return None
    return cleaned


# ── Website normalization ─────────────────────────────────────────────────────

def normalize_website(value: Optional[str]) -> Optional[str]:
    """
    Normalize website URL.

    - Strips whitespace
    - Adds https:// if scheme missing
    - Returns None for empty, bare domain fragments, or clearly invalid URLs
    - Does NOT follow redirects or validate DNS
    """
    cleaned = normalize_text(value)
    if not cleaned:
        return None

    # Skip if it looks like a directory listing URL (justdial.com/xyz etc)
    # These are source_url, not the business's own website
    _DIRECTORY_DOMAINS = ("justdial.com", "indiamart.com", "sulekha.com", "yellowpages.in")
    for d in _DIRECTORY_DOMAINS:
        if d in cleaned.lower():
            return None

    # Add scheme if missing
    if not cleaned.startswith(("http://", "https://")):
        cleaned = "https://" + cleaned

    try:
        parsed = urlparse(cleaned)
        if not parsed.netloc or "." not in parsed.netloc:
            return None
        return cleaned
    except Exception:
        return None


# ── Payload cleaning ──────────────────────────────────────────────────────────

def clean_empty_values(payload: dict) -> dict:
    """
    Remove None and empty string values from a dict (non-recursive).
    Used to keep normalized_payload clean.
    """
    return {k: v for k, v in payload.items() if v is not None and v != ""}


# ── Validation ────────────────────────────────────────────────────────────────

def validate_raw_lead(lead: dict) -> tuple[bool, str]:
    """
    Validate that a lead dict has the minimum required fields.

    Returns (True, "") if valid, (False, reason) if invalid.
    """
    business_name = lead.get("business_name")
    if not business_name or not str(business_name).strip():
        return False, "missing business_name"

    source_type = lead.get("source_type")
    if not source_type:
        return False, "missing source_type"

    return True, ""
