"""Shared fixtures for SQLite -> PostgreSQL/TimescaleDB migration integration tests."""
from __future__ import annotations

import os
import urllib.parse
import uuid

import psycopg2
import pytest
from psycopg2 import sql


def _require_base_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        if os.environ.get("MIGRATION_REQUIRE_DATABASE") == "1":
            pytest.fail("DATABASE_URL is required for migration integration tests")
        pytest.skip("DATABASE_URL is not set; skipping migration integration tests")
    return url


def _admin_url(base_url: str) -> str:
    parsed = urllib.parse.urlsplit(base_url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/postgres", parsed.query, ""))


def _db_url(base_url: str, dbname: str) -> str:
    parsed = urllib.parse.urlsplit(base_url)
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, "/" + dbname, parsed.query, "")
    )


@pytest.fixture(scope="session")
def base_pg_url() -> str:
    url = _require_base_url()
    try:
        conn = psycopg2.connect(_admin_url(url), connect_timeout=5)
        conn.close()
    except Exception as exc:  # pragma: no cover - depends on environment
        if os.environ.get("MIGRATION_REQUIRE_DATABASE") == "1":
            pytest.fail(f"PostgreSQL integration test server is unreachable: {type(exc).__name__}")
        pytest.skip(f"PostgreSQL integration test server is unreachable: {type(exc).__name__}")
    return url


@pytest.fixture
def temp_pg_url(base_pg_url: str) -> str:
    """Create an isolated temporary database and drop it after the test."""
    dbname = "finsight_mig_test_" + uuid.uuid4().hex[:12]
    admin_url = _admin_url(base_pg_url)
    conn = psycopg2.connect(admin_url)
    conn.autocommit = True
    try:
        conn.cursor().execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname)))
    finally:
        conn.close()
    try:
        yield _db_url(base_pg_url, dbname)
    finally:
        conn = psycopg2.connect(admin_url)
        conn.autocommit = True
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (dbname,),
            )
            cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(dbname)))
        finally:
            conn.close()


def timescaledb_available(url: str) -> bool:
    try:
        conn = psycopg2.connect(url, connect_timeout=5)
    except Exception:
        return False
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb'")
        row = cur.fetchone()
        return bool(row)
    except psycopg2.Error:
        return False
    finally:
        conn.close()


@pytest.fixture
def require_or_skip_timescaledb(temp_pg_url: str) -> str:
    if not timescaledb_available(temp_pg_url):
        if os.environ.get("MIGRATION_REQUIRE_TIMESCALEDB") == "1":
            pytest.fail(
                "Genuine TimescaleDB is required (MIGRATION_REQUIRE_TIMESCALEDB=1) "
                "but the timescaledb extension is not available on the test server"
            )
        pytest.skip("timescaledb extension is not available on this server")
    return temp_pg_url
