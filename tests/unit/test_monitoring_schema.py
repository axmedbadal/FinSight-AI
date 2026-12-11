"""Regression tests for the monitoring schema across SQLite and PostgreSQL.

An earlier schema declared ``metrics.timestamp`` as TEXT. SQLite tolerated the
comparison, but PostgreSQL raised ``operator does not exist: text > timestamp``
and the ``/api/monitoring/summary`` endpoint returned 500. Keep the column
declared as DATETIME so the PostgreSQL translation produces a TIMESTAMP.
"""

from __future__ import annotations

import db_layer
from monitoring_system.monitoring_api import _MONITORING_SCHEMA


def test_metrics_timestamp_is_declared_as_datetime():
    metrics_ddl = next(ddl for ddl in _MONITORING_SCHEMA if "metrics" in ddl)
    assert "timestamp DATETIME NOT NULL" in metrics_ddl
    assert "timestamp TEXT" not in metrics_ddl


def test_postgres_ddl_translates_datetime_to_timestamp(monkeypatch):
    monkeypatch.setattr(db_layer, "get_backend_name", lambda: "timescaledb")
    translated = db_layer.pg_compatible_ddl(
        "CREATE TABLE metrics (id INTEGER PRIMARY KEY AUTOINCREMENT, ts DATETIME NOT NULL)"
    )
    assert "DATETIME" not in translated
    assert "TIMESTAMP" in translated
    assert "SERIAL PRIMARY KEY" in translated


def test_sqlite_ddl_is_left_unchanged(monkeypatch):
    monkeypatch.setattr(db_layer, "get_backend_name", lambda: "sqlite")
    ddl = "CREATE TABLE metrics (ts DATETIME NOT NULL)"
    assert db_layer.pg_compatible_ddl(ddl) == ddl
