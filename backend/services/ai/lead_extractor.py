"""
AI Lead Extractor (AI-004).

Converts a content bundle for one business candidate into a validated
AIExtractedFields object using the provider-agnostic AI service (AI-001).

Key constraints enforced at the SCHEMA level (not just prompt level):
  - AIExtractedFields has NO phone field — phone can never come from AI (AC-3)
  - AIExtractedFields has NO email field — same reason
  - Invalid AI output → fallback to source-based fields — never crashes

Called once per candidate from the discovery engine.
"""

import asyncio
import json
import logging
import time
from typing import Optional

from pydantic import BaseModel

from schemas.raw_lead_schemas import AIExtractedFields, ConfidenceLevel

logger = logging.getLogger(__name__)

_EXTRACTION_DELAY_SECONDS = 0.5  # Respect AI provider rate limits between calls

_SYSTEM_PROMPT = """\
You are a B2B lead data extractor for Indian businesses.
Your job is to extract structured business information from the provided content.

STRICT RULES:
1. Return ONLY a valid JSON object. No explanation, no preamble, no markdown.
2. NEVER invent phone numbers or email addresses. If not found in the content, set them to null.
3. Phone numbers must appear verbatim in the provided content to be included.
4. Email addresses must appear verbatim in the provided content to be included.
5. If unsure about a field, return null — do not guess.
6. business_name and category are the most important fields.

JSON schema to follow exactly:
{
  "business_name": string or null,
  "category": string or null,
  "description": string (max 150 chars) or null,
  "location": string (city/area name) or null,
  "address": string or null,
  "confidence": "high" | "medium" | "low"
}

Confidence guide:
- "high": business name, category, and location are clearly confirmed by the content
- "medium": business name and one other field are confirmed
- "low": only partial information available\
"""


class LeadExtractionInput(BaseModel):
    """Input bundle passed to the AI extractor for one candidate."""
    source_name: Optional[str] = None
    source_address: Optional[str] = None
    source_website: Optional[str] = None
    website_content: Optional[str] = None
    search_query: str
    target_location: str


def _build_user_prompt(inp: LeadExtractionInput) -> str:
    return f"""Extract business information from the following data.

Business name (from source): {inp.source_name or "Unknown"}
Address (from source): {inp.source_address or "Not provided"}
Website (from source): {inp.source_website or "Not provided"}
Search query that found this: {inp.search_query}
Target location: {inp.target_location}

Website content:
{inp.website_content or "No website content available."}

Return only the JSON object."""


def _validate_extraction_output(raw: str, inp: LeadExtractionInput) -> AIExtractedFields:
    """
    Parse and validate AI output.
    Returns AIExtractedFields. Falls back to source-derived fields on any error.
    Phone and email are architecturally excluded from AIExtractedFields.
    """
    try:
        cleaned = raw.strip()
        # Strip markdown fences if present
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            if lines[-1].strip() in ("```", "```json"):
                lines = lines[1:-1]
            else:
                lines = lines[1:]
            cleaned = "\n".join(lines).strip()
        # Handle ```json prefix without newline
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:].strip().rstrip("```").strip()

        parsed = json.loads(cleaned)

        if not isinstance(parsed, dict):
            raise ValueError(f"Expected dict, got {type(parsed).__name__}")

        # Resolve confidence — default LOW for unknown values
        confidence_raw = str(parsed.get("confidence", "low")).lower()
        confidence = (
            ConfidenceLevel(confidence_raw)
            if confidence_raw in ("high", "medium", "low")
            else ConfidenceLevel.LOW
        )

        # Enforce max description length
        desc = parsed.get("description")
        if desc and len(desc) > 150:
            desc = desc[:150]

        return AIExtractedFields(
            business_name=parsed.get("business_name"),
            category=parsed.get("category"),
            description=desc,
            location=parsed.get("location"),
            address=parsed.get("address"),
            confidence=confidence,
            # NOTE: phone and email intentionally absent from AIExtractedFields
        )

    except Exception as exc:
        logger.warning("[lead_extractor] Output invalid (%s) — using fallback", exc)
        return AIExtractedFields(
            business_name=inp.source_name,
            location=inp.target_location,
            confidence=ConfidenceLevel.LOW,
        )


def _call_ai_sync(prompt: str) -> str:
    """
    Synchronous wrapper around the async AI service.
    Uses task='lead_extraction' which maps to AI_MODEL_LEAD_EXTRACTION in settings.
    Works in the RQ worker (no running event loop) and in tests.
    """
    from services.ai_service import get_ai_service

    ai = get_ai_service()

    async def _inner():
        return await ai.complete(
            prompt,
            task="lead_extraction",
            system_prompt=_SYSTEM_PROMPT,
        )

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("loop closed")
        return loop.run_until_complete(_inner())
    except RuntimeError:
        return asyncio.run(_inner())


def extract(inp: LeadExtractionInput) -> AIExtractedFields:
    """
    Extract structured fields from a lead content bundle.

    Args:
        inp: The content bundle for one candidate.

    Returns:
        AIExtractedFields. Never raises — fallback used on any AI failure.
    """
    try:
        prompt = _build_user_prompt(inp)
        raw = _call_ai_sync(prompt)
        result = _validate_extraction_output(raw, inp)
        time.sleep(_EXTRACTION_DELAY_SECONDS)
        return result
    except Exception as exc:
        logger.warning("[lead_extractor] AI call failed (%s) — using fallback", exc)
        return AIExtractedFields(
            business_name=inp.source_name,
            location=inp.target_location,
            confidence=ConfidenceLevel.LOW,
        )

