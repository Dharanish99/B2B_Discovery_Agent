"""
Report Summary Service (Phase 10 — AI-007).

Generates a 4–5 sentence AI report summary for a completed search.
Summary is stored on the search record (searches.ai_summary) and returned
from cache on subsequent calls — the AI is NOT called again.

Non-blocking contract:
  - Called by the worker after search completion.
  - On any exception: persists a static fallback string and returns it.
  - Does NOT raise. Does NOT change search status.

Also callable from the GET /searches/{id}/summary API endpoint.
"""

import asyncio
import logging

from database.ai_interactions_repository import log_interaction
from services import search_service
from services.ai.result_context_builder import build_context, context_to_prompt_string
from services.ai_service import get_ai_service

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

FALLBACK_SUMMARY = (
    "Summary generation failed. Please review the lead table directly."
)

_SYSTEM_PROMPT = (
    "You are a B2B lead intelligence assistant. Your task is to generate a concise, "
    "professional report summary based strictly on the provided search data. "
    "Do not invent data, numbers, or business names not present in the context."
)

_USER_PROMPT_TEMPLATE = """\
Here is the context for a completed lead discovery search:

{context_str}

Write a summary of 4–5 sentences covering:
1. Total raw leads found and how many were qualified after filtering.
2. How many duplicate leads were removed.
3. The top 1–2 strongest industry segments by count of Hot and Warm leads — name them specifically by their actual category names from the leads list.
4. A concrete recommended action for the user (e.g. "Contact the top hot leads in the [category] segment first.").

Rules:
- Be specific about the numbers.
- Use actual category names from the leads list above.
- Keep the tone professional and actionable.
- Do NOT invent data not present in the context.
- If there are no hot or warm leads, say so and recommend adjusting the business profile.
- Maximum 5 sentences. No bullet points — write in flowing prose.
"""


# ── Public interface ──────────────────────────────────────────────────────────

def generate_report_summary(search_id: str, user_id: str) -> str:
    """
    Generate (or return cached) AI report summary for a completed search.

    Sync-compatible: uses asyncio.run() to call the async AI service.
    Safe to call from the RQ worker (sync context).

    Args:
        search_id: UUID string of the completed search.
        user_id:   UUID string of the search owner (for interaction logging).

    Returns:
        The summary string (cached or freshly generated).
        On error: returns the static FALLBACK_SUMMARY string.
    """
    # ── Cache check ───────────────────────────────────────────────────────────
    cached = search_service.get_ai_summary(search_id)
    if cached:
        logger.info("[report_summary] Cache hit for search_id=%s", search_id)
        return cached

    # ── Generate ──────────────────────────────────────────────────────────────
    try:
        context = build_context(search_id)
        context_str = context_to_prompt_string(context)
        prompt = _USER_PROMPT_TEMPLATE.format(context_str=context_str)

        ai = get_ai_service()

        # Run async complete() in a new event loop (worker is sync context)
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Already inside an event loop (e.g. FastAPI route test) — use nest_asyncio
                import nest_asyncio  # type: ignore[import-untyped]
                nest_asyncio.apply()
                summary = loop.run_until_complete(
                    ai.complete(prompt=prompt, task="report_summary",
                                system_prompt=_SYSTEM_PROMPT, response_format="")
                )
            else:
                summary = loop.run_until_complete(
                    ai.complete(prompt=prompt, task="report_summary",
                                system_prompt=_SYSTEM_PROMPT, response_format="")
                )
        except RuntimeError:
            summary = asyncio.run(
                ai.complete(prompt=prompt, task="report_summary",
                            system_prompt=_SYSTEM_PROMPT, response_format="")
            )

        summary = summary.strip()
        if not summary:
            logger.warning("[report_summary] AI returned empty string for search_id=%s", search_id)
            summary = FALLBACK_SUMMARY

        # ── Persist + log ─────────────────────────────────────────────────────
        search_service.set_ai_summary(search_id, summary)

        try:
            model_used = ai._get_model_for_task("report_summary")
        except Exception:
            model_used = "unknown"

        log_interaction(
            search_id=search_id,
            user_id=user_id,
            interaction_type="report_summary",
            prompt="[report_summary] auto-generated after search completion",
            response=summary,
            model_used=model_used,
        )

        logger.info("[report_summary] Generated summary for search_id=%s length=%d", search_id, len(summary))
        return summary

    except Exception as exc:
        logger.error(
            "[report_summary] Generation FAILED for search_id=%s: %s",
            search_id, exc, exc_info=True,
        )
        # Persist fallback so repeated calls don't re-try the AI
        search_service.set_ai_summary(search_id, FALLBACK_SUMMARY)
        return FALLBACK_SUMMARY
