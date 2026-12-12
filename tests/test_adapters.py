from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters import (
    AdapterError,
    extract_gemini_usage_breakdown,
    normalize_anthropic_usage,
    normalize_gemini_usage,
    normalize_openai_usage,
)
from app.schemas import UsageCreate


def test_normalize_openai_responses_api_sdk_object_and_dict() -> None:
    sdk_response = SimpleNamespace(
        id="resp_123",
        model="fictional-openai-pro",
        output_text="Secret prompt answer that must never be stored",
        usage=SimpleNamespace(
            input_tokens=2000,
            output_tokens=500,
            total_tokens=2500,
            input_tokens_details=SimpleNamespace(cached_tokens=400),
            output_tokens_details=SimpleNamespace(reasoning_tokens=150),
        ),
    )

    normalized_sdk = normalize_openai_usage(
        sdk_response,
        team="Engineering",
        project="CodeAssistant",
        timestamp=datetime(2026, 12, 1, 10, 30, tzinfo=UTC),
    )

    assert normalized_sdk == {
        "provider": "openai",
        "model": "fictional-openai-pro",
        "input_tokens": 2000,
        "output_tokens": 500,
        "team": "Engineering",
        "project": "CodeAssistant",
        "timestamp": "2026-12-01T10:30:00Z",
    }
    # Must validate cleanly against UsageCreate and omit prompt/completion text
    validated = UsageCreate.model_validate(normalized_sdk)
    assert validated.input_tokens == 2000
    assert validated.output_tokens == 500

    dict_response = {
        "id": "resp_456",
        "model": "fictional-openai-pro",
        "output": [{"content": [{"text": "Do not store"}]}],
        "usage": {
            "input_tokens": 1200,
            "output_tokens": 300,
            "total_tokens": 1500,
        },
    }
    normalized_dict = normalize_openai_usage(
        dict_response,
        team="Engineering",
        project="CodeAssistant",
        timestamp="2026-12-01T10:30:00Z",
    )
    assert normalized_dict["input_tokens"] == 1200
    assert normalized_dict["output_tokens"] == 300


def test_normalize_openai_chat_completions_api_object_and_dict() -> None:
    chat_sdk = SimpleNamespace(
        id="chatcmpl-123",
        model="fictional-openai-pro",
        choices=[SimpleNamespace(message=SimpleNamespace(content="Private text"))],
        usage=SimpleNamespace(
            prompt_tokens=1500,
            completion_tokens=400,
            total_tokens=1900,
            prompt_tokens_details=SimpleNamespace(cached_tokens=500),
            completion_tokens_details=SimpleNamespace(reasoning_tokens=100),
        ),
    )
    normalized = normalize_openai_usage(
        chat_sdk,
        team="Support",
        project="TicketBot",
        timestamp=datetime(2026, 12, 2, 16, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))),
    )
    assert normalized["provider"] == "openai"
    assert normalized["model"] == "fictional-openai-pro"
    assert normalized["input_tokens"] == 1500
    assert normalized["output_tokens"] == 400
    assert normalized["team"] == "Support"
    assert normalized["project"] == "TicketBot"

    chat_dict = {
        "model": "fictional-openai-pro",
        "usage": {
            "prompt_tokens": 800,
            "completion_tokens": 200,
            "total_tokens": 1000,
        },
    }
    normalized_dict = normalize_openai_usage(
        chat_dict,
        team="Support",
        project="TicketBot",
        timestamp="2026-12-02T10:30:00Z",
    )
    assert normalized_dict["input_tokens"] == 800
    assert normalized_dict["output_tokens"] == 200


def test_normalize_anthropic_messages_api_object_and_dict() -> None:
    anthropic_sdk = SimpleNamespace(
        id="msg_01ABC",
        type="message",
        role="assistant",
        model="fictional-claude-sonnet",
        content=[SimpleNamespace(type="text", text="Private model output")],
        usage=SimpleNamespace(
            input_tokens=3000,
            output_tokens=600,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=0,
        ),
    )
    normalized_sdk = normalize_anthropic_usage(
        anthropic_sdk,
        team="Marketing",
        project="ContentAI",
        timestamp=datetime(2026, 12, 3, 9, 15, tzinfo=UTC),
    )
    assert normalized_sdk == {
        "provider": "anthropic",
        "model": "fictional-claude-sonnet",
        "input_tokens": 3000,
        "output_tokens": 600,
        "team": "Marketing",
        "project": "ContentAI",
        "timestamp": "2026-12-03T09:15:00Z",
    }

    anthropic_dict = {
        "id": "msg_02XYZ",
        "type": "message",
        "model": "fictional-claude-sonnet",
        "usage": {
            "input_tokens": 500,
            "output_tokens": 100,
        },
    }
    normalized_dict = normalize_anthropic_usage(
        anthropic_dict,
        team="Marketing",
        project="ContentAI",
        timestamp="2026-12-03T09:15:00Z",
    )
    assert normalized_dict["input_tokens"] == 500
    assert normalized_dict["output_tokens"] == 100


def test_adapter_end_to_end_submission_to_usage_endpoint(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    openai_resp = {
        "model": "fictional-openai-pro",
        "usage": {"input_tokens": 1_000_000, "output_tokens": 250_000},
    }
    anthropic_resp = {
        "model": "fictional-claude-sonnet",
        "usage": {"input_tokens": 1_000_000, "output_tokens": 200_000},
    }

    payload_1 = normalize_openai_usage(
        openai_resp,
        team="Engineering",
        project="CodeAssistant",
        timestamp="2026-12-05T10:00:00Z",
    )
    payload_2 = normalize_anthropic_usage(
        anthropic_resp,
        team="Engineering",
        project="CodeAssistant",
        timestamp="2026-12-05T11:00:00Z",
    )

    r1 = client.post("/usage", json=payload_1)
    assert r1.status_code == 201
    # 1M * 2 + 0.25M * 8 = 4.0
    assert Decimal(r1.json()["cost"]) == Decimal("4.000000000000")

    r2 = client.post("/usage", json=payload_2)
    assert r2.status_code == 201
    # 1M * 3 + 0.2M * 15 = 6.0
    assert Decimal(r2.json()["cost"]) == Decimal("6.000000000000")


def test_adapter_rejects_missing_malformed_or_ambiguous_usage() -> None:
    ts = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    # Missing usage
    with pytest.raises(AdapterError):
        normalize_openai_usage({"model": "fictional-openai-pro"}, "Eng", "App", ts)

    # None usage (e.g. streaming chunk before final chunk)
    with pytest.raises(AdapterError):
        normalize_openai_usage({"model": "fictional-openai-pro", "usage": None}, "Eng", "App", ts)

    # Missing output_tokens must NOT default to zero
    with pytest.raises(AdapterError):
        normalize_openai_usage(
            {"model": "fictional-openai-pro", "usage": {"input_tokens": 100}},
            "Eng",
            "App",
            ts,
        )

    # None token count must NOT default to zero
    with pytest.raises(AdapterError):
        normalize_anthropic_usage(
            {"model": "fictional-claude-sonnet", "usage": {"input_tokens": 100, "output_tokens": None}},
            "Eng",
            "App",
            ts,
        )

    # Missing model
    with pytest.raises(AdapterError):
        normalize_anthropic_usage(
            {"usage": {"input_tokens": 100, "output_tokens": 50}},
            "Eng",
            "App",
            ts,
        )

    # Non-integer / boolean token count
    with pytest.raises(AdapterError):
        normalize_openai_usage(
            {"model": "fictional-openai-pro", "usage": {"prompt_tokens": True, "completion_tokens": 10}},
            "Eng",
            "App",
            ts,
        )

    # Ambiguous mixed OpenAI token schema
    with pytest.raises(AdapterError):
        normalize_openai_usage(
            {
                "model": "fictional-openai-pro",
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                },
            },
            "Eng",
            "App",
            ts,
        )

    # Naive timestamp rejected
    with pytest.raises(AdapterError):
        normalize_openai_usage(
            {"model": "fictional-openai-pro", "usage": {"input_tokens": 10, "output_tokens": 5}},
            "Eng",
            "App",
            datetime(2026, 12, 1, 10, 0),
        )

    # Empty team rejected
    with pytest.raises(AdapterError):
        normalize_anthropic_usage(
            {"model": "fictional-claude-sonnet", "usage": {"input_tokens": 10, "output_tokens": 5}},
            "   ",
            "App",
            ts,
        )


def test_normalize_gemini_usage_with_and_without_thinking_tokens() -> None:
    # 1. SDK-like GenerateContentResponse with thinking tokens (not double counted)
    gemini_thinking_sdk = SimpleNamespace(
        model_version="gemini-3.1-flash-lite",
        text="Gemini answer omitted from ledger",
        usage_metadata=SimpleNamespace(
            prompt_token_count=1000,
            candidates_token_count=200,
            thoughts_token_count=300,
            total_token_count=1500,
        ),
    )

    normalized = normalize_gemini_usage(
        gemini_thinking_sdk,
        team="Engineering",
        project="CodeAssistant",
        timestamp=datetime(2026, 12, 12, 10, 0, tzinfo=UTC),
    )
    assert normalized == {
        "provider": "gemini",
        "model": "gemini-3.1-flash-lite",
        "input_tokens": 1000,
        "output_tokens": 500,  # 200 candidate + 300 thinking
        "team": "Engineering",
        "project": "CodeAssistant",
        "timestamp": "2026-12-12T10:00:00Z",
    }
    validated = UsageCreate.model_validate(normalized)
    assert validated.output_tokens == 500

    breakdown = extract_gemini_usage_breakdown(gemini_thinking_sdk)
    assert breakdown == {
        "input_tokens": 1000,
        "candidate_tokens": 200,
        "thinking_tokens": 300,
        "output_tokens": 500,
        "total_tokens": 1500,
    }

    # 2. Dict payload without thoughts_token_count (non-thinking request)
    gemini_dict = {
        "model_version": "gemini-2.5-flash-lite",
        "usage_metadata": {
            "prompt_token_count": 400,
            "candidates_token_count": 80,
            "thoughts_token_count": None,
            "total_token_count": 480,
        },
    }
    normalized_dict = normalize_gemini_usage(
        gemini_dict,
        team="Research",
        project="Eval",
        timestamp="2026-12-12T11:00:00Z",
    )
    assert normalized_dict["input_tokens"] == 400
    assert normalized_dict["output_tokens"] == 80


def test_normalize_gemini_rejects_missing_metadata_or_counts() -> None:
    ts = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)

    with pytest.raises(AdapterError):
        normalize_gemini_usage({"model_version": "gemini-3.1-flash-lite"}, "Eng", "App", ts)

    with pytest.raises(AdapterError):
        normalize_gemini_usage(
            {
                "model_version": "gemini-3.1-flash-lite",
                "usage_metadata": {"prompt_token_count": None, "candidates_token_count": 10},
            },
            "Eng",
            "App",
            ts,
        )

    with pytest.raises(AdapterError):
        normalize_gemini_usage(
            {
                "model_version": "gemini-3.1-flash-lite",
                "usage_metadata": {"prompt_token_count": 100, "candidates_token_count": None},
            },
            "Eng",
            "App",
            ts,
        )

    with pytest.raises(AdapterError):
        normalize_gemini_usage(
            {
                "usage_metadata": {"prompt_token_count": 100, "candidates_token_count": 10},
            },
            "Eng",
            "App",
            ts,
        )
