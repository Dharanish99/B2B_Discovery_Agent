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

from services.scoring.label_assigner import NOT_RELEVANT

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
    # Not Relevant: skip AI call entirely
    if label == NOT_RELEVANT:
        logger.debug(
            "[match_reason] Skipping AI (not_relevant): lead=%s score=%d",
            lead.get("id", "?"), score,
        )
        return _FALLBACK_NOT_RELEVANT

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
