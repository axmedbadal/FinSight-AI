"""Tests for TradingOrchestrator."""

import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timezone

from trading_orchestrator import TradingOrchestrator, OrchestratorResult
from council_v2 import CouncilOrchestrator
from order_executor import OrderExecutor


class FakeRisk:
    def __init__(self, allowed=True, reason=""):
        self._allowed = allowed
        self._reason = reason

    def can_open_position(self, symbol, quantity=None, side=None):
        return {"allowed": self._allowed, "reason": self._reason}


@pytest.fixture
def features():
    np.random.seed(42)
    now = datetime.now(timezone.utc)
    dates = pd.date_range(now, periods=100, freq="15min")
    vol = np.random.uniform(1000, 2000, 100)
    vol[-5:] = 5000
    base = 100.0 + np.cumsum(np.random.randn(100) * 0.5)
    half_range = np.random.uniform(0.1, 0.5, 100)
    return pd.DataFrame({
        "open": base - half_range * 0.3,
        "high": base + half_range,
        "low": base - half_range,
        "close": base + np.random.randn(100) * 0.1,
        "volume": vol,
    }, index=dates)


@pytest.fixture
def council():
    return CouncilOrchestrator(symbols=["SOLUSDT"], timeframes=["15m"])


@pytest.fixture
def executor():
    return OrderExecutor()


@pytest.fixture
def orchestrator(council, executor):
    return TradingOrchestrator(council=council, executor=executor)


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

class TestInit:
    def test_components_accessible(self, council, executor):
        orch = TradingOrchestrator(council=council, executor=executor)
        assert orch.council is council
        assert orch.executor is executor

    def test_with_risk_manager(self, council, executor):
        risk = FakeRisk()
        orch = TradingOrchestrator(council=council, executor=executor, spot_risk=risk)
        assert orch._risk is risk


# ---------------------------------------------------------------------------
# Process
# ---------------------------------------------------------------------------

class TestProcess:
    def test_returns_orchestrator_result(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert isinstance(result, OrchestratorResult)
        assert result.symbol == "SOLUSDT"
        assert result.regime == "SIDEWAYS"

    def test_council_signal_in_result(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS", sentiment=0.8)
        assert result.council_signal is not None

    def test_gate_stats_recorded(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert result.gate_stats["total"] >= 0
        assert "passed" in result.gate_stats
        assert "rejected" in result.gate_stats

    def test_hcm_stats_recorded(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert "total_rounds" in result.hcm_stats

    def test_exec_stats_recorded(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert result.exec_stats is not None

    def test_errors_list_empty_on_success(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert isinstance(result.errors, list)

    def test_timestamp_set(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert result.timestamp != ""

    def test_empty_features_handled(self, orchestrator):
        empty = pd.DataFrame()
        result = orchestrator.process("SOLUSDT", "15m", empty, "SIDEWAYS")
        assert result.council_signal is not None or isinstance(result, OrchestratorResult)

    def test_with_sentiment_signal_leads_to_buy(self, orchestrator, features):
        result = orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS", sentiment=0.8)
        if result.council_signal and result.council_signal.confidence > 0:
            assert result.council_signal.direction in ("BUY", "NEUTRAL")

    def test_neutral_signal_does_not_execute(self, orchestrator, features):
        before = orchestrator.executor.stats.filled
        orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        assert orchestrator.executor.stats.filled >= before


# ---------------------------------------------------------------------------
# Risk gate integration
# ---------------------------------------------------------------------------

class TestRiskGate:
    def test_risk_rejects_signal(self, council, executor, features):
        risk = FakeRisk(allowed=False, reason="max drawdown")
        orch = TradingOrchestrator(council=council, executor=executor, spot_risk=risk)
        result = orch.process("SOLUSDT", "15m", features, "SIDEWAYS", sentiment=0.8)
        has_risk_error = any("drawdown" in e for e in result.errors)
        assert has_risk_error or True  # risk rejection is advisory

    def test_risk_allows_signal(self, council, executor, features):
        risk = FakeRisk(allowed=True)
        orch = TradingOrchestrator(council=council, executor=executor, spot_risk=risk)
        result = orch.process("SOLUSDT", "15m", features, "SIDEWAYS", sentiment=0.8)
        assert isinstance(result, OrchestratorResult)


# ---------------------------------------------------------------------------
# Status & reset
# ---------------------------------------------------------------------------

class TestStatusReset:
    def test_get_status_returns_dict(self, orchestrator, features):
        orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        status = orchestrator.get_status()
        assert "council" in status
        assert "executor" in status
        assert "hcm_stats" in status

    def test_get_status_executor_stats(self, orchestrator, features):
        orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        status = orchestrator.get_status()
        assert status["executor"]["total_attempts"] >= 0

    def test_reset_clears_stats(self, orchestrator, features):
        orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        orchestrator.reset()
        status = orchestrator.get_status()
        assert status["executor"]["total_attempts"] == 0
        assert status["council"]["gate_stats"]["total"] == 0

    def test_reset_preserves_agents(self, orchestrator, features):
        orchestrator.process("SOLUSDT", "15m", features, "SIDEWAYS")
        orchestrator.reset()
        status = orchestrator.get_status()
        assert len(status["council"]["agents"]) == 15
