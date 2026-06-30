"""
AI Match Reason Generator (AI-005).

Generates a 2–3 sentence, factual, source-grounded match reason for each
qualified lead. Uses the provider-agnostic AI service (AI-001).

Rules:
  - Not Relevant leads (score < 50) receive a static fallback immediately.
    No AI call is made for these leads (saves cost + avoids hallucinations).
  - All other leads (score >= 50) trigger an AI completion via the reasoning model.
  - On any AI failure the fallback string is returned — never raises.
  - Model is loaded from config (task="match_reason" → AI_MODEL_REASONING).
  - No model name is hardcoded here.

Usage:
    from agents.match_reason_generator import generate_match_reason
    reason = generate_match_reason(lead, profile, factor_breakdown, score, label)
"""

import asyncio
import logging
from typing import Optional

# Phase 25: Define NOT_RELEVANT as a local constant rather than importing it
# from services.scoring.label_assigner. Importing from services.scoring triggers
# services/scoring/__init__.py which imports scoring_pipeline which imports
# this module (match_reason_generator) — causing a circular import.
# The constant value is 'not_relevant' per label_assigner.NOT_RELEVANT.
_NOT_RELEVANT_LABEL = "not_relevant"

logger = logging.getLogger(__name__)

# ── Static fallback strings ───────────────────────────────────────────────────

_FALLBACK_NOT_RELEVANT = (
    "This lead does not closely match your target profile based on location, "
    "industry, and service fit criteria."
)

_FALLBACK_AI_ERROR = (
    "This lead was scored based on location, industry, and contact availability "
    "factors. Review the source URL for more details."
)

# Max characters for match reason stored in DB
_MAX_REASON_CHARS = 500

# ── Prompt builder ────────────────────────────────────────────────────────────

def _build_prompt(
    lead: dict,
    profile: dict,
    factor_breakdown: dict,
    score: int,
    label: str,
) -> str:
    """Build the structured match reason prompt."""

    # Extract profile fields — handle both ai_profile_json and raw field layout
    prof = profile.get("ai_profile_json") or profile

    services       = ", ".join(prof.get("services_offered") or prof.get("services") or []) or "not specified"
    customers      = ", ".join(prof.get("target_customer_types") or prof.get("target_client_types") or []) or "not specified"
    target_loc     = prof.get("target_location") or profile.get("target_location") or "not specified"
    target_ind     = ", ".join(prof.get("target_industries") or []) or "not specified"

    biz_name       = lead.get("business_name") or "Unknown"
    category       = lead.get("category") or "not specified"
    lead_location  = lead.get("location") or lead.get("address") or "not specified"
    has_website    = "Yes" if (lead.get("website") or "").strip() else "No"
    has_phone      = "Yes" if (lead.get("phone") or "").strip() else "No"
    has_email      = "Yes" if (lead.get("email") or "").strip() else "No"
    description    = (lead.get("description") or lead.get("enriched_description") or "Not available")[:300]

    # Build factor summary — only show factors with positive contribution
    fired_factors = [
        f"  - {name.replace('_', ' ').title()}: {contribution:.1f}/{_get_weight(name)}"
        for name, contribution in factor_breakdown.items()
        if contribution > 0
    ]
    factors_text = "\n".join(fired_factors) if fired_factors else "  - No strong factor matches."

    return f"""\
You are a B2B lead analysis assistant.
Given the following information, write a 2–3 sentence explanation of why this business is a relevant (or partially relevant) lead for the user.

User's Business:
- Services: {services}
- Target Customers: {customers}
- Target Location: {target_loc}
- Target Industries: {target_ind}

Lead:
- Business Name: {biz_name}
- Category: {category}
- Location: {lead_location}
- Website Available: {has_website}
- Phone Available: {has_phone}
- Email Available: {has_email}
- Description: {description}

Score Factors That Fired Positively:
{factors_text}

FitScore: {score}/100
Label: {label}

Rules:
- Do not invent phone numbers, emails, or private information.
- Do not claim facts not present in the lead data.
- Reference the specific factors that made this lead relevant.
- Keep the explanation under 3 sentences.
- Write in plain English suitable for a sales team.
- Return only the explanation text. No bullet points. No JSON. No preamble."""


def _get_weight(factor_name: str) -> int:
    """Return the weight for a given factor name (avoids circular import)."""
    weights = {
        "location_match": 20, "industry_match": 20, "service_need_match": 20,
        "contact_availability": 15, "source_confidence": 10,
        "website_presence": 5, "business_size_fit": 5, "keyword_relevance": 5,
    }
    return weights.get(factor_name, 0)


def _build_not_relevant_reason(lead: dict, factor_breakdown: dict) -> str:
    """
    Build a lead-specific, factor-driven explanation for Not Relevant leads.

    No AI call is made. The reason is generated deterministically from the
    factor_breakdown scores, lead category, and location. Each lead gets
    a different reason based on which factors scored 0 and which scored positively.

    Phase 25: replaces the single static fallback that was identical for all
    Not Relevant leads.
    """
    fb = factor_breakdown or {}
    location_score  = fb.get("location_match", 0)
    industry_score  = fb.get("industry_match", 0)
    service_score   = fb.get("service_need_match", 0)
    contact_score   = fb.get("contact_availability", 0)
    keyword_score   = fb.get("keyword_relevance", 0)

    category    = (lead.get("category") or "").strip()
    lead_loc    = (lead.get("location") or lead.get("address") or "").strip()
    has_contact = contact_score > 0

    # Pattern 1: Location is wrong (most definitive disqualifier)
    if location_score == 0 and lead_loc:
        return (
            f"This lead ({lead_loc}) does not appear to be in your target location, "
            "which is the primary reason it was deprioritized. "
            "If you operate nationwide, consider adjusting your target location settings."
        )

    # Pattern 2: Location OK but both industry and service need are 0
    if location_score > 0 and industry_score == 0 and service_score == 0:
        cat_part = f" ({category})" if category else ""
        return (
            f"This lead{cat_part} is in the target area but its business category "
            "does not closely match your target buyer industries or the services/tools "
            "you offer. It may be outside your ideal client profile."
        )

    # Pattern 3: Industry matches but service need doesn't
    if industry_score > 0 and service_score == 0:
        return (
            "This lead is in a relevant industry sector, but there is limited evidence "
            "it needs the specific services or software you offer. "
            "It may benefit from further research before outreach."
        )

    # Pattern 4: Service need matches but industry doesn't
    if service_score > 0 and industry_score == 0:
        return (
            "This lead shows some overlap with your service area, but its business category "
            "does not strongly align with your target industries. "
            "Consider it a lower-priority prospect."
        )

    # Pattern 5: Low/no contact information
    if not has_contact and location_score > 0:
        return (
            "This lead is in the target area and may be relevant, but contact details "
            "(phone/email) are not available, limiting immediate outreach options. "
            "Consider finding contact information before reaching out."
        )

    # Pattern 6: Keyword signals present but overall score too low
    if keyword_score > 0:
        return (
            "This lead has partial relevance based on keyword signals, but other factors "
            "such as industry match or service fit are insufficient for a higher score. "
            "It may be worth monitoring but is not an immediate priority."
        )

    # Generic fallback (only if none of the above patterns apply)
    return _FALLBACK_NOT_RELEVANT


# ── AI caller (sync wrapper) ──────────────────────────────────────────────────

def _call_ai_sync(prompt: str) -> str:
    """Synchronous wrapper around async AI service. Works in RQ worker context."""
    from services.ai_service import get_ai_service

    ai = get_ai_service()

    async def _inner() -> str:
        # response_format="" so Ollama does NOT enforce JSON mode for plain text
        return await ai.complete(
            prompt=prompt,
            task="match_reason",
            response_format="",   # plain text, not JSON
        )

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("closed")
        return loop.run_until_complete(_inner())
    except RuntimeError:
        return asyncio.run(_inner())


# ── Output validation ─────────────────────────────────────────────────────────

def _clean_output(raw: str) -> str:
    """
    Strip whitespace and truncate to _MAX_REASON_CHARS.
    Returns the fallback if the result is empty.
    """
    cleaned = raw.strip()
    # Remove any accidental JSON wrapper (model sometimes wraps despite instructions)
    if cleaned.startswith("{") and cleaned.endswith("}"):
        cleaned = _FALLBACK_AI_ERROR
    if not cleaned:
        return _FALLBACK_AI_ERROR
    if len(cleaned) > _MAX_REASON_CHARS:
        cleaned = cleaned[:_MAX_REASON_CHARS].rsplit(" ", 1)[0] + "…"
    return cleaned


# ── Public interface ──────────────────────────────────────────────────────────

def generate_match_reason(
    lead: dict,
    business_profile: dict,
    factor_breakdown: dict,
    score: int,
    label: str,
) -> str:
    """
    Generate a match reason for the given lead.

    Args:
        lead:             Qualified lead dict.
        business_profile: Business profile dict.
        factor_breakdown: Factor name → weighted contribution dict from calculator.
        score:            FitScore integer 0–100.
        label:            Label tier string (e.g. "Hot Lead").

    Returns:
        A non-empty string. Never raises.
    """
    # Not Relevant: skip AI call, but generate lead-specific reason from factor_breakdown
    if label == _NOT_RELEVANT_LABEL:
        logger.debug(
            "[match_reason] Skipping AI (not_relevant): lead=%s score=%d",
            lead.get("id", "?"), score,
        )
        return _build_not_relevant_reason(lead, factor_breakdown)

    # Build prompt and call AI
    try:
        prompt = _build_prompt(lead, business_profile, factor_breakdown, score, label)
        raw    = _call_ai_sync(prompt)
        reason = _clean_output(raw)
        logger.debug(
            "[match_reason] Generated: lead=%s name=%r score=%d label=%s reason_len=%d",
            lead.get("id", "?"), lead.get("business_name", "?"), score, label, len(reason),
        )
        return reason

    except Exception as exc:
        logger.warning(
            "[match_reason] AI call FAILED: lead=%s name=%r score=%d error=%s — using fallback",
            lead.get("id", "?"), lead.get("business_name", "?"), score, exc,
        )
        return _FALLBACK_AI_ERROR
