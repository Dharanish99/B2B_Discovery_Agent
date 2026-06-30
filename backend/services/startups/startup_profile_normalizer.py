"""
Startup Profile Normalizer (Phase 17).

Provides normalization utilities specific to startup fields.
Used by all startup adapters (tracxn_adapter, startup_india_adapter,
apify_tracxn_actor_adapter) to produce clean, consistent values.

These functions extend the base raw_lead_normalizer utilities with
startup-specific rules.
"""

from __future__ import annotations

import re
from typing import Optional


# ── Stage normalization ───────────────────────────────────────────────────────

_STAGE_MAP: dict[str, str] = {
    "pre-seed":     "Pre-Seed",
    "preseed":      "Pre-Seed",
    "seed":         "Seed",
    "pre series a": "Pre-Series A",
    "pre-series a": "Pre-Series A",
    "series a":     "Series A",
    "series-a":     "Series A",
    "seriesa":      "Series A",
    "series b":     "Series B",
    "series-b":     "Series B",
    "series c":     "Series C",
    "series-c":     "Series C",
    "series d":     "Series D",
    "growth":       "Growth",
    "late stage":   "Late Stage",
    "ipo":          "IPO",
    "bootstrapped": "Bootstrapped",
    "self-funded":  "Self-Funded",
    "stealth":      "Stealth",
    "acquired":     "Acquired",
    "shut down":    "Shut Down",
}


def normalize_startup_stage(value: Optional[str]) -> Optional[str]:
    """Normalize funding stage to canonical form."""
    if not value:
        return None
    cleaned = str(value).strip().lower()
    return _STAGE_MAP.get(cleaned, str(value).strip().title() if value.strip() else None)


# ── Funding status normalization ──────────────────────────────────────────────

def normalize_funding_status(value: Optional[str]) -> Optional[str]:
    """Normalize funding status field."""
    if not value:
        return None
    cleaned = str(value).strip().lower()
    if "bootstrap" in cleaned or "self" in cleaned:
        return "Bootstrapped"
    if "funded" in cleaned or "raised" in cleaned or "backed" in cleaned:
        return "Funded"
    return str(value).strip().title() if value.strip() else None


# ── Total funding normalization ───────────────────────────────────────────────

_FUNDING_RE = re.compile(r"[\$₹€£]?\s*[\d.,]+\s*[KkMmBbCcLl]?", re.IGNORECASE)


def normalize_total_funding(value: Optional[str]) -> Optional[str]:
    """Return a clean funding string if it looks like a monetary amount."""
    if not value:
        return None
    s = str(value).strip()
    if _FUNDING_RE.match(s):
        return s
    # Reject non-monetary strings
    return s if any(c.isdigit() for c in s) else None


# ── Founded year normalization ────────────────────────────────────────────────

_YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-2]\d)\b")


def normalize_founded_year(value) -> Optional[int]:
    """Extract a valid 4-digit founding year (1950–2029)."""
    if value is None:
        return None
    s = str(value).strip()
    m = _YEAR_RE.search(s)
    if m:
        return int(m.group(1))
    return None


# ── Employee range normalization ──────────────────────────────────────────────

_EMPLOYEE_RANGES = ["1-10", "11-50", "51-100", "101-250", "251-500", "501-1000", "1000+"]


def normalize_employee_range(value) -> Optional[str]:
    """Normalize employee count into a range string."""
    if not value:
        return None
    s = str(value).strip()
    # Already a range string
    if "-" in s or "+" in s:
        return s
    # Numeric value → map to range
    try:
        n = int(re.sub(r"[^\d]", "", s))
        if n <= 10:    return "1-10"
        if n <= 50:    return "11-50"
        if n <= 100:   return "51-100"
        if n <= 250:   return "101-250"
        if n <= 500:   return "251-500"
        if n <= 1000:  return "501-1000"
        return "1000+"
    except (ValueError, TypeError):
        return s if s else None


# ── Sector / industry normalization ──────────────────────────────────────────

def normalize_sector(value) -> Optional[str]:
    """Normalize sector/industry to title case stripped string."""
    if isinstance(value, list):
        # Take first meaningful entry
        for v in value:
            result = normalize_sector(v)
            if result:
                return result
        return None
    if not value:
        return None
    s = str(value).strip()
    return s.title() if s else None


# ── List field normalization ──────────────────────────────────────────────────

def normalize_string_list(value) -> list[str]:
    """
    Normalize a value that should be a list of strings.
    Handles string, list[str], list[dict], and None.
    Returns clean, non-empty strings.
    """
    if value is None:
        return []
    if isinstance(value, str):
        s = value.strip()
        return [s] if s else []
    if isinstance(value, list):
        result = []
        for item in value:
            if isinstance(item, str):
                s = item.strip()
                if s:
                    result.append(s)
            elif isinstance(item, dict):
                # Extract name from dict (common in Tracxn/Crunchbase responses)
                for key in ("name", "fullName", "full_name", "displayName"):
                    s = item.get(key, "")
                    if s and str(s).strip():
                        result.append(str(s).strip())
                        break
        return result
    return []


# ── CIN normalization ─────────────────────────────────────────────────────────

_CIN_RE = re.compile(r"^[ULu]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}$", re.IGNORECASE)


def normalize_cin(value: Optional[str]) -> Optional[str]:
    """Validate and normalize Company Identification Number (CIN)."""
    if not value:
        return None
    s = re.sub(r"\s+", "", str(value)).upper()
    return s if _CIN_RE.match(s) else None


# ── DPIIT recognition normalization ─────────────────────────────────────────

def normalize_dpiit_recognized(value) -> Optional[bool]:
    """
    Normalize dpiit_recognized to True/False/None.
    Returns None if the value is ambiguous or missing.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("true", "yes", "1", "recognized", "approved", "registered"):
        return True
    if s in ("false", "no", "0", "not recognized", "not approved"):
        return False
    # Has a recognition number → treat as recognized
    if re.search(r"dipp|dpiit|startup\s*india", s, re.IGNORECASE):
        return True
    return None
