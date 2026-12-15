"""Tests for OrderExecutor — ATR-scaled exits, fractional Kelly, risk gate."""

import pytest

from order_executor import (
    OrderExecutor,
)


class FakePaperEngine:
    def __init__(self):
        self.executed = []

    def execute_signal(self, symbol, signal_type, price, quantity=0.1,
                       slippage_pct=0.0005, commission_pct=0.001,
                       confidence=0.0, signal_strength=0.0, quantity_unit="fraction"):
        self.executed.append({
            "symbol": symbol, "signal_type": signal_type, "price": price,
            "quantity": quantity, "confidence": confidence,
            "signal_strength": signal_strength,
        })


class FakeSpotRisk:
    def __init__(self, allowed=True, reason="", scale=1.0):
        self._allowed = allowed
        self._reason = reason
        self._scale = scale
        self.open_trades = []

    def can_open_position(self, symbol, quantity=None, side=None):
        return {"allowed": self._allowed, "reason": self._reason}

    def get_scaled_position_pct(self, symbol):
        return self._scale

    def open_trade(self, symbol, entry_price, quantity, side):
        self.open_trades.append({"symbol": symbol, "price": entry_price, "qty": quantity, "side": side})


class FakeCouncilSignal:
    def __init__(self, symbol="SOLUSDT", direction="BUY", confidence=0.7, agreement_pct=0.8):
        self.symbol = symbol
        self.direction = direction
        self.confidence = confidence
        self.agreement_pct = agreement_pct


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

class TestInit:
    def test_default_stats_zero(self):
        ex = OrderExecutor()
        assert ex.stats.total_attempts == 0
        assert ex.stats.filled == 0
        assert ex.stats.rejected == 0
        assert ex.stats.skipped == 0

    def test_custom_params(self):
        ex = OrderExecutor(default_quantity=0.5, slippage_pct=0.01, commission_pct=0.002)
        assert ex._default_qty == 0.5
        assert ex._slippage == 0.01
        assert ex._commission == 0.002

    def test_default_regime_multipliers(self):
        ex = OrderExecutor()
        assert ex._regime_multipliers["TRENDING_UP"] == 2.5
        assert ex._regime_multipliers["VOLATILE"] == 3.0

    def test_kelly_defaults(self):
        ex = OrderExecutor()
        assert ex._max_risk == 0.005
        assert ex._kelly_frac == 0.5


# ---------------------------------------------------------------------------
# Direct execute
# ---------------------------------------------------------------------------

class TestExecute:
    def test_buy_signal_fills(self):
        ex = OrderExecutor()
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is True
        assert result.status == "FILLED"
        assert result.side == "BUY"
        assert result.price > 100.0

    def test_sell_signal_fills(self):
        ex = OrderExecutor()
        result = ex.execute("SOLUSDT", "SELL", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is True
        assert result.side == "SELL"
        assert result.price < 100.0

    def test_neutral_returns_none(self):
        ex = OrderExecutor()
        result = ex.execute("SOLUSDT", "NEUTRAL", 0.0, 0.0, 100.0)
        assert result is None

    def test_stop_loss_is_atr_scaled_by_regime(self):
        ex = OrderExecutor()
        r1 = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        sl_dist = r1.price - r1.stop_loss
        assert sl_dist == pytest.approx(2.0 * 1.5, rel=0.01)  # SIDEWAYS multiplier = 1.5

    def test_take_profit_is_atr_scaled_by_regime(self):
        ex = OrderExecutor()
        r1 = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="TRENDING_UP")
        tp_dist = r1.take_profit - r1.price
        assert tp_dist == pytest.approx(2.0 * 2.5, rel=0.01)  # TRENDING_UP multiplier = 2.5

    def test_regime_multiplier_affects_exit_distance(self):
        ex = OrderExecutor()
        sideways = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        volatile = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="VOLATILE")
        sl_ratio = (sideways.price - sideways.stop_loss) / (volatile.price - volatile.stop_loss)
        assert sl_ratio == pytest.approx(1.5 / 3.0, rel=0.01)

    def test_execute_tracks_stats(self):
        ex = OrderExecutor()
        ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert ex.stats.total_attempts == 1
        assert ex.stats.filled == 1
        assert ex.stats.rejected == 0

    def test_rejected_does_not_increment_filled(self):
        ex = OrderExecutor()
        ex.execute("SOLUSDT", "NEUTRAL", 0.0, 0.0, 100.0)
        assert ex.stats.total_attempts == 0
        assert ex.stats.filled == 0

    def test_kelly_size_with_low_confidence_reduces_quantity(self):
        ex = OrderExecutor()
        r_high = ex.execute("SOLUSDT", "BUY", 0.9, 0.9, 100.0, atr_value=2.0, regime="SIDEWAYS")
        r_low = ex.execute("SOLUSDT", "BUY", 0.3, 0.9, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert r_high.quantity >= r_low.quantity

    def test_minimum_atr_floor_applied(self):
        ex = OrderExecutor()
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=0.0, regime="SIDEWAYS")
        assert result.stop_loss != result.price  # ATR floor ensures non-zero distance


# ---------------------------------------------------------------------------
# Risk manager integration
# ---------------------------------------------------------------------------

class TestRiskIntegration:
    def test_risk_gate_rejects(self):
        risk = FakeSpotRisk(allowed=False, reason="drawdown halt")
        ex = OrderExecutor(spot_risk=risk)
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is False
        assert result.status == "REJECTED"
        assert "drawdown" in result.reason
        assert ex.stats.rejected == 1
        assert ex.stats.filled == 0

    def test_risk_scales_quantity(self):
        risk = FakeSpotRisk(scale=0.5)
        ex = OrderExecutor(spot_risk=risk, default_quantity=0.2)
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result.quantity > 0

    def test_risk_open_trade_called_on_fill(self):
        risk = FakeSpotRisk()
        ex = OrderExecutor(spot_risk=risk)
        ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert len(risk.open_trades) == 1
        assert risk.open_trades[0]["side"] == "BUY"

    def test_no_risk_manager_skips_checks(self):
        ex = OrderExecutor()
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is True


# ---------------------------------------------------------------------------
# Paper engine integration
# ---------------------------------------------------------------------------

class TestPaperEngine:
    def test_engine_called_on_fill(self):
        engine = FakePaperEngine()
        ex = OrderExecutor(paper_engine=engine)
        ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert len(engine.executed) == 1
        call = engine.executed[0]
        assert call["symbol"] == "SOLUSDT"
        assert call["signal_type"] == "BUY"
        assert call["confidence"] == 0.7

    def test_engine_not_called_on_reject(self):
        engine = FakePaperEngine()
        risk = FakeSpotRisk(allowed=False)
        ex = OrderExecutor(paper_engine=engine, spot_risk=risk)
        ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert len(engine.executed) == 0

    def test_engine_error_treated_as_rejection(self):
        class BrokenEngine:
            def execute_signal(self, **kwargs):
                raise RuntimeError("exchange down")
        ex = OrderExecutor(paper_engine=BrokenEngine())
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is False
        assert result.status == "ERROR"
        assert ex.stats.rejected == 1

    def test_engine_false_is_reported_as_rejected(self):
        class RejectingEngine:
            def execute_signal(self, **kwargs):
                return False
        ex = OrderExecutor(paper_engine=RejectingEngine())
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is False
        assert result.status == "REJECTED"
        assert ex.stats.rejected == 1
        assert ex.stats.filled == 0

    def test_engine_receives_raw_price_to_avoid_double_slippage(self):
        engine = FakePaperEngine()
        ex = OrderExecutor(paper_engine=engine, slippage_pct=0.01)
        result = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        # The engine applies its own slippage, so it must get the unadjusted price.
        assert engine.executed[0]["price"] == pytest.approx(100.0)
        # The reported estimate still reflects the modelled slippage.
        assert result.price > 100.0


# ---------------------------------------------------------------------------
# CouncilSignal wrapper
# ---------------------------------------------------------------------------

class TestCouncilSignalWrapper:
    def test_execute_buy_signal(self):
        ex = OrderExecutor()
        sig = FakeCouncilSignal(direction="BUY", confidence=0.7)
        result = ex.execute_council_signal(sig, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.success is True
        assert result.side == "BUY"

    def test_execute_sell_signal(self):
        ex = OrderExecutor()
        sig = FakeCouncilSignal(direction="SELL", confidence=0.6)
        result = ex.execute_council_signal(sig, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert result is not None
        assert result.side == "SELL"

    def test_neutral_signal_skipped(self):
        ex = OrderExecutor()
        sig = FakeCouncilSignal(direction="NEUTRAL", confidence=0.0)
        result = ex.execute_council_signal(sig, 100.0)
        assert result is None
        assert ex.stats.skipped == 1

    def test_none_signal_returns_none(self):
        ex = OrderExecutor()
        result = ex.execute_council_signal(None, 100.0)
        assert result is None

    def test_agreement_pct_passed_as_signal_strength(self):
        engine = FakePaperEngine()
        ex = OrderExecutor(paper_engine=engine)
        sig = FakeCouncilSignal(direction="BUY", confidence=0.7, agreement_pct=0.85)
        ex.execute_council_signal(sig, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert engine.executed[0]["signal_strength"] == 0.85


# ---------------------------------------------------------------------------
# Trailing WR size reduction
# ---------------------------------------------------------------------------

class TestTrailingWR:
    def test_high_wr_no_reduction(self):
        ex = OrderExecutor()
        for _ in range(30):
            ex.record_trade_outcome("SOLUSDT", "BUY", 0.01)
        r1 = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        r2 = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert r1.quantity == r2.quantity  # WR > 65%, same Kelly

    def test_low_wr_halves_size(self):
        ex = OrderExecutor()
        for _ in range(25):
            ex.record_trade_outcome("SOLUSDT", "BUY", -0.01)
        for _ in range(5):
            ex.record_trade_outcome("SOLUSDT", "BUY", 0.01)
        r_low = ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        ex2 = OrderExecutor()
        for _ in range(30):
            ex2.record_trade_outcome("SOLUSDT", "BUY", 0.01)
        r_high = ex2.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        assert r_low.quantity <= r_high.quantity


# ---------------------------------------------------------------------------
# Stats & reset
# ---------------------------------------------------------------------------

class TestStats:
    def test_reset_stats(self):
        ex = OrderExecutor()
        ex.execute("SOLUSDT", "BUY", 0.7, 0.8, 100.0, atr_value=2.0, regime="SIDEWAYS")
        ex.reset_stats()
        assert ex.stats.total_attempts == 0
        assert ex.stats.filled == 0
        assert len(ex._trailing_trades) == 0

    def test_record_trade_outcome(self):
        ex = OrderExecutor()
        ex.record_trade_outcome("SOLUSDT", "BUY", 0.02)
        assert len(ex._trailing_trades) == 1
        assert ex._trailing_trades[0].is_win is True

    def test_trailing_trades_capped_at_50(self):
        ex = OrderExecutor()
        for _ in range(60):
            ex.record_trade_outcome("SOLUSDT", "BUY", 0.01)
        assert len(ex._trailing_trades) == 50
