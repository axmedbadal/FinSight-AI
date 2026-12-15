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


class _TransactionAbortingConnection:
    """Connection that models psycopg2 transaction semantics.

    A statement error aborts the transaction, so the following ``commit()``
    discards everything executed since the last commit. This is exactly how CI
    lost the monitoring tables: a SQLite-only ``PRAGMA`` ran in the same
    transaction as the ``CREATE TABLE`` statements.
    """

    def __init__(self):
        self.statements = []
        self.committed_statements = []
        self._pending = []
        self._aborted = False

    def cursor(self):
        return self

    def execute(self, sql):
        self.statements.append(sql)
        if "PRAGMA" in sql.upper():
            self._aborted = True
            raise RuntimeError('syntax error at or near "PRAGMA"')
        self._pending.append(sql)

    def fetchall(self):
        return []

    def commit(self):
        if not self._aborted:
            self.committed_statements.extend(self._pending)
        self._pending.clear()
        self._aborted = False

    def close(self):
        pass


def _committed_tables(fake):
    return " ".join(fake.committed_statements)


def test_ensure_schema_never_runs_sqlite_pragma_on_postgres(monkeypatch):
    """PostgreSQL must not receive PRAGMA: it aborts the DDL transaction."""
    import monitoring_system.monitoring_api as api

    fake = _TransactionAbortingConnection()
    monkeypatch.setattr(api, "_get_backend", lambda: "timescaledb")
    monkeypatch.setattr(db_layer, "get_backend_name", lambda: "timescaledb")
    monkeypatch.setattr(api, "_get_db_connection", lambda *a, **k: fake)

    assert api._ensure_monitoring_schema() is True

    assert not any("PRAGMA" in sql.upper() for sql in fake.statements)
    committed = _committed_tables(fake)
    for table in ("metrics", "alerts", "signal_performance", "system_health"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in committed


def test_pragma_failure_cannot_roll_back_committed_schema(monkeypatch):
    """Even if a PRAGMA fails, the schema DDL must already be committed."""
    import monitoring_system.monitoring_api as api

    fake = _TransactionAbortingConnection()
    monkeypatch.setattr(api, "_get_backend", lambda: "sqlite")
    monkeypatch.setattr(db_layer, "get_backend_name", lambda: "sqlite")
    monkeypatch.setattr(api, "_get_db_connection", lambda *a, **k: fake)

    assert api._ensure_monitoring_schema() is True

    committed = _committed_tables(fake)
    assert "CREATE TABLE IF NOT EXISTS metrics" in committed
    assert "CREATE TABLE IF NOT EXISTS alerts" in committed


def test_legacy_sqlite_alert_table_is_migrated(tmp_path, monkeypatch):
    """Old SQLite databases get the alert columns added without data loss."""
    import sqlite3

    import monitoring_system.monitoring_api as api

    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_file)
    try:
        conn.execute(
            "CREATE TABLE alerts ("
            "id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT, "
            "severity TEXT, category TEXT, timestamp DATETIME NOT NULL)"
        )
        conn.execute(
            "INSERT INTO alerts (id, title, severity, timestamp) "
            "VALUES ('health_1', 'legacy alert', 'warning', '2024-01-01 00:00:00')"
        )
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(api, "_get_backend", lambda: "sqlite")
    monkeypatch.setattr(db_layer, "get_backend_name", lambda: "sqlite")
    monkeypatch.setattr(
        api, "_get_db_connection", lambda *a, **k: sqlite3.connect(db_file)
    )

    assert api._ensure_monitoring_schema() is True

    conn = sqlite3.connect(db_file)
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(alerts)").fetchall()}
        rows = conn.execute("SELECT id, title FROM alerts").fetchall()
    finally:
        conn.close()

    assert {"acknowledged", "acknowledged_by", "acknowledged_at", "escalation_level",
            "resolved", "metadata"} <= cols
    assert rows == [("health_1", "legacy alert")]
