"""
Trading Orchestrator — end-to-end pipeline: council → gate → consensus → execution.

Wires CouncilOrchestrator, HierarchicalConsensusManager, SpotRiskManager,
and OrderExecutor into a single process() call.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from council_v2 import CouncilOrchestrator, CouncilSignal
from order_executor import ExecStats, OrderExecutor, OrderResult

logger = logging.getLogger(__name__)


@dataclass
class OrchestratorResult:
    symbol: str = ""
    regime: str = ""
    council_signal: CouncilSignal | None = None
    order_result: OrderResult | None = None
    gate_stats: dict[str, int] = field(default_factory=lambda: {"total": 0, "passed": 0, "rejected": 0})
    hcm_stats: dict[str, int] = field(default_factory=dict)
    exec_stats: ExecStats | None = None
    errors: list[str] = field(default_factory=list)
    timestamp: str = ""


class TradingOrchestrator:
    def __init__(
        self,
        council: CouncilOrchestrator,
        executor: OrderExecutor,
        spot_risk: Any = None,
    ):
        self._council = council
        self._executor = executor
        self._risk = spot_risk

    @property
    def council(self) -> CouncilOrchestrator:
        return self._council

    @property
    def executor(self) -> OrderExecutor:
        return self._executor

    @staticmethod
    def _compute_atr(features: Any, period: int = 14) -> float:
        try:
            if features.empty:
                return 0.0
            from feature_engineer import TechnicalIndicators
            atr = TechnicalIndicators.atr(features["high"], features["low"], features["close"], window=period)
            return float(atr.iloc[-1]) if not atr.empty else 0.0
        except Exception:
            return 0.0

    def process(
        self,
        symbol: str,
        timeframe: str,
        features: Any,
        regime: str,
        sentiment: float = 0.0,
        market_price: float | None = None,
        market_data: Any = None,
    ) -> OrchestratorResult:
        errors: list[str] = []
        council_signal: CouncilSignal | None = None
        order_result: OrderResult | None = None

        if market_price is None and not features.empty:
            market_price = float(features["close"].iloc[-1])
        elif market_price is None:
            market_price = 0.0

        atr_value = self._compute_atr(features)

        try:
            council_signal = self._council.evaluate(
                symbol=symbol,
                timeframe=timeframe,
                features=features,
                regime=regime,
                sentiment=sentiment,
                market_data=market_data,
            )
        except Exception as e:
            errors.append(f"council error: {e}")
            logger.exception("Council evaluation failed")

        if council_signal is not None and council_signal.direction != "NEUTRAL" and council_signal.confidence > 0:
            if self._risk is not None:
                if hasattr(self._risk, 'can_open_position'):
                    try:
                        risk_result = self._risk.can_open_position(symbol, self._executor._default_qty)
                        # Accept either (allowed, reason) tuple or {"allowed":..,"reason":..} dict
                        if isinstance(risk_result, dict):
                            allowed = risk_result.get("allowed", True)
                            reason = risk_result.get("reason", "")
                        elif isinstance(risk_result, tuple):
                            allowed, reason = risk_result[0], risk_result[1]
                        else:
                            allowed, reason = True, ""
                        if not allowed:
                            errors.append(f"risk gate: {reason}")
                    except TypeError:
                        pass
            order_result = self._executor.execute_council_signal(council_signal, market_price, atr_value=atr_value, regime=regime)
            if order_result is not None and not order_result.success:
                errors.append(f"execution: {order_result.reason}")
        else:
            self._executor.execute_council_signal(council_signal or CouncilSignal(symbol=symbol), market_price)

        return OrchestratorResult(
            symbol=symbol,
            regime=regime,
            council_signal=council_signal,
            order_result=order_result,
            gate_stats=dict(self._council._gate_stats),
            hcm_stats=dict(self._council._hcm.get_stats()),
            exec_stats=self._executor.stats,
            errors=errors,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def get_status(self) -> dict[str, Any]:
        return {
            "council": self._council.get_status(),
            "executor": {
                "total_attempts": self._executor.stats.total_attempts,
                "filled": self._executor.stats.filled,
                "rejected": self._executor.stats.rejected,
                "skipped": self._executor.stats.skipped,
            },
            "hcm_stats": self._council._hcm.get_stats(),
        }

    def reset(self) -> None:
        self._council.reset_performance()
        self._executor.reset_stats()
