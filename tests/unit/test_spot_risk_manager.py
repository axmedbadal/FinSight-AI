"""Tests for spot_risk_manager.py — Spot-specific risk management."""

from datetime import datetime, timezone

import pytest

from spot_risk_manager import SpotRiskManager, PairRiskState


class TestSpotRiskManager:
    def test_initialization(self):
        rm = SpotRiskManager(symbols=["SOLUSDT", "XRPUSDT"])
        assert rm.current_equity == 100000.0
        assert rm.peak_equity == 100000.0
        assert rm.drawdown_pct == 0.0
        assert len(rm.pairs) == 2

    def test_update_equity_increases_peak(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_equity(110000.0)
        assert rm.peak_equity == 110000.0
        assert rm.drawdown_pct == 0.0

    def test_update_equity_tracks_drawdown(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_equity(110000.0)
        rm.update_equity(99000.0)
        assert rm.drawdown_pct == pytest.approx(0.1, abs=0.01)

    def test_is_drawdown_halted(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"], max_drawdown_pct=0.15)
        rm.update_equity(100000.0)
        rm.update_equity(84000.0)
        assert rm.is_drawdown_halted() is True

    def test_is_drawdown_not_halted_below_threshold(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"], max_drawdown_pct=0.15)
        rm.update_equity(100000.0)
        rm.update_equity(90000.0)
        assert rm.is_drawdown_halted() is False

    def test_update_atr_sets_volatility_score(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_atr("SOLUSDT", 0.04)
        assert rm.pairs["SOLUSDT"].atr_pct == 0.04
        assert rm.pairs["SOLUSDT"].volatility_score == 2.0

    def test_update_atr_zero_handling(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_atr("SOLUSDT", 0.0)
        assert rm.pairs["SOLUSDT"].volatility_score == 1.0

    def test_update_atr_unknown_symbol_ignored(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_atr("BTCUSDT", 0.04)
        assert "BTCUSDT" not in rm.pairs

    def test_scaled_position_size_reduces_with_volatility(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_atr("SOLUSDT", 0.06)
        scaled = rm.get_scaled_position_pct("SOLUSDT")
        assert scaled < 0.1

    def test_scaled_position_size_reduces_with_drawdown(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_equity(100000.0)
        rm.update_equity(92000.0)
        scaled = rm.get_scaled_position_pct("SOLUSDT")
        assert scaled < 0.1

    def test_scaled_position_floor(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_atr("SOLUSDT", 0.5)
        scaled = rm.get_scaled_position_pct("SOLUSDT")
        assert scaled >= 0.01

    def test_can_open_position_ok(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        ok, msg = rm.can_open_position("SOLUSDT", 0.05)
        assert ok is True
        assert msg == "OK"

    def test_can_open_position_exceeds_max(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        ok, msg = rm.can_open_position("SOLUSDT", 0.5)
        assert ok is False

    def test_can_open_position_exceeds_total_exposure(self):
        rm = SpotRiskManager(symbols=["SOLUSDT", "XRPUSDT"])
        rm.open_trade("SOLUSDT", 0.4, 100.0)
        ok, msg = rm.can_open_position("XRPUSDT", 0.2)
        assert ok is False

    def test_can_open_position_unknown_symbol(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        ok, msg = rm.can_open_position("BTCUSDT", 0.05)
        assert ok is False

    def test_can_open_position_drawdown_halted(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"], max_drawdown_pct=0.1)
        rm.update_equity(100000.0)
        rm.update_equity(88000.0)
        ok, msg = rm.can_open_position("SOLUSDT", 0.05)
        assert ok is False

    def test_open_trade_sets_position(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.open_trade("SOLUSDT", 0.05, 100.0)
        assert rm.pairs["SOLUSDT"].position_size_pct == 0.05
        assert rm.pairs["SOLUSDT"].entry_price == 100.0

    def test_close_trade_clears_position(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.open_trade("SOLUSDT", 0.05, 100.0)
        rm.close_trade("SOLUSDT", 105.0)
        assert rm.pairs["SOLUSDT"].position_size_pct == 0.0
        assert rm.pairs["SOLUSDT"].entry_price is None

    def test_close_trade_without_open(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.close_trade("SOLUSDT", 100.0)

    def test_get_status_summary_structure(self):
        rm = SpotRiskManager(symbols=["SOLUSDT", "XRPUSDT"])
        summary = rm.get_status_summary()
        assert "current_equity" in summary
        assert "drawdown_pct" in summary
        assert "total_exposure_pct" in summary
        assert "pairs" in summary
        assert "SOLUSDT" in summary["pairs"]
        assert "XRPUSDT" in summary["pairs"]

    def test_get_total_exposure(self):
        rm = SpotRiskManager(symbols=["SOLUSDT", "XRPUSDT"])
        rm.open_trade("SOLUSDT", 0.05, 100.0)
        rm.open_trade("XRPUSDT", 0.03, 50.0)
        assert rm.get_total_exposure_pct() == pytest.approx(0.08)

    def test_equity_history_grows(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        rm.update_equity(100000.0)
        rm.update_equity(101000.0)
        rm.update_equity(102000.0)
        assert len(rm.equity_history) == 3

    def test_equity_history_capped(self):
        rm = SpotRiskManager(symbols=["SOLUSDT"])
        for i in range(11000):
            rm.update_equity(100000.0 + i)
        assert len(rm.equity_history) == 5999


class TestSpotRiskManagerWithCircuitBreaker:
    def test_can_open_position_cb_halted(self):
        from circuit_breakers import CircuitBreaker
        from config_schema import CircuitBreakerConfig

        cb = CircuitBreaker(CircuitBreakerConfig())
        for _ in range(5):
            cb.record_trade("SOLUSDT", -0.01, datetime.now(timezone.utc))

        rm = SpotRiskManager(symbols=["SOLUSDT"], circuit_breaker=cb)
        ok, msg = rm.can_open_position("SOLUSDT", 0.05)
        assert ok is False
        assert "Circuit breaker" in msg

    def test_open_trade_records_in_cb(self):
        from circuit_breakers import CircuitBreaker
        from config_schema import CircuitBreakerConfig

        cb = CircuitBreaker(CircuitBreakerConfig())
        rm = SpotRiskManager(symbols=["SOLUSDT"], circuit_breaker=cb)
        rm.open_trade("SOLUSDT", 0.05, 100.0)
        summary = cb.get_status_summary()
        assert summary["trailing_trade_count"] == 1
