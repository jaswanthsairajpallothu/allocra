from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AuthConfigurationError


EXPECTED_MIGRATION_HEAD = "20261216_02"
RLS_GLOBAL_TABLE_ALLOWLIST = frozenset({"alembic_version"})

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
    ORDER BY c.relname
    """
)
_ROLE_BYPASS_QUERY = text(
    "SELECT current_user, rolbypassrls, rolsuper "
    "FROM pg_roles WHERE rolname = current_user"
)
_AUDIT_PRIVILEGES_QUERY = text(
    """
    SELECT has_table_privilege('allocra_app', 'public.audit_logs', 'SELECT'),
           has_table_privilege('allocra_app', 'public.audit_logs', 'INSERT'),
           has_table_privilege('allocra_app', 'public.audit_logs', 'UPDATE'),
           has_table_privilege('allocra_app', 'public.audit_logs', 'DELETE'),
           has_table_privilege('allocra_app', 'public.audit_logs', 'TRUNCATE')
    """
)
_ROLE_OWNERSHIP_QUERY = text(
    """
    SELECT c.relname
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = current_schema()
      AND c.relkind IN ('r', 'p')
      AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
    """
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
        role_bypass = connection.execute(_ROLE_BYPASS_QUERY).one_or_none()
        if (
            role_bypass is None
            or role_bypass[0] != "allocra_app"
            or role_bypass[1]
            or role_bypass[2]
        ):
            raise AuthConfigurationError(
                "The active database role must be non-superuser allocra_app without BYPASSRLS."
            )

        audit_privileges = connection.execute(_AUDIT_PRIVILEGES_QUERY).one()
        if (
            not audit_privileges[0]
            or not audit_privileges[1]
            or any(audit_privileges[2:])
        ):
            raise AuthConfigurationError(
                "The allocra_app audit_logs role must have SELECT and INSERT only."
            )

        owned_tables = connection.execute(_ROLE_OWNERSHIP_QUERY).scalars().all()
        if owned_tables:
            raise AuthConfigurationError(
                "allocra_app must not own database tables: " + ", ".join(owned_tables)
            )

        unprotected_tables = [
            row.relname
            for row in connection.execute(_RLS_TABLES_QUERY)
            if row.relname not in RLS_GLOBAL_TABLE_ALLOWLIST
            and (
                not row.relrowsecurity
                or not row.relforcerowsecurity
                or not row.has_policy
            )
        ]

    if unprotected_tables:
        table_list = ", ".join(unprotected_tables)
        raise AuthConfigurationError(
            f"Production tables must have forced row-level security and policies: {table_list}"
        )
