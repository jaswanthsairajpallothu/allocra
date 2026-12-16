"""
Database configuration for Allocra v5.

Production uses Cloud SQL PostgreSQL through DATABASE_URL. SQLite remains
available only for local development and tests; it is not a fallback in
production and must not be used as a data migration source.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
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

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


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
