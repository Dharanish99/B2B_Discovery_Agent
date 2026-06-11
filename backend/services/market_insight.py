"""
AI Market Insight Generator (AI-006).

Produces a short, location-specific market insight for the user's target segment.
Uses the same AI service interface as the business profiler — no direct
provider calls anywhere in this module.
"""

import logging

from schemas.business_profile import AIProfileOutput
from services.ai_service import get_ai_service

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a B2B market analyst specialising in Indian local business markets.
Provide a short, specific market insight — not generic advice.
Be specific to the location, industry, and business type mentioned.
Respond with ONLY valid JSON, no markdown, no preamble."""


async def generate_market_insight(ai_profile: AIProfileOutput) -> str:
    """
    Generate a 2-3 sentence market insight for the given AI business profile.

    Args:
        ai_profile: The validated AI-generated business profile.

    Returns:
        A non-empty market insight string, or empty string if parsing fails.
    """
    ai = get_ai_service()

    prompt = f"""Business Type: {ai_profile.business_type}
Services: {", ".join(ai_profile.services_offered)}
Target Customers: {", ".join(ai_profile.target_customer_types)}
Target Industries: {", ".join(ai_profile.target_industries)}
Target Location: {ai_profile.target_location}

Write a 2-3 sentence market insight explaining the opportunity or challenge for this
type of business in the specified location and segment. Be specific — avoid generic advice
like "there is high demand" without mentioning why.

Return ONLY this JSON:
{{"market_insight": "your insight here"}}"""

    try:
        raw = await ai.complete(prompt, task="market_insight", system_prompt=_SYSTEM_PROMPT)
        parsed = ai.parse_json_response(raw)
        insight: str = parsed.get("market_insight", "")
        logger.info("Market insight generated, length=%d chars", len(insight))
        return insight
    except Exception as exc:
        logger.warning("Market insight generation failed (non-fatal): %s", exc)
        return ""
