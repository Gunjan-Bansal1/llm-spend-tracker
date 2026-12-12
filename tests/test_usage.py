from decimal import Decimal

from fastapi.testclient import TestClient


def test_ingest_valid_openai_usage_and_exact_cost(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    # OpenAI fictional price: input=2/M, output=8/M
    # Cost = (1_000_000 * 2 + 500_000 * 8) / 1_000_000 = 6.000000000000
    response = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1_000_000,
            "output_tokens": 500_000,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-10T10:30:00Z",
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["provider"] == "openai"
    assert data["model"] == "fictional-openai-pro"
    assert Decimal(data["cost"]) == Decimal("6.000000000000")


def test_ingest_valid_anthropic_usage(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    # Anthropic fictional price: input=3/M, output=15/M
    # Cost = (2_000_000 * 3 + 1_000_000 * 15) / 1_000_000 = 21.0
    response = client.post(
        "/usage",
        json={
            "provider": "anthropic",
            "model": "fictional-claude-sonnet",
            "input_tokens": 2_000_000,
            "output_tokens": 1_000_000,
            "team": "Marketing",
            "project": "ContentAI",
            "timestamp": "2026-01-11T12:00:00Z",
        },
    )

    assert response.status_code == 201
    assert Decimal(response.json()["cost"]) == Decimal("21.000000000000")


def test_fractional_cent_precision_preserved(client: TestClient) -> None:
    client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-micro",
            "input_price_per_million": "0.150000",
            "output_price_per_million": "0.600000",
        },
    )

    # Cost = (123 * 0.15 + 45 * 0.60) / 1_000_000 = (18.45 + 27.00) / 1_000_000 = 0.00004545
    response = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-micro",
            "input_tokens": 123,
            "output_tokens": 45,
            "team": "Research",
            "project": "EvalBench",
            "timestamp": "2026-01-12T08:00:00Z",
        },
    )

    assert response.status_code == 201
    assert Decimal(response.json()["cost"]) == Decimal("0.000045450000")


def test_zero_token_handling(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    response = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 0,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "HealthCheck",
            "timestamp": "2026-01-12T09:00:00Z",
        },
    )

    assert response.status_code == 201
    assert Decimal(response.json()["cost"]) == Decimal("0")


def test_reject_negative_tokens(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    neg_input = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": -1,
            "output_tokens": 100,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-12T09:00:00Z",
        },
    )
    assert neg_input.status_code == 422

    neg_output = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 100,
            "output_tokens": -5,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-12T09:00:00Z",
        },
    )
    assert neg_output.status_code == 422


def test_reject_non_integer_tokens(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    for bad_val in [10.5, "100", True]:
        response = client.post(
            "/usage",
            json={
                "provider": "openai",
                "model": "fictional-openai-pro",
                "input_tokens": bad_val,
                "output_tokens": 50,
                "team": "Engineering",
                "project": "CodeAssistant",
                "timestamp": "2026-01-12T09:00:00Z",
            },
        )
        assert response.status_code == 422


def test_reject_unknown_model_with_understandable_error(client: TestClient) -> None:
    response = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "nonexistent-model",
            "input_tokens": 100,
            "output_tokens": 50,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-12T09:00:00Z",
        },
    )

    assert response.status_code == 404
    assert "No price configured" in response.json()["detail"]


def test_reject_unexpected_caller_provided_cost(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    response = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1000,
            "output_tokens": 500,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-12T09:00:00Z",
            "cost": "0.01",
        },
    )
    assert response.status_code == 422


def test_reject_missing_team_and_project(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    response = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1000,
            "output_tokens": 500,
            "timestamp": "2026-01-12T09:00:00Z",
        },
    )
    assert response.status_code == 422


def test_historical_stored_cost_unchanged_after_price_update(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    # First usage at 2/M input, 8/M output -> 1M input + 0 output = 2.0
    first_usage = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1_000_000,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-01T10:00:00Z",
        },
    )
    assert first_usage.status_code == 201
    assert Decimal(first_usage.json()["cost"]) == Decimal("2.000000000000")

    # Update pricing to 10/M input, 20/M output
    price_update = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_price_per_million": "10.000000",
            "output_price_per_million": "20.000000",
        },
    )
    assert price_update.status_code == 200

    # New usage uses updated rate -> 10.0
    second_usage = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1_000_000,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-02T10:00:00Z",
        },
    )
    assert second_usage.status_code == 201
    assert Decimal(second_usage.json()["cost"]) == Decimal("10.000000000000")

    # Historical total for Engineering must be 2.0 + 10.0 = 12.0 (not 20.0)
    spend = client.get("/spend?group_by=team").json()
    assert spend == [{"group": "Engineering", "total_cost": "12.000000000000"}]


def test_reject_naive_or_invalid_timestamp(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    naive_ts = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 100,
            "output_tokens": 50,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-12T09:00:00",
        },
    )
    assert naive_ts.status_code == 422

    bad_ts = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 100,
            "output_tokens": 50,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "not-a-timestamp",
        },
    )
    assert bad_ts.status_code == 422


def test_usage_history_pagination_ordering_and_filters(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    entries = [
        {
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1000,
            "output_tokens": 500,
            "team": "Engineering",
            "project": "Alpha",
            "timestamp": "2026-12-01T10:00:00Z",
        },
        {
            "provider": "anthropic",
            "model": "fictional-claude-sonnet",
            "input_tokens": 2000,
            "output_tokens": 100,
            "team": "Support",
            "project": "Beta",
            "timestamp": "2026-12-02T10:00:00Z",
            "source": "demo",
        },
        {
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 300,
            "output_tokens": 200,
            "team": "Engineering",
            "project": "Gamma",
            "timestamp": "2026-12-03T10:00:00Z",
        },
    ]
    for item in entries:
        r = client.post("/usage", json=item)
        assert r.status_code == 201

    page_1 = client.get("/usage?limit=2&offset=0").json()
    assert page_1["total"] == 3
    assert [row["project"] for row in page_1["items"]] == ["Gamma", "Beta"]
    assert page_1["items"][0]["total_tokens"] == 500
    assert page_1["items"][0]["source"] == "manual"
    assert page_1["items"][1]["source"] == "demo"

    page_2 = client.get("/usage?limit=2&offset=2").json()
    assert [row["project"] for row in page_2["items"]] == ["Alpha"]

    filtered = client.get("/usage?team=Engineering&provider=openai&source=manual").json()
    assert filtered["total"] == 2
    assert [row["project"] for row in filtered["items"]] == ["Gamma", "Alpha"]

    # Reject attempting to spoof 'playground' source directly via POST /usage
    spoof = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 100,
            "output_tokens": 50,
            "team": "Engineering",
            "project": "Alpha",
            "timestamp": "2026-12-04T10:00:00Z",
            "source": "playground",
        },
    )
    assert spoof.status_code == 422
