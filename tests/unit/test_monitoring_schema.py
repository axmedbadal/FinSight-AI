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


def test_alerts_schema_has_acknowledgement_columns():
    alerts_ddl = next(ddl for ddl in _MONITORING_SCHEMA if "alerts" in ddl)
    for column in (
        "acknowledged",
        "acknowledged_by",
        "acknowledged_at",
        "escalation_level",
        "resolved",
    ):
        assert column in alerts_ddl
    # Must remain a TEXT primary key so alert IDs like "health_123" work.
    assert "id TEXT PRIMARY KEY" in alerts_ddl


def test_schema_includes_model_and_risk_tables():
    joined = " ".join(_MONITORING_SCHEMA)
    assert "CREATE TABLE IF NOT EXISTS model_performance" in joined
    assert "CREATE TABLE IF NOT EXISTS risk_metrics" in joined


def test_ensure_schema_creates_complete_alerts_table(tmp_path, monkeypatch):
    """A fresh database must get every column the alert endpoints query."""
    import sqlite3

    import monitoring_system.monitoring_api as api

    db_file = tmp_path / "fresh.db"
    monkeypatch.setattr(db_layer, "get_backend_name", lambda: "sqlite")
    monkeypatch.setattr(api, "_get_db_connection", lambda *a, **k: sqlite3.connect(db_file))

    assert api._ensure_monitoring_schema() is True

    conn = sqlite3.connect(db_file)
    try:
        alert_cols = {row[1] for row in conn.execute("PRAGMA table_info(alerts)").fetchall()}
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    finally:
        conn.close()

    assert {"acknowledged", "acknowledged_by", "acknowledged_at", "escalation_level"} <= alert_cols
    assert {"model_performance", "risk_metrics"} <= tables
