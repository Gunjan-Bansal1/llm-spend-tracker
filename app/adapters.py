"""Adapters to normalize OpenAI, Anthropic, and Google Gemini API responses into UsageCreate payloads.

Official documentation verified on 2026-12-13:
- OpenAI Responses API Reference:
  https://developers.openai.com/api/reference/resources/responses
  (usage.input_tokens, usage.output_tokens)
- OpenAI Chat Completions API Reference:
  https://developers.openai.com/api/reference/resources/chat
  (usage.prompt_tokens, usage.completion_tokens)
- Anthropic Messages API Reference:
  https://platform.claude.com/docs/en/api/messages
  (usage.input_tokens, usage.output_tokens)
- Google Gemini API Reference & Thinking Billing:
  https://ai.google.dev/gemini-api/docs/models
  https://ai.google.dev/gemini-api/docs/thinking
  https://ai.google.dev/gemini-api/docs/pricing
  (usage_metadata.prompt_token_count, usage_metadata.candidates_token_count,
   usage_metadata.thoughts_token_count, usage_metadata.total_token_count)

Limitations:
- Streaming responses: OpenAI Chat Completions omits `usage` on streamed chunks unless
  `stream_options={"include_usage": True}` is enabled (usage arrives on the final chunk),
  Anthropic streaming delivers final usage on `message_delta` events, and Gemini streaming
  reports cumulative totals on the final chunk. These adapters expect a complete response
  object/dict containing populated usage metadata.
- Cached tokens & cache creation: OpenAI `input_tokens_details.cached_tokens` is a subset
  of `input_tokens`, Anthropic `cache_creation_input_tokens` / `cache_read_input_tokens`
  use separate pricing tiers, and Gemini `cached_content_token_count` / context caching
  storage fees use separate rates. Because this tracker models only base input and output
  per-million rates, cached/cache-creation tiers are not separately priced.
- Thinking & reasoning tokens:
  - For OpenAI `output_tokens_details.reasoning_tokens` and Anthropic `thinking_tokens`,
    those counts are internal breakdowns already included or tracked separately; we do not
    add them on top of `output_tokens` to avoid double counting.
  - For Google Gemini (`usage_metadata`), `thoughts_token_count` is separate from
    `candidates_token_count` and billed at the output token rate per official Gemini docs
    (`Output Cost = (candidates_token_count + thoughts_token_count) * output_rate`).
    Therefore `normalize_gemini_usage` adds `thoughts_token_count` (when present) to
    `candidates_token_count` to form billable `output_tokens` without double counting.
- Tool use prompt tokens (`tool_use_prompt_token_count`), grounding fees, multimodal
  modality-specific pricing (e.g. separate Gemini audio input rates), batch pricing, and
  special service tiers (e.g. Flex, Priority) are not modeled.
- Raw prompts and model-generated content are never extracted or stored.
"""

from datetime import datetime
from typing import Any

from pydantic import ValidationError

from app.schemas import UsageCreate


class AdapterError(ValueError):
    """Raised when a provider response cannot be safely normalized into usage data."""


def _read_field(obj: Any, name: str) -> Any:
    """Read an attribute from an SDK object or a key from a mapping."""
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def _has_field(obj: Any, name: str) -> bool:
    if isinstance(obj, dict):
        return name in obj
    return hasattr(obj, name)


def _require_non_empty_model(response: Any) -> str:
    model = _read_field(response, "model")
    if not isinstance(model, str) or not model.strip():
        raise AdapterError("Provider response is missing a valid 'model' identifier.")
    return model.strip()


def _require_usage_object(response: Any) -> Any:
    if response is None:
        raise AdapterError("Provider response cannot be None.")
    usage = _read_field(response, "usage")
    if usage is None:
        raise AdapterError(
            "Provider response is missing 'usage' metadata. "
            "For streaming calls, ensure final usage reporting is enabled and pass the completed usage payload."
        )
    return usage


def _require_token_int(usage: Any, field_name: str) -> int:
    if not _has_field(usage, field_name):
        raise AdapterError(f"Usage payload is missing required '{field_name}' count.")
    value = _read_field(usage, field_name)
    if value is None:
        raise AdapterError(
            f"Usage field '{field_name}' is None; missing token counts are not defaulted to zero."
        )
    if isinstance(value, bool) or not isinstance(value, int):
        raise AdapterError(
            f"Usage field '{field_name}' must be an integer, got {type(value).__name__}."
        )
    if value < 0:
        raise AdapterError(f"Usage field '{field_name}' cannot be negative.")
    return value


def _build_validated_payload(
    *,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    team: str,
    project: str,
    timestamp: datetime | str,
) -> dict[str, Any]:
    if isinstance(timestamp, datetime):
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise AdapterError("Timestamp must be timezone-aware.")

    try:
        validated = UsageCreate(
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            team=team,
            project=project,
            timestamp=timestamp,
        )
    except ValidationError as exc:
        raise AdapterError(f"Normalized usage failed schema validation: {exc}") from exc

    return validated.model_dump(mode="json", exclude={"source"})


def normalize_openai_usage(
    response: Any,
    team: str,
    project: str,
    timestamp: datetime | str,
) -> dict[str, Any]:
    """Normalize an OpenAI Responses API or Chat Completions API response into UsageCreate format."""
    usage = _require_usage_object(response)
    model = _require_non_empty_model(response)

    has_responses_fields = _has_field(usage, "input_tokens") or _has_field(
        usage, "output_tokens"
    )
    has_chat_fields = _has_field(usage, "prompt_tokens") or _has_field(
        usage, "completion_tokens"
    )

    if has_responses_fields and has_chat_fields:
        raise AdapterError(
            "Ambiguous OpenAI usage payload containing both Responses and Chat Completions token fields."
        )

    if has_responses_fields:
        input_tokens = _require_token_int(usage, "input_tokens")
        output_tokens = _require_token_int(usage, "output_tokens")
    elif has_chat_fields:
        input_tokens = _require_token_int(usage, "prompt_tokens")
        output_tokens = _require_token_int(usage, "completion_tokens")
    else:
        raise AdapterError(
            "Unrecognized OpenAI usage format: expected "
            "('input_tokens', 'output_tokens') for Responses API or "
            "('prompt_tokens', 'completion_tokens') for Chat Completions API."
        )

    return _build_validated_payload(
        provider="openai",
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        team=team,
        project=project,
        timestamp=timestamp,
    )


def normalize_anthropic_usage(
    response: Any,
    team: str,
    project: str,
    timestamp: datetime | str,
) -> dict[str, Any]:
    """Normalize an Anthropic Claude Messages API response into UsageCreate format."""
    usage = _require_usage_object(response)
    model = _require_non_empty_model(response)

    input_tokens = _require_token_int(usage, "input_tokens")
    output_tokens = _require_token_int(usage, "output_tokens")

    return _build_validated_payload(
        provider="anthropic",
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        team=team,
        project=project,
        timestamp=timestamp,
    )


def extract_gemini_usage_breakdown(response: Any) -> dict[str, int]:
    """Extract prompt, candidate, thinking, and total token counts from Gemini usage_metadata."""
    if response is None:
        raise AdapterError("Provider response cannot be None.")

    usage = _read_field(response, "usage_metadata")
    if usage is None:
        raise AdapterError("Gemini response is missing 'usage_metadata'.")

    prompt_tokens = _require_token_int(usage, "prompt_token_count")

    # thoughts_token_count is optional on non-thinking models; None means 0 thinking tokens.
    thinking_tokens = 0
    if _has_field(usage, "thoughts_token_count"):
        raw_thoughts = _read_field(usage, "thoughts_token_count")
        if raw_thoughts is not None:
            thinking_tokens = _require_token_int(usage, "thoughts_token_count")

    # total_token_count is optional metadata; validate if present and non-None.
    total_token_count: int | None = None
    if _has_field(usage, "total_token_count"):
        raw_total = _read_field(usage, "total_token_count")
        if raw_total is not None:
            total_token_count = _require_token_int(usage, "total_token_count")

    # candidates_token_count is required unless thinking consumed all output (verified by total_token_count).
    raw_candidates = (
        _read_field(usage, "candidates_token_count")
        if _has_field(usage, "candidates_token_count")
        else None
    )
    if raw_candidates is not None:
        candidate_tokens = _require_token_int(usage, "candidates_token_count")
    elif (
        thinking_tokens > 0
        and total_token_count is not None
        and total_token_count == prompt_tokens + thinking_tokens
    ):
        candidate_tokens = 0
    else:
        raise AdapterError(
            "Gemini usage_metadata is missing required 'candidates_token_count'; "
            "missing token counts are not fabricated."
        )

    output_tokens = candidate_tokens + thinking_tokens
    reported_total = (
        total_token_count
        if total_token_count is not None
        else prompt_tokens + output_tokens
    )

    return {
        "input_tokens": prompt_tokens,
        "candidate_tokens": candidate_tokens,
        "thinking_tokens": thinking_tokens,
        "output_tokens": output_tokens,
        "total_tokens": reported_total,
    }


def normalize_gemini_usage(
    response: Any,
    team: str,
    project: str,
    timestamp: datetime | str,
    *,
    fallback_model: str | None = None,
) -> dict[str, Any]:
    """Normalize a Google Gemini GenerateContentResponse into UsageCreate format.

    Billable thinking tokens (`thoughts_token_count`) are added to
    `candidates_token_count` to form `output_tokens`, matching Gemini output-rate billing
    without double counting `total_token_count`.
    """
    if response is None:
        raise AdapterError("Provider response cannot be None.")

    raw_model = _read_field(response, "model_version") or _read_field(response, "model")
    if isinstance(raw_model, str) and raw_model.strip():
        model = raw_model.strip()
    elif isinstance(fallback_model, str) and fallback_model.strip():
        model = fallback_model.strip()
    else:
        raise AdapterError(
            "Gemini response is missing a valid 'model_version' or 'model' identifier."
        )

    breakdown = extract_gemini_usage_breakdown(response)

    return _build_validated_payload(
        provider="gemini",
        model=model,
        input_tokens=breakdown["input_tokens"],
        output_tokens=breakdown["output_tokens"],
        team=team,
        project=project,
        timestamp=timestamp,
    )
