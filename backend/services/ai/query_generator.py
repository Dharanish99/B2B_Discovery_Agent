"""
AI Search Query Generator (AI-003).

Converts a structured business profile into a list of location-specific,
multi-angle search query strings used by the Discovery Engine in Phase 5.

All model calls go through the existing provider-agnostic AI service (AI-001).
No Ollama or HTTP client is instantiated here directly.
If AI output is malformed, a rule-based fallback generates safe queries so the
search job never fails due to query generation issues.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from services.ai_service import get_ai_service

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

DEFAULT_QUERY_COUNT = 10
MAX_QUERY_COUNT = 15
MIN_QUERY_COUNT = 3

_SYSTEM_PROMPT = (
    "You are a B2B lead discovery specialist for Indian local businesses. "
    "Your only output is a valid JSON array of strings. "
    "No explanation. No markdown fences. No preamble. Only the JSON array."
)


# ── Prompt builder ────────────────────────────────────────────────────────────

def _build_query_prompt(profile: dict, target_location: str, query_count: int) -> str:
    business_type   = profile.get("business_type", "business")
    services        = ", ".join(profile.get("services_offered") or profile.get("services") or [])
    industries      = ", ".join(profile.get("target_industries") or [])
    customers       = ", ".join(
        profile.get("target_customer_types") or profile.get("target_client_types") or []
    )
    keywords        = ", ".join(profile.get("suggested_keywords") or [])
    excluded        = ", ".join(profile.get("excluded_keywords") or [])

    return f"""Generate {query_count} search queries to find local businesses in {target_location} that match this profile.

Business Type: {business_type}
Services Offered: {services}
Target Industries: {industries}
Target Customers: {customers}
Suggested Keywords: {keywords}
Excluded Keywords: {excluded}

Rules:
- Each query must be specific, anchored to "{target_location}", and designed to find real local businesses.
- Vary the angle: some queries by industry, some by service type, some by contact intent, some by locality area.
- Do NOT include any excluded keyword in any query.
- Return ONLY a JSON array of strings with no markdown, no explanation, no surrounding text.
- Example format: ["query one in {target_location}", "query two in {target_location}"]"""


# ── Output validation + fallback ──────────────────────────────────────────────

def _extract_json_array(raw: str) -> list | None:
    """
    Robustly extract the first JSON array from raw text.

    Handles all common model output styles:
      - Pure array:             ["q1", "q2"]
      - Markdown-fenced:        ```json\n[...]\n```
      - Array embedded in prose
      - <think>...</think> reasoning blocks
    Returns None if no valid JSON array is found.
    """
    import re

    text = raw.strip()

    # Remove <think>...</think> blocks from reasoning models
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    # Strip markdown fences  (handles trailing whitespace / extra newlines)
    if text.startswith("```"):
        # Remove the opening fence line (```json or just ```)
        text = re.sub(r"^```[a-z]*\n?", "", text, flags=re.IGNORECASE)
        # Remove the closing fence (standalone ``` possibly preceded by whitespace)
        text = re.sub(r"\n?```\s*$", "", text).strip()

    # Try direct parse first
    try:
        result = json.loads(text)
        if isinstance(result, list):
            return result
    except json.JSONDecodeError:
        pass

    # Scan for first [...] block in text (handles prose wrappers)
    start = text.find("[")
    if start != -1:
        depth = 0
        for i, ch in enumerate(text[start:], start):
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    candidate = text[start : i + 1]
                    try:
                        result = json.loads(candidate)
                        if isinstance(result, list):
                            return result
                    except json.JSONDecodeError:
                        break

    return None


def _validate_query_output(raw_output: str, profile: dict, target_location: str) -> list[str]:
    """
    Parse and validate AI output.
    Returns a list of strings. Falls back to rule-based queries on any failure.
    """
    try:
        result = _extract_json_array(raw_output)

        if result is None:
            raise ValueError("No valid JSON array found in AI output")

        queries = [q.strip() for q in result if isinstance(q, str) and len(q.strip()) > 5]

        if len(queries) < MIN_QUERY_COUNT:
            raise ValueError(f"Only {len(queries)} valid queries (min {MIN_QUERY_COUNT})")

        logger.info("AI query generator: %d valid queries parsed", len(queries))
        return queries

    except Exception as exc:
        logger.warning("Query output validation failed (%s) — using fallback", exc)
        return _generate_fallback_queries(profile, target_location)


def _generate_fallback_queries(profile: dict, target_location: str) -> list[str]:
    """
    Rule-based fallback: generates safe queries from profile fields.
    Ensures the worker never fails due to AI output issues.
    """
    industries = profile.get("target_industries") or []
    services   = profile.get("services_offered") or profile.get("services") or []
    keywords   = profile.get("suggested_keywords") or []

    queries: list[str] = []

    for industry in industries[:4]:
        queries.append(f"{industry} businesses in {target_location}")
    for service in services[:3]:
        queries.append(f"{service} services in {target_location}")
    for kw in keywords[:3]:
        queries.append(f"{kw} in {target_location}")

    if not queries:
        queries = [
            f"local businesses in {target_location}",
            f"B2B companies in {target_location}",
            f"SME businesses {target_location}",
        ]

    logger.info("Fallback query generator: %d queries produced", len(queries))
    return queries[:MAX_QUERY_COUNT]


# ── Public function ───────────────────────────────────────────────────────────

def generate_search_queries(
    profile: dict,
    target_location: str,
    desired_lead_count: Optional[int] = None,
) -> list[str]:
    """
    Generate a list of search query strings for the given business profile.

    Uses the provider-agnostic AI service (AI-001). On AI failure or malformed
    output, returns rule-based fallback queries. Never raises an exception.

    Args:
        profile: Business profile dict (ai_profile_json fields or raw profile fields).
        target_location: Target city/region for the search.
        desired_lead_count: Hint for how many queries to generate (higher → more queries).

    Returns:
        list[str]: At least MIN_QUERY_COUNT query strings. Never empty.
    """
    # Scale query count with desired leads — more leads → more search angles
    if desired_lead_count:
        query_count = min(DEFAULT_QUERY_COUNT + (desired_lead_count // 20), MAX_QUERY_COUNT)
    else:
        query_count = DEFAULT_QUERY_COUNT

    # Extract profile data — handle both ai_profile_json format and raw profile format
    ai_profile = profile.get("ai_profile_json") or profile

    try:
        ai = get_ai_service()
        prompt = _build_query_prompt(ai_profile, target_location, query_count)

        import asyncio

        async def _run_with_retry() -> str:
            """Call AI with one automatic retry on empty response."""
            for attempt in range(2):
                response = await ai.complete(
                    prompt, task="query_generation", system_prompt=_SYSTEM_PROMPT
                )
                if response.strip():
                    return response
                if attempt == 0:
                    logger.warning(
                        "[query_generator] Empty AI response on attempt 1 — retrying..."
                    )
            logger.warning("[query_generator] AI returned empty response on both attempts")
            return ""

        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                raise RuntimeError("event loop closed")
            raw = loop.run_until_complete(_run_with_retry())
        except RuntimeError:
            raw = asyncio.run(_run_with_retry())

        return _validate_query_output(raw, ai_profile, target_location)

    except Exception as exc:
        logger.warning(
            "AI query generation failed (%s) — using fallback queries", exc
        )
        return _generate_fallback_queries(ai_profile, target_location)
