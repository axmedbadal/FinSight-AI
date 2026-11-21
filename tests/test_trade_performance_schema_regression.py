"""Regression tests for trade_performance schema compatibility.

The legacy PostgreSQL schema created by migrate_to_postgres.py has `win` and
`pnl` columns, while the execution engine writes `win_loss` and `pnl_percent`.
Reading the legacy column by mistake reports a 0% win rate, which in turn
spams retraining alerts. A failed SELECT followed by a fallback on the same
PostgreSQL connection also aborts the transaction, producing 500s and
"current transaction is aborted" errors.
"""

import asyncio
import sqlite3
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db_layer import get_table_columns
from monitoring_system import component_integrations, monitoring_api
from monitoring_system.monitoring_manager import ModelPerformanceMonitor


def _create_db(path, *, legacy_only=False):
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE paper_positions (id INTEGER PRIMARY KEY, symbol TEXT)"
    )
    conn.execute("INSERT INTO paper_positions (id, symbol) VALUES (1, 'BTCUSDT')")
    if legacy_only:
        conn.execute(
            "CREATE TABLE trade_performance ("
            "id INTEGER PRIMARY KEY, position_id INTEGER, win INTEGER, "
            "pnl REAL, timestamp TEXT)"
        )
        conn.execute(
            "INSERT INTO trade_performance (position_id, win, pnl, timestamp) "
            "VALUES (1, 1, 5.0, '2026-01-01T00:00:00')"
        )
    else:
        # Both column families exist on migrated PostgreSQL databases. The
        # legacy columns are never populated by the execution engine.
        conn.execute(
            "CREATE TABLE trade_performance ("
            "id INTEGER PRIMARY KEY, position_id INTEGER, win INTEGER, "
            "win_loss INTEGER, pnl REAL, pnl_percent REAL, timestamp TEXT)"
        )
        conn.execute(
            "INSERT INTO trade_performance "
            "(position_id, win, win_loss, pnl, pnl_percent, timestamp) "
            "VALUES (1, 0, 1, -1.0, 10.0, '2026-01-01T00:00:00')"
        )
    conn.commit()
    conn.close()


@pytest.fixture
def dual_schema_db(tmp_path):
    path = tmp_path / "dual.db"
    _create_db(path)
    return path


@pytest.fixture
def legacy_schema_db(tmp_path):
    path = tmp_path / "legacy.db"
    _create_db(path, legacy_only=True)
    return path


def _use_db(monkeypatch, path):
    monkeypatch.setattr(
        monitoring_api, "_get_db_connection", lambda: sqlite3.connect(path)
    )


class _FakePgCursor:
    def __init__(self):
        self.sql = ""

    def execute(self, sql, params=None):
        self.sql = sql

    def fetchall(self):
        return [("win",), ("win_loss",), ("pnl",), ("pnl_percent",)]


class _FakePgConnection:
    """Minimal duck-typed stand-in for db_layer's psycopg2 wrapper."""

    def __init__(self):
        self._pg = object()
        self.cursors = []

    def cursor(self):
        cursor = _FakePgCursor()
        self.cursors.append(cursor)
        return cursor


def test_get_table_columns_uses_catalog_on_postgres():
    conn = _FakePgConnection()
    columns = get_table_columns(conn, "trade_performance")
    assert columns == {"win", "win_loss", "pnl", "pnl_percent"}
    assert "information_schema.columns" in conn.cursors[0].sql
    # Crucially, no candidate data column is SELECTed — that would abort the
    # transaction if the column were missing.
    assert "tp.win" not in conn.cursors[0].sql


def test_winrate_prefers_populated_column(monkeypatch, dual_schema_db):
    _use_db(monkeypatch, dual_schema_db)
    with monitoring_api.app.test_client() as client:
        response = client.get(
            "/api/trading/winrate?limit=50",
            headers={"Authorization": f"Bearer {monitoring_api.API_TOKEN}"},
        )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["win_rate"] == 1.0
    assert data["wins"] == 1
    assert data["total_trades"] == 1


def test_winrate_handles_legacy_schema(monkeypatch, legacy_schema_db):
    _use_db(monkeypatch, legacy_schema_db)
    with monitoring_api.app.test_client() as client:
        response = client.get(
            "/api/trading/winrate?limit=50",
            headers={"Authorization": f"Bearer {monitoring_api.API_TOKEN}"},
        )
    assert response.status_code == 200
    assert response.get_json()["win_rate"] == 1.0


def test_profit_factor_prefers_populated_column(monkeypatch, dual_schema_db):
    _use_db(monkeypatch, dual_schema_db)
    with monitoring_api.app.test_client() as client:
        response = client.get(
            "/api/trading/profit_factor?limit=50",
            headers={"Authorization": f"Bearer {monitoring_api.API_TOKEN}"},
        )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["profit_factor"] == 10.0


def test_profit_factor_handles_legacy_schema(monkeypatch, legacy_schema_db):
    _use_db(monkeypatch, legacy_schema_db)
    with monitoring_api.app.test_client() as client:
        response = client.get(
            "/api/trading/profit_factor?limit=50",
            headers={"Authorization": f"Bearer {monitoring_api.API_TOKEN}"},
        )
    assert response.status_code == 200
    assert response.get_json()["profit_factor"] == 5.0


class _DummyMetric:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _DummySignalsMonitor:
    MonitoringMetric = _DummyMetric

    def __init__(self):
        self.metrics = []

    def log_metric(self, metric):
        self.metrics.append(metric)


class _DummyMonitoringSystem:
    def __init__(self, db_path):
        self.db_manager = type("DBManager", (), {"db_path": str(db_path)})()
        self.monitors = {"signals": _DummySignalsMonitor()}


def test_signal_performance_uses_populated_column(monkeypatch, dual_schema_db):
    monkeypatch.setattr(
        component_integrations,
        "_db_get_sync_connection",
        lambda db_path: sqlite3.connect(db_path),
    )
    integrator = component_integrations.SignalGeneratorIntegrator(
        _DummyMonitoringSystem(dual_schema_db)
    )
    integrator.track_signal_performance()

    metrics = integrator.monitoring_system.monitors["signals"].metrics
    assert len(metrics) == 1
    assert metrics[0].name == "signal_accuracy"
    assert metrics[0].value == 1.0


def test_retraining_trigger_is_cooldown_limited(tmp_path, monkeypatch):
    path = tmp_path / "monitor.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE trade_performance (id INTEGER PRIMARY KEY, position_id INTEGER)"
    )
    conn.execute("CREATE TABLE paper_positions (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    monitor = ModelPerformanceMonitor()
    monitor.db_manager.db_path = str(path)
    monitor.baseline_accuracy = 0.9  # force a large drop via the freshness estimate
    monitor.retraining_trigger = AsyncMock()
    monkeypatch.setattr(monitor, "log_metric", lambda *args, **kwargs: None)

    asyncio.run(monitor.monitor())
    asyncio.run(monitor.monitor())

    monitor.retraining_trigger.assert_awaited_once()
