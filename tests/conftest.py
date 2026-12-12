import os
from collections.abc import Callable, Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session


def _verify_test_database_env() -> None:
    """Refuse to run tests unless configured against a dedicated *_test database."""
    db_name = os.environ.get("POSTGRES_DB", "")
    db_host = os.environ.get("POSTGRES_HOST", "")

    if not db_name or db_name == "llm_spend_db" or not db_name.endswith("_test"):
        raise RuntimeError(
            "Unsafe database configuration for tests: "
            f"POSTGRES_DB={db_name!r}, POSTGRES_HOST={db_host!r}. "
            "Tests require a dedicated test database whose name ends with '_test' "
            "(e.g. 'llm_spend_test')."
        )


# Enforce safeguard BEFORE importing app.database (which initializes the engine).
_verify_test_database_env()

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import get_utc_now  # noqa: E402


def _verify_connected_database_is_test() -> None:
    """Double-check both the SQLAlchemy URL and live PostgreSQL database name."""
    url_db = engine.url.database or ""
    if url_db == "llm_spend_db" or not url_db.endswith("_test"):
        raise RuntimeError(
            f"Refusing destructive setup on non-test engine database: {url_db!r}"
        )

    with engine.connect() as conn:
        current_db = conn.execute(text("SELECT current_database()")).scalar_one()
        if current_db == "llm_spend_db" or not str(current_db).endswith("_test"):
            raise RuntimeError(
                f"Refusing destructive setup on connected database: {current_db!r}"
            )


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema() -> Generator[None, None, None]:
    """Create a fresh schema in the isolated test PostgreSQL database."""
    _verify_connected_database_is_test()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    _verify_connected_database_is_test()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables() -> Generator[None, None, None]:
    """Truncate all application tables before each test for isolation."""
    _verify_connected_database_is_test()
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE TABLE usage, prices, budgets RESTART IDENTITY CASCADE")
        )
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide a direct SQLAlchemy session for test verification."""
    with SessionLocal() as session:
        yield session


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient running with lifespan against the test DB."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def set_utc_now() -> Callable[[datetime], None]:
    """Override the application UTC clock dependency deterministically."""

    def _set(fixed_now: datetime) -> None:
        if fixed_now.tzinfo is None:
            fixed_now = fixed_now.replace(tzinfo=UTC)
        app.dependency_overrides[get_utc_now] = lambda: fixed_now

    return _set


@pytest.fixture()
def sample_prices(client: TestClient) -> dict[str, dict]:
    """Seed clearly fictional OpenAI and Anthropic model pricing."""
    openai_payload = {
        "provider": "openai",
        "model": "fictional-openai-pro",
        "input_price_per_million": "2.000000",
        "output_price_per_million": "8.000000",
    }
    anthropic_payload = {
        "provider": "anthropic",
        "model": "fictional-claude-sonnet",
        "input_price_per_million": "3.000000",
        "output_price_per_million": "15.000000",
    }

    r1 = client.post("/prices", json=openai_payload)
    assert r1.status_code == 200
    r2 = client.post("/prices", json=anthropic_payload)
    assert r2.status_code == 200

    return {
        "openai": r1.json(),
        "anthropic": r2.json(),
    }
