from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Budget


def test_create_and_upsert_monthly_budget(
    client: TestClient,
    db_session: Session,
) -> None:
    created = client.post(
        "/budgets",
        json={
            "team": "Engineering",
            "month": "2026-03-01",
            "monthly_limit": "100.00",
        },
    )
    assert created.status_code == 200
    assert Decimal(created.json()["monthly_limit"]) == Decimal("100.00")

    updated = client.post(
        "/budgets",
        json={
            "team": "Engineering",
            "month": "2026-03-01",
            "monthly_limit": "250.50",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == created.json()["id"]
    assert Decimal(updated.json()["monthly_limit"]) == Decimal("250.50")

    count = db_session.scalar(select(func.count()).select_from(Budget))
    assert count == 1


def test_budget_validation_errors(client: TestClient) -> None:
    # Zero budget rejected
    zero = client.post(
        "/budgets",
        json={"team": "Engineering", "month": "2026-03-01", "monthly_limit": "0.00"},
    )
    assert zero.status_code == 422

    # Negative budget rejected
    neg = client.post(
        "/budgets",
        json={"team": "Engineering", "month": "2026-03-01", "monthly_limit": "-50.00"},
    )
    assert neg.status_code == 422

    # Non-first-day-of-month rejected
    bad_day = client.post(
        "/budgets",
        json={"team": "Engineering", "month": "2026-03-15", "monthly_limit": "50.00"},
    )
    assert bad_day.status_code == 422


def test_budget_status_scenarios_and_monthly_separation(
    client: TestClient,
    sample_prices: dict[str, dict],
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 4, 15, 12, 0, tzinfo=UTC))

    # Budgets for April 2026
    for team, limit in [
        ("Alpha", "10.00"),   # will be under budget (spend = 4.00)
        ("Beta", "10.00"),    # will be exactly at budget (spend = 10.00)
        ("Gamma", "10.00"),   # will be over budget (spend = 12.00)
        ("Delta", "50.00"),   # zero expenditure
    ]:
        resp = client.post(
            "/budgets",
            json={"team": team, "month": "2026-04-01", "monthly_limit": limit},
        )
        assert resp.status_code == 200

    # Budget in May 2026 must remain separate
    may_budget = client.post(
        "/budgets",
        json={"team": "Alpha", "month": "2026-05-01", "monthly_limit": "500.00"},
    )
    assert may_budget.status_code == 200

    # Fictional openai rate: input=2/M, output=8/M -> 1M input = 2.0
    usage_rows = [
        ("Alpha", 2_000_000, "2026-04-05T10:00:00Z"),   # 4.0
        ("Beta", 5_000_000, "2026-04-06T10:00:00Z"),    # 10.0
        ("Gamma", 6_000_000, "2026-04-07T10:00:00Z"),   # 12.0
        # Previous month usage must not count toward April
        ("Alpha", 10_000_000, "2026-03-31T23:59:59Z"),  # 20.0 in March
        # Next month usage must not count toward April
        ("Alpha", 10_000_000, "2026-05-01T00:00:00Z"),  # 20.0 in May
    ]
    for team, input_tokens, ts in usage_rows:
        r = client.post(
            "/usage",
            json={
                "provider": "openai",
                "model": "fictional-openai-pro",
                "input_tokens": input_tokens,
                "output_tokens": 0,
                "team": team,
                "project": "Core",
                "timestamp": ts,
            },
        )
        assert r.status_code == 201

    april_status = client.get("/budgets/status?month=2026-04-01")
    assert april_status.status_code == 200
    by_team = {row["team"]: row for row in april_status.json()}

    assert set(by_team.keys()) == {"Alpha", "Beta", "Gamma", "Delta"}

    # Alpha: under budget
    assert Decimal(by_team["Alpha"]["total_spend"]) == Decimal("4.000000000000")
    assert Decimal(by_team["Alpha"]["remaining_budget"]) == Decimal("6.000000000000")
    assert Decimal(by_team["Alpha"]["utilization_percentage"]) == Decimal("40.00")
    assert by_team["Alpha"]["over_budget"] is False

    # Beta: exactly at budget
    assert Decimal(by_team["Beta"]["total_spend"]) == Decimal("10.000000000000")
    assert Decimal(by_team["Beta"]["remaining_budget"]) == Decimal("0.000000000000")
    assert Decimal(by_team["Beta"]["utilization_percentage"]) == Decimal("100.00")
    assert by_team["Beta"]["over_budget"] is False

    # Gamma: over budget
    assert Decimal(by_team["Gamma"]["total_spend"]) == Decimal("12.000000000000")
    assert Decimal(by_team["Gamma"]["remaining_budget"]) == Decimal("-2.000000000000")
    assert Decimal(by_team["Gamma"]["utilization_percentage"]) == Decimal("120.00")
    assert by_team["Gamma"]["over_budget"] is True

    # Delta: zero expenditure
    assert Decimal(by_team["Delta"]["total_spend"]) == Decimal("0")
    assert Decimal(by_team["Delta"]["remaining_budget"]) == Decimal("50.00")
    assert Decimal(by_team["Delta"]["utilization_percentage"]) == Decimal("0.00")
    assert by_team["Delta"]["over_budget"] is False

    # May check confirms monthly separation
    may_status = client.get("/budgets/status?month=2026-05-01").json()
    assert len(may_status) == 1
    assert may_status[0]["team"] == "Alpha"
    assert Decimal(may_status[0]["total_spend"]) == Decimal("20.000000000000")
    assert Decimal(may_status[0]["utilization_percentage"]) == Decimal("4.00")


def test_budget_status_defaults_to_current_utc_month(
    client: TestClient,
    set_utc_now,
) -> None:
    set_utc_now(datetime(2026, 6, 18, 9, 0, tzinfo=UTC))
    client.post(
        "/budgets",
        json={"team": "Engineering", "month": "2026-06-01", "monthly_limit": "100.00"},
    )

    resp = client.get("/budgets/status")
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["month"] == "2026-06-01"
