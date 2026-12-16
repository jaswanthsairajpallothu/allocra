import pytest
from sqlalchemy import create_engine, text

from app.core.db_readiness import verify_migration_head, verify_postgres_rls
from app.core.errors import AuthConfigurationError


def test_migration_head_check_accepts_current_revision():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:version)"),
            {"version": "20261216_02"},
        )

    verify_migration_head(engine)


def test_migration_head_check_rejects_stale_revision():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:version)"),
            {"version": "older_revision"},
        )

    with pytest.raises(AuthConfigurationError, match="missing or stale"):
        verify_migration_head(engine)


def test_migration_head_check_fails_if_alembic_not_installed():
    engine = create_engine("sqlite://")
    with pytest.raises(AuthConfigurationError, match="not installed"):
        verify_migration_head(engine)


def test_rls_readiness_requires_postgresql():
    engine = create_engine("sqlite://")
    with pytest.raises(AuthConfigurationError, match="require PostgreSQL"):
        verify_postgres_rls(engine)
