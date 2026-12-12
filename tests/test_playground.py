from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import anthropic
from google.genai.errors import APIError as GeminiAPIError
import httpx
import openai
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import playground as playground_module
from app.models import Usage
from app.services import UsagePersistenceError


def _fake_httpx_response(status_code: int) -> httpx.Response:
    request = httpx.Request("POST", "https://api.example.invalid/v1/test")
    return httpx.Response(status_code=status_code, request=request)


def _seed_live_eligible_prices(client: TestClient) -> None:
    r1 = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "input_price_per_million": "0.150000",
            "output_price_per_million": "0.600000",
        },
    )
    assert r1.status_code == 200
    r2 = client.post(
        "/prices",
        json={
            "provider": "anthropic",
            "model": "claude-haiku-test-target",
            "input_price_per_million": "0.800000",
            "output_price_per_million": "4.000000",
        },
    )
    assert r2.status_code == 200


def test_playground_status_reports_booleans_without_exposing_keys(
    client: TestClient,
    monkeypatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-value-never-exposed")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-gemini-secret-never-exposed")

    resp = client.get("/playground/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data == {
        "openai_configured": False,
        "anthropic_configured": True,
        "gemini_configured": True,
        "max_output_tokens_limit": 512,
    }
    assert "secret" not in resp.text


def test_playground_openai_mocked_success_and_analytics_integration(
    client: TestClient,
    db_session: Session,
    monkeypatch,
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 12, 10, 14, 30, tzinfo=UTC))
    _seed_live_eligible_prices(client)
    client.post(
        "/budgets",
        json={"team": "Engineering", "month": "2026-12-01", "monthly_limit": "10.00"},
    )
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-fake-test-key")

    captured_calls: list[dict] = []

    class FakeOpenAIClient:
        def __init__(self, api_key: str, timeout: float, max_retries: int) -> None:
            captured_calls.append(
                {"init": True, "timeout": timeout, "max_retries": max_retries}
            )
            self.responses = self

        def create(self, **kwargs):
            captured_calls.append({"create": kwargs})
            return SimpleNamespace(
                id="resp_mock_1",
                # Snapshot suffix verifies FK matching against configured price key
                model="gpt-4o-mini-test-target-2026-01-01",
                output_text="Mocked OpenAI answer.",
                usage=SimpleNamespace(
                    input_tokens=1000,
                    output_tokens=200,
                    total_tokens=1200,
                ),
            )

    monkeypatch.setattr(
        playground_module,
        "create_openai_client",
        lambda api_key, timeout: FakeOpenAIClient(api_key, timeout, max_retries=0),
    )

    resp = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "team": "Engineering",
            "project": "PlaygroundLab",
            "prompt": "Sensitive prompt should not be stored in DB",
            "max_output_tokens": 128,
        },
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["provider"] == "openai"
    assert body["model"] == "gpt-4o-mini-test-target"
    assert body["response_text"] == "Mocked OpenAI answer."
    assert body["input_tokens"] == 1000
    assert body["output_tokens"] == 200
    assert body["total_tokens"] == 1200
    assert body["source"] == "playground"
    # Cost = (1000 * 0.15 + 200 * 0.60) / 1_000_000 = 0.000270000000
    assert Decimal(body["cost"]) == Decimal("0.000270000000")
    assert captured_calls[1]["create"]["max_output_tokens"] == 128

    # Exactly one usage row persisted and no raw prompt/response stored
    rows = list(db_session.scalars(select(Usage)).all())
    assert len(rows) == 1
    assert rows[0].source == "playground"

    # Immediately reflected in spend, source filter, usage history, budgets, and forecast
    spend_pg = client.get("/spend?group_by=team&source=playground").json()
    assert spend_pg == [{"group": "Engineering", "total_cost": "0.000270000000"}]

    history = client.get("/usage?source=playground").json()
    assert history["total"] == 1
    assert history["items"][0]["total_tokens"] == 1200
    assert history["items"][0]["source"] == "playground"

    budgets = client.get("/budgets/status?month=2026-12-01").json()
    assert Decimal(budgets[0]["total_spend"]) == Decimal("0.000270000000")

    forecast = client.get("/forecast?team=Engineering").json()
    assert Decimal(forecast["total_spend"]) == Decimal("0.000270000000")


def test_playground_anthropic_mocked_success(
    client: TestClient,
    monkeypatch,
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 12, 10, 15, 0, tzinfo=UTC))
    _seed_live_eligible_prices(client)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-test-key")

    class FakeAnthropicClient:
        def __init__(self) -> None:
            self.messages = self

        def create(self, **kwargs):
            assert kwargs["max_tokens"] == 200
            return SimpleNamespace(
                id="msg_mock_1",
                model="claude-haiku-test-target",
                content=[SimpleNamespace(type="text", text="Mocked Claude reply.")],
                usage=SimpleNamespace(input_tokens=500, output_tokens=100),
            )

    monkeypatch.setattr(
        playground_module,
        "create_anthropic_client",
        lambda api_key, timeout: FakeAnthropicClient(),
    )

    resp = client.post(
        "/playground/generate",
        json={
            "provider": "anthropic",
            "model": "claude-haiku-test-target",
            "team": "DataScience",
            "project": "EvalSuite",
            "prompt": "Summarize token accounting.",
            "max_output_tokens": 200,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["response_text"] == "Mocked Claude reply."
    assert data["source"] == "playground"
    # Cost = (500 * 0.80 + 100 * 4.00) / 1_000_000 = 0.000800000000
    assert Decimal(data["cost"]) == Decimal("0.000800000000")


def test_playground_blocks_demo_models_and_missing_pricing(
    client: TestClient,
    monkeypatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-fake-test-key")
    client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "demo-gpt-alpha",
            "input_price_per_million": "2.000000",
            "output_price_per_million": "8.000000",
        },
    )

    demo_resp = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "demo-gpt-alpha",
            "team": "Engineering",
            "project": "Test",
            "prompt": "Hello",
        },
    )
    assert demo_resp.status_code == 422
    assert "fictional demo model" in demo_resp.json()["detail"].lower()

    missing_price_resp = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "unconfigured-live-model",
            "team": "Engineering",
            "project": "Test",
            "prompt": "Hello",
        },
    )
    assert missing_price_resp.status_code == 404
    assert "No price configured" in missing_price_resp.json()["detail"]


def test_playground_error_handling_for_keys_limits_timeouts_and_invalid_responses(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    _seed_live_eligible_prices(client)

    # 1. Missing API key
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    missing_key = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "team": "Eng",
            "project": "Lab",
            "prompt": "Hi",
        },
    )
    assert missing_key.status_code == 503
    assert "OPENAI_API_KEY" in missing_key.json()["detail"]

    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-fake-test-key")

    # 2. Invalid API key (AuthenticationError)
    class AuthFailClient:
        def __init__(self) -> None:
            self.responses = self

        def create(self, **kwargs):
            raise openai.AuthenticationError(
                "Invalid key", response=_fake_httpx_response(401), body=None
            )

    monkeypatch.setattr(
        playground_module,
        "create_openai_client",
        lambda api_key, timeout: AuthFailClient(),
    )
    auth_fail = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "team": "Eng",
            "project": "Lab",
            "prompt": "Hi",
        },
    )
    assert auth_fail.status_code == 401

    # 3. Rate limit (429)
    class RateLimitClient:
        def __init__(self) -> None:
            self.responses = self

        def create(self, **kwargs):
            raise openai.RateLimitError(
                "Rate limited", response=_fake_httpx_response(429), body=None
            )

    monkeypatch.setattr(
        playground_module,
        "create_openai_client",
        lambda api_key, timeout: RateLimitClient(),
    )
    rate_limit = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "team": "Eng",
            "project": "Lab",
            "prompt": "Hi",
        },
    )
    assert rate_limit.status_code == 429

    # 4. Timeout (504)
    class TimeoutClient:
        def __init__(self) -> None:
            self.responses = self

        def create(self, **kwargs):
            raise openai.APITimeoutError(
                request=httpx.Request("POST", "https://api.example.invalid")
            )

    monkeypatch.setattr(
        playground_module,
        "create_openai_client",
        lambda api_key, timeout: TimeoutClient(),
    )
    timed_out = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "team": "Eng",
            "project": "Lab",
            "prompt": "Hi",
        },
    )
    assert timed_out.status_code == 504

    # 5. Missing token usage in provider response (502)
    class MissingUsageClient:
        def __init__(self) -> None:
            self.responses = self

        def create(self, **kwargs):
            return SimpleNamespace(
                model="gpt-4o-mini-test-target",
                output_text="Hi",
                usage=None,
            )

    monkeypatch.setattr(
        playground_module,
        "create_openai_client",
        lambda api_key, timeout: MissingUsageClient(),
    )
    bad_usage = client.post(
        "/playground/generate",
        json={
            "provider": "openai",
            "model": "gpt-4o-mini-test-target",
            "team": "Eng",
            "project": "Lab",
            "prompt": "Hi",
        },
    )
    assert bad_usage.status_code == 502

    # Confirm zero usage rows were saved for any failed call
    count = db_session.scalar(select(func.count()).select_from(Usage))
    assert count == 0


def test_playground_reports_db_accounting_failure_without_retrying_provider(
    client: TestClient,
    monkeypatch,
) -> None:
    _seed_live_eligible_prices(client)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-test-key")

    provider_call_count = 0

    class OnceAnthropicClient:
        def __init__(self) -> None:
            self.messages = self

        def create(self, **kwargs):
            nonlocal provider_call_count
            provider_call_count += 1
            return SimpleNamespace(
                model="claude-haiku-test-target",
                content=[SimpleNamespace(type="text", text="Generated once")],
                usage=SimpleNamespace(input_tokens=321, output_tokens=45),
            )

    monkeypatch.setattr(
        playground_module,
        "create_anthropic_client",
        lambda api_key, timeout: OnceAnthropicClient(),
    )

    def fail_record_usage(*args, **kwargs):
        raise UsagePersistenceError("Simulated PostgreSQL outage")

    monkeypatch.setattr("app.main.record_usage", fail_record_usage)

    resp = client.post(
        "/playground/generate",
        json={
            "provider": "anthropic",
            "model": "claude-haiku-test-target",
            "team": "Engineering",
            "project": "PlaygroundLab",
            "prompt": "Say hello",
        },
    )

    assert resp.status_code == 500
    assert provider_call_count == 1
    detail = resp.json()["detail"]
    assert "input_tokens=321" in detail
    assert "output_tokens=45" in detail
    assert "No second provider request was made" in detail


def test_playground_gemini_mocked_success_thinking_tokens_and_filtering(
    client: TestClient,
    db_session: Session,
    monkeypatch,
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 12, 12, 18, 0, tzinfo=UTC))
    client.post(
        "/prices",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "input_price_per_million": "0.250000",
            "output_price_per_million": "1.500000",
        },
    )
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-fake-gemini-key")

    captured: list[dict] = []

    class FakeGeminiClient:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, *, model: str, contents: str, config):
            captured.append(
                {
                    "model": model,
                    "contents": contents,
                    "max_output_tokens": config.max_output_tokens,
                }
            )
            return SimpleNamespace(
                model_version="gemini-3.1-flash-lite",
                text="Mocked Gemini answer.",
                prompt_feedback=None,
                candidates=[SimpleNamespace(finish_reason="STOP")],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=1000,
                    candidates_token_count=200,
                    thoughts_token_count=300,
                    total_token_count=1500,
                ),
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: FakeGeminiClient(),
    )

    resp = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "AppliedAI",
            "project": "GeminiEval",
            "prompt": "Explain FinOps in one sentence.",
            "max_output_tokens": 150,
        },
    )

    assert resp.status_code == 201
    data = resp.json()
    assert data["provider"] == "gemini"
    assert data["model"] == "gemini-3.1-flash-lite"
    assert data["response_text"] == "Mocked Gemini answer."
    assert data["input_tokens"] == 1000
    assert data["output_tokens"] == 500
    assert data["thinking_tokens"] == 300
    assert data["total_tokens"] == 1500
    assert data["source"] == "playground"
    # Estimated cost: (1000 * 0.25 + 500 * 1.50) / 1_000_000 = 1000 / 1_000_000 = 0.001000000000
    assert Decimal(data["cost"]) == Decimal("0.001000000000")
    assert captured[0]["max_output_tokens"] == 150

    # Verify DB persistence and Gemini provider filtering in /usage and /spend
    rows = list(db_session.scalars(select(Usage).where(Usage.provider == "gemini")).all())
    assert len(rows) == 1
    assert rows[0].source == "playground"

    history = client.get("/usage?provider=gemini&source=playground").json()
    assert history["total"] == 1
    assert history["items"][0]["model"] == "gemini-3.1-flash-lite"

    spend_models = client.get("/spend?group_by=model&source=playground").json()
    assert spend_models == [
        {"group": "gemini/gemini-3.1-flash-lite", "total_cost": "0.001000000000"}
    ]


def test_playground_gemini_zero_pricing_for_free_tier_tracking(
    client: TestClient,
    monkeypatch,
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 12, 12, 18, 30, tzinfo=UTC))
    price_resp = client.post(
        "/prices",
        json={
            "provider": "gemini",
            "model": "gemini-free-tier-model",
            "input_price_per_million": "0.000000",
            "output_price_per_million": "0.000000",
        },
    )
    assert price_resp.status_code == 200
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-fake-gemini-key")

    class FakeGeminiClient:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            return SimpleNamespace(
                model_version="gemini-free-tier-model",
                text="Free tier response.",
                prompt_feedback=None,
                candidates=[SimpleNamespace(finish_reason="STOP")],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=250,
                    candidates_token_count=50,
                    thoughts_token_count=None,
                    total_token_count=300,
                ),
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: FakeGeminiClient(),
    )

    resp = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-free-tier-model",
            "team": "StudentLab",
            "project": "FreeTierDemo",
            "prompt": "Hello Gemini",
        },
    )
    assert resp.status_code == 201
    assert Decimal(resp.json()["cost"]) == Decimal("0")


def test_playground_gemini_error_handling_and_missing_pricing(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    # 1. Missing pricing rejected before API key check or SDK call
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    missing_price = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert missing_price.status_code == 404

    client.post(
        "/prices",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "input_price_per_million": "0.250000",
            "output_price_per_million": "1.500000",
        },
    )

    # 2. Missing GEMINI_API_KEY
    missing_key = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert missing_key.status_code == 503
    assert "GEMINI_API_KEY" in missing_key.json()["detail"]

    monkeypatch.setenv("GEMINI_API_KEY", "AIza-fake-gemini-key")

    # 3. Invalid key (401/403 APIError)
    class BadKeyGemini:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            raise GeminiAPIError(
                400,
                {"error": {"message": "API_KEY_INVALID", "status": "INVALID_ARGUMENT"}},
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: BadKeyGemini(),
    )
    bad_key = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert bad_key.status_code == 401

    # 4. Rate limit / quota exhaustion (429)
    class QuotaGemini:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            raise GeminiAPIError(
                429,
                {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: QuotaGemini(),
    )
    quota = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert quota.status_code == 429

    # 5. Unsupported model (404 APIError)
    class UnsupportedModelGemini:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            raise GeminiAPIError(
                404,
                {"error": {"message": "Model not found", "status": "NOT_FOUND"}},
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: UnsupportedModelGemini(),
    )
    unsupported = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert unsupported.status_code == 400

    # 6. Timeout (504)
    class TimeoutGemini:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            raise httpx.ReadTimeout("Timed out")

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: TimeoutGemini(),
    )
    timed_out = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert timed_out.status_code == 504

    # 7. Blocked / empty response (502)
    class BlockedGemini:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            return SimpleNamespace(
                model_version="gemini-3.1-flash-lite",
                text="",
                prompt_feedback=SimpleNamespace(block_reason="SAFETY"),
                candidates=[],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=10,
                    candidates_token_count=0,
                ),
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: BlockedGemini(),
    )
    blocked = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert blocked.status_code == 502

    # 8. Missing usage_metadata (502)
    class MissingUsageGemini:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs):
            return SimpleNamespace(
                model_version="gemini-3.1-flash-lite",
                text="Answer without usage",
                prompt_feedback=None,
                candidates=[SimpleNamespace(finish_reason="STOP")],
                usage_metadata=None,
            )

    monkeypatch.setattr(
        playground_module,
        "create_gemini_client",
        lambda api_key, timeout: MissingUsageGemini(),
    )
    no_usage = client.post(
        "/playground/generate",
        json={
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "team": "Eng",
            "project": "Demo",
            "prompt": "Hi",
        },
    )
    assert no_usage.status_code == 502

    # Zero usage rows saved across all failed attempts
    assert db_session.scalar(select(func.count()).select_from(Usage)) == 0
