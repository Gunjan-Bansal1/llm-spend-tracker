from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, localcontext
import os
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import schemas
from app.database import Base, engine, get_db, run_safe_migrations
from app.models import Budget, Price, Usage
from app.playground import (
    PlaygroundError,
    execute_playground_generation,
    get_max_output_tokens_limit,
    is_provider_configured,
)
from app.services import (
    CostPrecisionError,
    PriceNotFoundError,
    UsagePersistenceError,
    calculate_forecast,
    get_configured_price,
    get_month_range,
    get_utc_now,
    is_demo_model,
    record_usage,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    run_safe_migrations(engine)
    yield
    engine.dispose()


app = FastAPI(
    title="LLM Spend Tracker",
    description="Track LLM usage, costs, budgets and forecasts.",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins_raw = os.environ.get(
    "CORS_ORIGINS",
    "http://localhost:5174,http://127.0.0.1:5174",
)
cors_origins = [
    origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


DBSession = Annotated[Session, Depends(get_db)]
CurrentUTCNow = Annotated[datetime, Depends(get_utc_now)]


def monthly_usage_bounds(month: date):
    start_date, end_date = get_month_range(month)

    start_time = datetime.combine(
        start_date,
        datetime.min.time(),
        tzinfo=UTC,
    )

    end_time = datetime.combine(
        end_date,
        datetime.min.time(),
        tzinfo=UTC,
    )

    return start_time, end_time


def _normalize_optional_filter(
    value: str | None,
    field_name: str,
    max_length: int,
) -> str | None:
    if value is None:
        return None

    stripped = value.strip()
    if not stripped:
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} filter cannot be empty or whitespace.",
        )

    if len(stripped) > max_length:
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} filter must be at most {max_length} characters.",
        )

    return stripped


def _commit_with_rollback(db: Session) -> None:
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Database transaction failed.",
        ) from exc


@app.post(
    "/prices",
    response_model=schemas.PriceResponse,
    tags=["Pricing"],
)
def create_price(
    data: schemas.PriceCreate,
    db: DBSession,
):
    statement = insert(Price).values(**data.model_dump())

    statement = statement.on_conflict_do_update(
        constraint="uq_prices_provider_model",
        set_={
            "input_price_per_million": data.input_price_per_million,
            "output_price_per_million": data.output_price_per_million,
        },
    ).returning(Price)

    price = db.scalar(statement)

    _commit_with_rollback(db)

    return price


@app.get(
    "/prices",
    response_model=list[schemas.PriceResponse],
    tags=["Pricing"],
)
def list_prices(db: DBSession):
    statement = select(Price).order_by(Price.provider, Price.model)
    return list(db.scalars(statement).all())


@app.post(
    "/usage",
    response_model=schemas.UsageResponse,
    status_code=201,
    tags=["Usage"],
)
def create_usage(
    data: schemas.UsageCreate,
    db: DBSession,
):
    try:
        return record_usage(db=db, data=data, source=data.source)
    except PriceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CostPrecisionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except UsagePersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get(
    "/usage",
    response_model=schemas.UsageListResponse,
    tags=["Usage"],
)
def list_usage(
    db: DBSession,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    team: str | None = Query(default=None),
    project: str | None = Query(default=None),
    provider: str | None = Query(default=None),
    source: schemas.UsageSource | None = Query(default=None),
):
    normalized_team = _normalize_optional_filter(team, "team", max_length=100)
    normalized_project = _normalize_optional_filter(project, "project", max_length=150)
    normalized_provider = _normalize_optional_filter(provider, "provider", max_length=50)

    filters = []
    if normalized_team is not None:
        filters.append(Usage.team == normalized_team)
    if normalized_project is not None:
        filters.append(Usage.project == normalized_project)
    if normalized_provider is not None:
        filters.append(Usage.provider == normalized_provider)
    if source is not None:
        filters.append(Usage.source == source)

    total_statement = select(func.count()).select_from(Usage).where(*filters)
    total = int(db.scalar(total_statement) or 0)

    items_statement = (
        select(Usage)
        .where(*filters)
        .order_by(Usage.timestamp.desc(), Usage.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(items_statement).all())

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.get(
    "/spend",
    response_model=list[schemas.SpendResponse],
    tags=["Analytics"],
)
def get_spend(
    db: DBSession,
    group_by: Literal["team", "model", "day", "project"] = "team",
    team: str | None = Query(default=None),
    project: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    source: schemas.UsageSource | None = Query(default=None),
):
    normalized_team = _normalize_optional_filter(team, "team", max_length=100)
    normalized_project = _normalize_optional_filter(project, "project", max_length=150)

    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date cannot be later than end_date.",
        )

    if group_by == "team":
        group_column = Usage.team
    elif group_by == "project":
        group_column = Usage.project
    elif group_by == "model":
        group_column = func.concat(
            Usage.provider,
            "/",
            Usage.model,
        )
    else:
        group_column = func.date(
            func.timezone("UTC", Usage.timestamp)
        )

    statement = select(
        group_column.label("group_name"),
        func.sum(Usage.cost).label("total_cost"),
    )

    if normalized_team is not None:
        statement = statement.where(Usage.team == normalized_team)

    if normalized_project is not None:
        statement = statement.where(Usage.project == normalized_project)

    if source is not None:
        statement = statement.where(Usage.source == source)

    if start_date is not None:
        start_time = datetime.combine(
            start_date,
            datetime.min.time(),
            tzinfo=UTC,
        )
        statement = statement.where(Usage.timestamp >= start_time)

    if end_date is not None:
        try:
            next_day = end_date + timedelta(days=1)
        except OverflowError as exc:
            raise HTTPException(
                status_code=422,
                detail="end_date exceeds supported reporting range.",
            ) from exc

        # Use an exclusive next-day UTC boundary so the entire end_date is included.
        end_exclusive = datetime.combine(
            next_day,
            datetime.min.time(),
            tzinfo=UTC,
        )
        statement = statement.where(Usage.timestamp < end_exclusive)

    statement = statement.group_by(group_column).order_by(group_column)

    results = db.execute(statement).all()

    return [
        {
            "group": str(row.group_name),
            "total_cost": row.total_cost,
        }
        for row in results
    ]


@app.post(
    "/budgets",
    response_model=schemas.BudgetResponse,
    tags=["Budgets"],
)
def create_budget(
    data: schemas.BudgetCreate,
    db: DBSession,
):
    statement = insert(Budget).values(**data.model_dump())

    statement = statement.on_conflict_do_update(
        constraint="uq_budgets_team_month",
        set_={
            "monthly_limit": data.monthly_limit,
        },
    ).returning(Budget)

    budget = db.scalar(statement)

    _commit_with_rollback(db)

    return budget


@app.get(
    "/budgets/status",
    response_model=list[schemas.BudgetStatusResponse],
    tags=["Budgets"],
)
def get_budget_status(
    db: DBSession,
    now: CurrentUTCNow,
    month: date | None = None,
):
    selected_month = month or now.date()

    selected_month = selected_month.replace(day=1)

    if selected_month == date(9999, 12, 1):
        raise HTTPException(
            status_code=422,
            detail="Month exceeds supported reporting range.",
        )

    start_time, end_time = monthly_usage_bounds(selected_month)

    spend_by_team = (
        select(
            Usage.team,
            func.sum(Usage.cost).label("total_spend"),
        )
        .where(
            Usage.timestamp >= start_time,
            Usage.timestamp < end_time,
        )
        .group_by(Usage.team)
        .subquery()
    )

    statement = (
        select(
            Budget,
            func.coalesce(
                spend_by_team.c.total_spend,
                Decimal("0"),
            ).label("total_spend"),
        )
        .outerjoin(
            spend_by_team,
            Budget.team == spend_by_team.c.team,
        )
        .where(Budget.month == selected_month)
        .order_by(Budget.team)
    )

    results = db.execute(statement).all()

    response = []

    for budget, total_spend in results:
        with localcontext() as context:
            context.prec = 40
            remaining_budget = budget.monthly_limit - total_spend
            utilization = (
                total_spend / budget.monthly_limit
            ) * Decimal("100")

            response.append(
                {
                    "team": budget.team,
                    "month": budget.month,
                    "monthly_limit": budget.monthly_limit,
                    "total_spend": total_spend,
                    "remaining_budget": remaining_budget,
                    "utilization_percentage": utilization.quantize(
                        Decimal("0.01")
                    ),
                    "over_budget": total_spend > budget.monthly_limit,
                }
            )

    return response


@app.get(
    "/forecast",
    response_model=schemas.ForecastResponse,
    tags=["Forecast"],
)
def get_forecast(
    db: DBSession,
    now: CurrentUTCNow,
    team: str = Query(min_length=1, max_length=100),
):
    team = team.strip()

    if not team:
        raise HTTPException(
            status_code=422,
            detail="Team cannot be empty.",
        )

    today = now.date()

    start_time, _ = monthly_usage_bounds(today)

    statement = select(
        func.coalesce(
            func.sum(Usage.cost),
            Decimal("0"),
        )
    ).where(
        Usage.team == team,
        Usage.timestamp >= start_time,
        Usage.timestamp <= now,
    )

    total_spend = db.scalar(statement)

    forecast = calculate_forecast(
        total_spend=total_spend,
        today=today,
    )

    return {
        "team": team,
        "month": today.replace(day=1),
        "total_spend": total_spend,
        **forecast,
    }


@app.get(
    "/playground/status",
    response_model=schemas.PlaygroundStatusResponse,
    tags=["Playground"],
)
def get_playground_status():
    return {
        "openai_configured": is_provider_configured("openai"),
        "anthropic_configured": is_provider_configured("anthropic"),
        "gemini_configured": is_provider_configured("gemini"),
        "max_output_tokens_limit": get_max_output_tokens_limit(),
    }


@app.post(
    "/playground/generate",
    response_model=schemas.PlaygroundGenerateResponse,
    status_code=201,
    tags=["Playground"],
)
def generate_playground_response(
    data: schemas.PlaygroundGenerateRequest,
    db: DBSession,
    now: CurrentUTCNow,
):
    if is_demo_model(data.model):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Model '{data.model}' is a fictional demo model and cannot be submitted "
                "to real LLM providers. Configure a real provider model in Model Pricing."
            ),
        )

    # Confirm model pricing exists in PostgreSQL BEFORE making any paid API request.
    price = get_configured_price(db, data.provider, data.model)
    if price is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No price configured for provider '{data.provider}' "
                f"and model '{data.model}'. Configure pricing before generating."
            ),
        )

    try:
        execution = execute_playground_generation(
            provider=data.provider,
            model=data.model,
            team=data.team,
            project=data.project,
            prompt=data.prompt,
            max_output_tokens=data.max_output_tokens,
            timestamp=now,
        )
    except PlaygroundError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    normalized = execution.normalized_usage
    usage_payload = schemas.UsageCreate(
        provider=normalized["provider"],
        # Record under the configured pricing key so snapshot suffixes don't break FK lookup.
        model=price.model,
        input_tokens=normalized["input_tokens"],
        output_tokens=normalized["output_tokens"],
        team=normalized["team"],
        project=normalized["project"],
        timestamp=normalized["timestamp"],
    )

    try:
        usage = record_usage(
            db=db,
            data=usage_payload,
            source="playground",
            price=price,
        )
    except (CostPrecisionError, UsagePersistenceError) as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                f"The LLM response was generated successfully "
                f"(input_tokens={usage_payload.input_tokens}, "
                f"output_tokens={usage_payload.output_tokens}), "
                f"but recording the usage in PostgreSQL failed: {exc} "
                "No second provider request was made."
            ),
        ) from exc

    return {
        "usage_id": usage.id,
        "provider": usage.provider,
        "model": usage.model,
        "team": usage.team,
        "project": usage.project,
        "response_text": execution.response_text,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "thinking_tokens": execution.thinking_tokens,
        "total_tokens": usage.total_tokens,
        "cost": usage.cost,
        "timestamp": usage.timestamp,
        "source": "playground",
    }