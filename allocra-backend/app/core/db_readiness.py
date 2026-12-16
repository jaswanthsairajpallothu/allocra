from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AuthConfigurationError


EXPECTED_MIGRATION_HEAD = "20261216_01"

_MIGRATION_VERSION_QUERY = text(
    "SELECT version_num FROM alembic_version"
)
_RLS_TABLES_QUERY = text(
    """
    SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
           EXISTS (
               SELECT 1
               FROM pg_policies p
               WHERE p.schemaname = n.nspname
                 AND p.tablename = c.relname
           ) AS has_policy
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = current_schema()
      AND c.relkind IN ('r', 'p')
      AND c.relname <> 'alembic_version'
    ORDER BY c.relname
    """
)
_ROLE_BYPASS_QUERY = text(
    "SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user"
)


def verify_migration_head(engine: Engine) -> None:
    with engine.connect() as connection:
        try:
            versions = connection.execute(_MIGRATION_VERSION_QUERY).scalars().all()
        except SQLAlchemyError as error:
            raise AuthConfigurationError(
                "Database migrations are not installed; run `alembic upgrade head`."
            ) from error

    if versions != [EXPECTED_MIGRATION_HEAD]:
        raise AuthConfigurationError(
            "Database migration head is missing or stale; run `alembic upgrade head`."
        )


def verify_postgres_rls(engine: Engine) -> None:
    if engine.dialect.name != "postgresql":
        raise AuthConfigurationError(
            "Production tenant-isolation checks require PostgreSQL."
        )

    with engine.connect() as connection:
        role_bypass = connection.execute(_ROLE_BYPASS_QUERY).scalar_one_or_none()
        if role_bypass is None or role_bypass:
            raise AuthConfigurationError(
                "The production database role must exist and must not BYPASSRLS."
            )

        unprotected_tables = [
            row.relname
            for row in connection.execute(_RLS_TABLES_QUERY)
            if not row.relrowsecurity or not row.relforcerowsecurity or not row.has_policy
        ]

    if unprotected_tables:
        table_list = ", ".join(unprotected_tables)
        raise AuthConfigurationError(
            f"Production tables must have forced row-level security and policies: {table_list}"
        )
