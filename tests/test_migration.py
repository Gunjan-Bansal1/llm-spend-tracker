from sqlalchemy import inspect, text

from app.database import Base, engine, run_safe_migrations


def test_safe_migration_adds_source_and_preserves_historical_rows() -> None:
    """Simulate a pre-source-column usage table and verify safe backfill to 'unknown'."""
    try:
        Base.metadata.drop_all(bind=engine)
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE prices (
                        id SERIAL PRIMARY KEY,
                        provider VARCHAR(50) NOT NULL,
                        model VARCHAR(150) NOT NULL,
                        input_price_per_million NUMERIC(18, 6) NOT NULL,
                        output_price_per_million NUMERIC(18, 6) NOT NULL,
                        CONSTRAINT uq_prices_provider_model UNIQUE (provider, model)
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TABLE usage (
                        id BIGSERIAL PRIMARY KEY,
                        provider VARCHAR(50) NOT NULL,
                        model VARCHAR(150) NOT NULL,
                        input_tokens BIGINT NOT NULL,
                        output_tokens BIGINT NOT NULL,
                        team VARCHAR(100) NOT NULL,
                        project VARCHAR(150) NOT NULL,
                        cost NUMERIC(30, 12) NOT NULL,
                        timestamp TIMESTAMPTZ NOT NULL,
                        CONSTRAINT fk_usage_price FOREIGN KEY (provider, model)
                            REFERENCES prices (provider, model)
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO prices (provider, model, input_price_per_million, output_price_per_million)
                    VALUES ('openai', 'legacy-model', 2.000000, 8.000000)
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO usage (provider, model, input_tokens, output_tokens, team, project, cost, timestamp)
                    VALUES ('openai', 'legacy-model', 1000000, 0, 'Engineering', 'LegacyApp', 2.000000000000, '2026-12-01T10:00:00+00')
                    """
                )
            )

        # Run migration twice to prove idempotency
        run_safe_migrations(engine)
        run_safe_migrations(engine)

        columns = {col["name"] for col in inspect(engine).get_columns("usage")}
        assert "source" in columns

        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT team, project, cost, source FROM usage")
            ).one()
            assert row.team == "Engineering"
            assert row.project == "LegacyApp"
            assert str(row.cost) == "2.000000000000"
            assert row.source == "unknown"
    finally:
        # Restore full ORM schema cleanly for remaining tests
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
