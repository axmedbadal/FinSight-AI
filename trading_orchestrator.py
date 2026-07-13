"""
Trading Orchestrator — end-to-end pipeline: council → gate → consensus → execution.

Wires CouncilOrchestrator, HierarchicalConsensusManager, SpotRiskManager,
and OrderExecutor into a single process() call.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from council_v2 import CouncilOrchestrator, CouncilSignal
from order_executor import OrderExecutor, ExecStats, OrderResult

logger = logging.getLogger(__name__)


@dataclass
class OrchestratorResult:
    symbol: str = ""
    regime: str = ""
    council_signal: Optional[CouncilSignal] = None
    order_result: Optional[OrderResult] = None
    gate_stats: Dict[str, int] = field(default_factory=lambda: {"total": 0, "passed": 0, "rejected": 0})
    hcm_stats: Dict[str, int] = field(default_factory=dict)
    exec_stats: Optional[ExecStats] = None
    errors: List[str] = field(default_factory=list)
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
            high, low, close = features["high"], features["low"], features["close"]
            tr = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
            return float(tr.rolling(period).mean().iloc[-1])
        except Exception:
            return 0.0

    def process(
        self,
        symbol: str,
        timeframe: str,
        features: Any,
        regime: str,
        sentiment: float = 0.0,
        market_price: Optional[float] = None,
        market_data: Any = None,
    ) -> OrchestratorResult:
        import pandas as pd
        errors: List[str] = []
        council_signal: Optional[CouncilSignal] = None
        order_result: Optional[OrderResult] = None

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
                risk_check = self._risk.can_open_position(
                    symbol, quantity=self._executor._default_qty, side=council_signal.direction,
                )
                if isinstance(risk_check, dict) and not risk_check.get("allowed", True):
                    errors.append(f"risk gate: {risk_check.get('reason')}")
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

    def get_status(self) -> Dict[str, Any]:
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
