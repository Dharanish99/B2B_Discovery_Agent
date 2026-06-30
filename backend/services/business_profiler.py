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
    services_str        = ", ".join(profile.services)
    client_types_str    = ", ".join(profile.target_client_types)
    target_industries_str = ", ".join(profile.target_industries)
    location            = profile.target_location or "India"

    return f"""Convert this business information into a structured lead discovery profile.

Business Name: {profile.business_name}
Business Description: {profile.business_description}
Services / Products: {services_str}
Ideal Client Types: {client_types_str}
Target Industries: {target_industries_str}
Target Location: {location}
Excluded Keywords: {excluded}

IMPORTANT RULES for suggested_keywords:
- Each keyword MUST describe a TYPE OF BUSINESS to find as a potential buyer/client.
- Do NOT use your own service/product names as keywords (e.g. NOT 'CAD software', NOT 'clinic CRM').
- Keywords must be search phrases a salesperson would type to find potential customers.
- Include the target location city ("{location.split(',')[0].strip()}") in each keyword phrase.
- Use the Ideal Client Types as the primary source of keyword ideas.
- Format: "[buyer company type] [city]"  e.g. "CNC machining companies Coimbatore"

Good keyword examples for context:
- If target clients are dental clinics → 'dental clinics {location.split(',')[0].strip()}'
- If target clients are CNC machining companies → 'CNC machining companies {location.split(',')[0].strip()}'
- If target clients are packaging manufacturers → 'packaging manufacturers {location.split(',')[0].strip()}'

Bad keywords to avoid:
- Your own service names (e.g. 'CAD software', 'manufacturing software', 'clinic management app')
- Competitor/vendor terms
- Generic industry jargon without buyer type
- Training, course, job, institute, recruitment terms

Return ONLY this exact JSON structure with no extra text:
{{
  "business_type": "short label for this type of business (e.g. 'CAD Software Provider', 'Clinic CRM SaaS')",
  "services_offered": ["service1", "service2"],
  "target_customer_types": ["buyer company type 1", "buyer company type 2"],
  "target_industries": ["industry1", "industry2"],
  "target_location": "primary city name only",
  "suggested_keywords": ["buyer type + city phrase 1", "buyer type + city phrase 2", "buyer type + city phrase 3", "buyer type + city phrase 4", "buyer type + city phrase 5"],
  "excluded_keywords": ["excluded1", "excluded2"],
  "ideal_client_summary": "2-3 sentences describing the ideal client company, NOT your services"
}}"""


# ── Keyword quality validator (Phase 25) ─────────────────────────────────────

# Terms that indicate a keyword is describing the seller, not the buyer.
# If a keyword ONLY matches seller terms and NOT a buyer-company phrase, reject it.
_SELLER_ONLY_PATTERNS = frozenset([
    # Generic software/product self-referential terms
    "cad software", "cam software", "erp software", "crm software",
    "clinic crm", "clinic software", "hospital software",
    "manufacturing software", "design software", "automation software",
    "accounting software", "billing software", "inventory software",
    "digital marketing", "seo services", "web development", "app development",
    "mobile app", "web app", "saas", "software company", "software vendor",
    "software provider", "software solution", "it solution",
    # Pure brand/product terms without buyer context
    "cad cam", "mold design software", "2d drafting software", "3d modeling software",
])


def _is_seller_keyword(keyword: str) -> bool:
    """Return True if the keyword describes the seller's product, not the buyer."""
    kw = keyword.strip().lower()
    return kw in _SELLER_ONLY_PATTERNS


def _validate_and_correct_keywords(
    keywords: list[str],
    target_client_types: list[str],
    target_location: str,
) -> list[str]:
    """
    Post-process AI-generated suggested_keywords to improve buyer-targeting quality.

    Phase 25: Fixes the hallucination pattern where the AI generates seller-identity
    keywords (e.g. 'CAD software', 'manufacturing software') instead of buyer-company
    search queries (e.g. 'CNC machining companies Coimbatore').

    Rules:
    1. Reject keywords that exactly match seller-only patterns.
    2. If a keyword does NOT contain the target city, append the primary city.
    3. If too many keywords are rejected, fall back to client_types + location.
    """
    city = target_location.split(",")[0].strip() if target_location else ""
    result: list[str] = []
    rejected: list[str] = []

    for kw in keywords:
        kw_stripped = kw.strip()
        if not kw_stripped:
            continue
        if _is_seller_keyword(kw_stripped):
            rejected.append(kw_stripped)
            logger.debug("[profiler] Rejected seller-only keyword: %r", kw_stripped)
            continue
        # Append city if missing and city is known
        if city and city.lower() not in kw_stripped.lower():
            kw_stripped = f"{kw_stripped} {city}"
        result.append(kw_stripped)

    if rejected:
        logger.info(
            "[profiler] Keyword validator rejected %d seller-only keywords: %s",
            len(rejected), rejected,
        )

    # If we rejected so many that < 3 remain, supplement from target_client_types
    if len(result) < 3 and target_client_types and city:
        for client_type in target_client_types:
            candidate = f"{client_type.strip()} {city}"
            if candidate.lower() not in [r.lower() for r in result]:
                result.append(candidate)
            if len(result) >= 5:
                break
        logger.info(
            "[profiler] Supplemented keywords from target_client_types: %s",
            result,
        )

    return result or keywords  # fallback: return original if all rejected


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

    # Phase 25: Post-process keywords to ensure buyer-targeting quality
    if result.suggested_keywords and profile_input.target_location:
        corrected_keywords = _validate_and_correct_keywords(
            result.suggested_keywords,
            list(profile_input.target_client_types),
            profile_input.target_location,
        )
        # Rebuild result with corrected keywords (Pydantic V2 model_copy)
        try:
            result = result.model_copy(update={"suggested_keywords": corrected_keywords})
        except AttributeError:
            # Pydantic V1 fallback
            result = result.copy(update={"suggested_keywords": corrected_keywords})

    logger.info(
        "AI profile generated: business_type='%s', keywords=%d (after validation)",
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
