"""Offline demonstration of normalizing OpenAI and Anthropic responses and submitting to POST /usage.

No paid API keys are required. Uses fictional model identifiers and offline response fixtures.
Run offline normalization only:
    python scripts/example_adapters.py
Run and submit to a local running backend (http://localhost:8001):
    python scripts/example_adapters.py --submit --api-url http://localhost:8001
"""

import argparse
from datetime import UTC, datetime
from pathlib import Path
import sys
from types import SimpleNamespace

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.adapters import normalize_anthropic_usage, normalize_openai_usage


def build_offline_examples() -> list[dict]:
    """Create normalized usage payloads from offline provider response fixtures."""
    now = datetime.now(UTC)

    # 1. Simulated OpenAI Responses API SDK object
    openai_responses_sdk = SimpleNamespace(
        id="resp_demo_001",
        model="demo-openai",
        output_text="(response text omitted from tracking)",
        usage=SimpleNamespace(
            input_tokens=2000,
            output_tokens=500,
            total_tokens=2500,
            input_tokens_details=SimpleNamespace(cached_tokens=0),
            output_tokens_details=SimpleNamespace(reasoning_tokens=0),
        ),
    )

    # 2. Simulated OpenAI Chat Completions API dict payload
    openai_chat_dict = {
        "id": "chatcmpl-demo-002",
        "model": "demo-openai",
        "choices": [{"message": {"role": "assistant", "content": "ignored"}}],
        "usage": {
            "prompt_tokens": 1500,
            "completion_tokens": 400,
            "total_tokens": 1900,
        },
    }

    # 3. Simulated Anthropic Messages API SDK object
    anthropic_message_sdk = SimpleNamespace(
        id="msg_demo_003",
        type="message",
        role="assistant",
        model="demo-claude",
        content=[SimpleNamespace(type="text", text="ignored")],
        usage=SimpleNamespace(
            input_tokens=3000,
            output_tokens=800,
        ),
    )

    return [
        normalize_openai_usage(
            openai_responses_sdk,
            team="Engineering",
            project="CodeAssistant",
            timestamp=now,
        ),
        normalize_openai_usage(
            openai_chat_dict,
            team="Support",
            project="SupportPilot",
            timestamp=now,
        ),
        normalize_anthropic_usage(
            anthropic_message_sdk,
            team="Marketing",
            project="ContentAI",
            timestamp=now,
        ),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline LLM usage adapter example.")
    parser.add_argument(
        "--submit",
        action="store_true",
        help="Submit normalized payloads to POST /usage on a running backend.",
    )
    parser.add_argument(
        "--api-url",
        default="http://localhost:8001",
        help="Base URL of the running LLM Spend Tracker backend.",
    )
    args = parser.parse_args()

    payloads = build_offline_examples()
    for idx, payload in enumerate(payloads, start=1):
        print(f"Normalized payload #{idx}: {payload}")

    if args.submit:
        with httpx.Client(base_url=args.api_url, timeout=10.0) as client:
            for payload in payloads:
                resp = client.post("/usage", json=payload)
                resp.raise_for_status()
                print(f"Submitted -> id={resp.json()['id']}, cost={resp.json()['cost']}")


if __name__ == "__main__":
    main()
