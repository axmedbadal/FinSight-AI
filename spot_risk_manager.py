"""
Spot Risk Manager for FinSight AI v5.1.

Manages spot-specific risk: max drawdown, volatility-based position sizing,
per-pair exposure limits, and integration with the circuit breaker system.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from circuit_breakers import CircuitBreaker

logger = logging.getLogger(__name__)


@dataclass
class PairRiskState:
    symbol: str
    position_size_pct: float = 0.0
    max_position_pct: float = 0.1
    entry_price: Optional[float] = None
    current_price: Optional[float] = None
    unrealized_pnl_pct: float = 0.0
    atr_pct: Optional[float] = None
    volatility_score: float = 1.0
    last_update: float = 0.0


@dataclass
class EquitySnapshot:
    timestamp: datetime
    total_equity: float
    peak_equity: float
    drawdown_pct: float


class SpotRiskManager:
    """
    Spot-specific risk controls:
      - Peak-to-current drawdown tracking
      - Volatility-based position sizing
      - Per-pair exposure limits
      - Integration with CircuitBreaker for trade gating
    """

    def __init__(
        self,
        symbols: List[str],
        initial_capital: float = 100000.0,
        max_drawdown_pct: float = 0.15,
        max_single_position_pct: float = 0.1,
        max_total_exposure_pct: float = 0.5,
        atr_period: int = 14,
        circuit_breaker: Optional[CircuitBreaker] = None,
    ):
        self.initial_capital = initial_capital
        self.max_drawdown_pct = max_drawdown_pct
        self.max_single_position_pct = max_single_position_pct
        self.max_total_exposure_pct = max_total_exposure_pct
        self.atr_period = atr_period
        self.circuit_breaker = circuit_breaker

        self.current_equity = initial_capital
        self.peak_equity = initial_capital
        self.drawdown_pct = 0.0

        self.pairs: Dict[str, PairRiskState] = {
            s: PairRiskState(symbol=s, max_position_pct=max_single_position_pct)
            for s in symbols
        }

        self.equity_history: List[EquitySnapshot] = []
        self._open_trades: Dict[str, dict] = {}

    # ─── Equity Tracking ───

    def update_equity(self, total_equity: float, timestamp: Optional[datetime] = None):
        ts = timestamp or datetime.now(timezone.utc)
        self.current_equity = total_equity

        if total_equity > self.peak_equity:
            self.peak_equity = total_equity

        self.drawdown_pct = (
            (self.peak_equity - self.current_equity) / self.peak_equity
            if self.peak_equity > 0 else 0.0
        )

        self.equity_history.append(EquitySnapshot(
            timestamp=ts,
            total_equity=total_equity,
            peak_equity=self.peak_equity,
            drawdown_pct=self.drawdown_pct,
        ))

        if len(self.equity_history) > 10000:
            self.equity_history = self.equity_history[-5000:]

    def is_drawdown_halted(self) -> bool:
        return self.drawdown_pct >= self.max_drawdown_pct

    # ─── Volatility Scaling ───

    def update_atr(self, symbol: str, atr_pct: float):
        pair = self.pairs.get(symbol)
        if pair is None:
            return
        pair.atr_pct = atr_pct
        base_vol = 0.02
        if atr_pct > 0:
            pair.volatility_score = min(atr_pct / base_vol, 3.0)
        else:
            pair.volatility_score = 1.0

    def get_scaled_position_pct(self, symbol: str) -> float:
        pair = self.pairs.get(symbol)
        if pair is None:
            return self.max_single_position_pct

        base = pair.max_position_pct
        if pair.volatility_score > 1.0:
            base = base / pair.volatility_score

        if self.drawdown_pct > self.max_drawdown_pct * 0.5:
            reduction = 1.0 - (self.drawdown_pct / self.max_drawdown_pct) * 0.5
            base *= max(reduction, 0.25)

        return max(base, 0.01)

    def get_total_exposure_pct(self) -> float:
        total = sum(p.position_size_pct for p in self.pairs.values())
        return total

    def can_open_position(self, symbol: str, size_pct: float) -> tuple[bool, str]:
        if self.circuit_breaker and not self.circuit_breaker.can_trade():
            return False, "Circuit breaker halted trading"

        if self.is_drawdown_halted():
            return False, f"Max drawdown {self.drawdown_pct:.1%} >= {self.max_drawdown_pct:.1%}"

        pair = self.pairs.get(symbol)
        if pair is None:
            return False, f"Unknown symbol: {symbol}"

        scaled_max = self.get_scaled_position_pct(symbol)
        if size_pct > scaled_max:
            return False, (
                f"Position size {size_pct:.2%} exceeds scaled max {scaled_max:.2%} "
                f"(volatility={pair.volatility_score:.1f}x)"
            )

        total_exposure = self.get_total_exposure_pct() + size_pct
        if total_exposure > self.max_total_exposure_pct:
            return False, (
                f"Total exposure {total_exposure:.1%} would exceed "
                f"{self.max_total_exposure_pct:.1%}"
            )

        return True, "OK"

    # ─── Trade Lifecycle ───

    def open_trade(self, symbol: str, size_pct: float, entry_price: float):
        pair = self.pairs.get(symbol)
        if pair is None:
            return

        pair.position_size_pct = size_pct
        pair.entry_price = entry_price
        pair.current_price = entry_price

        self._open_trades[symbol] = {
            "symbol": symbol,
            "size_pct": size_pct,
            "entry_price": entry_price,
            "opened_at": datetime.now(timezone.utc).isoformat(),
        }

        if self.circuit_breaker:
            self.circuit_breaker.record_trade(symbol, 0, datetime.now(timezone.utc))

    def close_trade(self, symbol: str, exit_price: float):
        trade = self._open_trades.pop(symbol, None)
        pair = self.pairs.get(symbol)
        if pair is None:
            return

        if trade and pair.entry_price and pair.entry_price > 0:
            pnl_pct = (exit_price - pair.entry_price) / pair.entry_price

            if self.circuit_breaker:
                self.circuit_breaker.record_trade(symbol, pnl_pct, datetime.now(timezone.utc))

        pair.position_size_pct = 0.0
        pair.entry_price = None

    # ─── Status ───

    def get_status_summary(self) -> dict:
        return {
            "current_equity": self.current_equity,
            "peak_equity": self.peak_equity,
            "drawdown_pct": self.drawdown_pct,
            "max_drawdown_pct": self.max_drawdown_pct,
            "drawdown_halted": self.is_drawdown_halted(),
            "total_exposure_pct": self.get_total_exposure_pct(),
            "open_trades": len(self._open_trades),
            "pairs": {
                s: {
                    "position_size_pct": p.position_size_pct,
                    "volatility_score": p.volatility_score,
                    "scaled_max_pct": self.get_scaled_position_pct(s),
                    "atr_pct": p.atr_pct,
                }
                for s, p in self.pairs.items()
            },
            "equity_snapshots": len(self.equity_history),
        }
