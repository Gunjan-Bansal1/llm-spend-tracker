from decimal import Decimal

from fastapi.testclient import TestClient


def _seed_usage_records(client: TestClient) -> None:
    records = [
        # 2026-01-01 UTC: Engineering/CodeAssistant on openai -> 2.0 + 4.0 = 6.0
        {
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1_000_000,
            "output_tokens": 500_000,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-01T10:00:00Z",
        },
        # Offset timezone +05:30 that falls on 2026-01-01 UTC (2026-01-02T01:00+05:30 == 2026-01-01T19:30Z)
        # anthropic -> 3.0 + 15.0 = 18.0
        {
            "provider": "anthropic",
            "model": "fictional-claude-sonnet",
            "input_tokens": 1_000_000,
            "output_tokens": 1_000_000,
            "team": "Engineering",
            "project": "RAGPipeline",
            "timestamp": "2026-01-02T01:00:00+05:30",
        },
        # 2026-01-02 UTC: Support/TicketBot on openai -> 1.0 + 4.0 = 5.0
        {
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 500_000,
            "output_tokens": 500_000,
            "team": "Support",
            "project": "TicketBot",
            "timestamp": "2026-01-02T15:00:00Z",
        },
    ]

    for item in records:
        resp = client.post("/usage", json=item)
        assert resp.status_code == 201


def test_spend_empty_database(client: TestClient) -> None:
    response = client.get("/spend")
    assert response.status_code == 200
    assert response.json() == []


def test_spend_group_by_team_model_day_consistency(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    _seed_usage_records(client)

    by_team = client.get("/spend?group_by=team")
    assert by_team.status_code == 200
    team_rows = by_team.json()
    assert team_rows == [
        {"group": "Engineering", "total_cost": "24.000000000000"},
        {"group": "Support", "total_cost": "5.000000000000"},
    ]

    by_model = client.get("/spend?group_by=model")
    assert by_model.status_code == 200
    model_rows = by_model.json()
    assert model_rows == [
        {"group": "anthropic/fictional-claude-sonnet", "total_cost": "18.000000000000"},
        {"group": "openai/fictional-openai-pro", "total_cost": "11.000000000000"},
    ]

    by_day = client.get("/spend?group_by=day")
    assert by_day.status_code == 200
    day_rows = by_day.json()
    assert day_rows == [
        {"group": "2026-01-01", "total_cost": "24.000000000000"},
        {"group": "2026-01-02", "total_cost": "5.000000000000"},
    ]

    sum_team = sum(Decimal(r["total_cost"]) for r in team_rows)
    sum_model = sum(Decimal(r["total_cost"]) for r in model_rows)
    sum_day = sum(Decimal(r["total_cost"]) for r in day_rows)
    assert sum_team == sum_model == sum_day == Decimal("29.000000000000")


def test_spend_invalid_grouping_rejected(client: TestClient) -> None:
    response = client.get("/spend?group_by=invalid_group")
    assert response.status_code == 422


def test_spend_group_by_project_and_consistency(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    _seed_usage_records(client)

    by_project = client.get("/spend?group_by=project")
    assert by_project.status_code == 200
    rows = by_project.json()
    assert rows == [
        {"group": "CodeAssistant", "total_cost": "6.000000000000"},
        {"group": "RAGPipeline", "total_cost": "18.000000000000"},
        {"group": "TicketBot", "total_cost": "5.000000000000"},
    ]
    assert sum(Decimal(r["total_cost"]) for r in rows) == Decimal("29.000000000000")


def test_spend_filtering_by_team_project_and_dates(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    _seed_usage_records(client)

    # Add a late-night UTC usage on 2026-01-02 to verify inclusive end_date boundary
    late = client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 500_000,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "CodeAssistant",
            "timestamp": "2026-01-02T23:59:59Z",
        },
    )
    assert late.status_code == 201

    # Filter by team only
    team_filtered = client.get("/spend?group_by=project&team=Engineering").json()
    assert team_filtered == [
        {"group": "CodeAssistant", "total_cost": "7.000000000000"},
        {"group": "RAGPipeline", "total_cost": "18.000000000000"},
    ]

    # Filter by project only
    project_filtered = client.get("/spend?group_by=day&project=CodeAssistant").json()
    assert project_filtered == [
        {"group": "2026-01-01", "total_cost": "6.000000000000"},
        {"group": "2026-01-02", "total_cost": "1.000000000000"},
    ]

    # Filter by start_date alone
    from_day2 = client.get("/spend?group_by=team&start_date=2026-01-02").json()
    assert from_day2 == [
        {"group": "Engineering", "total_cost": "1.000000000000"},
        {"group": "Support", "total_cost": "5.000000000000"},
    ]

    # Filter by end_date alone
    through_day1 = client.get("/spend?group_by=team&end_date=2026-01-01").json()
    assert through_day1 == [
        {"group": "Engineering", "total_cost": "24.000000000000"},
    ]

    # Combined filters with inclusive single-day range
    combined = client.get(
        "/spend?group_by=model&team=Engineering&project=CodeAssistant"
        "&start_date=2026-01-02&end_date=2026-01-02"
    ).json()
    assert combined == [
        {"group": "openai/fictional-openai-pro", "total_cost": "1.000000000000"},
    ]

    # Non-matching filter returns empty list
    empty = client.get("/spend?team=NonExistentTeam").json()
    assert empty == []


def test_spend_preserves_provider_model_identity_when_model_names_match(
    client: TestClient,
) -> None:
    for provider, rate in [("openai", "2.000000"), ("anthropic", "4.000000")]:
        client.post(
            "/prices",
            json={
                "provider": provider,
                "model": "shared-model-name",
                "input_price_per_million": rate,
                "output_price_per_million": rate,
            },
        )
        client.post(
            "/usage",
            json={
                "provider": provider,
                "model": "shared-model-name",
                "input_tokens": 1_000_000,
                "output_tokens": 0,
                "team": "Engineering",
                "project": "Eval",
                "timestamp": "2026-01-05T10:00:00Z",
            },
        )

    rows = client.get("/spend?group_by=model").json()
    assert rows == [
        {"group": "anthropic/shared-model-name", "total_cost": "4.000000000000"},
        {"group": "openai/shared-model-name", "total_cost": "2.000000000000"},
    ]


def test_spend_rejects_invalid_dates_and_blank_filters(client: TestClient) -> None:
    inverted = client.get("/spend?start_date=2026-01-10&end_date=2026-01-01")
    assert inverted.status_code == 422

    overflow = client.get("/spend?end_date=9999-12-31")
    assert overflow.status_code == 422

    blank_team = client.get("/spend?team=%20%20")
    assert blank_team.status_code == 422

    empty_project = client.get("/spend?project=")
    assert empty_project.status_code == 422


def test_spend_filters_by_data_source(
    client: TestClient,
    sample_prices: dict[str, dict],
) -> None:
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 1_000_000,
            "output_tokens": 0,
            "team": "Engineering",
            "project": "RealApp",
            "timestamp": "2026-12-01T10:00:00Z",
            "source": "manual",
        },
    )
    client.post(
        "/usage",
        json={
            "provider": "openai",
            "model": "fictional-openai-pro",
            "input_tokens": 2_000_000,
            "output_tokens": 0,
            "team": "DemoTeam",
            "project": "DemoApp",
            "timestamp": "2026-12-01T10:00:00Z",
            "source": "demo",
        },
    )

    manual_spend = client.get("/spend?group_by=team&source=manual").json()
    assert manual_spend == [{"group": "Engineering", "total_cost": "2.000000000000"}]

    demo_spend = client.get("/spend?group_by=team&source=demo").json()
    assert demo_spend == [{"group": "DemoTeam", "total_cost": "4.000000000000"}]
