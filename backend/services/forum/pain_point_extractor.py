"""
Pain Point Extractor (Phase 18 — Objective 10).

Rule-based extraction of pain points, keywords, urgency, and sentiment
from forum post text. No AI required.

Returns:
    {
        "pain_point": str | None,
        "extracted_keywords": list[str],
        "mentioned_companies": list[str],
        "urgency_label": "low" | "medium" | "high",
        "sentiment_label": "positive" | "neutral" | "negative" | "mixed",
    }

Privacy rules:
  - Never treats text authors as leads.
  - Does not extract personal names as companies.
  - Keyword extraction is topic-level only.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# ── Buying/demand signal phrases ──────────────────────────────────────────────
_DEMAND_PATTERNS = [
    r"\blooking for\b",
    r"\bneed\b",
    r"\bneeding\b",
    r"\bsearching for\b",
    r"\bany (?:good |great |decent )?(?:recommendations?|suggestions?)\b",
    r"\brecommend\b",
    r"\bany suggestions?\b",
    r"\bbest (?:\w+ )?for\b",
    r"\balternative to\b",
    r"\bstruggling with\b",
    r"\bproblem with\b",
    r"\bhow (?:do|can|should) I\b",
    r"\bwhere can I find\b",
    r"\bwhere to find\b",
    r"\blooking to hire\b",
    r"\blooking for a (?:vendor|supplier|agency|consultant|developer)\b",
    r"\bneed (?:a |an )?(?:vendor|supplier|agency|consultant|developer|partner)\b",
    r"\bwant to (?:find|hire|get)\b",
    r"\bsoftware for\b",
    r"\bCRM for\b",
    r"\btool for\b",
    r"\bplatform for\b",
    r"\bwebsite developer\b",
    r"\bmarketing agency\b",
    r"\bmanufacturer\b",
    r"\bdistributor\b",
    r"\bwholesale\b",
    r"\bsupplier\b",
    r"\bcontractor\b",
    r"\bconsultant\b",
]

# ── Urgency signal phrases ────────────────────────────────────────────────────
_URGENCY_HIGH = [
    r"\burgent(?:ly)?\b",
    r"\bimmediately\b",
    r"\basap\b",
    r"\bas soon as possible\b",
    r"\btoday\b",
    r"\bthis week\b",
    r"\bneed quickly\b",
    r"\bdeadline\b",
    r"\bemergency\b",
    r"\bright now\b",
    r"\bright away\b",
    r"\btime.sensitive\b",
]
_URGENCY_MEDIUM = [
    r"\bsoon\b",
    r"\bwithin (?:a )?(?:few )?(?:days?|weeks?|month)\b",
    r"\bplanning to\b",
    r"\bnext (?:month|quarter|year)\b",
]

# ── Sentiment patterns ────────────────────────────────────────────────────────
_POSITIVE_PATTERNS = [
    r"\bgreat\b", r"\bexcellent\b", r"\bamazing\b", r"\bwonderful\b",
    r"\bhappy\b", r"\bsatisfied\b", r"\blove\b", r"\bperfect\b",
    r"\brecommend\b", r"\bbest\b",
]
_NEGATIVE_PATTERNS = [
    r"\bterrible\b", r"\bawful\b", r"\bbad\b", r"\bworst\b", r"\bfail\b",
    r"\bfrustrat\b", r"\bdisappoint\b", r"\bproblem\b", r"\bissue\b",
    r"\bstrug\b", r"\bbroken\b", r"\buseless\b", r"\bscam\b",
]

# ── Business/company extraction: capitalized multi-word nouns ────────────────
# Matches "CompanyName Ltd", "XYZ Inc", "ABC Corp" — not personal names
_COMPANY_PATTERNS = [
    r"\b([A-Z][a-z]+ (?:Ltd|Inc|Corp|Pvt|Technologies|Solutions|Systems|Software|Services|Group|Digital))\b",
    r"\b([A-Z]{2,10})\b",  # Uppercase acronyms — filtered later
]

# ── Common stop-words for keyword extraction ──────────────────────────────────
_STOP_WORDS = frozenset({
    "the", "a", "an", "is", "in", "it", "of", "to", "for", "on", "at",
    "be", "by", "or", "as", "do", "we", "he", "she", "they", "our",
    "my", "was", "has", "had", "not", "but", "if", "with", "from",
    "this", "that", "are", "you", "me", "no", "so", "up", "out",
    "any", "all", "can", "how", "who", "what", "which", "been",
    "have", "will", "just", "use", "get", "new", "also", "very",
    "good", "more", "some", "than", "them", "then", "than", "into",
    "about", "would", "could", "want", "need", "like", "know",
})

# ── Domain-specific meaningful keywords ──────────────────────────────────────
_DOMAIN_KEYWORDS = frozenset({
    "crm", "erp", "saas", "api", "pos", "lms", "hrm", "cms",
    "website", "app", "mobile", "cloud", "ai", "automation",
    "clinic", "hospital", "dental", "pharmacy", "healthcare",
    "marketing", "seo", "branding", "advertising", "social media",
    "accounting", "invoicing", "billing", "payroll",
    "logistics", "shipping", "warehouse", "inventory",
    "manufacturer", "supplier", "distributor", "wholesale",
    "software", "developer", "agency", "consultant",
    "startup", "fintech", "edtech", "healthtech", "agritech",
    "ecommerce", "marketplace", "store",
})


def _compile_patterns(patterns: list[str]) -> re.Pattern:
    return re.compile("|".join(patterns), re.IGNORECASE)


_DEMAND_RE  = _compile_patterns(_DEMAND_PATTERNS)
_URGENT_HI  = _compile_patterns(_URGENCY_HIGH)
_URGENT_MED = _compile_patterns(_URGENCY_MEDIUM)
_POS_RE     = _compile_patterns(_POSITIVE_PATTERNS)
_NEG_RE     = _compile_patterns(_NEGATIVE_PATTERNS)


def extract_pain_point(
    text: str,
    business_profile: Optional[dict] = None,
) -> dict:
    """
    Extract pain point intelligence from forum post text.

    Args:
        text:             The forum post/comment text.
        business_profile: Optional profile dict for context matching.

    Returns:
        dict with keys:
          pain_point, extracted_keywords, mentioned_companies,
          urgency_label, sentiment_label.

    Never raises — returns empty result on error.
    """
    if not text or not text.strip():
        return _empty_result()

    try:
        text_clean = text.strip()
        text_lower = text_clean.lower()

        # ── Detect demand phrase ───────────────────────────────────────────────
        demand_match = _DEMAND_RE.search(text_clean)
        pain_point: Optional[str] = None
        if demand_match:
            # Extract a 120-char window around the match as the pain point
            start = max(0, demand_match.start() - 20)
            end   = min(len(text_clean), demand_match.end() + 100)
            snippet = text_clean[start:end].strip()
            # Clean up snippet
            snippet = re.sub(r"\s+", " ", snippet)
            pain_point = snippet[:200] if snippet else None

        # ── Urgency ────────────────────────────────────────────────────────────
        urgency: str = "low"
        if _URGENT_HI.search(text_lower):
            urgency = "high"
        elif _URGENT_MED.search(text_lower):
            urgency = "medium"

        # ── Sentiment ─────────────────────────────────────────────────────────
        pos_count = len(_POS_RE.findall(text_lower))
        neg_count = len(_NEG_RE.findall(text_lower))
        if pos_count > 0 and neg_count > 0:
            sentiment = "mixed"
        elif pos_count > neg_count:
            sentiment = "positive"
        elif neg_count > pos_count:
            sentiment = "negative"
        else:
            sentiment = "neutral"

        # ── Keyword extraction ────────────────────────────────────────────────
        # Extract 2-3 word technical/domain phrases
        words = re.findall(r"\b[a-z][a-z0-9]{2,}\b", text_lower)
        keywords = [
            w for w in words
            if w not in _STOP_WORDS and (w in _DOMAIN_KEYWORDS or len(w) > 5)
        ]

        # Add profile service terms that appear in text
        profile_terms: list[str] = []
        if business_profile:
            services = business_profile.get("services_offered") or []
            if isinstance(services, str):
                services = [services]
            for svc in services:
                svc_clean = svc.lower().strip()
                if len(svc_clean) > 3 and svc_clean in text_lower:
                    profile_terms.append(svc_clean)

        all_keywords = list(dict.fromkeys(profile_terms + keywords))[:10]

        # ── Company mentions ──────────────────────────────────────────────────
        # Only extract clearly labelled company names (Ltd, Inc, Corp, etc.)
        companies: list[str] = []
        company_re = re.compile(
            r"\b([A-Z][a-zA-Z0-9]+(?: [A-Z][a-zA-Z0-9]+)*"
            r"(?: (?:Ltd|Inc|Corp|Pvt|Technologies|Solutions|Systems|"
            r"Software|Services|Group|Digital|Analytics|Labs|Tech))\b)",
        )
        for m in company_re.finditer(text_clean):
            c = m.group(0).strip()
            if c and c not in companies:
                companies.append(c)
        companies = companies[:5]

        return {
            "pain_point":         pain_point,
            "extracted_keywords": all_keywords,
            "mentioned_companies": companies,
            "urgency_label":      urgency,
            "sentiment_label":    sentiment,
        }

    except Exception as exc:
        logger.error("[pain_point_extractor] Error: %s", exc)
        return _empty_result()


def _empty_result() -> dict:
    return {
        "pain_point":          None,
        "extracted_keywords":  [],
        "mentioned_companies": [],
        "urgency_label":       "low",
        "sentiment_label":     "neutral",
    }
