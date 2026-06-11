"""
AI Business Profiler (AI-002).

Converts raw user-submitted business information into a structured
AI-generated discovery profile using the provider-agnostic AI service.

The output is validated against AIProfileOutput before being stored.
A malformed or incomplete AI response raises an exception — it is never
silently stored as partial data.
"""

import logging

from schemas.business_profile import AIProfileOutput, BusinessProfileCreate
from services.ai_service import get_ai_service

logger = logging.getLogger(__name__)

# ── Prompt definitions ────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are a B2B lead discovery assistant for Indian businesses.
Your job is to convert a raw business description into a structured discovery profile.
You must respond with ONLY valid JSON — no explanation, no markdown fences, no preamble.
Do not invent details not present in the input. Keep all values concise and factual."""


def _build_profiler_prompt(profile: BusinessProfileCreate) -> str:
    excluded = ", ".join(profile.excluded_keywords or []) or "none"
    return f"""Convert this business information into a structured lead discovery profile.

Business Name: {profile.business_name}
Business Description: {profile.business_description}
Services / Products: {", ".join(profile.services)}
Ideal Client Types: {", ".join(profile.target_client_types)}
Target Industries: {", ".join(profile.target_industries)}
Target Location: {profile.target_location}
Excluded Keywords: {excluded}

Return ONLY this exact JSON structure with no extra text:
{{
  "business_type": "short label for this type of business (e.g. 'Accounting Firm', 'IT Services')",
  "services_offered": ["service1", "service2"],
  "target_customer_types": ["type1", "type2"],
  "target_industries": ["industry1", "industry2"],
  "target_location": "primary city or district name",
  "suggested_keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
  "excluded_keywords": ["excluded1", "excluded2"],
  "ideal_client_summary": "2-3 sentences describing the ideal client for this business"
}}"""


# ── Required fields for validation ───────────────────────────────────────────

_REQUIRED_FIELDS = [
    "business_type",
    "services_offered",
    "target_customer_types",
    "target_industries",
    "target_location",
    "suggested_keywords",
    "excluded_keywords",
    "ideal_client_summary",
]


# ── Public function ───────────────────────────────────────────────────────────

async def generate_business_profile(
    profile_input: BusinessProfileCreate,
) -> AIProfileOutput:
    """
    Generate an AI-structured discovery profile from user-provided input.

    Args:
        profile_input: Validated user-submitted business profile data.

    Returns:
        AIProfileOutput: Validated structured profile ready for DB storage.

    Raises:
        ValueError: If the AI response is malformed or missing required fields.
        httpx.HTTPError: If the AI provider is unreachable.
    """
    ai = get_ai_service()
    prompt = _build_profiler_prompt(profile_input)

    logger.info(
        "Generating AI profile for business '%s' in '%s'",
        profile_input.business_name,
        profile_input.target_location,
    )

    raw = await ai.complete(prompt, task="profile_generation", system_prompt=_SYSTEM_PROMPT)
    parsed = ai.parse_json_response(raw)

    # Validate required fields are present before constructing the schema
    missing = [f for f in _REQUIRED_FIELDS if f not in parsed or parsed[f] is None]
    if missing:
        raise ValueError(
            f"AI profile output is missing required fields: {missing}. "
            f"Raw response excerpt: {raw[:300]}"
        )

    result = AIProfileOutput(**parsed)
    logger.info(
        "AI profile generated: business_type='%s', keywords=%d",
        result.business_type,
        len(result.suggested_keywords),
    )
    return result


# ── Enrichment system prompt ──────────────────────────────────────────────────

_ENRICHMENT_SYSTEM_PROMPT = """You are a B2B market research specialist for Indian local businesses.
Your task is to enrich a structured business profile with additional targeting intelligence.
Return ONLY a valid JSON object. No explanation, no markdown, no preamble."""


def _deduplicate(items: list[str]) -> list[str]:
    """Remove duplicates while preserving insertion order (case-insensitive comparison)."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(item.strip())
    return result


def _deduplicate_lower(items: list[str]) -> list[str]:
    """Deduplicate and lowercase all items."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result


async def enrich_business_profile(ai_profile: dict) -> dict:
    """
    Run a second AI enrichment pass on a structured ai_profile_json dict.

    Expands target_industries, populates suggested_keywords with high-signal
    terms, and suggests exclusion keywords to filter irrelevant leads.

    This function NEVER raises. On any failure it logs a WARNING and returns
    the original profile dict unchanged. Callers can check for the
    'enrichment_applied' key to know if enrichment ran successfully.

    Args:
        ai_profile: The structured ai_profile_json dict from generate_business_profile().

    Returns:
        Enriched copy of ai_profile with three fields expanded and
        'enrichment_applied': True added. On failure: original dict unchanged.
    """
    import json as _json

    business_type   = ai_profile.get("business_type", "business")
    target_location = ai_profile.get("target_location", "India")

    profile_json_str = _json.dumps(ai_profile, indent=2, ensure_ascii=False)

    prompt = f"""Here is a structured business profile for a {business_type} business
based in {target_location}.

Current profile:
{profile_json_str}

Your task is to return an enrichment JSON object with exactly these three keys:

"expanded_industries": [
  // 3 to 8 new industry/category strings to ADD to the existing list
  // Do not repeat what is already in target_industries
  // Each 2-4 words, relevant to the stated services and location
],

"additional_keywords": [
  // 10 to 20 keyword strings to ADD to suggested_keywords
  // These should appear in target lead business names or descriptions
  // Lowercase, 1-4 words each, no user service names
],

"suggested_exclusions": [
  // 5 to 12 exclusion keyword strings to ADD to excluded_keywords
  // Specific enough to not cause false positives
  // Lowercase
]

Return only the JSON object with these three keys. No other text."""

    try:
        ai = get_ai_service()
        raw = await ai.complete(
            prompt,
            task="profile_generation",
            system_prompt=_ENRICHMENT_SYSTEM_PROMPT,
        )
        parsed = ai.parse_json_response(raw)

        # Validate all three required keys exist and are lists
        required_enrichment_keys = ["expanded_industries", "additional_keywords", "suggested_exclusions"]
        for key in required_enrichment_keys:
            if key not in parsed or not isinstance(parsed[key], list):
                logger.warning(
                    "[enrich_business_profile] Missing or invalid key '%s' in AI response — skipping enrichment",
                    key,
                )
                return ai_profile

        # Merge each field — originals preserved, additions appended, deduplicated
        original_industries   = [str(x) for x in (ai_profile.get("target_industries") or [])]
        original_keywords     = [str(x) for x in (ai_profile.get("suggested_keywords") or [])]
        original_exclusions   = [str(x) for x in (ai_profile.get("excluded_keywords") or [])]

        expanded_industries  = [str(x) for x in parsed["expanded_industries"] if x]
        additional_keywords  = [str(x) for x in parsed["additional_keywords"] if x]
        suggested_exclusions = [str(x) for x in parsed["suggested_exclusions"] if x]

        enriched = dict(ai_profile)
        enriched["target_industries"]   = _deduplicate(original_industries + expanded_industries)
        enriched["suggested_keywords"]  = _deduplicate_lower(original_keywords + additional_keywords)
        enriched["excluded_keywords"]   = _deduplicate_lower(original_exclusions + suggested_exclusions)
        enriched["enrichment_applied"]  = True

        logger.info(
            "[enrich_business_profile] Enrichment applied: "
            "+%d industries, +%d keywords, +%d exclusions",
            len(enriched["target_industries"]) - len(original_industries),
            len(enriched["suggested_keywords"]) - len(original_keywords),
            len(enriched["excluded_keywords"]) - len(original_exclusions),
        )
        return enriched

    except Exception as exc:
        logger.warning(
            "[enrich_business_profile] Enrichment failed (non-fatal) — using original profile: %s", exc
        )
        return ai_profile
