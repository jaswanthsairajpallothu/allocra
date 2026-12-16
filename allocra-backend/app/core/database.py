"""
Database configuration for Allocra v5.

Production uses Cloud SQL PostgreSQL through DATABASE_URL. SQLite remains
available only for local development and tests; it is not a fallback in
production and must not be used as a data migration source.
"""
import os
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session as SQLAlchemySession, declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

environment = os.getenv("ENVIRONMENT", "dev").lower()
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")
if not SQLALCHEMY_DATABASE_URL:
    if environment in {"prod", "production"}:
        raise RuntimeError("DATABASE_URL is required in production.")
    SQLALCHEMY_DATABASE_URL = "sqlite:///./allocra.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
)

if environment in {"prod", "production"}:
    @event.listens_for(engine, "connect")
    def _assume_application_role(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SET ROLE allocra_app")
        finally:
            cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def set_rls_context(
    db: SQLAlchemySession,
    user_id: str,
    workspace_id: str | None = None,
) -> None:
    db.info["app_user_id"] = user_id
    if workspace_id is not None:
        db.info["app_workspace_id"] = workspace_id
    if db.in_transaction() and db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": user_id},
        )
        db.execute(
            text("SELECT set_config('app.workspace_id', :workspace_id, true)"),
            {"workspace_id": db.info.get("app_workspace_id", "")},
        )


@event.listens_for(SQLAlchemySession, "after_begin")
def _set_transaction_rls_context(session, transaction, connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    connection.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": session.info.get("app_user_id", "")},
    )
    connection.execute(
        text("SELECT set_config('app.workspace_id', :workspace_id, true)"),
        {"workspace_id": session.info.get("app_workspace_id", "")},
    )


def get_engine_for_tests():
    """In-memory DB, single shared connection, so all sessions in a test
    see the same data (mirrors one Postgres instance)."""
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    return test_engine


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
