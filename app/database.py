import os
from collections.abc import Generator

from sqlalchemy import Engine, URL, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


# Build the PostgreSQL connection URL
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.environ["POSTGRES_HOST"],
    port=int(os.environ["POSTGRES_PORT"]),
    database=os.environ["POSTGRES_DB"],
)


# Create the database engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)


# Create the database session factory
SessionLocal = sessionmaker(
    bind=engine,
)


# Base class for all database models
class Base(DeclarativeBase):
    pass


# Provide a database session for each request
def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as db:
        yield db


def run_safe_migrations(target_engine: Engine) -> None:
    """Safely evolve existing tables without deleting or misclassifying historical rows."""
    inspector = inspect(target_engine)
    if not inspector.has_table("usage"):
        return

    existing_columns = {col["name"] for col in inspector.get_columns("usage")}
    existing_checks = {
        ck["name"] for ck in inspector.get_check_constraints("usage") if ck.get("name")
    }

    with target_engine.begin() as conn:
        if "source" not in existing_columns:
            # Historical rows created before source tracking remain explicitly 'unknown'.
            conn.execute(text("ALTER TABLE usage ADD COLUMN source VARCHAR(30)"))
            conn.execute(
                text("UPDATE usage SET source = 'unknown' WHERE source IS NULL")
            )
            conn.execute(
                text("ALTER TABLE usage ALTER COLUMN source SET DEFAULT 'unknown'")
            )
            conn.execute(text("ALTER TABLE usage ALTER COLUMN source SET NOT NULL"))

        if "ck_usage_source_valid" not in existing_checks:
            conn.execute(
                text(
                    "ALTER TABLE usage ADD CONSTRAINT ck_usage_source_valid "
                    "CHECK (source IN ('unknown', 'manual', 'demo', 'playground'))"
                )
            )

        conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_usage_source ON usage (source)")
        )