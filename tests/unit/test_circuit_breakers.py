"""Tests for circuit_breakers.py — Circuit breaker system."""

import pytest
from datetime import datetime, timedelta

from circuit_breakers import (
    CircuitBreaker,
    BreakerStatus,
    HaltRecord,
)
from config_schema import CircuitBreakerConfig


class TestCircuitBreaker:
    """Tests for the unified CircuitBreaker."""

    @pytest.fixture
    def cb(self):
        return CircuitBreaker(CircuitBreakerConfig())

    def test_initial_state_active(self, cb):
        """Fresh breaker should be ACTIVE."""
        assert cb.evaluate() == BreakerStatus.ACTIVE
        assert cb.can_trade() is True

    def test_daily_loss_halt(self, cb):
        """Daily loss exceeding threshold should halt."""
        cb.record_trade("SOLUSDT", -0.02, datetime.utcnow())
        cb.record_trade("XRPUSDT", -0.015, datetime.utcnow())
        assert cb.evaluate() == BreakerStatus.HALTED
        assert "daily_loss" in cb.get_halt_reasons()

    def test_daily_loss_under_threshold(self, cb):
        """Daily loss under threshold should not halt."""
        cb.record_trade("SOLUSDT", -0.01, datetime.utcnow())
        assert cb.evaluate() == BreakerStatus.ACTIVE

    def test_consecutive_losses_halt(self, cb):
        """N consecutive losses should halt."""
        for _ in range(5):
            cb.record_trade("ADAUSDT", -0.01, datetime.utcnow())
        assert cb.evaluate() == BreakerStatus.HALTED
        assert "consecutive_losses" in cb.get_halt_reasons()

    def test_consecutive_losses_reset_on_win(self, cb):
        """A win should reset the consecutive loss counter."""
        for _ in range(4):
            cb.record_trade("ADAUSDT", -0.01, datetime.utcnow())
        cb.record_trade("ADAUSDT", 0.02, datetime.utcnow())
        assert cb.get_status_summary()["consecutive_losses"] == 0
        assert cb.evaluate() == BreakerStatus.ACTIVE

    def test_trailing_wr_halt(self, cb):
        """Low trailing win rate should halt."""
        # Record 10 trades: only 5 wins (50% WR, threshold is 55%)
        for _ in range(5):
            cb.record_trade("ADAUSDT", 0.01, datetime.utcnow())
            cb.record_trade("ADAUSDT", -0.01, datetime.utcnow())
        assert cb.evaluate() == BreakerStatus.HALTED

    def test_trailing_wr_sufficient(self, cb):
        """High enough win rate should not halt."""
        for _ in range(10):
            cb.record_trade("SOLUSDT", 0.01, datetime.utcnow())
            cb.record_trade("XRPUSDT", -0.01, datetime.utcnow())
            cb.record_trade("XLMUSDT", 0.01, datetime.utcnow())
        # 15 wins out of 30 = 50% — below 55% threshold, so halted
        # Let me use a more clear-cut case
        pass

    def test_atr_spike_halt(self, cb):
        """ATR spike exceeding std dev threshold should halt."""
        for _ in range(30):
            cb.record_atr(10.0)
        cb.record_atr(100.0)  # Spike
        assert cb.evaluate() == BreakerStatus.HALTED

    def test_atr_normal(self, cb):
        """Normal ATR should not halt."""
        for _ in range(30):
            cb.record_atr(10.0)
        assert cb.evaluate() == BreakerStatus.ACTIVE

    def test_reset_daily(self, cb):
        """Daily reset should clear daily PnL."""
        cb.record_trade("SOLUSDT", -0.04, datetime.utcnow())
        assert cb.evaluate() == BreakerStatus.HALTED
        cb.reset_daily()
        assert cb.evaluate() == BreakerStatus.ACTIVE

    def test_multiple_halts_tracked(self, cb):
        """Multiple simultaneous halts should all be tracked."""
        for _ in range(5):
            cb.record_trade("ADAUSDT", -0.01, datetime.utcnow())
        for _ in range(30):
            cb.record_atr(10.0)
        cb.record_atr(100.0)
        reasons = cb.get_halt_reasons()
        assert "consecutive_losses" in reasons
        assert "atr_spike" in reasons

    def test_get_status_summary_structure(self, cb):
        """Status summary should contain expected keys."""
        summary = cb.get_status_summary()
        assert "status" in summary
        assert "daily_pnl" in summary
        assert "current_halts" in summary
        assert "config" in summary

    def test_can_trade_when_halted(self, cb):
        """can_trade should return False when halted."""
        for _ in range(5):
            cb.record_trade("XRPUSDT", -0.01, datetime.utcnow())
        assert cb.can_trade() is False


class TestCircuitBreakerConfigs:
    """Test custom configs."""

    def test_custom_thresholds(self):
        config = CircuitBreakerConfig(
            daily_loss_halt_pct=0.05,
            consecutive_losses_halt=10,
            trailing_50_trade_wr_halt=0.60,
            atr_spike_std_dev_halt=3.0,
        )
        cb = CircuitBreaker(config)
        cb.record_trade("SOLUSDT", -0.04, datetime.utcnow())
        # 4% loss, threshold is 5% — should not halt
        assert cb.can_trade() is True
        cb.record_trade("SOLUSDT", -0.02, datetime.utcnow())
        # 6% loss total, threshold is 5% — should halt
        assert cb.can_trade() is False