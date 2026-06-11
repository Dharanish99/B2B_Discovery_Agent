"""
Deep AI Enrichment Extractor (Phase 6 — AI-004 deepened).

Separate service from Phase 5's lead_extractor.py. Uses a richer prompt
and produces EnrichedLeadFields with services_offered, social_links, and
a deeper description.

Phase 5 AIExtractedFields (lightweight, fast, per-candidate during collection)
is NOT replaced — both schemas coexist. This extractor runs as a second pass
on persisted raw leads only.

Critical invariants:
  - EnrichedLeadFields has NO phone field (schema-level, not just prompt)
  - EnrichedLeadFields has NO email field
  - services_offered capped at 6 items, each ≤ 40 chars
  - social_links values must start with 'http' or be null
  - enriched_description capped at 250 chars
  - On any failure → fallback EnrichedLeadFields returned, never raises
"""

import asyncio
import json
import logging
import time
from typing import Optional

from schemas.enrichment_schemas import EnrichedLeadFields, SocialLinks

logger = logging.getLogger(__name__)

_EXTRACTION_DELAY = 0.5  # seconds between AI calls

_SYSTEM_PROMPT = """\
You are a B2B lead intelligence analyst for Indian businesses.
Extract detailed structured information from the provided business website content.

STRICT RULES:
1. Return ONLY a valid JSON object. No preamble, no explanation, no markdown.
2. NEVER include phone numbers or email addresses in your output — omit those fields entirely.
3. Only include information that is clearly supported by the provided content.
4. services_offered must be a JSON array of short strings (max 6 items, max 40 chars each).
5. social_links must only include URLs that appear verbatim in the content.
6. enriched_description must be 1-2 sentences, max 250 characters.
7. If a field is unclear, return null for strings and [] for arrays.

Return this exact JSON schema:
{
  "business_name": string or null,
  "category": string or null,
  "enriched_description": string (max 250 chars) or null,
  "services_offered": array of strings (max 6 items) or [],
  "location": string or null,
  "address": string or null,
  "social_links": {
    "facebook": string or null,
    "instagram": string or null,
    "twitter": string or null,
    "linkedin": string or null,
    "youtube": string or null,
    "whatsapp": string or null
  } or null,
  "confidence": "high" | "medium" | "low"
}\
"""


def _build_prompt(
    source_name: Optional[str],
    source_website: Optional[str],
    target_location: str,
    combined_text: str,
) -> str:
    return f"""Analyse the following business website content and extract structured information.

Business name (from source): {source_name or "Unknown"}
Source website: {source_website or "Not provided"}
Location being searched: {target_location}

Combined website content (homepage + contact page + about page):
{combined_text or "No content available."}

Return only the JSON object."""


def _validate_social_links(raw_links: Optional[dict]) -> Optional[SocialLinks]:
    """Validate social link values — each must start with 'http' or be null."""
    if not raw_links or not isinstance(raw_links, dict):
        return None
    cleaned = {}
    for platform in ("facebook", "instagram", "twitter", "linkedin", "youtube", "whatsapp"):
        val = raw_links.get(platform)
        if val and isinstance(val, str) and val.startswith("http"):
            cleaned[platform] = val
        else:
            cleaned[platform] = None
    if any(v for v in cleaned.values()):
        return SocialLinks(**cleaned)
    return None


def _validate_services(raw_services: object) -> list[str]:
    """Validate and cap services_offered list."""
    if not isinstance(raw_services, list):
        return []
    result = []
    for item in raw_services[:6]:  # Cap at 6
        if isinstance(item, str) and item.strip():
            result.append(item.strip()[:40])  # Truncate to 40 chars
    return result


def _validate_output(raw: str, source_name: Optional[str]) -> EnrichedLeadFields:
    """
    Parse and validate AI enrichment output.
    Returns EnrichedLeadFields. Falls back gracefully on any parse error.
    """
    try:
        cleaned = raw.strip()
        # Strip markdown fences
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = lines[1:] if lines else lines
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:].strip().rstrip("```").strip()

        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError("Expected dict")

        # enriched_description — cap at 250 chars
        desc = parsed.get("enriched_description")
        if desc and len(desc) > 250:
            desc = desc[:250]

        # confidence
        conf_raw = str(parsed.get("confidence", "low")).lower()
        confidence = conf_raw if conf_raw in ("high", "medium", "low") else "low"

        return EnrichedLeadFields(
            business_name        = parsed.get("business_name"),
            category             = parsed.get("category"),
            enriched_description = desc,
            services_offered     = _validate_services(parsed.get("services_offered")),
            location             = parsed.get("location"),
            address              = parsed.get("address"),
            social_links         = _validate_social_links(parsed.get("social_links")),
            confidence           = confidence,
            # NOTE: phone and email intentionally absent from EnrichedLeadFields schema
        )

    except Exception as exc:
        logger.warning("[enrichment_extractor] Output parse failed (%s) — using fallback", exc)
        return EnrichedLeadFields(
            business_name=source_name,
            confidence="low",
        )


def _call_ai_sync(prompt: str) -> str:
    """Synchronous wrapper around async AI service. Works in RQ worker context."""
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
            raise RuntimeError("closed")
        return loop.run_until_complete(_inner())
    except RuntimeError:
        return asyncio.run(_inner())


def extract_enriched_fields(
    source_name: Optional[str],
    source_website: Optional[str],
    target_location: str,
    combined_text: str,
) -> EnrichedLeadFields:
    """
    Deep AI enrichment extraction for one business lead.

    Args:
        source_name:     Business name from raw lead record.
        source_website:  Website URL.
        target_location: Target city/region for context.
        combined_text:   Combined homepage+contact+about text (max 5000 chars).

    Returns:
        EnrichedLeadFields. Never raises — fallback used on any AI failure.
    """
    try:
        prompt = _build_prompt(source_name, source_website, target_location, combined_text)
        raw = _call_ai_sync(prompt)
        result = _validate_output(raw, source_name)
        time.sleep(_EXTRACTION_DELAY)
        return result
    except Exception as exc:
        logger.warning("[enrichment_extractor] AI call failed (%s) — fallback", exc)
        return EnrichedLeadFields(business_name=source_name, confidence="low")
