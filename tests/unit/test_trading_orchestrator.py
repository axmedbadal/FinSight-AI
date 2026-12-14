"""Risk-gate and MTF wiring tests for ``TradingOrchestrator``.

These use tiny test doubles for the council/executor boundary so the test is
about the orchestrator's control flow: a denied risk check must prevent the
executor from being called at all.
"""

from __future__ import annotations

import pandas as pd
import pytest

from council_v2 import CouncilSignal
from order_executor import ExecStats, OrderResult
from trading_orchestrator import TradingOrchestrator


class FakeHCM:
    def get_stats(self) -> dict[str, int]:
        return {"total_rounds": 1}


class FakeCouncil:
    def __init__(self) -> None:
        self._gate_stats = {"total": 1, "passed": 1, "rejected": 0}
        self._hcm = FakeHCM()
        self.received_tf_directions = None
        self.signal = CouncilSignal(
            symbol="BTCUSDT",
            direction="BUY",
            confidence=0.7,
            agreement_pct=0.8,
            committee_votes={},
            passed_gate_count=2,
            total_agents=15,
            rejected_agents=[],
        )

    def evaluate(self, **kwargs: object) -> CouncilSignal:
        self.received_tf_directions = kwargs.get("tf_directions")
        return self.signal

    def get_status(self) -> dict[str, object]:
        return {"ok": True}

    def reset_performance(self) -> None:
        pass


class FakeExecutor:
    def __init__(self) -> None:
        self._default_qty = 0.1
        self.calls: list[dict[str, object]] = []
        self.stats = ExecStats()

    def execute_council_signal(self, signal, market_price, **kwargs) -> OrderResult | None:
        self.calls.append({"signal": signal, "price": market_price, **kwargs})
        self.stats.total_attempts += 1
        self.stats.filled += 1
        return OrderResult(
            success=True,
            symbol=signal.symbol,
            side=signal.direction,
            quantity=0.001,
            price=market_price,
            status="FILLED",
        )


class FakeRisk:
    def __init__(self, decision: object = (True, "")) -> None:
        self.decision = decision
        self.calls: list[tuple[object, ...]] = []

    def can_open_position(self, *args: object, **kwargs: object) -> object:
        self.calls.append((*args, kwargs))
        if isinstance(self.decision, Exception):
            raise self.decision
        return self.decision


def _features() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": [100.0, 100.0, 101.0],
            "high": [100.2, 100.2, 101.3],
            "low": [99.8, 99.8, 100.7],
            "close": [100.0, 100.0, 101.0],
            "volume": [1000.0, 1000.0, 3000.0],
        }
    )


@pytest.mark.unit
class TestTradingOrchestratorRiskGate:
    def test_denied_risk_check_prevents_execution(self) -> None:
        council = FakeCouncil()
        executor = FakeExecutor()
        risk = FakeRisk((False, "drawdown halt"))
        orchestrator = TradingOrchestrator(council, executor, risk)

        result = orchestrator.process("BTCUSDT", "1d", _features(), "TRENDING_UP")

        assert executor.calls == []
        assert result.order_result is None
        assert any("risk gate" in error and "drawdown halt" in error for error in result.errors)

    def test_risk_gate_exception_fails_closed(self) -> None:
        council = FakeCouncil()
        executor = FakeExecutor()
        risk = FakeRisk(RuntimeError("risk database down"))
        orchestrator = TradingOrchestrator(council, executor, risk)

        result = orchestrator.process("BTCUSDT", "1d", _features(), "TRENDING_UP")

        assert executor.calls == []
        assert result.order_result is None
        assert any("risk gate error" in error for error in result.errors)

    def test_allowed_risk_check_executes_once(self) -> None:
        council = FakeCouncil()
        executor = FakeExecutor()
        risk = FakeRisk((True, ""))
        orchestrator = TradingOrchestrator(council, executor, risk)

        result = orchestrator.process("BTCUSDT", "1d", _features(), "TRENDING_UP")

        assert len(executor.calls) == 1
        assert result.order_result is not None
        assert result.order_result.success is True
        assert risk.calls

    def test_tf_directions_are_forwarded_to_council(self) -> None:
        council = FakeCouncil()
        executor = FakeExecutor()
        directions = {"1h": "up", "4h": "up", "1d": "up"}
        orchestrator = TradingOrchestrator(council, executor, None)

        orchestrator.process(
            "BTCUSDT",
            "1h",
            _features(),
            "TRENDING_UP",
            tf_directions=directions,
        )

        assert council.received_tf_directions == directions

    @pytest.mark.parametrize(
        "decision",
        [
            {"allowed": False, "reason": "dict denied"},
            (False, "tuple denied"),
            False,
            "not-a-decision",
        ],
    )
    def test_unrecognised_or_denied_shapes_do_not_execute(self, decision: object) -> None:
        council = FakeCouncil()
        executor = FakeExecutor()
        orchestrator = TradingOrchestrator(council, executor, FakeRisk(decision))

        result = orchestrator.process("BTCUSDT", "1d", _features(), "TRENDING_UP")

        assert executor.calls == []
        assert result.order_result is None

    def test_no_risk_manager_preserves_legacy_execution(self) -> None:
        council = FakeCouncil()
        executor = FakeExecutor()
        orchestrator = TradingOrchestrator(council, executor, None)

        result = orchestrator.process("BTCUSDT", "1d", _features(), "TRENDING_UP")

        assert len(executor.calls) == 1
        assert result.order_result is not None

    def test_risk_decision_parser_accepts_bool(self) -> None:
        assert TradingOrchestrator._parse_risk_decision(True) == (True, "")
        assert TradingOrchestrator._parse_risk_decision(False)[0] is False
