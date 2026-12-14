"""End-to-end paper-trading pipeline verification.

This test exercises the real production components in one path:

    engineered OHLCV -> CouncilOrchestrator (15 agents) -> SignalIntegrityGate
    -> HierarchicalConsensusManager -> TradingOrchestrator risk gate
    -> OrderExecutor -> PaperTradingEngine -> SQLite trade ledger

No live exchange is contacted. All databases are temporary SQLite files and the
market data is deterministic. The failure tests inject faults at real component
boundaries (stale timestamps, missing meta-label predictions, a broken database
connection) rather than replacing the pipeline with a fake.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import db_layer
from council_v2 import CouncilOrchestrator
from monitoring_system.execution_engine import PaperTradingEngine
from order_executor import OrderExecutor
from risk_manager import RiskManager
from trading_orchestrator import TradingOrchestrator


@dataclass
class MarketSnapshot:
    timestamp: datetime
    atr: float
    price: float


@pytest.fixture(autouse=True)
def _force_sqlite_backend(monkeypatch):
    """Never let a developer's DATABASE_URL redirect these tests to Postgres."""
    monkeypatch.setattr(db_layer, "_DB_BACKEND", "sqlite")
    monkeypatch.setattr(db_layer, "_DATABASE_URL", "")
    monkeypatch.setattr(db_layer, "_pg_fellback", False)
    db_layer._sync_conn_map.clear()
    yield
    db_layer._sync_conn_map.clear()


def _features(last_volume: float = 3000.0) -> pd.DataFrame:
    """Deterministic 80-bar series with a final breakout and volume spike.

    The last close (101) clears the prior close plus ATR, and final volume is
    3x the baseline. This is enough for the real VolBreakout/momentum agents to
    produce a non-neutral signal without any hand-written prediction.
    """
    n = 80
    index = pd.date_range("2026-01-01", periods=n, freq="D", tz="UTC")
    close = np.concatenate([np.full(n - 1, 100.0), [101.0]])
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(open_, close) + 0.2
    low = np.minimum(open_, close) - 0.2
    high[-1] = close[-1] + 0.3
    low[-1] = close[-1] - 0.3
    volume = np.full(n, 1000.0)
    volume[-1] = last_volume
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=index,
    )


def _snapshot(age_seconds: int = 0) -> MarketSnapshot:
    return MarketSnapshot(
        timestamp=datetime.now(timezone.utc) - timedelta(seconds=age_seconds),
        atr=0.5,
        price=101.0,
    )


def _build_pipeline(
    tmp_path: Path,
    *,
    portfolio_value: float = 100_000.0,
    meta_labeler_fn=lambda: 0.9,
    engine: PaperTradingEngine | None = None,
    risk: RiskManager | None = None,
) -> tuple[TradingOrchestrator, OrderExecutor, PaperTradingEngine, RiskManager]:
    db_path = str(tmp_path / "paper.db")
    engine = engine or PaperTradingEngine(
        db_path=db_path, portfolio_value=portfolio_value
    )
    risk = risk or RiskManager(initial_capital=portfolio_value)
    executor = OrderExecutor(paper_engine=engine, spot_risk=risk)
    council = CouncilOrchestrator(
        symbols=["BTCUSDT"],
        timeframes=["1d", "1h"],
        meta_labeler_fn=meta_labeler_fn,
    )
    orchestrator = TradingOrchestrator(council, executor, risk)
    return orchestrator, executor, engine, risk


def _ledger_count(db_path: str) -> int:
    if not Path(db_path).exists():
        return 0
    conn = sqlite3.connect(db_path)
    try:
        return int(conn.execute("SELECT COUNT(*) FROM paper_trades").fetchone()[0])
    finally:
        conn.close()


def _open_position_count(db_path: str) -> int:
    if not Path(db_path).exists():
        return 0
    conn = sqlite3.connect(db_path)
    try:
        return int(
            conn.execute(
                "SELECT COUNT(*) FROM paper_positions WHERE status = 'OPEN'"
            ).fetchone()[0]
        )
    finally:
        conn.close()


def _backdate_open_position(db_path: str, minutes: int = 10) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            f"UPDATE paper_positions SET opened_at = datetime('now', '-{int(minutes)} minutes') "
            "WHERE status = 'OPEN'"
        )
        conn.commit()
    finally:
        conn.close()


@pytest.mark.integration
class TestCompleteTradingPipeline:
    def test_successful_signal_reaches_paper_ledger(self, tmp_path: Path) -> None:
        orchestrator, _, engine, risk = _build_pipeline(tmp_path)

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        assert result.council_signal is not None
        assert result.council_signal.direction == "BUY"
        assert result.council_signal.confidence > 0
        assert result.gate_stats["total"] > 0
        assert result.gate_stats["passed"] > 0
        assert result.order_result is not None
        assert result.order_result.success is True
        assert result.order_result.status == "FILLED"
        assert result.errors == []

        trades = engine.get_trade_history()
        positions = engine.get_active_positions()
        assert len(trades) == 1
        assert len(positions) == 1
        assert len(risk.positions) == 1

        trade = trades[0]
        assert trade["symbol"] == "BTCUSDT"
        assert trade["trade_type"] == "BUY"
        assert trade["price"] > 0
        assert trade["quantity"] > 0
        assert trade["position_id"] is not None
        assert trade["timestamp"]
        assert trade["realized_pnl"] <= 0  # entry commission only

        position = positions[0]
        assert position["confidence"] == pytest.approx(
            result.council_signal.confidence
        )
        assert position["signal_strength"] == pytest.approx(
            result.council_signal.agreement_pct
        )
        assert position["peak_price"] > 0
        assert _ledger_count(str(tmp_path / "paper.db")) == 1

    def test_invalid_signal_is_rejected_by_integrity_gate(
        self, tmp_path: Path
    ) -> None:
        orchestrator, _, engine, _ = _build_pipeline(tmp_path)

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(last_volume=100.0),  # 0.1x average volume
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        assert result.gate_stats["rejected"] > 0
        assert result.gate_stats["passed"] == 0
        assert result.order_result is None
        assert engine.get_trade_history() == []
        assert engine.get_active_positions() == []

    def test_stale_market_data_is_rejected(self, tmp_path: Path) -> None:
        orchestrator, _, engine, _ = _build_pipeline(tmp_path)

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(age_seconds=600),
            tf_directions={"1d": "up"},
        )

        assert result.gate_stats["rejected"] > 0
        assert result.order_result is None
        assert engine.get_trade_history() == []

    def test_missing_model_predictions_are_rejected(self, tmp_path: Path) -> None:
        orchestrator, _, engine, _ = _build_pipeline(
            tmp_path, meta_labeler_fn=lambda: None
        )

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        assert result.gate_stats["rejected"] > 0
        assert result.order_result is None
        assert engine.get_trade_history() == []

    def test_insufficient_capital_is_rejected_by_paper_engine(
        self, tmp_path: Path
    ) -> None:
        engine = PaperTradingEngine(
            db_path=str(tmp_path / "paper.db"), portfolio_value=100_000.0
        )

        # 2,000 units at $100 = $200,000, twice the simulated equity.
        accepted = engine.execute_signal(
            "BTCUSDT", "BUY", 100.0, quantity=2000.0, quantity_unit="units"
        )

        assert accepted is False
        assert engine.get_trade_history() == []
        assert engine.get_active_positions() == []

    def test_excessive_portfolio_exposure_blocks_execution(
        self, tmp_path: Path
    ) -> None:
        risk = RiskManager(initial_capital=100_000.0)
        risk.risk_limits.max_total_exposure = 0.15
        # Existing $8,000 ETH notional = 8% of equity.
        assert risk.open_trade("ETHUSDT", 100.0, 0.08, "BUY") is True

        orchestrator, _, engine, _ = _build_pipeline(tmp_path, risk=risk)
        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        assert result.order_result is None
        assert any("exposure limit" in error for error in result.errors)
        assert engine.get_trade_history() == []
        assert engine.get_active_positions() == []

    def test_duplicate_signal_submission_does_not_double_execute(
        self, tmp_path: Path
    ) -> None:
        orchestrator, _, engine, _ = _build_pipeline(tmp_path)
        kwargs = dict(
            regime="TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        first = orchestrator.process("BTCUSDT", "1d", _features(), **kwargs)
        second = orchestrator.process("BTCUSDT", "1d", _features(), **kwargs)

        assert first.order_result is not None
        assert first.order_result.success is True
        assert second.order_result is None
        assert any("Duplicate" in error for error in second.errors)
        assert len(engine.get_trade_history()) == 1
        assert len(engine.get_active_positions()) == 1

    def test_paper_execution_failure_never_enters_ledger(
        self, tmp_path: Path
    ) -> None:
        class RejectingEngine(PaperTradingEngine):
            def execute_signal(self, *args, **kwargs):
                return False

        engine = RejectingEngine(
            db_path=str(tmp_path / "paper.db"), portfolio_value=100_000.0
        )
        orchestrator, _, _, risk = _build_pipeline(tmp_path, engine=engine)

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        assert result.order_result is not None
        assert result.order_result.success is False
        assert result.order_result.status == "REJECTED"
        assert engine.get_trade_history() == []
        assert risk.positions == []

    def test_database_failure_is_reported_and_never_enters_ledger(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        orchestrator, executor, engine, risk = _build_pipeline(tmp_path)

        def broken_connection():
            raise sqlite3.OperationalError("simulated database outage")

        monkeypatch.setattr(engine, "_get_db_connection", broken_connection)

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )

        assert result.order_result is not None
        assert result.order_result.success is False
        assert result.order_result.status == "ERROR"
        assert any("execution:" in error for error in result.errors)
        assert executor.stats.filled == 0
        assert risk.positions == []
        assert _ledger_count(str(tmp_path / "paper.db")) == 0

    def test_closing_a_trade_releases_risk_exposure(
        self, tmp_path: Path
    ) -> None:
        orchestrator, executor, engine, risk = _build_pipeline(tmp_path)
        db_path = str(tmp_path / "paper.db")

        opened = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )
        assert opened.order_result is not None
        assert opened.order_result.success is True
        assert len(risk.positions) == 1

        _backdate_open_position(db_path)
        closed = executor.execute(
            "BTCUSDT",
            "SELL",
            0.7,
            0.8,
            price=101.0,
            atr_value=0.5,
            regime="TRENDING_UP",
        )

        assert closed is not None and closed.success is True
        # The risk book is reconciled from the durable ledger, so the closed
        # position releases both its duplicate guard and its exposure.
        assert risk.positions == []
        assert engine.get_active_positions() == []
        assert len(engine.get_trade_history()) == 2
        equity = engine.get_equity()
        assert equity is not None
        assert risk.portfolio_value == pytest.approx(equity)
        assert risk._daily_realized_pnl == pytest.approx(equity - 100_000.0)

        allowed, reason = risk.can_open_position("BTCUSDT", 0.01, price=100.0)
        assert allowed is True, reason

    def test_restart_recovers_open_position_and_trade_history(
        self, tmp_path: Path
    ) -> None:
        db_path = str(tmp_path / "paper.db")
        orchestrator, _, engine, _ = _build_pipeline(tmp_path)

        result = orchestrator.process(
            "BTCUSDT",
            "1d",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1d": "up"},
        )
        assert result.order_result is not None
        assert result.order_result.success is True

        # Drop the process-local SQLite handle cache to emulate a fresh process.
        key = str(Path(db_path).resolve())
        cached = db_layer._sync_conn_map.pop(key, None)
        if cached is not None:
            cached.close()

        recovered = PaperTradingEngine(
            db_path=db_path, portfolio_value=100_000.0
        )
        positions = recovered.get_active_positions()
        trades = recovered.get_trade_history()

        assert len(positions) == 1
        assert positions[0]["symbol"] == "BTCUSDT"
        assert positions[0]["status"] == "OPEN"
        assert len(trades) == 1
        assert trades[0]["position_id"] == positions[0]["id"]

        # The durable paper engine still rejects a duplicate after restart,
        # even though the in-memory RiskManager book is intentionally fresh.
        assert (
            recovered.execute_signal("BTCUSDT", "BUY", 101.0, quantity=0.001)
            is False
        )
        assert len(recovered.get_trade_history()) == 1

    def test_mtf_directions_are_required_and_plumbed_through_council(
        self, tmp_path: Path
    ) -> None:
        orchestrator, _, engine, _ = _build_pipeline(tmp_path)

        missing = orchestrator.process(
            "BTCUSDT",
            "1h",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions=None,
        )
        assert missing.gate_stats["passed"] == 0
        assert missing.order_result is None

        supplied = orchestrator.process(
            "BTCUSDT",
            "1h",
            _features(),
            "TRENDING_UP",
            market_data=_snapshot(),
            tf_directions={"1h": "up", "4h": "up", "1d": "up"},
        )
        assert supplied.gate_stats["passed"] > 0
        assert supplied.order_result is not None
        assert supplied.order_result.success is True
        assert len(engine.get_active_positions()) == 1
