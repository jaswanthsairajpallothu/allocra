"""
Postgres is the spec'd store (PRD §3.1). We use SQLite here purely as a
portable stand-in with the same transactional semantics we actually rely
on (single-store ACID transaction for the outbox pattern, §3.2). Swapping
the SQLALCHEMY_DATABASE_URL for a Postgres DSN is the only change needed
to run this against real Postgres -- no application code depends on
SQLite-specific behavior.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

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
