"""
Ask AI Service (Phase 10 — AI-008).

Orchestrates the Ask AI flow:
  1. Validate search ownership + completed status.
  2. Build context from result_context_builder.
  3. Call AI with a strict system prompt that enforces result-grounded answers.
  4. Log to ai_interactions.
  5. Return AskAIResponse.

Guardrail: if the question cannot be answered from the provided context,
the model is instructed to return the exact refusal phrase below.

Error contract: on AI exception, returns a graceful error answer string
as the response body — never raises HTTP 500 to the frontend.
"""

import asyncio
import logging
from uuid import UUID

from database.ai_interactions_repository import log_interaction
from schemas.ask_ai_schemas import AskAIResponse
from services import search_service
from services.ai.result_context_builder import build_context, context_to_prompt_string
from services.ai_service import get_ai_service

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

GUARDRAIL_REFUSAL = (
    "I can only answer questions about your current search results and business profile. "
    "This question is outside that scope."
)

GRACEFUL_ERROR = (
    "Sorry, I was unable to process your question. Please try again."
)

ZERO_LEADS_ANSWER = (
    "No leads were found in this search. "
    "Please start a new search with different criteria or adjust your business profile."
)

_SYSTEM_PROMPT = """\
You are a focused B2B lead analysis assistant. You ONLY answer questions about \
the business profile and lead search results provided below. \
You do not browse the web, use external knowledge, or discuss topics unrelated to these results.

If a question cannot be answered from the provided context, respond with exactly:
"I can only answer questions about your current search results and business profile. \
This question is outside that scope."

Rules:
- Answer based solely on the data in the USER CONTEXT block.
- Do not invent lead details, contact information, or business facts not present in the context.
- Be specific: reference actual business names, categories, and scores from the context.
- Keep answers concise and actionable (2–6 sentences unless a list is more helpful).
"""

_USER_PROMPT_TEMPLATE = """\
USER CONTEXT:
{context_str}

USER QUESTION:
{question}
"""


# ── Public interface ──────────────────────────────────────────────────────────

async def ask_ai(
    search_id: str,
    user_id: UUID,
    question: str,
) -> AskAIResponse:
    """
    Process an Ask AI request and return a grounded answer.

    Args:
        search_id: UUID string of the completed search.
        user_id:   Authenticated user UUID (used for ownership check + logging).
        question:  The user's question (already validated to ≤500 chars by Pydantic).

    Returns:
        AskAIResponse with answer, search_id, and interaction_id.

    Raises:
        ValueError("FORBIDDEN"):    if search does not belong to user_id.
        ValueError("NOT_COMPLETED"): if search status is not "completed".
        (Never raises other exceptions to the caller — graceful error returned instead.)
    """
    # ── 1. Ownership + completion check ───────────────────────────────────────
    row = search_service.get_search_by_id(UUID(search_id), user_id)
    if not row:
        raise ValueError("FORBIDDEN")
    if row.get("status") != "completed":
        raise ValueError("NOT_COMPLETED")

    # ── 2. Zero-leads fast path ───────────────────────────────────────────────
    if row.get("qualified_leads", 0) == 0:
        interaction_id = log_interaction(
            search_id=search_id,
            user_id=str(user_id),
            interaction_type="ask_ai",
            prompt=question,
            response=ZERO_LEADS_ANSWER,
            model_used="none (zero leads fast path)",
        )
        return AskAIResponse(
            answer=ZERO_LEADS_ANSWER,
            search_id=search_id,
            interaction_id=interaction_id,
        )

    # ── 3. Build context ──────────────────────────────────────────────────────
    try:
        context = build_context(search_id)
        context_str = context_to_prompt_string(context)
    except Exception as exc:
        logger.error("[ask_ai] Context build failed: search_id=%s error=%s", search_id, exc)
        interaction_id = log_interaction(
            search_id=search_id,
            user_id=str(user_id),
            interaction_type="ask_ai",
            prompt=question,
            response=GRACEFUL_ERROR,
            model_used="none (context error)",
        )
        return AskAIResponse(
            answer=GRACEFUL_ERROR,
            search_id=search_id,
            interaction_id=interaction_id,
        )

    # ── 4. Call AI ────────────────────────────────────────────────────────────
    prompt = _USER_PROMPT_TEMPLATE.format(
        context_str=context_str,
        question=question,
    )

    ai = get_ai_service()
    try:
        model_used = ai._get_model_for_task("ask_ai")
    except Exception:
        model_used = "unknown"

    try:
        answer = await ai.complete(
            prompt=prompt,
            task="ask_ai",
            system_prompt=_SYSTEM_PROMPT,
            response_format="",         # plain-text, not JSON
        )
        answer = answer.strip()
        if not answer:
            logger.warning("[ask_ai] AI returned empty string for search_id=%s", search_id)
            answer = GRACEFUL_ERROR

    except Exception as exc:
        logger.error(
            "[ask_ai] AI call failed: search_id=%s question='%s' error=%s",
            search_id, question[:80], exc,
        )
        answer = GRACEFUL_ERROR

    # ── 5. Log interaction ────────────────────────────────────────────────────
    interaction_id = log_interaction(
        search_id=search_id,
        user_id=str(user_id),
        interaction_type="ask_ai",
        prompt=question,                # log the question, NOT the full context prompt
        response=answer,
        model_used=model_used,
    )

    logger.info(
        "[ask_ai] Answered: search_id=%s question_len=%d answer_len=%d interaction_id=%s",
        search_id, len(question), len(answer), interaction_id,
    )

    return AskAIResponse(
        answer=answer,
        search_id=search_id,
        interaction_id=interaction_id,
    )
