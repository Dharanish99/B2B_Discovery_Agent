"""
Website Quality Analyser (Phase 6 — Objective 2).

Entirely rule-based — ZERO AI inference. Inspects homepage HTML structure
and produces a WebsiteQualitySignal with a composite quality_score (0–100).

Quality score → Phase 8 FitScore mapping (documented for Phase 8 agent):
  ┌──────────────┬──────────────────────────────┐
  │ Quality Score│ Phase 8 Website Signal Points │
  ├──────────────┼──────────────────────────────┤
  │  70 – 100    │ 5 points (full weight)        │
  │  40 – 69     │ 3 points                      │
  │   1 – 39     │ 1 point                       │
  │      0       │ 0 points (no website/failed)  │
  └──────────────┴──────────────────────────────┘

Score breakdown (weights sum to 100):
  has_phone_visible       → 20 pts  (strongest B2B contact signal)
  has_ssl                 → 15 pts  (trust/security)
  has_contact_page        → 15 pts  (accessibility)
  has_email_visible       → 10 pts
  has_address_visible     → 10 pts
  appears_mobile_friendly → 10 pts
  has_social_links        →  10 pts
  has_about_page          →   5 pts
  has_meta_description    →   5 pts
  page_load_success       →   0 pts (prerequisite, not a quality indicator)
"""

import re
from typing import Optional

from bs4 import BeautifulSoup

from schemas.enrichment_schemas import MultiPageResult, WebsiteQualitySignal

# ── Regex patterns ────────────────────────────────────────────────────────────
# Indian mobile: 6-9 followed by 9 digits; landline: 0xx-xxxxxxx patterns
PHONE_PATTERN = re.compile(
    r"(\+91[\s\-]?)?[6-9]\d{9}"        # Indian mobile
    r"|(\+91[\s\-]?)?\d{10}"            # 10-digit any
    r"|\d{3,5}[\s\-]\d{3,4}[\s\-]\d{4}"  # Formatted
    r"|0\d{2,4}[\s\-]\d{6,8}"           # STD code + number
)

EMAIL_PATTERN = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

# Address signals — at least 2 terms must be present to count
ADDRESS_SIGNALS = [
    "street", "road", "nagar", "colony", "district", "pincode",
    "pin code", "pin-code", "tamil nadu", "coimbatore", "chennai",
    "bangalore", "bengaluru", "mumbai", "india", "th floor",
    "floor", "phase", "sector", "layout", "main road",
]


def analyse_website_quality(
    root_url: str,
    raw_html: Optional[str],
    multi_page_result: MultiPageResult,
) -> WebsiteQualitySignal:
    """
    Inspect homepage HTML and return a rule-based WebsiteQualitySignal.

    Args:
        root_url:          The business website root URL.
        raw_html:          Raw homepage HTML string. May be None if fetch failed.
        multi_page_result: The MultiPageResult from the fetcher (provides
                           contact/about discovery results and social links).

    Returns:
        WebsiteQualitySignal with quality_score 0–100.
        If raw_html is None, returns page_load_success=False, score=0.
    """
    if not raw_html:
        return WebsiteQualitySignal(page_load_success=False, quality_score=0)

    try:
        soup = BeautifulSoup(raw_html, "lxml")
    except Exception:
        return WebsiteQualitySignal(page_load_success=False, quality_score=0)

    full_text = soup.get_text(separator=" ", strip=True).lower()

    signals: dict = {}

    # ── SSL ────────────────────────────────────────────────────────────────────
    signals["has_ssl"] = bool(root_url.startswith("https://"))

    # ── Phone visible ──────────────────────────────────────────────────────────
    signals["has_phone_visible"] = bool(PHONE_PATTERN.search(full_text))

    # ── Email visible ──────────────────────────────────────────────────────────
    signals["has_email_visible"] = bool(EMAIL_PATTERN.search(full_text))

    # ── Address signal (≥2 terms) ──────────────────────────────────────────────
    address_hits = sum(1 for term in ADDRESS_SIGNALS if term in full_text)
    signals["has_address_visible"] = address_hits >= 2

    # ── Contact page (from multi-page result) ──────────────────────────────────
    signals["has_contact_page"] = multi_page_result.contact_page_found

    # ── About page (from multi-page result) ───────────────────────────────────
    signals["has_about_page"] = multi_page_result.about_page_found

    # ── Social links (from multi-page result) ─────────────────────────────────
    social = multi_page_result.social_links
    signals["has_social_links"] = bool(
        social and any(v for v in social.model_dump().values() if v)
    )

    # ── Mobile-friendly (viewport meta tag) ───────────────────────────────────
    viewport = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
    signals["appears_mobile_friendly"] = viewport is not None

    # ── Meta description ───────────────────────────────────────────────────────
    meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    signals["has_meta_description"] = bool(
        meta_desc and meta_desc.get("content", "").strip()
    )

    # ── Page load succeeded ────────────────────────────────────────────────────
    signals["page_load_success"] = True

    # ── Composite quality score ────────────────────────────────────────────────
    score = 0
    score += 20 if signals["has_phone_visible"]       else 0
    score += 15 if signals["has_ssl"]                 else 0
    score += 15 if signals["has_contact_page"]        else 0
    score += 10 if signals["has_email_visible"]       else 0
    score += 10 if signals["has_address_visible"]     else 0
    score += 10 if signals["appears_mobile_friendly"] else 0
    score += 10 if signals["has_social_links"]        else 0
    score +=  5 if signals["has_about_page"]          else 0
    score +=  5 if signals["has_meta_description"]    else 0
    # page_load_success = 0 pts (prerequisite, not a quality indicator)

    return WebsiteQualitySignal(**signals, quality_score=score)
