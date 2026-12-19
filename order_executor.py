"""
Order Executor — converts council signals into executable orders.

Pipeline:
  CouncilSignal → Kelly sizing → risk gate → ATR-scaled exits → PaperTradingEngine → OrderResult

No fixed-pip or fixed-percentage exits. All stops/targets are ATR-scaled by regime.
Sizing uses fractional Kelly (0.5) with max 0.5% risk; halved if trailing WR < 65%.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

REGIME_MULTIPLIERS: dict[str, float] = {
    "TRENDING_UP": 2.5,
    "TRENDING_DOWN": 2.5,
    "SIDEWAYS": 1.5,
    "VOLATILE": 3.0,
    "UNKNOWN": 2.0,
}


@dataclass
class OrderRequest:
    symbol: str
    side: str
    order_type: str
    quantity: float
    price: float
    stop_loss: float
    take_profit: float
    confidence: float
    reason: str = ""


@dataclass
class OrderResult:
    success: bool
    symbol: str
    side: str
    quantity: float
    price: float
    status: str
    order_type: str = "MARKET"
    order_id: str = ""
    timestamp: str = ""
    reason: str = ""
    stop_loss: float = 0.0
    take_profit: float = 0.0


@dataclass
class ExecStats:
    total_attempts: int = 0
    filled: int = 0
    rejected: int = 0
    skipped: int = 0


@dataclass
class TradeRecord:
    timestamp: datetime
    symbol: str
    direction: str
    is_win: bool
    pnl_pct: float


class OrderExecutor:
    """Converts validated council signals into executed orders via PaperTradingEngine."""

    def __init__(
        self,
        paper_engine: Any = None,
        spot_risk: Any = None,
        default_quantity: float = 0.1,
        slippage_pct: float = 0.0005,
        commission_pct: float = 0.001,
        regime_multipliers: dict[str, float] | None = None,
        max_risk_per_trade: float = 0.005,
        kelly_fraction: float = 0.5,
        signal_validator: Any = None,
        slippage_model: Any = None,
    ):
        self._engine = paper_engine
        self._risk = spot_risk
        self._default_qty = default_quantity
        self._slippage = slippage_pct
        self._commission = commission_pct
        self._regime_multipliers = regime_multipliers or dict(REGIME_MULTIPLIERS)
        self._max_risk = max_risk_per_trade
        self._kelly_frac = kelly_fraction
        self._trailing_trades: list[TradeRecord] = []
        self._stats: ExecStats = ExecStats()
        self._validator = signal_validator
        self._slippage_model = slippage_model

    @property
    def stats(self) -> ExecStats:
        return self._stats

    def reset_stats(self) -> None:
        self._stats = ExecStats()
        self._trailing_trades.clear()

    def _trailing_win_rate(self, n: int = 30) -> float | None:
        recent = self._trailing_trades[-n:]
        if len(recent) < 10:
            return None
        wins = sum(1 for t in recent if t.is_win)
        return wins / len(recent)

    def _kelly_size(self, confidence: float, tp_dist: float, sl_dist: float, equity_fraction: float) -> float:
        rr = tp_dist / max(sl_dist, 1e-10)
        kelly_opt = (confidence * rr - (1.0 - confidence)) / max(rr, 1e-10)
        kelly_opt = max(0.0, min(kelly_opt, 0.5))
        size_multiplier = 1.0
        wr = self._trailing_win_rate(30)
        if wr is not None and wr < 0.65:
            size_multiplier = 0.5
        return min(self._kelly_frac * kelly_opt * size_multiplier, self._max_risk) * equity_fraction

    def execute(
        self,
        symbol: str,
        direction: str,
        confidence: float,
        agreement_pct: float,
        price: float,
        atr_value: float = 0.0,
        regime: str = "UNKNOWN",
        equity: float = 100000.0,
        reason: str = "",
    ) -> OrderResult | None:
        if direction not in ("BUY", "SELL"):
            return None

        self._stats.total_attempts += 1

        if self._risk is not None:
            if hasattr(self._risk, 'can_open_position'):
                try:
                    try:
                        risk_result = self._risk.can_open_position(
                            symbol, self._default_qty, side=direction
                        )
                    except TypeError:
                        risk_result = self._risk.can_open_position(
                            symbol, self._default_qty
                        )
                    # Accept either (allowed, reason) tuple or {"allowed":..,"reason":..} dict
                    if isinstance(risk_result, dict):
                        allowed = risk_result.get("allowed", True)
                        reason = risk_result.get("reason", "")
                    elif isinstance(risk_result, tuple):
                        allowed, reason = risk_result[0], risk_result[1]
                    else:
                        allowed, reason = True, ""
                    if not allowed:
                        self._stats.rejected += 1
                        return OrderResult(
                            success=False, symbol=symbol, side=direction,
                            quantity=0, price=price, status="REJECTED",
                            reason=reason or "risk gate rejected",
                            timestamp=datetime.now(timezone.utc).isoformat(),
                        )
                except TypeError:
                    pass

        # Use regime-aware slippage model if available
        if self._slippage_model is not None:
            effective_slippage = self._slippage_model.get(symbol, regime)
        else:
            effective_slippage = self._slippage

        price_with_slippage = price * (1 + effective_slippage) if direction == "BUY" else price * (1 - effective_slippage)

        multiplier = self._regime_multipliers.get(regime, 2.0)
        atr = max(atr_value, price_with_slippage * 0.001)
        atr_scaled = atr * multiplier

        if direction == "BUY":
            stop_loss = price_with_slippage - atr_scaled
            take_profit = price_with_slippage + atr_scaled
        else:
            stop_loss = price_with_slippage + atr_scaled
            take_profit = price_with_slippage - atr_scaled

        tp_dist = abs(take_profit - price_with_slippage)
        sl_dist = abs(stop_loss - price_with_slippage)
        equity_fraction = self._default_qty

        kelly_qty = self._kelly_size(confidence, tp_dist, sl_dist, equity_fraction)
        quantity = max(kelly_qty, 0.01 * equity_fraction)

        if self._risk is not None and hasattr(self._risk, "get_scaled_position_pct"):
            scaled = self._risk.get_scaled_position_pct(symbol)
            quantity *= max(scaled, 0.01)

        # Second risk pass with the *actual* order notional. The early pass uses
        # the executor's default fractional size and can only check account-wide
        # state; this pass enforces per-asset sizing against the final quantity.
        if self._risk is not None and hasattr(self._risk, "can_open_position"):
            actual_decision = None
            try:
                actual_decision = self._risk.can_open_position(
                    symbol,
                    quantity,
                    price=price_with_slippage,
                    quantity_unit="fraction",
                    side=direction,
                )
            except TypeError:
                # Legacy risk managers with the old two-argument signature.
                actual_decision = None
            except Exception as exc:
                self._stats.rejected += 1
                return OrderResult(
                    success=False, symbol=symbol, side=direction,
                    quantity=quantity, price=price_with_slippage,
                    status="ERROR", reason=f"risk gate error: {exc}",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )

            if actual_decision is not None:
                if isinstance(actual_decision, dict):
                    allowed = bool(actual_decision.get("allowed", False))
                    reason_text = str(actual_decision.get("reason", ""))
                elif isinstance(actual_decision, tuple):
                    allowed = bool(actual_decision[0]) if actual_decision else False
                    reason_text = str(actual_decision[1]) if len(actual_decision) > 1 else ""
                elif isinstance(actual_decision, bool):
                    allowed, reason_text = actual_decision, ""
                else:
                    allowed, reason_text = False, "unrecognised risk decision"
                if not allowed:
                    self._stats.rejected += 1
                    return OrderResult(
                        success=False, symbol=symbol, side=direction,
                        quantity=quantity, price=price_with_slippage,
                        status="REJECTED", reason=reason_text or "risk gate rejected",
                        timestamp=datetime.now(timezone.utc).isoformat(),
                    )

        OrderRequest(
            symbol=symbol, side=direction, order_type="MARKET",
            quantity=quantity, price=price_with_slippage,
            stop_loss=stop_loss, take_profit=take_profit,
            confidence=confidence, reason=reason,
        )

        equity_before = None
        if self._engine is not None and self._risk is not None:
            equity_getter = getattr(self._engine, "get_equity", None)
            if callable(equity_getter):
                try:
                    equity_before = equity_getter()
                except Exception:
                    equity_before = None

        if self._engine is not None:
            try:
                # Pass the *raw* price: PaperTradingEngine applies its own
                # adaptive slippage. Passing the already-slipped price would
                # apply slippage twice.
                engine_result = self._engine.execute_signal(
                    symbol=symbol, signal_type=direction, price=price,
                    quantity=quantity, slippage_pct=effective_slippage,
                    commission_pct=self._commission, confidence=confidence,
                    signal_strength=agreement_pct, quantity_unit="fraction",
                )
            except Exception as e:
                self._stats.rejected += 1
                return OrderResult(
                    success=False, symbol=symbol, side=direction,
                    quantity=quantity, price=price_with_slippage,
                    status="ERROR", reason=str(e),
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
            # An explicit False means the engine declined the order (risk/cash/
            # duplicate guard). Never report such an order as FILLED.
            if engine_result is False:
                self._stats.rejected += 1
                return OrderResult(
                    success=False, symbol=symbol, side=direction,
                    quantity=quantity, price=price_with_slippage,
                    status="REJECTED", reason="paper engine rejected order",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )

        synced = False
        if (
            self._risk is not None
            and self._engine is not None
            and hasattr(self._risk, "sync_open_positions")
        ):
            position_getter = getattr(self._engine, "get_active_positions", None)
            if callable(position_getter):
                try:
                    positions = position_getter()
                    equity_after = None
                    equity_getter = getattr(self._engine, "get_equity", None)
                    if callable(equity_getter):
                        equity_after = equity_getter()
                    if (
                        equity_before is not None
                        and equity_after is not None
                        and hasattr(self._risk, "record_realized_pnl")
                    ):
                        realized_delta = float(equity_after) - float(equity_before)
                        if abs(realized_delta) > 1e-9:
                            try:
                                self._risk.record_realized_pnl(realized_delta, symbol=symbol)
                            except TypeError:
                                # Backward-compatible risk manager signature.
                                self._risk.record_realized_pnl(realized_delta)
                    self._risk.sync_open_positions(positions, equity=equity_after)
                    synced = True
                except Exception:
                    logger.exception("Risk book sync failed after fill")

        if not synced and self._risk is not None and hasattr(self._risk, "open_trade"):
            try:
                self._risk.open_trade(
                    symbol=symbol, entry_price=price_with_slippage,
                    quantity=quantity, side=direction,
                )
            except TypeError:
                # SpotRiskManager-style signature: open_trade(symbol, size_pct, entry_price)
                try:
                    self._risk.open_trade(
                        symbol, quantity, price_with_slippage,
                    )
                except Exception as e:
                    logger.warning("open_trade failed: %s", e)

        self._stats.filled += 1
        record = TradeRecord(
            timestamp=datetime.now(timezone.utc),
            symbol=symbol, direction=direction,
            is_win=True, pnl_pct=0.0,
        )
        self._trailing_trades.append(record)
        self._trailing_trades = self._trailing_trades[-50:]

        return OrderResult(
            success=True, symbol=symbol, side=direction,
            quantity=quantity, price=price_with_slippage,
            status="FILLED", order_type="MARKET",
            stop_loss=stop_loss, take_profit=take_profit,
            timestamp=datetime.now(timezone.utc).isoformat(),
            reason=reason,
        )

    def record_trade_outcome(self, symbol: str, direction: str, pnl_pct: float) -> None:
        self._trailing_trades.append(TradeRecord(
            timestamp=datetime.now(timezone.utc),
            symbol=symbol, direction=direction,
            is_win=pnl_pct > 0, pnl_pct=pnl_pct,
        ))
        self._trailing_trades = self._trailing_trades[-50:]

    def execute_council_signal(self, signal: Any, market_price: float, atr_value: float = 0.0, regime: str = "UNKNOWN", equity: float = 100000.0, timeframe: str = "15m") -> OrderResult | None:
        if signal is None:
            return None
        sym = getattr(signal, "symbol", "")
        direction = getattr(signal, "direction", "NEUTRAL")
        confidence = getattr(signal, "confidence", 0.0)
        agreement = getattr(signal, "agreement_pct", 0.0)
        if direction == "NEUTRAL" or confidence <= 0:
            self._stats.skipped += 1
            return None

        # Log signal for TradingView validation before execution
        if self._validator is not None:
            try:
                multiplier = self._regime_multipliers.get(regime, 2.0)
                atr = max(atr_value, market_price * 0.001)
                atr_scaled = atr * multiplier
                if direction == "BUY":
                    stop_price = market_price - atr_scaled
                else:
                    stop_price = market_price + atr_scaled

                agent_votes = []
                committee_votes = getattr(signal, "committee_votes", {})
                for vote_data in committee_votes.values():
                    if isinstance(vote_data, dict):
                        for agent_name, agent_info in vote_data.items():
                            if isinstance(agent_info, dict):
                                agent_votes.append({
                                    "name": agent_name,
                                    "direction": agent_info.get("direction", "NEUTRAL"),
                                    "confidence": agent_info.get("confidence", 0.0),
                                })

                self._validator.log_signal(
                    symbol=sym,
                    timeframe=timeframe,
                    direction=direction,
                    entry_price=market_price,
                    stop_price=stop_price,
                    atr_value=atr_value,
                    atr_multiplier=multiplier,
                    regime=regime,
                    council_confidence=confidence,
                    agents=agent_votes,
                    predicted_slippage=self._slippage,
                    predicted_commission=self._commission,
                )
            except Exception as e:
                logger.warning("Failed to log signal for validation: %s", e)

        return self.execute(
            symbol=sym, direction=direction, confidence=confidence,
            agreement_pct=agreement, price=market_price,
            atr_value=atr_value, regime=regime, equity=equity,
            reason=f"council dir={direction} conf={confidence:.2f} agree={agreement:.0%}",
        )
