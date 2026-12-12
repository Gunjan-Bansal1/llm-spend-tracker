"""Seed clearly fictional demo pricing, usage, and monthly budgets via the REST API.

Usage inside Docker:
    docker compose exec backend python scripts/seed_demo.py

Usage from host (Windows PowerShell):
    python scripts/seed_demo.py --api-url http://localhost:8001
"""

import argparse
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import sys

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# Clearly fictional model identifiers and pricing for demonstration only.
DEMO_PRICES = [
    {
        "provider": "openai",
        "model": "demo-gpt-alpha",
        "input_price_per_million": "2.500000",
        "output_price_per_million": "10.000000",
    },
    {
        "provider": "openai",
        "model": "demo-gpt-mini",
        "input_price_per_million": "0.200000",
        "output_price_per_million": "0.800000",
    },
    {
        "provider": "anthropic",
        "model": "demo-claude-pro",
        "input_price_per_million": "3.000000",
        "output_price_per_million": "15.000000",
    },
    {
        "provider": "anthropic",
        "model": "demo-claude-lite",
        "input_price_per_million": "0.800000",
        "output_price_per_million": "4.000000",
    },
]

DEMO_TEAMS = ("Platform", "DataScience", "CustomerAI", "Research")


def _safe_utc_timestamp(now: datetime, target_day: int, hour: int, minute: int) -> str:
    """Build a UTC ISO timestamp in the current month guaranteed not to exceed `now`."""
    clamped_day = max(1, min(target_day, now.day))
    candidate = now.replace(
        day=clamped_day,
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
    )
    if candidate >= now:
        candidate = now - timedelta(minutes=5 + minute % 30)
        if candidate.month != now.month:
            candidate = now.replace(hour=0, minute=1, second=0, microsecond=0)
    return candidate.isoformat().replace("+00:00", "Z")


def build_demo_usage_records(now: datetime) -> list[dict]:
    """Generate realistic fictional usage spread across days 1..today of the current UTC month."""
    today_day = now.day

    def day_at_fraction(fraction: float) -> int:
        if today_day == 1:
            return 1
        return max(1, min(today_day, 1 + int((today_day - 1) * fraction)))

    return [
        # Platform team (under budget: ~$46.15 vs $120.00 limit)
        {
            "provider": "openai",
            "model": "demo-gpt-alpha",
            "input_tokens": 2_400_000,
            "output_tokens": 600_000,
            "team": "Platform",
            "project": "APIGateway",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.05), 9, 15),
        },
        {
            "provider": "anthropic",
            "model": "demo-claude-pro",
            "input_tokens": 1_500_000,
            "output_tokens": 500_000,
            "team": "Platform",
            "project": "DocSearch",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.30), 11, 20),
        },
        {
            "provider": "openai",
            "model": "demo-gpt-mini",
            "input_tokens": 4_000_000,
            "output_tokens": 1_500_000,
            "team": "Platform",
            "project": "APIGateway",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.65), 14, 10),
        },
        {
            "provider": "anthropic",
            "model": "demo-claude-lite",
            "input_tokens": 3_000_000,
            "output_tokens": 1_200_000,
            "team": "Platform",
            "project": "DocSearch",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.95), 8, 45),
        },
        # DataScience team (over budget: ~$63.00 vs $45.00 limit)
        {
            "provider": "anthropic",
            "model": "demo-claude-pro",
            "input_tokens": 3_000_000,
            "output_tokens": 1_200_000,
            "team": "DataScience",
            "project": "EvalSuite",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.15), 10, 5),
        },
        {
            "provider": "openai",
            "model": "demo-gpt-alpha",
            "input_tokens": 4_000_000,
            "output_tokens": 1_600_000,
            "team": "DataScience",
            "project": "FeatureStore",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.50), 13, 30),
        },
        {
            "provider": "anthropic",
            "model": "demo-claude-pro",
            "input_tokens": 2_000_000,
            "output_tokens": 200_000,
            "team": "DataScience",
            "project": "EvalSuite",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.85), 16, 0),
        },
        # CustomerAI team (under budget, near limit: ~$41.20 vs $50.00 limit)
        {
            "provider": "anthropic",
            "model": "demo-claude-lite",
            "input_tokens": 8_000_000,
            "output_tokens": 3_200_000,
            "team": "CustomerAI",
            "project": "HelpDeskCopilot",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.25), 7, 40),
        },
        {
            "provider": "openai",
            "model": "demo-gpt-alpha",
            "input_tokens": 2_400_000,
            "output_tokens": 1_600_000,
            "team": "CustomerAI",
            "project": "HelpDeskCopilot",
            "timestamp": _safe_utc_timestamp(now, day_at_fraction(0.75), 15, 25),
        },
    ]


def seed_demo(api_url: str, force: bool = False) -> None:
    now = datetime.now(UTC)
    month_start = now.date().replace(day=1).isoformat()
    today_iso = now.date().isoformat()

    with httpx.Client(base_url=api_url.rstrip("/"), timeout=15.0) as client:
        # 1. Upsert fictional demo pricing
        for price in DEMO_PRICES:
            resp = client.post("/prices", json=price)
            resp.raise_for_status()
        print(f"Configured {len(DEMO_PRICES)} fictional demo pricing entries.")

        # 2. Upsert monthly budgets (under budget, near limit, over budget, zero spend)
        budgets = [
            {"team": "Platform", "month": month_start, "monthly_limit": "120.00"},
            {"team": "DataScience", "month": month_start, "monthly_limit": "45.00"},
            {"team": "CustomerAI", "month": month_start, "monthly_limit": "50.00"},
            {"team": "Research", "month": month_start, "monthly_limit": "30.00"},
        ]
        for budget in budgets:
            resp = client.post("/budgets", json=budget)
            resp.raise_for_status()
        print(f"Configured {len(budgets)} monthly budgets for {month_start}.")

        # 3. Duplicate-run protection without deleting unrelated user records
        if not force:
            existing = client.get(
                "/spend",
                params={
                    "group_by": "team",
                    "start_date": month_start,
                    "end_date": today_iso,
                },
            )
            existing.raise_for_status()
            existing_teams = {row["group"] for row in existing.json()}
            demo_spend_teams = {"Platform", "DataScience", "CustomerAI"}
            already_present = sorted(demo_spend_teams & existing_teams)
            if already_present:
                print(
                    "Demo usage records already exist for the current UTC month "
                    f"({', '.join(already_present)}). Skipping usage insertion to avoid duplicates. "
                    "Pass --force to insert another batch."
                )
                return

        # 4. Insert demo usage records via POST /usage
        usage_records = build_demo_usage_records(now)
        for record in usage_records:
            resp = client.post("/usage", json={**record, "source": "demo"})
            resp.raise_for_status()

        print(
            f"Inserted {len(usage_records)} fictional demo usage records "
            f"for UTC month {month_start} (through {today_iso})."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed LLM Spend Tracker demo data.")
    parser.add_argument(
        "--api-url",
        default=os.environ.get("API_BASE_URL", "http://127.0.0.1:8000"),
        help="Target FastAPI base URL (default: http://127.0.0.1:8000 inside container).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Insert demo usage records even if demo teams already have spend this month.",
    )
    args = parser.parse_args()

    try:
        seed_demo(api_url=args.api_url, force=args.force)
    except httpx.HTTPError as exc:
        print(f"ERROR: Demo seeding failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
