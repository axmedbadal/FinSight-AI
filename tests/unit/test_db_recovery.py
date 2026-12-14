"""Database interrupted-write and recovery tests for the paper ledger.

A crash or disk error between the position insert and the trade insert used to
leave a half-written trade. These tests force real SQLite write failures with
triggers, so the rollback path executes exactly as it would on an interrupted
write, then verify the next write succeeds and a restart sees a clean ledger.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

import db_layer
from monitoring_system.execution_engine import PaperTradingEngine


@pytest.fixture(autouse=True)
def _force_sqlite_backend(monkeypatch):
    monkeypatch.setattr(db_layer, "_DB_BACKEND", "sqlite")
    monkeypatch.setattr(db_layer, "_DATABASE_URL", "")
    monkeypatch.setattr(db_layer, "_pg_fellback", False)
    db_layer._sync_conn_map.clear()
    yield
    for conn in list(db_layer._sync_conn_map.values()):
        try:
            conn.close()
        except Exception:
            pass
    db_layer._sync_conn_map.clear()


@pytest.fixture()
def db_path(tmp_path: Path) -> str:
    return str(tmp_path / "paper.db")


@pytest.fixture()
def engine(db_path: str) -> PaperTradingEngine:
    return PaperTradingEngine(db_path=db_path, portfolio_value=100_000.0)


def _execute(db_path: str, sql: str, params: tuple = ()) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def _count(db_path: str, table: str, where: str = "") -> int:
    conn = sqlite3.connect(db_path)
    try:
        query = f"SELECT COUNT(*) FROM {table}"
        if where:
            query += f" WHERE {where}"
        return int(conn.execute(query).fetchone()[0])
    finally:
        conn.close()


def _fail_trade_inserts(db_path: str) -> None:
    _execute(
        db_path,
        """
        CREATE TRIGGER fail_paper_trade_insert
        BEFORE INSERT ON paper_trades
        BEGIN
            SELECT RAISE(ABORT, 'simulated interrupted write');
        END;
        """,
    )


def _fail_position_inserts(db_path: str) -> None:
    _execute(
        db_path,
        """
        CREATE TRIGGER fail_paper_position_insert
        BEFORE INSERT ON paper_positions
        BEGIN
            SELECT RAISE(ABORT, 'simulated position write failure');
        END;
        """,
    )


def _drop(db_path: str, trigger: str) -> None:
    _execute(db_path, f"DROP TRIGGER {trigger}")


@pytest.mark.database
class TestInterruptedWrite:
    def test_trade_insert_failure_rolls_back_position(
        self, engine: PaperTradingEngine, db_path: str
    ) -> None:
        _fail_trade_inserts(db_path)

        accepted = engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01)

        assert accepted is False
        assert _count(db_path, "paper_positions") == 0
        assert _count(db_path, "paper_trades") == 0
        assert engine.get_active_positions() == []
        assert engine.get_trade_history() == []

    def test_position_insert_failure_writes_no_trade(
        self, engine: PaperTradingEngine, db_path: str
    ) -> None:
        _fail_position_inserts(db_path)

        accepted = engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01)

        assert accepted is False
        assert _count(db_path, "paper_positions") == 0
        assert _count(db_path, "paper_trades") == 0

    def test_retry_after_failure_succeeds_exactly_once(
        self, engine: PaperTradingEngine, db_path: str
    ) -> None:
        _fail_trade_inserts(db_path)
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is False

        _drop(db_path, "fail_paper_trade_insert")
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True

        assert _count(db_path, "paper_positions", "status = 'OPEN'") == 1
        assert _count(db_path, "paper_trades") == 1
        assert len(engine.get_active_positions()) == 1

    def test_interrupted_close_leaves_position_open(
        self, engine: PaperTradingEngine, db_path: str
    ) -> None:
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True
        # Clear the whipsaw guard: this position is old enough to close.
        _execute(
            db_path,
            "UPDATE paper_positions SET opened_at = datetime('now', '-10 minutes')",
        )

        _fail_trade_inserts(db_path)
        assert engine.execute_signal("BTCUSDT", "SELL", 101.0, quantity=0.01) is False

        assert _count(db_path, "paper_positions", "status = 'OPEN'") == 1
        assert _count(db_path, "paper_trades") == 1  # opening leg only
        assert _count(db_path, "trade_performance") == 0

        _drop(db_path, "fail_paper_trade_insert")
        assert engine.execute_signal("BTCUSDT", "SELL", 101.0, quantity=0.01) is True

        assert _count(db_path, "paper_positions", "status = 'OPEN'") == 0
        assert _count(db_path, "paper_positions", "status = 'CLOSED'") == 1
        assert _count(db_path, "paper_trades") == 2
        assert _count(db_path, "trade_performance") == 1

    def test_restart_after_interrupted_write_sees_clean_ledger(
        self, engine: PaperTradingEngine, db_path: str
    ) -> None:
        _fail_trade_inserts(db_path)
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is False
        _drop(db_path, "fail_paper_trade_insert")

        # Emulate a full process restart: drop the cached handle, open a new
        # engine against the same file.
        for conn in list(db_layer._sync_conn_map.values()):
            conn.close()
        db_layer._sync_conn_map.clear()

        restarted = PaperTradingEngine(db_path=db_path, portfolio_value=100_000.0)

        assert restarted.get_active_positions() == []
        assert restarted.get_trade_history() == []
        assert restarted.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True
        assert len(restarted.get_active_positions()) == 1

    def test_wal_and_busy_timeout_are_configured(
        self, engine: PaperTradingEngine
    ) -> None:
        conn = engine._get_db_connection()
        try:
            journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            busy_timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        finally:
            conn.close()

        assert str(journal_mode).lower() == "wal"
        assert int(busy_timeout) >= 5000

    def test_available_cash_reflects_open_positions(
        self, engine: PaperTradingEngine
    ) -> None:
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True

        cash = engine.get_available_cash()

        # 1% of 100,000 = 1,000 deployed (plus commission), so nearly all cash
        # remains available but never more than equity.
        assert cash < 100_000.0
        assert cash > 98_000.0
