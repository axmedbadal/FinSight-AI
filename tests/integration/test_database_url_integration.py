"""Real PostgreSQL connection test for encoded/structured credentials (B3).

Runs only when ``DB_CONFIG_ADMIN_URL`` points at an admin-capable PostgreSQL
instance (the CI migration-integration job provides one). Creates a temporary
role whose password contains URL-reserved characters and Unicode, connects with
a ``build_database_url`` DSN (and through ``db_layer``), then removes it.
"""

from __future__ import annotations

import os
import uuid

import psycopg2
import pytest
from psycopg2 import sql

import db_layer


def _admin_url() -> str:
    url = os.environ.get("DB_CONFIG_ADMIN_URL", "").strip()
    if not url:
        pytest.skip("DB_CONFIG_ADMIN_URL not configured")
    return url


@pytest.mark.integration
def test_encoded_reserved_password_connects_and_selects(monkeypatch):
    admin_url = _admin_url()
    suffix = uuid.uuid4().hex[:10]
    role = f"finsight_cfg_{suffix}"
    database = f"finsight_cfg_{suffix}"
    password = f"p@ss:w/rd#1%2?ü-{suffix}"

    admin = psycopg2.connect(admin_url)
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                )
            )
            cur.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(database), sql.Identifier(role)
                )
            )
    finally:
        admin.close()

    try:
        parsed = psycopg2.extensions.parse_dsn(admin_url)
        encoded = db_layer.build_database_url(
            username=role,
            password=password,
            host=parsed.get("host") or "localhost",
            port=int(parsed.get("port") or 5432),
            database=database,
        )
        assert password not in encoded

        conn = psycopg2.connect(encoded, connect_timeout=10)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), current_user, 1")
                db_name, user_name, value = cur.fetchone()
            assert db_name == database
            assert user_name == role
            assert value == 1
        finally:
            conn.close()

        # Also prove the db_layer sync path consumes the encoded URL.
        monkeypatch.setattr(db_layer, "_DB_BACKEND", "timescaledb")
        monkeypatch.setattr(db_layer, "_DATABASE_URL", encoded)
        monkeypatch.setattr(db_layer, "_DB_REQUIRE_DATABASE", True)
        monkeypatch.setattr(db_layer, "_DB_ALLOW_SQLITE_FALLBACK", False)
        monkeypatch.setattr(db_layer, "_DATABASE_CONFIG_ERROR", "")
        monkeypatch.setattr(db_layer, "_pg_fellback", False)
        readiness = db_layer.check_database_readiness()
        assert readiness["ready"] is True
        assert readiness["backend"] == "timescaledb"
    finally:
        cleanup = psycopg2.connect(admin_url)
        cleanup.autocommit = True
        try:
            with cleanup.cursor() as cur:
                cur.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                        sql.Identifier(database)
                    )
                )
                cur.execute(
                    sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role))
                )
        finally:
            cleanup.close()
