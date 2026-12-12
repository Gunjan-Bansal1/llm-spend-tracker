from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Price


def test_create_valid_model_pricing(client: TestClient) -> None:
    response = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-model-alpha",
            "input_price_per_million": "2.500000",
            "output_price_per_million": "10.000000",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "openai"
    assert data["model"] == "fictional-model-alpha"
    assert Decimal(data["input_price_per_million"]) == Decimal("2.500000")
    assert Decimal(data["output_price_per_million"]) == Decimal("10.000000")
    assert isinstance(data["id"], int)


def test_upsert_updates_existing_price_without_duplicates(
    client: TestClient,
    db_session: Session,
) -> None:
    first = client.post(
        "/prices",
        json={
            "provider": "anthropic",
            "model": "fictional-claude-mini",
            "input_price_per_million": "1.000000",
            "output_price_per_million": "5.000000",
        },
    )
    assert first.status_code == 200

    second = client.post(
        "/prices",
        json={
            "provider": "anthropic",
            "model": "fictional-claude-mini",
            "input_price_per_million": "1.500000",
            "output_price_per_million": "6.000000",
        },
    )
    assert second.status_code == 200

    updated = second.json()
    assert updated["id"] == first.json()["id"]
    assert Decimal(updated["input_price_per_million"]) == Decimal("1.500000")
    assert Decimal(updated["output_price_per_million"]) == Decimal("6.000000")

    row_count = db_session.scalar(select(func.count()).select_from(Price))
    assert row_count == 1


def test_reject_negative_pricing(client: TestClient) -> None:
    neg_input = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-neg",
            "input_price_per_million": "-0.01",
            "output_price_per_million": "1.00",
        },
    )
    assert neg_input.status_code == 422

    neg_output = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-neg",
            "input_price_per_million": "1.00",
            "output_price_per_million": "-1.00",
        },
    )
    assert neg_output.status_code == 422


def test_reject_missing_fields(client: TestClient) -> None:
    response = client.post(
        "/prices",
        json={
            "provider": "openai",
            "input_price_per_million": "1.00",
        },
    )
    assert response.status_code == 422


def test_reject_unsupported_decimal_precision(client: TestClient) -> None:
    # Column supports up to 6 decimal places (Numeric(18, 6))
    too_many_decimals = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-precision",
            "input_price_per_million": "1.1234567",
            "output_price_per_million": "2.000000",
        },
    )
    assert too_many_decimals.status_code == 422


def test_reject_empty_whitespace_and_extra_fields(client: TestClient) -> None:
    blank_provider = client.post(
        "/prices",
        json={
            "provider": "   ",
            "model": "fictional-model",
            "input_price_per_million": "1.0",
            "output_price_per_million": "2.0",
        },
    )
    assert blank_provider.status_code == 422

    extra_field = client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-model",
            "input_price_per_million": "1.0",
            "output_price_per_million": "2.0",
            "currency": "USD",
        },
    )
    assert extra_field.status_code == 422


def test_list_configured_prices_ordered(client: TestClient) -> None:
    client.post(
        "/prices",
        json={
            "provider": "openai",
            "model": "fictional-z",
            "input_price_per_million": "1.000000",
            "output_price_per_million": "2.000000",
        },
    )
    client.post(
        "/prices",
        json={
            "provider": "anthropic",
            "model": "fictional-a",
            "input_price_per_million": "3.000000",
            "output_price_per_million": "15.000000",
        },
    )

    resp = client.get("/prices")
    assert resp.status_code == 200
    rows = resp.json()
    assert [(r["provider"], r["model"]) for r in rows] == [
        ("anthropic", "fictional-a"),
        ("openai", "fictional-z"),
    ]
