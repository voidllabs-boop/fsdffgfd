"""Thin async wrapper around OpenRouter (OpenAI-compatible API)."""

from __future__ import annotations

import asyncio
import logging
from typing import Sequence

from openai import AsyncOpenAI
from openai import APIConnectionError, APIError, APIStatusError, APITimeoutError

logger = logging.getLogger(__name__)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class GroqError(Exception):
    """Raised when an LLM generation cannot be completed."""


class GroqClient:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
    ) -> None:
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=OPENROUTER_BASE_URL,
            timeout=timeout_seconds,
            default_headers={
                "HTTP-Referer": "https://github.com/voidllabs-boop/fsdffgfd",
                "X-Title": "AI Roleplay Discord Bot",
            },
        )
        self._model = model
        self._timeout = timeout_seconds

    @property
    def model(self) -> str:
        return self._model

    async def aclose(self) -> None:
        try:
            await self._client.close()
        except Exception:  # noqa: BLE001
            logger.exception("Failed to close OpenRouter client cleanly")

    async def generate(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.85,
        top_p: float = 0.95,
        max_tokens: int = 1024,
    ) -> str:
        """Call OpenRouter chat completions and return the assistant text.

        Wraps the most common API errors into a single ``GroqError`` so the
        Discord side does not need to know SDK internals.
        """
        try:
            response = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=self._model,
                    messages=list(messages),  # type: ignore[arg-type]
                    temperature=temperature,
                    top_p=top_p,
                    max_tokens=max_tokens,
                    extra_body={"transforms": ["middle-out"]},
                ),
                timeout=self._timeout + 5.0,
            )
        except asyncio.TimeoutError as exc:
            raise GroqError("Request timed out. Please try again.") from exc
        except APITimeoutError as exc:
            raise GroqError("Request timed out. Please try again.") from exc
        except APIConnectionError as exc:
            raise GroqError("Could not reach OpenRouter. Check connectivity and try again.") from exc
        except APIStatusError as exc:
            raise GroqError(
                f"OpenRouter returned an error ({exc.status_code}). Please try again later."
            ) from exc
        except APIError as exc:
            raise GroqError(f"OpenRouter API error: {exc}") from exc

        try:
            choice = response.choices[0]
            content = choice.message.content or ""
        except (AttributeError, IndexError) as exc:
            logger.warning("Unexpected payload from OpenRouter: %s", response)
            raise GroqError("OpenRouter returned an unexpected payload.") from exc

        content = content.strip()
        if not content:
            logger.warning(
                "Empty response from OpenRouter (model=%s, finish_reason=%s)",
                self._model,
                getattr(choice, "finish_reason", "unknown"),
            )
            raise GroqError("OpenRouter returned an empty response.")
        return content
