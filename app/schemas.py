from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

UsageSource = Literal["unknown", "manual", "demo", "playground"]
WritableUsageSource = Literal["manual", "demo"]
ProviderName = Literal["openai", "anthropic", "gemini"]


# Shared configuration for all API schemas
class SchemaBase(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


# Pricing schemas
class PriceCreate(SchemaBase):
    provider: str = Field(min_length=1, max_length=50)
    model: str = Field(min_length=1, max_length=150)

    input_price_per_million: Decimal = Field(
        ge=0,
        max_digits=18,
        decimal_places=6,
        allow_inf_nan=False,
    )

    output_price_per_million: Decimal = Field(
        ge=0,
        max_digits=18,
        decimal_places=6,
        allow_inf_nan=False,
    )


class PriceResponse(PriceCreate):
    id: int


# Usage schemas
class UsageCreate(SchemaBase):
    provider: str = Field(min_length=1, max_length=50)
    model: str = Field(min_length=1, max_length=150)

    input_tokens: int = Field(
        ge=0,
        le=9223372036854775807,
        strict=True,
    )

    output_tokens: int = Field(
        ge=0,
        le=9223372036854775807,
        strict=True,
    )

    team: str = Field(min_length=1, max_length=100)
    project: str = Field(min_length=1, max_length=150)

    timestamp: AwareDatetime

    source: WritableUsageSource = "manual"


class UsageResponse(UsageCreate):
    id: int
    cost: Decimal
    source: UsageSource
    total_tokens: int


class UsageListResponse(SchemaBase):
    items: list[UsageResponse]
    total: int
    limit: int
    offset: int


# Budget schemas
class BudgetCreate(SchemaBase):
    team: str = Field(min_length=1, max_length=100)

    month: date

    monthly_limit: Decimal = Field(
        gt=0,
        max_digits=18,
        decimal_places=2,
        allow_inf_nan=False,
    )

    @field_validator("month")
    @classmethod
    def validate_month(cls, value: date) -> date:
        if value.day != 1:
            raise ValueError(
                "Month must be the first day of the month."
            )

        return value


class BudgetResponse(BudgetCreate):
    id: int


# Spend reporting schema
class SpendResponse(SchemaBase):
    group: str
    total_cost: Decimal


# Budget status schema
class BudgetStatusResponse(SchemaBase):
    team: str
    month: date
    monthly_limit: Decimal
    total_spend: Decimal
    remaining_budget: Decimal
    utilization_percentage: Decimal
    over_budget: bool


# Forecast schema
class ForecastResponse(SchemaBase):
    team: str
    month: date
    total_spend: Decimal
    days_elapsed: int
    days_in_month: int
    average_daily_spend: Decimal
    forecasted_spend: Decimal


# Live LLM Playground schemas
class PlaygroundGenerateRequest(SchemaBase):
    provider: ProviderName
    model: str = Field(min_length=1, max_length=150)
    team: str = Field(min_length=1, max_length=100)
    project: str = Field(min_length=1, max_length=150)
    prompt: str = Field(min_length=1, max_length=4000)
    max_output_tokens: int = Field(default=256, ge=1, le=512, strict=True)


class PlaygroundGenerateResponse(SchemaBase):
    usage_id: int
    provider: str
    model: str
    team: str
    project: str
    response_text: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int | None = None
    total_tokens: int
    cost: Decimal
    timestamp: AwareDatetime
    source: Literal["playground"]


class PlaygroundStatusResponse(SchemaBase):
    openai_configured: bool
    anthropic_configured: bool
    gemini_configured: bool
    max_output_tokens_limit: int