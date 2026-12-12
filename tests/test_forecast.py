from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient


def test_forecast_run_rate_and_future_usage_excluded(
    client: TestClient,
    sample_prices: dict[str, dict],
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 5, 10, 12, 0, tzinfo=UTC))

    # 10 days elapsed in a 31-day month; past spend = 20.00 -> avg 2.00/day -> forecast 62.00
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 10_000_000,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-05-05T10:00:00Z",
        },
    )
    # Future usage later in the same month must be excluded from month-to-date forecast
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 50_000_000,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-05-20T10:00:00Z",
        },
    )

    resp = client.get("/forecast?team=Engineering")
    assert resp.status_code == 200
    data = resp.json()
    assert data["team"] == "Engineering"
    assert data["month"] == "2026-05-01"
    assert Decimal(data["total_spend"]) == Decimal("20.000000000000")
    assert data["days_elapsed"] == 10
    assert data["days_in_month"] == 31
    assert Decimal(data["average_daily_spend"]) == Decimal("2.00")
    assert Decimal(data["forecasted_spend"]) == Decimal("62.00")


def test_forecast_zero_spend_and_unknown_team(
    client: TestClient,
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 5, 10, 12, 0, tzinfo=UTC))

    resp = client.get("/forecast?team=UnknownTeam")
    assert resp.status_code == 200
    data = resp.json()
    assert data["team"] == "UnknownTeam"
    assert data["month"] == "2026-05-01"
    assert Decimal(data["total_spend"]) == Decimal("0")
    assert Decimal(data["average_daily_spend"]) == Decimal("0.00")
    assert Decimal(data["forecasted_spend"]) == Decimal("0.00")


def test_forecast_first_and_last_day_of_month(
    client: TestClient,
    sample_prices: dict[str, dict],
    set_utc_now,
) -> None:
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 5_000_000,
            "output_tokens": 0,
            "team": "DataScience",
            "project": "Training",
            "timestamp": "2026-07-01T08:00:00Z",
        },
    )  # 10.0

    set_utc_now(datetime(2026, 7, 1, 12, 0, tzinfo=UTC))
    day_one = client.get("/forecast?team=DataScience").json()
    assert day_one["days_elapsed"] == 1
    assert day_one["days_in_month"] == 31
    assert Decimal(day_one["average_daily_spend"]) == Decimal("10.00")
    assert Decimal(day_one["forecasted_spend"]) == Decimal("310.00")

    set_utc_now(datetime(2026, 7, 31, 23, 59, tzinfo=UTC))
    day_last = client.get("/forecast?team=DataScience").json()
    assert day_last["days_elapsed"] == 31
    assert day_last["days_in_month"] == 31
    assert Decimal(day_last["forecasted_spend"]) == Decimal("10.00")


def test_forecast_february_leap_and_non_leap_years(
    client: TestClient,
    sample_prices: dict[str, dict],
    set_utc_now,
) -> None:
    # Leap year 2024: Feb has 29 days
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 7_000_000,
            "output_tokens": 0,
            "team": "Platform",
            "project": "Gateway",
            "timestamp": "2024-02-07T10:00:00Z",
        },
    )  # 14.0
    set_utc_now(datetime(2024, 2, 14, 12, 0, tzinfo=UTC))
    leap = client.get("/forecast?team=Platform").json()
    assert leap["days_elapsed"] == 14
    assert leap["days_in_month"] == 29
    assert Decimal(leap["average_daily_spend"]) == Decimal("1.00")
    assert Decimal(leap["forecasted_spend"]) == Decimal("29.00")

    # Non-leap year 2025: Feb has 28 days
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 7_000_000,
            "output_tokens": 0,
            "team": "Platform",
            "project": "Gateway",
            "timestamp": "2025-02-07T10:00:00Z",
        },
    )  # 14.0
    set_utc_now(datetime(2025, 2, 14, 12, 0, tzinfo=UTC))
    non_leap = client.get("/forecast?team=Platform").json()
    assert non_leap["days_elapsed"] == 14
    assert non_leap["days_in_month"] == 28
    assert Decimal(non_leap["average_daily_spend"]) == Decimal("1.00")
    assert Decimal(non_leap["forecasted_spend"]) == Decimal("28.00")


def test_forecast_december_to_january_transition(
    client: TestClient,
    sample_prices: dict[str, dict],
    set_utc_now,
) -> None:
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 15_500_000,
            "output_tokens": 0,
            "team": "Infra",
            "project": "Router",
            "timestamp": "2026-12-15T10:00:00Z",
        },
    )  # 31.0 in December 2026

    set_utc_now(datetime(2026, 12, 31, 18, 0, tzinfo=UTC))
    dec = client.get("/forecast?team=Infra").json()
    assert dec["month"] == "2026-12-01"
    assert Decimal(dec["total_spend"]) == Decimal("31.000000000000")
    assert Decimal(dec["forecasted_spend"]) == Decimal("31.00")

    # On January 1, 2027, December 2026 usage must not carry over
    set_utc_now(datetime(2027, 1, 1, 10, 0, tzinfo=UTC))
    jan = client.get("/forecast?team=Infra").json()
    assert jan["month"] == "2027-01-01"
    assert Decimal(jan["total_spend"]) == Decimal("0")
    assert Decimal(jan["forecasted_spend"]) == Decimal("0.00")


def test_forecast_rejects_whitespace_team(client: TestClient) -> None:
    resp = client.get("/forecast?team=%20%20%20")
    assert resp.status_code == 422
