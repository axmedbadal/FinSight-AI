"""
Circuit Breaker System for FinSight AI v5.1

Implements four granular circuit breakers that halt trading when
risk thresholds are breached. Each breaker independently tracks
its condition and auto-resumes after a cooldown period.

Breakers:
  1. DailyLossBreaker     — Halts if daily PnL loss exceeds threshold
  2. ConsecutiveLossBreaker — Halts after N consecutive losing trades
  3. TrailingWRBreaker     — Halts if trailing 50-trade win rate drops below threshold
  4. ATRSpikeBreaker       — Halts if ATR spikes beyond N standard deviations
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import List, Optional, Tuple

from config_schema import CircuitBreakerConfig

logger = logging.getLogger(__name__)


class BreakerStatus(str, Enum):
    ACTIVE = "active"
    HALTED = "halted"


@dataclass
class HaltRecord:
    reason: str
    halted_at: datetime
    resume_at: datetime
    details: str


@dataclass
class TradeRecord:
    timestamp: datetime
    symbol: str
    pnl_pct: float
    is_win: bool


class CircuitBreaker:
    """
    Base class combining all four circuit breakers into a single
    authoritative gate. Trading is permitted only when ALL breakers
    are in ACTIVE status.
    """

    def __init__(self, config: CircuitBreakerConfig):
        self.config = config
        self._daily_pnl: float = 0.0
        self._daily_start: datetime = datetime.utcnow()
        self._consecutive_losses: int = 0
        self._trailing_trades: List[TradeRecord] = []
        self._atr_history: List[float] = []
        self._atr_mean: Optional[float] = None
        self._atr_std: Optional[float] = None
        self._halts: List[HaltRecord] = []
        self._current_halts: dict = {}

    # ─── Trade Recording ───

    def record_trade(self, symbol: str, pnl_pct: float, timestamp: Optional[datetime] = None) -> None:
        """Record a completed trade for breaker evaluation."""
        ts = timestamp or datetime.utcnow()
        is_win = pnl_pct > 0
        record = TradeRecord(timestamp=ts, symbol=symbol, pnl_pct=pnl_pct, is_win=is_win)

        self._trailing_trades.append(record)
        self._trailing_trades = self._trailing_trades[-50:]

        if is_win:
            self._consecutive_losses = 0
        else:
            self._consecutive_losses += 1

        self._daily_pnl += pnl_pct

    def record_atr(self, atr_value: float) -> None:
        """Record an ATR reading for spike detection."""
        self._atr_history.append(atr_value)
        self._atr_history = self._atr_history[-90:]
        if len(self._atr_history) >= 30:
            import statistics
            self._atr_mean = statistics.mean(self._atr_history[-30:])
            self._atr_std = statistics.stdev(self._atr_history[-30:])

    # ─── Evaluation ───

    def evaluate(self) -> BreakerStatus:
        """
        Evaluate all breakers. Returns HALTED if any breaker trips.
        Also sets auto-resume times.
        """
        now = datetime.utcnow()
        self._current_halts = {}

        self._check_daily_loss(now)
        self._check_consecutive_losses(now)
        self._check_trailing_wr(now)
        self._check_atr_spike(now)

        if self._current_halts:
            for reason, halt in self._current_halts.items():
                if reason not in [h.reason for h in self._halts[-10:]]:
                    self._halts.append(halt)
                    logger.warning(
                        f"CIRCUIT BREAKER: {reason} — {halt.details}. "
                        f"Resume at {halt.resume_at.isoformat()}"
                    )
            return BreakerStatus.HALTED

        return BreakerStatus.ACTIVE

    def can_trade(self) -> bool:
        """Convenience: returns True if trading is permitted."""
        return self.evaluate() == BreakerStatus.ACTIVE

    # ─── Individual Breakers ───

    def _check_daily_loss(self, now: datetime) -> None:
        if self._daily_pnl <= -self.config.daily_loss_halt_pct:
            resume = now + timedelta(hours=self.config.daily_loss_resume_hours)
            self._current_halts["daily_loss"] = HaltRecord(
                reason="daily_loss",
                halted_at=now,
                resume_at=resume,
                details=f"Daily loss {self._daily_pnl:.4%} exceeds {-self.config.daily_loss_halt_pct:.4%}",
            )

    def _check_consecutive_losses(self, now: datetime) -> None:
        if self._consecutive_losses >= self.config.consecutive_losses_halt:
            resume = now + timedelta(hours=self.config.consecutive_loss_resume_hours)
            self._current_halts["consecutive_losses"] = HaltRecord(
                reason="consecutive_losses",
                halted_at=now,
                resume_at=resume,
                details=f"{self._consecutive_losses} consecutive losses (threshold: {self.config.consecutive_losses_halt})",
            )

    def _check_trailing_wr(self, now: datetime) -> None:
        if len(self._trailing_trades) < 10:
            return
        wins = sum(1 for t in self._trailing_trades if t.is_win)
        wr = wins / len(self._trailing_trades)
        if wr < self.config.trailing_50_trade_wr_halt:
            resume = now + timedelta(hours=self.config.trailing_wr_resume_hours)
            self._current_halts["trailing_wr"] = HaltRecord(
                reason="trailing_wr",
                halted_at=now,
                resume_at=resume,
                details=f"Trailing {len(self._trailing_trades)}-trade WR {wr:.1%} below {self.config.trailing_50_trade_wr_halt:.1%}",
            )

    def _check_atr_spike(self, now: datetime) -> None:
        if self._atr_mean is None or self._atr_std is None or self._atr_std == 0:
            return
        if not self._atr_history:
            return
        current_atr = self._atr_history[-1]
        z = (current_atr - self._atr_mean) / self._atr_std
        if z > self.config.atr_spike_std_dev_halt:
            resume = now + timedelta(hours=self.config.atr_spike_resume_hours)
            self._current_halts["atr_spike"] = HaltRecord(
                reason="atr_spike",
                halted_at=now,
                resume_at=resume,
                details=f"ATR z-score {z:.2f} exceeds {self.config.atr_spike_std_dev_halt:.1f} std dev",
            )

    # ─── Reset / Query ───

    def reset_daily(self) -> None:
        """Reset daily PnL at start of new trading day."""
        self._daily_pnl = 0.0
        self._daily_start = datetime.utcnow()

    def reset_consecutive(self) -> None:
        """Reset consecutive loss counter after a win."""
        self._consecutive_losses = 0

    def get_halt_reasons(self) -> List[str]:
        """Return list of currently active halt reasons."""
        self.evaluate()
        return list(self._current_halts.keys())

    def get_halt_details(self) -> List[HaltRecord]:
        """Return detail records for all current halts."""
        self.evaluate()
        return list(self._current_halts.values())

    def get_status_summary(self) -> dict:
        """Return a summary dict suitable for dashboard/API."""
        status = self.evaluate()
        return {
            "status": status.value,
            "daily_pnl": self._daily_pnl,
            "consecutive_losses": self._consecutive_losses,
            "trailing_trade_count": len(self._trailing_trades),
            "trailing_win_rate": (
                sum(1 for t in self._trailing_trades if t.is_win) / len(self._trailing_trades)
                if self._trailing_trades else None
            ),
            "current_halts": {
                reason: {
                    "details": halt.details,
                    "resume_at": halt.resume_at.isoformat(),
                }
                for reason, halt in self._current_halts.items()
            },
            "config": {
                "daily_loss_halt_pct": self.config.daily_loss_halt_pct,
                "consecutive_losses_halt": self.config.consecutive_losses_halt,
                "trailing_50_trade_wr_halt": self.config.trailing_50_trade_wr_halt,
                "atr_spike_std_dev_halt": self.config.atr_spike_std_dev_halt,
            },
        }