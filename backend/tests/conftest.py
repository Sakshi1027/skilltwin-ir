"""
Shared pytest configuration and isolated PostgreSQL test database fixtures.

Safety guarantees:
  - PostgreSQL integration tests ALWAYS target TEST_DATABASE_URL (default: skilltwin_test).
  - Never connects to, migrates, truncates, or drops the development database (skilltwin).
  - Fails immediately with RuntimeError if TEST_DATABASE_URL matches DATABASE_URL or
    does not point to a dedicated test database name containing 'test'.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import get_db
from app.main import app

# Keep background LLM auto-generation disabled during pytest unless explicitly tested
settings.AUTO_GENERATE_ON_SKILL_EVENT = False

BACKEND_DIR = Path(__file__).resolve().parent.parent


def assert_safe_test_database_url(test_url_str: str, dev_url_str: str | None = None) -> str:
    """Validate that test_url_str points to an isolated PostgreSQL test database, never dev."""
    if not test_url_str:
        raise RuntimeError("TEST_DATABASE_URL must be configured for PostgreSQL tests.")

    test_url = make_url(test_url_str)
    dev_url = make_url(dev_url_str or settings.DATABASE_URL)

    if not test_url.drivername.startswith("postgresql"):
        raise RuntimeError(
            f"TEST_DATABASE_URL must use PostgreSQL, got driver '{test_url.drivername}'."
        )

    test_db_name = (test_url.database or "").strip()
    dev_db_name = (dev_url.database or "").strip()

    if not test_db_name or test_db_name == dev_db_name or test_db_name == "skilltwin":
        raise RuntimeError(
            f"Refusing to run PostgreSQL tests against development database '{test_db_name}'. "
            "Configure TEST_DATABASE_URL to point to an isolated test database (e.g. 'skilltwin_test')."
        )

    if "test" not in test_db_name.lower():
        raise RuntimeError(
            f"Refusing to run PostgreSQL tests against non-test database '{test_db_name}'. "
            "Database name must contain 'test'."
        )

    return test_url_str


def get_test_database_url() -> str:
    """Resolve and validate the isolated PostgreSQL test database URL."""
    raw_url = os.getenv("TEST_DATABASE_URL") or settings.TEST_DATABASE_URL
    return assert_safe_test_database_url(raw_url, settings.DATABASE_URL)


def _run_alembic_upgrade_head(test_url: str) -> None:
    """Run `alembic upgrade head` against the isolated test database only."""
    assert_safe_test_database_url(test_url, settings.DATABASE_URL)
    env = os.environ.copy()
    env["DATABASE_URL"] = test_url
    alembic_exe = Path(sys.executable).parent / ("alembic.exe" if os.name == "nt" else "alembic")
    cmd = [str(alembic_exe), "upgrade", "head"] if alembic_exe.exists() else [sys.executable, "-m", "alembic", "upgrade", "head"]
    result = subprocess.run(
        cmd,
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Alembic upgrade head failed on test database:\n{result.stdout}\n{result.stderr}"
        )


def _truncate_all_tables(engine) -> None:
    """Truncate all application tables in the isolated test database (preserving alembic_version)."""
    assert_safe_test_database_url(str(engine.url), settings.DATABASE_URL)
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
            )
        ).fetchall()
        table_names = [r[0] for r in rows]
        if table_names:
            quoted = ", ".join(f'"{t}"' for t in table_names)
            conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session")
def pg_test_url() -> str:
    return get_test_database_url()


@pytest.fixture(scope="session")
def pg_engine(pg_test_url: str):
    _run_alembic_upgrade_head(pg_test_url)
    engine = create_engine(pg_test_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def pg_session_factory(pg_engine):
    return sessionmaker(autocommit=False, autoflush=False, bind=pg_engine)


@pytest.fixture()
def pg_db(pg_engine, pg_session_factory):
    """Clean isolated PostgreSQL session per test."""
    _truncate_all_tables(pg_engine)
    session = pg_session_factory()
    try:
        yield session
    finally:
        session.close()
        _truncate_all_tables(pg_engine)


@pytest.fixture()
def pg_client(pg_db):
    """FastAPI TestClient backed by the isolated PostgreSQL test session."""
    def override_get_db():
        try:
            yield pg_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
