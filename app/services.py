from calendar import monthrange
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Price, Usage
from app.schemas import UsageCreate


DEMO_MODEL_PREFIXES = ("demo-", "fictional-", "mock-")


class PriceNotFoundError(LookupError):
    """Raised when no price is configured for a provider and model."""


class CostPrecisionError(ValueError):
    """Raised when calculated cost exceeds database Numeric(30, 12) precision."""


class UsagePersistenceError(RuntimeError):
    """Raised when persisting a usage record fails in PostgreSQL."""


def is_demo_model(model: str) -> bool:
    """Return True if a model name represents a fictional/demo model."""
    return model.strip().lower().startswith(DEMO_MODEL_PREFIXES)


def get_configured_price(db: Session, provider: str, model: str) -> Price | None:
    """Fetch configured pricing for a (provider, model) pair."""
    statement = select(Price).where(
        Price.provider == provider,
        Price.model == model,
    )
    return db.scalar(statement)


def record_usage(
    db: Session,
    data: UsageCreate,
    source: str,
    price: Price | None = None,
) -> Usage:
    """Calculate exact cost and persist a single usage record in PostgreSQL."""
    resolved_price = price or get_configured_price(db, data.provider, data.model)
    if resolved_price is None:
        raise PriceNotFoundError(
            f"No price configured for provider '{data.provider}' and model '{data.model}'."
        )

    cost = calculate_cost(
        input_tokens=data.input_tokens,
        output_tokens=data.output_tokens,
        input_price_per_million=resolved_price.input_price_per_million,
        output_price_per_million=resolved_price.output_price_per_million,
    )

    if cost >= Decimal("1000000000000000000"):
        raise CostPrecisionError(
            "Calculated cost exceeds supported database precision."
        )

    usage = Usage(
        **data.model_dump(exclude={"source"}),
        source=source,
        cost=cost,
    )
    db.add(usage)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise UsagePersistenceError("Failed to save usage record to PostgreSQL.") from exc

    db.refresh(usage)
    return usage


def get_utc_now() -> datetime:
    """Return the current UTC timestamp (isolated for deterministic testing)."""
    return datetime.now(UTC)


def calculate_cost(
    input_tokens: int,
    output_tokens: int,
    input_price_per_million: Decimal,
    output_price_per_million: Decimal,
) -> Decimal:

    with localcontext() as context:
        context.prec = 40

        input_cost = input_tokens * input_price_per_million
        output_cost = output_tokens * output_price_per_million

        total_cost = (
            input_cost + output_cost
        ) / Decimal("1000000")

        return total_cost


def get_month_range(month: date) -> tuple[date, date]:

    start_date = month.replace(day=1)

    if month.month == 12:
        end_date = date(month.year + 1, 1, 1)
    else:
        end_date = date(month.year, month.month + 1, 1)

    return start_date, end_date


def calculate_forecast(
    total_spend: Decimal,
    today: date,
) -> dict:

    days_elapsed = today.day

    days_in_month = monthrange(
        today.year,
        today.month,
    )[1]

    with localcontext() as context:
        context.prec = 40
        average_daily_spend = total_spend / days_elapsed
        forecasted_spend = average_daily_spend * days_in_month

        return {
            "days_elapsed": days_elapsed,
            "days_in_month": days_in_month,
            "average_daily_spend": average_daily_spend.quantize(
                Decimal("0.01")
            ),
            "forecasted_spend": forecasted_spend.quantize(
                Decimal("0.01")
            ),
        }