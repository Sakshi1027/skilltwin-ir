"""
Phase 16 Step 1 — Backend Test Infrastructure Verification

Verifies:
  1. Fail-safe guard blocks development DB URLs, non-test DB names, and non-Postgres URLs.
  2. Isolated PostgreSQL test database (skilltwin_test) is reachable, migrated to Alembic head,
     and isolated from the development database.
"""

import pytest
from sqlalchemy import text

from tests.conftest import assert_safe_test_database_url


def test_fail_safe_rejects_dev_database_url():
    dev_url = "postgresql+psycopg2://skilltwin:skilltwin@localhost:5432/skilltwin"
    with pytest.raises(RuntimeError, match="development database"):
        assert_safe_test_database_url(dev_url, dev_url)


def test_fail_safe_rejects_non_test_database_name():
    dev_url = "postgresql+psycopg2://skilltwin:skilltwin@localhost:5432/skilltwin"
    with pytest.raises(RuntimeError, match="non-test database"):
        assert_safe_test_database_url(
            "postgresql+psycopg2://skilltwin:skilltwin@localhost:5432/staging_db",
            dev_url,
        )


def test_fail_safe_rejects_sqlite_url():
    dev_url = "postgresql+psycopg2://skilltwin:skilltwin@localhost:5432/skilltwin"
    with pytest.raises(RuntimeError, match="must use PostgreSQL"):
        assert_safe_test_database_url("sqlite:///:memory:", dev_url)


def test_pg_db_connects_to_isolated_skilltwin_test(pg_db):
    db_name = pg_db.execute(text("SELECT current_database()")).scalar_one()
    assert db_name == "skilltwin_test"
    rev = pg_db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert rev == "c3d4e5f6a7b8"
