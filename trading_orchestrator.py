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
            from finsight_ai.core import indicators
            atr = indicators.calculate_atr(features["high"], features["low"], features["close"], period=period)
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
        tf_directions: dict[str, str] | None = None,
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
                tf_directions=tf_directions,
            )
        except Exception as e:
            errors.append(f"council error: {e}")
            logger.exception("Council evaluation failed")

        signal_is_actionable = (
            council_signal is not None
            and council_signal.direction != "NEUTRAL"
            and council_signal.confidence > 0
        )

        if signal_is_actionable:
            allowed = True
            if self._risk is not None and hasattr(self._risk, "can_open_position"):
                try:
                    try:
                        risk_result = self._risk.can_open_position(
                            symbol,
                            self._executor._default_qty,
                            side=council_signal.direction,
                        )
                    except TypeError:
                        # Legacy risk managers without a ``side`` parameter.
                        risk_result = self._risk.can_open_position(
                            symbol, self._executor._default_qty
                        )
                    allowed, reason = self._parse_risk_decision(risk_result)
                    if not allowed:
                        errors.append(f"risk gate: {reason or 'rejected'}")
                        logger.warning("Risk gate blocked %s: %s", symbol, reason or "rejected")
                except Exception as e:
                    # A broken risk gate must never permit execution.
                    allowed = False
                    errors.append(f"risk gate error: {e}")
                    logger.exception("Risk gate failed")

            if allowed:
                order_result = self._executor.execute_council_signal(
                    council_signal,
                    market_price,
                    atr_value=atr_value,
                    regime=regime,
                    timeframe=timeframe,
                )
                if order_result is not None and not order_result.success:
                    errors.append(f"execution: {order_result.reason}")
        elif council_signal is not None:
            # Preserve executor skip accounting for a genuine neutral signal,
            # but never route it through the order path.
            self._executor.execute_council_signal(council_signal, market_price)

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

    @staticmethod
    def _parse_risk_decision(risk_result: Any) -> tuple[bool, str]:
        """Normalize the supported risk-gate return shapes, failing closed."""
        if isinstance(risk_result, dict):
            return bool(risk_result.get("allowed", False)), str(risk_result.get("reason", ""))
        if isinstance(risk_result, tuple):
            allowed = bool(risk_result[0]) if risk_result else False
            reason = str(risk_result[1]) if len(risk_result) > 1 else ""
            return allowed, reason
        if isinstance(risk_result, bool):
            return risk_result, ""
        # Unknown shape: reject rather than silently approve.
        return False, "unrecognised risk decision"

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
