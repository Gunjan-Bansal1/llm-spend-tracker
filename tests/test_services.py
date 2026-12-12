from datetime import date
from decimal import Decimal

from app.services import calculate_cost, calculate_forecast, get_month_range


def test_calculate_cost_exact_and_sub_cent() -> None:
    cost = calculate_cost(
        input_tokens=250,
        output_tokens=100,
        input_price_per_million=Decimal("1.500000"),
        output_price_per_million=Decimal("6.000000"),
    )
    assert cost == Decimal("0.000975")


def test_get_month_range_regular_and_december() -> None:
    assert get_month_range(date(2026, 4, 17)) == (date(2026, 4, 1), date(2026, 5, 1))
    assert get_month_range(date(2026, 12, 20)) == (date(2026, 12, 1), date(2027, 1, 1))
    assert get_month_range(date(2024, 2, 10)) == (date(2024, 2, 1), date(2024, 3, 1))


def test_calculate_forecast_leap_and_non_leap() -> None:
    leap = calculate_forecast(Decimal("20.00"), date(2024, 2, 10))
    assert leap["days_elapsed"] == 10
    assert leap["days_in_month"] == 29
    assert leap["average_daily_spend"] == Decimal("2.00")
    assert leap["forecasted_spend"] == Decimal("58.00")

    non_leap = calculate_forecast(Decimal("20.00"), date(2025, 2, 10))
    assert non_leap["days_elapsed"] == 10
    assert non_leap["days_in_month"] == 28
    assert non_leap["average_daily_spend"] == Decimal("2.00")
    assert non_leap["forecasted_spend"] == Decimal("56.00")
