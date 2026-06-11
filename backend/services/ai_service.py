"""
Provider-agnostic AI service interface (AI-001).

ALL AI calls in the application go through this class.
No AI provider SDK may be imported anywhere except inside this file.

No model names are hardcoded here — they are read from config/settings.py.
To switch providers, change AI_PROVIDER and AI_BASE_URL in .env only.

Supported providers
-------------------
ollama  — Local Ollama server (http://localhost:11434)
          Endpoint : POST {base_url}/api/chat
          Auth     : none (or Bearer if AI_API_KEY is set)
          JSON mode: payload field  "format": "json"

openai  — Any OpenAI-compatible REST API, including:
            • OpenAI itself   (https://api.openai.com/v1)
            • Ollama cloud    (https://ollama.com/v1)
            • Together AI     (https://api.together.xyz/v1)
            • Groq            (https://api.groq.com/openai/v1)
            • Novita / Infini-AI / SiliconFlow / etc.
          Endpoint : POST {base_url}/chat/completions
          Auth     : Authorization: Bearer {AI_API_KEY}
          JSON mode: payload field  "response_format": {"type": "json_object"}

Usage:
    from services.ai_service import get_ai_service

    ai = get_ai_service()
    raw_text = await ai.complete(prompt, task="profile_generation")
    data = ai.parse_json_response(raw_text)
"""

import asyncio
import json
import logging
from typing import Any

import httpx

from config.settings import get_settings

logger = logging.getLogger(__name__)


class AIService:
    """
    Provider-agnostic AI interface.

    All business logic calls this class — never the provider SDK directly.
    Model names are loaded from settings; none are hardcoded here.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    # ── Task → model mapping ───────────────────────────────────────────────────

    def _get_model_for_task(self, task: str) -> str:
        """Return the configured model name for the given task."""
        task_model_map: dict[str, str] = {
            "profile_generation": self.settings.AI_MODEL_PROFILE_GENERATION,
            "market_insight":     self.settings.AI_MODEL_PROFILE_GENERATION,
            "query_generation":   self.settings.AI_MODEL_QUERY_GENERATION,
            "lead_extraction":    self.settings.AI_MODEL_LEAD_EXTRACTION,
            "reasoning":          self.settings.AI_MODEL_REASONING,
            "match_reason":       self.settings.AI_MODEL_REASONING,
            "ask_ai":     (self.settings.AI_MODEL_ASK_AI or self.settings.AI_MODEL_REASONING),
            "report_summary": (self.settings.AI_MODEL_SUMMARY or self.settings.AI_MODEL_REASONING),
        }
        model = task_model_map.get(task)
        if not model:
            raise ValueError(
                f"No model configured for AI task '{task}'. "
                f"Set the appropriate AI_MODEL_* variable in .env."
            )
        return model

    # ── Public interface ───────────────────────────────────────────────────────

    async def complete(
        self,
        prompt: str,
        task: str,
        system_prompt: str = "",
        response_format: str = "json",
    ) -> str:
        """
        Send a completion request to the configured AI provider.

        Args:
            prompt:          The user-facing prompt.
            task:            Task identifier — determines which model is used.
            system_prompt:   Optional system/instruction prefix.
            response_format: "json" → provider enforces JSON output.
                             ""     → plain text output (e.g. match reasons).

        Returns:
            Raw text response from the model.

        Raises:
            ValueError:        If task has no configured model.
            httpx.HTTPError:   On network or HTTP errors.
        """
        model    = self._get_model_for_task(task)
        provider = self.settings.AI_PROVIDER

        logger.debug(
            "AI complete: provider=%s task=%s model=%s format=%s",
            provider, task, model, response_format,
        )

        if provider == "ollama":
            return await self._call_ollama(prompt, model, system_prompt, response_format)

        if provider == "openai":
            return await self._call_openai(prompt, model, system_prompt, response_format)

        raise NotImplementedError(
            f"AI provider '{provider}' is not implemented. "
            "Supported providers: ollama, openai"
        )

    def parse_json_response(self, raw: str) -> dict:
        """
        Extract and parse a JSON object from the model's raw text response.

        Handles all common model output styles:
          - Pure JSON: {"key": "value"}
          - Markdown-fenced: ```json\n{...}\n```
          - JSON embedded in prose: "Here is the result: {...} done."
          - Reasoning models that wrap output in <think>...</think> tags

        Strategy:
          1. Strip markdown fences if present
          2. Try direct parse
          3. Scan for the first {...} block in the string (handles prose wrappers)

        Returns:
            Parsed dict.

        Raises:
            ValueError: If no valid JSON object is found anywhere in the response.
        """
        import re
        cleaned = raw.strip()

        # Remove <think>...</think> reasoning blocks some models emit
        cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()

        # Strip markdown fences (``` or ```json)
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()

        # Try direct parse first (fastest path)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        # Scan for the first { ... } block anywhere in the text.
        # This handles models that wrap JSON in prose or add explanations.
        start = cleaned.find("{")
        if start != -1:
            # Walk forward tracking brace depth to find the matching closing brace
            depth = 0
            for i, ch in enumerate(cleaned[start:], start):
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        candidate = cleaned[start : i + 1]
                        try:
                            return json.loads(candidate)
                        except json.JSONDecodeError:
                            break  # Malformed even after extraction

        raise ValueError(
            f"AI returned no valid JSON object.\n"
            f"Raw response (first 500 chars): {raw[:500]}"
        )

    # ── Provider: Ollama (/api/chat) ───────────────────────────────────────────

    async def _call_ollama(
        self,
        prompt: str,
        model: str,
        system_prompt: str,
        response_format: str = "json",
    ) -> str:
        """
        Call the Ollama /api/chat endpoint (local Ollama-native format).

        Uses the chat API so that system prompts are correctly separated
        from user content.
        """
        base_url = self.settings.AI_BASE_URL.rstrip("/")
        url = f"{base_url}/api/chat"

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model":    model,
            "messages": messages,
            "stream":   False,
        }
        if response_format == "json":
            payload["format"] = "json"

        headers = {"Content-Type": "application/json"}
        api_key = self.settings.AI_API_KEY
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()

        data     = response.json()
        content: str = data["message"]["content"]
        logger.debug("Ollama response received, length=%d chars", len(content))
        return content

    # ── Provider: OpenAI-compatible (/chat/completions) ────────────────────────

    async def _call_openai(
        self,
        prompt: str,
        model: str,
        system_prompt: str,
        response_format: str = "json",
    ) -> str:
        """
        Call any OpenAI-compatible /chat/completions endpoint.

        Retries up to 3 times with exponential backoff (1s, 2s) on transient
        network errors (DNS blips, connection timeouts). This prevents a brief
        network hiccup from silently failing all AI extraction for a batch.
        """
        base_url = self.settings.AI_BASE_URL.rstrip("/")
        url = f"{base_url}/chat/completions"

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model":    model,
            "messages": messages,
            "stream":   False,
        }
        # NOTE: Do NOT set response_format: json_object here.
        # gpt-oss reasoning models (gpt-oss:20b-cloud, gpt-oss:120b-cloud) put all
        # output into the 'reasoning' field when json_object mode is active, leaving
        # 'content' empty — causing json.loads("") → "Expecting value" errors.
        # JSON correctness is enforced via the prompt system instead.

        api_key = self.settings.AI_API_KEY
        headers = {
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        _RETRYABLE = (httpx.ConnectError, httpx.ConnectTimeout, httpx.NetworkError)
        last_exc: Exception | None = None

        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=90.0) as client:
                    response = await client.post(url, json=payload, headers=headers)
                    if response.status_code == 401:
                        logger.error(
                            "[ai_service] 401 Unauthorized — check AI_API_KEY in .env"
                        )
                        response.raise_for_status()
                    if response.status_code == 422:
                        # Provider doesn't support response_format — retry without it
                        logger.warning(
                            "[ai_service] 422 on response_format — retrying without JSON mode"
                        )
                        payload.pop("response_format", None)
                        response = await client.post(url, json=payload, headers=headers)
                    response.raise_for_status()

                data = response.json()

                try:
                    msg = data["choices"][0]["message"]
                except (KeyError, IndexError) as exc:
                    raise ValueError(
                        f"Unexpected OpenAI response shape: {exc}\n"
                        f"Raw response: {str(data)[:500]}"
                    ) from exc

                content: str = msg.get("content") or ""

                # gpt-oss reasoning models (gpt-oss:20b-cloud / 120b-cloud) place their
                # actual answer in 'reasoning' when content is empty. Fall back to it.
                if not content.strip():
                    content = msg.get("reasoning") or ""
                    if content.strip():
                        logger.debug(
                            "[ai_service] 'content' was empty — using 'reasoning' field "
                            "(%d chars)", len(content)
                        )

                logger.debug("OpenAI response received, length=%d chars", len(content))
                return content

            except _RETRYABLE as exc:
                last_exc = exc
                if attempt < 2:
                    wait = 2 ** attempt  # 1s then 2s
                    logger.warning(
                        "[ai_service] Network error (attempt %d/3): %s — retrying in %ds",
                        attempt + 1, exc, wait,
                    )
                    await asyncio.sleep(wait)
                else:
                    logger.error(
                        "[ai_service] All %d connection attempts failed: %s",
                        attempt + 1, exc,
                    )
                    raise

        # Should not be reached, but keeps type checker happy
        raise last_exc or RuntimeError("Unexpected exit from retry loop")


# ── Module-level singleton ─────────────────────────────────────────────────────

_ai_service: AIService | None = None


def get_ai_service() -> AIService:
    """Return the singleton AIService instance."""
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
