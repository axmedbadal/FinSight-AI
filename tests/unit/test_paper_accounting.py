"""End-to-end accounting tests for the paper-trading engine.

These use a real SQLite database (temporary file) rather than a mock, because
the bugs being guarded against live in the SQL layer: realized PnL persistence
and the shared-connection close that used to break the opening insert.
"""

from __future__ import annotations

import pytest

import db_layer
from backtester import BacktestConfig, Backtester, PerformanceMetrics
from db_layer import get_sync_connection
from monitoring_system.execution_engine import PaperTradingEngine


@pytest.fixture(autouse=True)
def _force_sqlite_backend(monkeypatch):
    """Isolate every test from any configured TimescaleDB backend.

    Without this, ``db_layer`` would honour ``DATABASE_URL`` from the
    developer's ``.env`` and these tests would write to a real database.
    """
    monkeypatch.setattr(db_layer, "_DB_BACKEND", "sqlite")
    monkeypatch.setattr(db_layer, "_DATABASE_URL", "")
    monkeypatch.setattr(db_layer, "_pg_fellback", False)
    db_layer._sync_conn_map.clear()
    yield
    db_layer._sync_conn_map.clear()


@pytest.fixture()
def engine(tmp_path) -> PaperTradingEngine:
    return PaperTradingEngine(
        db_path=str(tmp_path / "paper.db"), portfolio_value=100_000.0
    )


def _sum_realized(db_path: str) -> float:
    conn = get_sync_connection(db_path)
    try:
        row = conn.execute("SELECT SUM(realized_pnl) FROM paper_trades").fetchone()
        return float(row[0] or 0.0)
    finally:
        conn.close()


def _backdate_open_position(db_path: str, seconds: int = 3600) -> None:
    """Move opened_at into the past so the 5-minute whipsaw guard permits a flip."""
    from datetime import datetime, timedelta

    conn = get_sync_connection(db_path)
    try:
        conn.execute(
            "UPDATE paper_positions SET opened_at = ? WHERE status = 'OPEN'",
            ((datetime.now() - timedelta(seconds=seconds)).isoformat(),),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.mark.unit
class TestPaperTradingAccounting:
    def test_open_then_close_persists_net_realized_pnl(self, engine, tmp_path) -> None:
        # 1% of a 100k portfolio at $100 = 10 units.
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True
        _backdate_open_position(str(tmp_path / "paper.db"))
        assert engine.execute_signal("BTCUSDT", "SELL", 110.0, quantity=0.01) is True

        conn = get_sync_connection(str(tmp_path / "paper.db"))
        try:
            rows = conn.execute(
                "SELECT trade_type, realized_pnl FROM paper_trades ORDER BY id"
            ).fetchall()
        finally:
            conn.close()

        assert len(rows) == 2
        opening_pnl, closing_pnl = rows[0][1], rows[1][1]
        # Opening leg only carries the entry commission (negative).
        assert opening_pnl < 0
        # Closing leg must carry the actual price gain, not just -exit_commission.
        assert closing_pnl > 20.0
        # Net across both legs is a real profit (close is clamped to +3% TP).
        assert _sum_realized(str(tmp_path / "paper.db")) == pytest.approx(28.0, abs=2.0)

    def test_stop_loss_close_records_net_realized_pnl_and_percent(self, engine, tmp_path) -> None:
        """QA-3: the stop/take-profit exit path must persist net-realized PnL.

        ``trade_performance.pnl_percent`` is ``realized_pnl / entry_notional``
        (after exit commission), and the closing ``paper_trades`` row carries
        that realized PnL rather than only ``-exit_commission``.
        """
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True
        engine.update_unrealized_pnl("BTCUSDT", 90.0)  # breaches the 2% stop

        conn = get_sync_connection(str(tmp_path / "paper.db"))
        try:
            trades = conn.execute(
                "SELECT price, quantity, realized_pnl FROM paper_trades ORDER BY id"
            ).fetchall()
            perf = conn.execute(
                "SELECT win_loss, pnl_percent FROM trade_performance ORDER BY id DESC LIMIT 1"
            ).fetchone()
            status = conn.execute(
                "SELECT status FROM paper_positions ORDER BY id DESC LIMIT 1"
            ).fetchone()[0]
        finally:
            conn.close()

        assert len(trades) == 2
        opening_price, opening_qty, opening_pnl = trades[0]
        _closing_price, _closing_qty, closing_pnl = trades[1]
        assert status == "CLOSED"
        assert opening_pnl < 0  # entry commission
        # Closing leg includes the price loss, not just the exit commission.
        assert closing_pnl < -50.0
        # Net across both legs is the price move minus both commissions.
        assert opening_pnl + closing_pnl == pytest.approx(
            (_closing_price - opening_price) * opening_qty, abs=3.0
        )

        entry_notional = opening_price * opening_qty
        assert perf[0] == 0  # losing trade
        assert perf[1] == pytest.approx(closing_pnl / entry_notional, rel=1e-9)
        assert perf[1] < -0.09

    def test_equity_snapshot_includes_realized_pnl(self, engine, tmp_path) -> None:
        engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01)
        _backdate_open_position(str(tmp_path / "paper.db"))
        engine.execute_signal("BTCUSDT", "SELL", 110.0, quantity=0.01)

        equity = engine.record_equity_snapshot()

        assert equity is not None
        assert equity == pytest.approx(100_000.0 + _sum_realized(str(tmp_path / "paper.db")), abs=1e-6)

    def test_duplicate_same_direction_is_rejected(self, engine) -> None:
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01) is True
        assert engine.execute_signal("BTCUSDT", "BUY", 101.0, quantity=0.01) is False

    def test_insufficient_cash_is_rejected(self, engine) -> None:
        # 2000 units at $100 = $200k, far above the 100k portfolio.
        assert (
            engine.execute_signal(
                "BTCUSDT", "BUY", 100.0, quantity=2000.0, quantity_unit="units"
            )
            is False
        )

    def test_invalid_price_and_quantity_are_rejected(self, engine) -> None:
        assert engine.execute_signal("BTCUSDT", "BUY", 0.0, quantity=0.01) is False
        assert engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.0) is False


@pytest.mark.unit
class TestBacktestMetrics:
    def _backtester_with_trades(self) -> Backtester:
        bt = Backtester(BacktestConfig(initial_capital=100_000.0))
        import pandas as pd

        bt.trades = pd.DataFrame(
            [
                {"type": "BUY", "pnl": float("nan")},
                {"type": "SELL", "pnl": 100.0},
                {"type": "BUY", "pnl": float("nan")},
                {"type": "SELL", "pnl": -40.0},
            ]
        )
        bt.portfolio_value = pd.Series(
            [100_000.0, 100_100.0, 100_050.0, 100_060.0]
        )
        bt._exposed_bars = 3
        bt._holding_periods = [10.0, 20.0]
        bt._bar_count = 4
        return bt

    def test_win_rate_uses_closed_trades_only(self) -> None:
        metrics = self._backtester_with_trades().calculate_performance_metrics()

        assert isinstance(metrics, PerformanceMetrics)
        assert metrics.trade_count == 2
        assert metrics.win_rate == pytest.approx(0.5)

    def test_extended_metrics_are_populated(self) -> None:
        metrics = self._backtester_with_trades().calculate_performance_metrics()

        assert metrics.expectancy == pytest.approx(30.0)
        assert metrics.average_win == pytest.approx(100.0)
        assert metrics.average_loss == pytest.approx(-40.0)
        assert metrics.exposure == pytest.approx(0.75)
        assert metrics.average_holding_seconds == pytest.approx(15.0)
