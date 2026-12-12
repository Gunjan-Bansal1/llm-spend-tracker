# LLM Spend Tracker

Internal multi-provider LLM usage accounting, cost allocation, monthly budget tracking, and arithmetic run-rate forecasting platform built with **FastAPI**, **PostgreSQL 16**, **React**, **TypeScript**, and **Docker Compose**.

[![CI](https://github.com/Gunjan-Bansal1/llm-spend-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/Gunjan-Bansal1/llm-spend-tracker/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

> **Verification Note:** Live **Google Gemini** Playground execution (`gemini-3.1-flash-lite`, Usage ID `15`) and all **57** isolated PostgreSQL-backed `pytest` tests + TypeScript/Vite production builds are verified locally. Live OpenAI/Anthropic API execution and remote GitHub Actions CI remain unverified until run with those provider keys / pushed to GitHub.

## Spend overview

The earlier demo dataset shows $203.40 in simulated spend across six teams and eight projects (synthetic demonstration data clearly separated from live Playground requests).

![Spend overview](docs/screenshots/overview.webp)

---

## Problem Statement

Organizations integrating multiple LLM providers (OpenAI, Anthropic, Google Gemini) across different teams and applications need clear visibility into token expenditure:

- Which **team** and **project** generated the expenditure?
- Which **provider and model** consumed the most budget?
- How much is being spent **each UTC day**?
- Are teams approaching or exceeding their **monthly budgets**?
- What is the **projected month-end expenditure** at the current spending pace?

---

## Solution & Key Features

**LLM Spend Tracker** provides an internal token accounting ledger, configurable pricing engine, and React analytics dashboard:

- **Configurable Model Pricing (`GET /prices`, `POST /prices`)**: Register and update per-million USD input/output rates via PostgreSQL UPSERT by `(provider, model)` (or `$0.00` for free-tier tracking). Historical `usage.cost` records remain immutable after price updates.
- **Exact Usage Ledger & History (`POST /usage`, `GET /usage`)**: Validates integer token counts and timezone-aware timestamps, stores sub-cent USD costs in `NUMERIC(30, 12)`, and tracks data provenance (`playground`, `manual`, `demo`, `unknown`).
- **Live LLM Playground (`POST /playground/generate`, `GET /playground/status`)**: Executes single, non-retried, output-capped requests via official OpenAI, Anthropic, and Google Gen AI (`google-genai`) SDKs, extracts verified token counts (including billable Gemini thinking tokens), and saves one usage row without storing raw prompts or responses.
- **PostgreSQL Spend Analytics (`GET /spend`)**: Aggregates spend in PostgreSQL by `team`, `model` (`provider/model`), `day` (UTC), or `project` with optional `team`, `project`, `source`, `start_date`, and inclusive `end_date` filters.
- **Monthly Budget Monitoring (`POST /budgets`, `GET /budgets/status`)**: Tracks whole-team monthly USD limits, remaining balance (including negative overages), utilization percentage, and over-budget flags.
- **Arithmetic Run-Rate Forecasting (`GET /forecast`)**: Projects current-UTC-month expenditure from month-to-date spend divided by elapsed days.
- **Provider Usage Adapters (`app/adapters.py`)**: Normalizes OpenAI Responses API, OpenAI Chat Completions API, Anthropic Messages API, and Google Gemini `GenerateContentResponse` payloads into `UsageCreate` schemas.

## Live Gemini demo

Usage #15 shows 25 input and 141 output tokens for the Engineering team’s GeminiLiveDemo project. The configured rates give an estimated cost of **$0.00021775** for 166 tokens (calculated from configured per-million rates; not an actual provider invoice).

| Metric | Verified Live Value |
| --- | --- |
| **Usage ID** | `15` |
| **Provider / Model** | `gemini` / `gemini-3.1-flash-lite` |
| **Team / Project** | `Engineering` / `GeminiLiveDemo` |
| **Input Tokens** | `25` |
| **Output Tokens** | `141` |
| **Total Tokens** | `166` |
| **Estimated Cost (USD)** | `$0.00021775` *(configured-rate estimate)* |
| **Data Source Tag** | `Live Playground` (`source="playground"`) |

![Live Gemini request](docs/screenshots/playground.webp)

<details>
<summary>View usage history, pricing, analytics and budgets</summary>

### Usage history

The newest entry matches the Playground result. The ledger shows one live request (`Live Playground`) and 14 earlier demonstration records marked `Historical (Unknown)` (preserved safely during the `usage.source` migration).

![Usage history](docs/screenshots/usage-history.webp)

### Model pricing

Input and output rates are configurable per million tokens. The Gemini rate shown is the one used for this example (and `$0.000000` can be entered to represent free-tier usage).

![Model pricing](docs/screenshots/pricing.webp)

### Spend by model and project

The overview’s demo records are grouped by model and project to show where spending originated.

![Spend by model and project](docs/screenshots/analytics.webp)

### Monthly budgets and forecasts

In the demo, DataScience spent $62 against a $45 budget. At that pace, the 31-day projection after 12 days is $160.17.

![Monthly budgets and forecasts](docs/screenshots/budgets.webp)

</details>

---

## Architecture Diagram

```mermaid
flowchart LR
    App["AI Application / Script"] -->|"normalize_openai_usage()\nnormalize_anthropic_usage()\nnormalize_gemini_usage()"| Adapter["app/adapters.py"]
    Adapter -->|"POST /usage (JSON)"| API["FastAPI Backend (:8001 -> :8000)"]
    Browser["User Browser (:5174)"] -->|"Static SPA"| Web["Nginx Frontend Container"]
    Browser -->|"GET /spend, /budgets/status, /forecast\nGET /prices, /usage\nPOST /playground/generate, /prices"| API
    API -->|"app/playground.py\n(Backend-only API keys, no auto-retries)"| Providers["OpenAI / Anthropic / Google Gemini APIs"]
    Providers -->|"Token Usage -> app/adapters.py"| API
    API -->|"SQLAlchemy 2.x + Decimal"| DB[("PostgreSQL 16 (db:5432)")]
```

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| Backend API | Python 3.12, FastAPI, Pydantic v2, Uvicorn |
| LLM SDKs | `openai`, `anthropic`, `google-genai` |
| ORM & Driver | SQLAlchemy 2.x (synchronous), Psycopg 3 |
| Database | PostgreSQL 16 (`NUMERIC` fixed-point monetary columns) |
| Frontend | React 18, TypeScript, Vite, Recharts (`BigInt` fixed-point display summation) |
| Testing & CI | `pytest`, FastAPI `TestClient` (HTTPX), GitHub Actions |
| Containers | Docker, Docker Compose, Nginx |

---

## Database ER Diagram

```mermaid
erDiagram
    PRICES {
        int id PK
        varchar(50) provider
        varchar(150) model
        numeric(18_6) input_price_per_million
        numeric(18_6) output_price_per_million
    }

    USAGE {
        bigint id PK
        varchar(50) provider FK
        varchar(150) model FK
        bigint input_tokens
        bigint output_tokens
        varchar(100) team
        varchar(150) project
        numeric(30_12) cost
        timestamptz timestamp
        varchar(30) source
    }

    BUDGETS {
        int id PK
        varchar(100) team
        date month
        numeric(18_2) monthly_limit
    }

    PRICES ||--o{ USAGE : "references (provider, model)"
```

---

## Cost Calculation Methodology

All monetary calculations on the backend use Python `Decimal` (`localcontext(prec=40)`) and PostgreSQL `NUMERIC(30, 12)` to preserve sub-cent precision; the React dashboard sums serialized `Decimal` strings using 12-decimal scaled `BigInt` values rather than JavaScript floating-point numbers.

$$\text{cost} = \frac{(\text{input\_tokens} \times \text{input\_price\_per\_million}) + (\text{output\_tokens} \times \text{output\_price\_per\_million})}{1{,}000{,}000}$$

- **Google Gemini Thinking Tokens**: Per official Gemini billing documentation, `thoughts_token_count` is separate from `candidates_token_count` and billed at the output token rate, so `normalize_gemini_usage` adds `thoughts_token_count` (when present) to `candidates_token_count` to form `output_tokens` without double counting `total_token_count`.
- **Fictional Example**: With `demo-gpt-alpha` priced at `$2.500000 / 1M` input and `$10.000000 / 1M` output, `1,000,000` input + `250,000` output tokens = `$5.000000000000`.
- **Free-Tier Accounting**: Setting `$0.000000` rates tracks free-tier calls at `$0.00`; setting standard paid-tier rates produces an **estimated** cost for demonstration/capacity planning rather than an actual billed charge.

---

## Budget Management

`POST /budgets` upserts monthly limits per `(team, month)` (enforced to the 1st day of the month), and `GET /budgets/status` computes whole-team spend within the UTC month:

$$\text{remaining\_budget} = \text{monthly\_limit} - \text{total\_spend}$$

$$\text{utilization\_percentage} = \text{round}\left(\frac{\text{total\_spend}}{\text{monthly\_limit}} \times 100,\ 2\right)$$

$$\text{over\_budget} = (\text{total\_spend} > \text{monthly\_limit})$$

Visual progress bars in the UI cap width at `100%` while displaying true utilization percentages above `100%` and negative remaining balances in red.

---

## Run-Rate Forecasting

> **Note:** Forecasting is strictly simple arithmetic run-rate projection, not machine learning or predictive AI.

`GET /forecast?team=...` computes month-end projections for the current UTC month (excluding any future-dated usage timestamps after UTC `now`):

$$\text{average\_daily\_spend} = \frac{\text{total\_month\_to\_date\_spend}}{\text{days\_elapsed}}$$

$$\text{forecasted\_spend} = \text{average\_daily\_spend} \times \text{days\_in\_month}$$

Both `average_daily_spend` and `forecasted_spend` are quantized to 2 decimal places (`Decimal("0.01")`).

---

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/prices` | List configured `(provider, model)` per-million USD rates. |
| `POST` | `/prices` | Create or update model pricing via PostgreSQL UPSERT. |
| `POST` | `/usage` | Validate token counts, compute USD cost, and insert a `manual` or `demo` usage record. |
| `GET` | `/usage` | Paginated usage history ordered newest first with `team`, `project`, `provider`, and `source` filters. |
| `GET` | `/spend` | Aggregate spend in PostgreSQL (`group_by=team\|model\|day\|project`, optional `team`, `project`, `source`, `start_date`, `end_date`). |
| `POST` | `/budgets` | Create or update a team's monthly USD budget via UPSERT (`(team, month)`). |
| `GET` | `/budgets/status` | Return limit, spend, remaining balance, utilization %, and `over_budget` flag for a UTC month. |
| `GET` | `/forecast` | Compute arithmetic run-rate month-end forecast for a team in the current UTC month. |
| `GET` | `/playground/status` | Return boolean backend API key availability (`openai_configured`, `anthropic_configured`, `gemini_configured`) and output token cap. |
| `POST` | `/playground/generate` | Verify pricing, call OpenAI, Anthropic, or Gemini once (no auto-retries), extract tokens, and save one `playground` usage record. |

### Official Provider Pricing & SDK References (Verified 2026-12-13)

Application code **never hardcodes real model prices**. Copy rates manually into **Model Pricing** (`POST /prices`):

- **OpenAI**: [Pricing](https://openai.com/api/pricing/) · [Responses API](https://developers.openai.com/api/reference/resources/responses) · [Chat Completions API](https://developers.openai.com/api/reference/resources/chat)
- **Anthropic**: [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) · [Messages API](https://platform.claude.com/docs/en/api/messages)
- **Google Gemini**: [Pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Models](https://ai.google.dev/gemini-api/docs/models) · [Thinking & Billing](https://ai.google.dev/gemini-api/docs/thinking)

### PowerShell & Adapter Examples

```powershell
# Configure fictional pricing via POST /prices
Invoke-RestMethod -Method Post -Uri "http://localhost:8001/prices" -ContentType "application/json" -Body '{
  "provider": "openai",
  "model": "demo-gpt-alpha",
  "input_price_per_million": "2.500000",
  "output_price_per_million": "10.000000"
}'

# Query filtered spend
Invoke-RestMethod "http://localhost:8001/spend?group_by=project&team=Platform&start_date=2026-12-01&end_date=2026-12-31"
```

```python
from datetime import UTC, datetime
import httpx
from app.adapters import normalize_gemini_usage  # or normalize_openai_usage / normalize_anthropic_usage

payload = normalize_gemini_usage(
    response=gemini_response,
    team="Engineering",
    project="GeminiLiveDemo",
    timestamp=datetime.now(UTC),
)
httpx.post("http://localhost:8001/usage", json=payload).raise_for_status()
```

Run the offline adapter demonstration or repeatable demo seeder:

```powershell
docker compose exec backend python scripts/example_adapters.py
docker compose exec backend python scripts/seed_demo.py
```

---

## Docker Setup Instructions & Repository Structure

### Repository Structure

```text
llm-spend-tracker/
├── .github/workflows/ci.yml
├── app/
│   ├── __init__.py
│   ├── adapters.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── playground.py
│   ├── schemas.py
│   └── services.py
├── docs/
│   └── screenshots/
│       ├── analytics.webp
│       ├── budgets.webp
│       ├── overview.webp
│       ├── playground.webp
│       ├── pricing.webp
│       └── usage-history.webp
├── frontend/
│   ├── src/
│   │   ├── api/client.ts
│   │   ├── components/
│   │   │   ├── BudgetStatusSection.tsx
│   │   │   ├── FiltersBar.tsx
│   │   │   ├── ForecastSection.tsx
│   │   │   ├── KpiCard.tsx
│   │   │   ├── PlaygroundPage.tsx
│   │   │   ├── PricingPage.tsx
│   │   │   ├── ProjectSpendTable.tsx
│   │   │   ├── SpendCharts.tsx
│   │   │   ├── StatusStates.tsx
│   │   │   └── UsageHistoryPage.tsx
│   │   ├── types/api.ts
│   │   ├── utils/
│   │   │   ├── currency.ts
│   │   │   └── dates.ts
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── main.tsx
│   │   └── vite-env.d.ts
│   ├── .dockerignore
│   ├── .env.example
│   ├── Dockerfile
│   ├── index.html
│   ├── nginx.conf
│   ├── package-lock.json
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   └── vite.config.ts
├── scripts/
│   ├── __init__.py
│   ├── example_adapters.py
│   └── seed_demo.py
├── tests/
│   ├── conftest.py
│   ├── test_adapters.py
│   ├── test_budgets.py
│   ├── test_forecast.py
│   ├── test_migration.py
│   ├── test_playground.py
│   ├── test_prices.py
│   ├── test_services.py
│   ├── test_spend.py
│   └── test_usage.py
├── .dockerignore
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Dockerfile
├── pytest.ini
├── README.md
└── requirements.txt
```

### Start & Stop (Windows PowerShell)

```powershell
# Build and start PostgreSQL, FastAPI backend, and Nginx/React frontend
docker compose up -d --build

# Check service status
docker compose ps

# Stop containers without deleting the PostgreSQL volume (postgres_data)
docker compose down
```

> **Important:** Never run `docker compose down -v` if you want to preserve existing PostgreSQL development records.

| Service | Local URL |
| --- | --- |
| React Dashboard | `http://localhost:5174` |
| FastAPI Backend | `http://localhost:8001` |
| Swagger UI (OpenAPI) | `http://localhost:8001/docs` |

---

## Environment Configuration

Copy `.env.example` to `.env` and configure PostgreSQL credentials plus optional backend-only LLM keys:

```powershell
Copy-Item .env.example .env
```

| Variable | Description | Default / Example |
| --- | --- | --- |
| `POSTGRES_USER` | PostgreSQL username | `llm_user` |
| `POSTGRES_PASSWORD` | PostgreSQL password | `your_password_here` |
| `POSTGRES_DB` | Development database name | `llm_spend_db` |
| `POSTGRES_HOST` | Compose DB service hostname | `db` |
| `POSTGRES_PORT` | PostgreSQL internal port | `5432` |
| `OPENAI_API_KEY` | Optional backend-only OpenAI key for Live Playground | *(empty)* |
| `ANTHROPIC_API_KEY` | Optional backend-only Anthropic key for Live Playground | *(empty)* |
| `GEMINI_API_KEY` | Optional backend-only Google Gemini key for Live Playground | *(empty)* |

API keys remain strictly on the backend, are never passed to React or browser responses, and are never committed. All analytics, pricing, budgets, forecasts, and demo tools work without API keys.

---

## Automated Testing & GitHub Actions

Tests run against an isolated PostgreSQL 16 test database (`db_test` / `llm_spend_test`) under the Compose `test` profile; `tests/conftest.py` enforces database-name safeguards before importing `app.database` or truncating tables.

```powershell
# Run full isolated PostgreSQL-backed pytest suite (mocked provider SDKs)
docker compose --profile test run --rm test
```

Verified local execution: **57 passed, 0 failed, 0 skipped** across `tests/test_adapters.py`, `tests/test_budgets.py`, `tests/test_forecast.py`, `tests/test_migration.py`, `tests/test_playground.py`, `tests/test_prices.py`, `tests/test_services.py`, `tests/test_spend.py`, and `tests/test_usage.py`.

Frontend TypeScript and Vite production build checks (`cd frontend`):

```powershell
npm ci
npx tsc --noEmit
npm run build
```

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) defines two jobs (`backend-tests` on Python 3.12 + PostgreSQL 16 and `frontend-build` on Node 20) triggered on `push` and `pull_request`. Remote GitHub Actions execution remains pending until pushed.

---

## Limitations & Future Improvements

### Known Limitations

- Usage records from external apps must be pushed via `POST /usage` or generated via the Playground; provider APIs are not polled automatically.
- No automatic provider invoice reconciliation, authentication, RBAC, or multi-tenant isolation.
- Duplicate `POST /usage` submissions are not deduplicated unless idempotency keys are added.
- Historical pricing is not versioned over effective date ranges (existing `usage.cost` rows remain immutable, while backdated submissions use the current rate).
- **Free-Tier vs. Paid-Tier Accounting**: Using Gemini's free tier with standard paid-tier rates produces **estimated** USD expenditure rather than actual provider charges (use `$0.000000` for `$0.00` free-tier accounting).
- Basic input/output pricing does not model cached token tiers, Gemini context caching storage, tool-use prompt tokens, Grounding with Google Search fees, modality-specific audio rates, batch discounts, priority/flex tiers, or streaming partial chunks.
- Live **Google Gemini** generation has been verified (`gemini-3.1-flash-lite`, Usage ID `15`); live OpenAI and Anthropic provider requests remain unverified until executed with user-supplied keys.
- Run-rate forecasting assumes a uniform daily UTC spending rate; monthly `over_budget` flags are evaluated on request without proactive email/Slack alerts.
- Currency is USD only and deployment targets local Docker Compose.

### Future Improvements

- Natural-language cost assistant.
- ClickHouse for large-scale usage analytics.
- Authentication, RBAC, and multi-tenant isolation.
- Automated provider invoice reconciliation and idempotency keys for `POST /usage`.
- Versioned historical model pricing and automated budget alerts.
- Cloud deployment, advanced forecasting if justified, and additional provider integrations (e.g., AWS Bedrock, Azure OpenAI).
