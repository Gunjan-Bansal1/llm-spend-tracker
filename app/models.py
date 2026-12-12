from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Price(Base):
    __tablename__ = "prices"

    id: Mapped[int] = mapped_column(primary_key=True)

    provider: Mapped[str] = mapped_column(String(50))

    model: Mapped[str] = mapped_column(String(150))

    input_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(18, 6)
    )

    output_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(18, 6)
    )

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "model",
            name="uq_prices_provider_model",
        ),
        CheckConstraint(
            "input_price_per_million >= 0",
            name="ck_prices_input_nonnegative",
        ),
        CheckConstraint(
            "output_price_per_million >= 0",
            name="ck_prices_output_nonnegative",
        ),
    )


class Usage(Base):
    __tablename__ = "usage"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    provider: Mapped[str] = mapped_column(String(50))

    model: Mapped[str] = mapped_column(String(150))

    input_tokens: Mapped[int] = mapped_column(BigInteger)

    output_tokens: Mapped[int] = mapped_column(BigInteger)

    team: Mapped[str] = mapped_column(String(100))

    project: Mapped[str] = mapped_column(String(150))

    cost: Mapped[Decimal] = mapped_column(Numeric(30, 12))

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    source: Mapped[str] = mapped_column(
        String(30),
        default="unknown",
        server_default="unknown",
    )

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    __table_args__ = (
        ForeignKeyConstraint(
            ["provider", "model"],
            ["prices.provider", "prices.model"],
            name="fk_usage_price",
        ),
        CheckConstraint(
            "input_tokens >= 0",
            name="ck_usage_input_tokens_nonnegative",
        ),
        CheckConstraint(
            "output_tokens >= 0",
            name="ck_usage_output_tokens_nonnegative",
        ),
        CheckConstraint(
            "cost >= 0",
            name="ck_usage_cost_nonnegative",
        ),
        CheckConstraint(
            "source IN ('unknown', 'manual', 'demo', 'playground')",
            name="ck_usage_source_valid",
        ),
        Index(
            "ix_usage_team_timestamp",
            "team",
            "timestamp",
        ),
        Index(
            "ix_usage_timestamp",
            "timestamp",
        ),
        Index(
            "ix_usage_source",
            "source",
        ),
    )


class Budget(Base):
    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(primary_key=True)

    team: Mapped[str] = mapped_column(String(100))

    month: Mapped[date] = mapped_column(Date)

    monthly_limit: Mapped[Decimal] = mapped_column(
        Numeric(18, 2)
    )

    __table_args__ = (
        UniqueConstraint(
            "team",
            "month",
            name="uq_budgets_team_month",
        ),
        CheckConstraint(
            "monthly_limit > 0",
            name="ck_budgets_positive_limit",
        ),
        CheckConstraint(
            "EXTRACT(DAY FROM month) = 1",
            name="ck_budgets_first_day",
        ),
    )