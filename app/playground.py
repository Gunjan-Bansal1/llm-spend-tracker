"""Live LLM Playground provider SDK integration (OpenAI, Anthropic, and Google Gemini).

Official Python SDK references consulted (2026-12-13):
- OpenAI Python SDK (`client.responses.create`, `response.output_text`, `max_retries=0`):
  https://developers.openai.com/api/reference/resources/responses
- Anthropic Python SDK (`client.messages.create`, `response.content`, `max_retries=0`):
  https://platform.claude.com/docs/en/api/messages
- Google Gen AI Python SDK (`genai.Client`, `client.models.generate_content`,
  `HttpRetryOptions(attempts=1)`, `usage_metadata`):
  https://ai.google.dev/gemini-api/docs/models
  https://ai.google.dev/gemini-api/docs/thinking
"""

from dataclasses import dataclass
from datetime import datetime
import os
from typing import Any

import anthropic
from google import genai
from google.genai import types as genai_types
from google.genai.errors import APIError as GeminiAPIError
import httpx
import openai

from app.adapters import (
    AdapterError,
    extract_gemini_usage_breakdown,
    normalize_anthropic_usage,
    normalize_gemini_usage,
    normalize_openai_usage,
)


DEFAULT_MAX_OUTPUT_TOKENS_LIMIT = 512
DEFAULT_TIMEOUT_SECONDS = 30.0


class PlaygroundError(Exception):
    """Base error raised by playground provider execution."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def get_max_output_tokens_limit() -> int:
    raw = os.environ.get("PLAYGROUND_MAX_OUTPUT_TOKENS", "").strip()
    if not raw:
        return DEFAULT_MAX_OUTPUT_TOKENS_LIMIT
    try:
        parsed = int(raw)
    except ValueError:
        return DEFAULT_MAX_OUTPUT_TOKENS_LIMIT
    return max(1, min(parsed, DEFAULT_MAX_OUTPUT_TOKENS_LIMIT))


def get_playground_timeout() -> float:
    raw = os.environ.get("PLAYGROUND_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        parsed = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return max(1.0, min(parsed, 120.0))


_PROVIDER_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


def is_provider_configured(provider: str) -> bool:
    env_var = _PROVIDER_KEY_ENV.get(provider)
    if not env_var:
        return False
    return bool(os.environ.get(env_var, "").strip())


def _require_api_key(provider: str) -> str:
    env_var = _PROVIDER_KEY_ENV.get(provider)
    if not env_var:
        raise PlaygroundError(422, f"Unsupported provider '{provider}'.")
    key = os.environ.get(env_var, "").strip()
    if not key:
        raise PlaygroundError(
            status_code=503,
            detail=(
                f"{env_var} is not configured on the backend server. "
                "Add it to your backend .env file and restart the backend service."
            ),
        )
    return key


def create_openai_client(api_key: str, timeout: float) -> openai.OpenAI:
    # max_retries=0 ensures paid generation requests are never automatically retried.
    return openai.OpenAI(api_key=api_key, timeout=timeout, max_retries=0)


def create_anthropic_client(api_key: str, timeout: float) -> anthropic.Anthropic:
    # max_retries=0 ensures paid generation requests are never automatically retried.
    return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=0)


def create_gemini_client(api_key: str, timeout: float) -> genai.Client:
    # attempts=1 disables automatic retries so requests are sent at most once.
    return genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(
            timeout=int(timeout * 1000),
            retry_options=genai_types.HttpRetryOptions(attempts=1),
        ),
    )


def _extract_openai_text(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    output_items = getattr(response, "output", None)
    if isinstance(output_items, list):
        parts: list[str] = []
        for item in output_items:
            content = getattr(item, "content", None)
            if isinstance(content, list):
                for block in content:
                    text_val = getattr(block, "text", None)
                    if isinstance(text_val, str) and text_val:
                        parts.append(text_val)
        if parts:
            return "".join(parts)

    raise PlaygroundError(
        status_code=502,
        detail="OpenAI returned an invalid response without generated text. No usage record was saved.",
    )


def _extract_anthropic_text(response: Any) -> str:
    content_blocks = getattr(response, "content", None)
    if not isinstance(content_blocks, list):
        raise PlaygroundError(
            status_code=502,
            detail="Anthropic returned an invalid response without content blocks. No usage record was saved.",
        )

    parts: list[str] = []
    for block in content_blocks:
        block_type = block.get("type") if isinstance(block, dict) else getattr(block, "type", None)
        if block_type == "text":
            text_val = block.get("text") if isinstance(block, dict) else getattr(block, "text", None)
            if isinstance(text_val, str):
                parts.append(text_val)

    combined = "".join(parts)
    if not combined.strip():
        raise PlaygroundError(
            status_code=502,
            detail="Anthropic returned an empty response without text output. No usage record was saved.",
        )
    return combined


def _extract_gemini_text(response: Any) -> str:
    prompt_feedback = getattr(response, "prompt_feedback", None)
    if getattr(prompt_feedback, "block_reason", None):
        raise PlaygroundError(
            status_code=502,
            detail="Gemini blocked the prompt due to safety or policy filters. No usage record was saved.",
        )

    candidates = getattr(response, "candidates", None)
    if isinstance(candidates, list) and candidates:
        finish_reason = str(getattr(candidates[0], "finish_reason", "") or "").upper()
        if any(
            flag in finish_reason
            for flag in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED", "SPII")
        ):
            raise PlaygroundError(
                status_code=502,
                detail="Gemini blocked the response due to safety or policy filters. No usage record was saved.",
            )

    try:
        text_val = getattr(response, "text", None)
    except ValueError as exc:
        raise PlaygroundError(
            status_code=502,
            detail="Gemini returned an empty or blocked response. No usage record was saved.",
        ) from exc

    if isinstance(text_val, str) and text_val.strip():
        return text_val

    raise PlaygroundError(
        status_code=502,
        detail="Gemini returned an empty response without usable text output. No usage record was saved.",
    )


@dataclass
class PlaygroundExecutionResult:
    response_text: str
    normalized_usage: dict[str, Any]
    thinking_tokens: int | None = None


def execute_playground_generation(
    *,
    provider: str,
    model: str,
    team: str,
    project: str,
    prompt: str,
    max_output_tokens: int,
    timestamp: datetime,
) -> PlaygroundExecutionResult:
    """Call the configured LLM provider once and normalize its verified token usage."""
    api_key = _require_api_key(provider)
    timeout = get_playground_timeout()
    capped_tokens = min(max_output_tokens, get_max_output_tokens_limit())

    if provider == "openai":
        client = create_openai_client(api_key=api_key, timeout=timeout)
        try:
            raw_response = client.responses.create(
                model=model,
                input=prompt,
                max_output_tokens=capped_tokens,
            )
        except openai.AuthenticationError as exc:
            raise PlaygroundError(
                401,
                "OpenAI rejected the configured API key. Verify OPENAI_API_KEY on the backend.",
            ) from exc
        except openai.RateLimitError as exc:
            raise PlaygroundError(
                429,
                "OpenAI rate limit or quota exceeded. Please wait before submitting another request.",
            ) from exc
        except openai.APITimeoutError as exc:
            raise PlaygroundError(
                504,
                "OpenAI request timed out before returning a response.",
            ) from exc
        except (openai.NotFoundError, openai.BadRequestError) as exc:
            raise PlaygroundError(
                400,
                "OpenAI rejected the model or request parameters. Verify the model identifier is valid.",
            ) from exc
        except (openai.APIConnectionError, openai.APIError) as exc:
            raise PlaygroundError(
                502,
                "OpenAI API error occurred while generating a response.",
            ) from exc

        try:
            normalized = normalize_openai_usage(
                raw_response,
                team=team,
                project=project,
                timestamp=timestamp,
            )
        except AdapterError as exc:
            raise PlaygroundError(
                502,
                f"OpenAI response lacked valid token usage ({exc}). No usage record was saved.",
            ) from exc

        text = _extract_openai_text(raw_response)
        return PlaygroundExecutionResult(response_text=text, normalized_usage=normalized)

    if provider == "anthropic":
        client = create_anthropic_client(api_key=api_key, timeout=timeout)
        try:
            raw_response = client.messages.create(
                model=model,
                max_tokens=capped_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.AuthenticationError as exc:
            raise PlaygroundError(
                401,
                "Anthropic rejected the configured API key. Verify ANTHROPIC_API_KEY on the backend.",
            ) from exc
        except anthropic.RateLimitError as exc:
            raise PlaygroundError(
                429,
                "Anthropic rate limit or quota exceeded. Please wait before submitting another request.",
            ) from exc
        except anthropic.APITimeoutError as exc:
            raise PlaygroundError(
                504,
                "Anthropic request timed out before returning a response.",
            ) from exc
        except (anthropic.NotFoundError, anthropic.BadRequestError) as exc:
            raise PlaygroundError(
                400,
                "Anthropic rejected the model or request parameters. Verify the model identifier is valid.",
            ) from exc
        except (anthropic.APIConnectionError, anthropic.APIError) as exc:
            raise PlaygroundError(
                502,
                "Anthropic API error occurred while generating a response.",
            ) from exc

        try:
            normalized = normalize_anthropic_usage(
                raw_response,
                team=team,
                project=project,
                timestamp=timestamp,
            )
        except AdapterError as exc:
            raise PlaygroundError(
                502,
                f"Anthropic response lacked valid token usage ({exc}). No usage record was saved.",
            ) from exc

        text = _extract_anthropic_text(raw_response)
        return PlaygroundExecutionResult(response_text=text, normalized_usage=normalized)

    if provider == "gemini":
        client = create_gemini_client(api_key=api_key, timeout=timeout)
        try:
            raw_response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    max_output_tokens=capped_tokens,
                ),
            )
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise PlaygroundError(
                504,
                "Gemini request timed out before returning a response.",
            ) from exc
        except GeminiAPIError as exc:
            code = getattr(exc, "code", None)
            msg_lower = str(getattr(exc, "message", "") or exc).lower()
            if code in (401, 403) or "api_key_invalid" in msg_lower or "api key not valid" in msg_lower:
                raise PlaygroundError(
                    401,
                    "Gemini rejected the configured API key. Verify GEMINI_API_KEY on the backend.",
                ) from exc
            if code == 429 or "resource_exhausted" in msg_lower or "quota" in msg_lower:
                raise PlaygroundError(
                    429,
                    "Gemini rate limit or free-tier quota exceeded. Please wait before submitting another request.",
                ) from exc
            if code in (408, 504):
                raise PlaygroundError(
                    504,
                    "Gemini request timed out before returning a response.",
                ) from exc
            if code in (400, 404):
                raise PlaygroundError(
                    400,
                    "Gemini rejected the model or request parameters. Verify the model identifier is valid.",
                ) from exc
            raise PlaygroundError(
                502,
                "Gemini API error occurred while generating a response.",
            ) from exc
        except httpx.HTTPError as exc:
            raise PlaygroundError(
                502,
                "Gemini network error occurred while generating a response.",
            ) from exc

        text = _extract_gemini_text(raw_response)

        try:
            normalized = normalize_gemini_usage(
                raw_response,
                team=team,
                project=project,
                timestamp=timestamp,
                fallback_model=model,
            )
            breakdown = extract_gemini_usage_breakdown(raw_response)
        except AdapterError as exc:
            raise PlaygroundError(
                502,
                f"Gemini response lacked valid usage metadata ({exc}). No usage record was saved.",
            ) from exc

        return PlaygroundExecutionResult(
            response_text=text,
            normalized_usage=normalized,
            thinking_tokens=breakdown["thinking_tokens"],
        )

    raise PlaygroundError(422, f"Unsupported provider '{provider}'.")
