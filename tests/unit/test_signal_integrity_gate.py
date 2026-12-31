"""Tests for signal_integrity_gate.py — Signal Integrity Gate."""

from datetime import datetime, timezone

import pytest

from signal_integrity_gate import (
    ConfidenceCalibrationCheck,
    FreshnessCheck,
    IndependentConfirmationCheck,
    MetaLabelerCheck,
    MTFAlignmentCheck,
    RegimeConsistencyCheck,
    SignalIntegrityGate,
    VolatilityNormalizationCheck,
    VolumeCheck,
)


class TestVolumeCheck:
    def test_sufficient_volume(self):
        check = VolumeCheck(threshold=2.0)
        result = check.check(100.0, 40.0)
        assert result.passed is True

    def test_insufficient_volume(self):
        check = VolumeCheck(threshold=2.0)
        result = check.check(50.0, 40.0)
        assert result.passed is False

    def test_no_avg_volume(self):
        check = VolumeCheck(threshold=2.0)
        result = check.check(100.0, 0.0)
        assert result.passed is False


class TestVolatilityNormalizationCheck:
    def test_valid_stop(self):
        check = VolatilityNormalizationCheck()
        # ATR = 100, price = 1000 => ATR% = 10%
        # Stop distance = 6% => 6% >= 5% (50% of 10%) => pass
        result = check.check(atr=100.0, entry_price=1000.0, stop_distance_pct=0.06)
        assert result.passed is True

    def test_too_tight_stop(self):
        check = VolatilityNormalizationCheck()
        # ATR = 200, price = 1000 => ATR% = 20%
        # Stop distance = 5% => 5% < 10% (50% of 20%) => fail
        result = check.check(atr=200.0, entry_price=1000.0, stop_distance_pct=0.05)
        assert result.passed is False

    def test_invalid_price(self):
        check = VolatilityNormalizationCheck()
        result = check.check(atr=100.0, entry_price=0.0, stop_distance_pct=0.05)
        assert result.passed is False


class TestMTFAlignmentCheck:
    def test_5m_needs_three_confirmations(self):
        check = MTFAlignmentCheck()
        result = check.check("5m", {"5m": "up", "15m": "up", "1h": "up", "4h": "up"})
        assert result.passed is True

    def test_5m_insufficient_agreement(self):
        check = MTFAlignmentCheck()
        result = check.check("5m", {"5m": "up", "15m": "down", "1h": "down", "4h": "down"})
        assert result.passed is False

    def test_1d_no_confirmation_needed(self):
        check = MTFAlignmentCheck()
        result = check.check("1d", {"1d": "up"})
        assert result.passed is True

    def test_4h_needs_one_confirmation(self):
        check = MTFAlignmentCheck()
        result = check.check("4h", {"4h": "up", "1d": "up"})
        assert result.passed is True

    def test_4h_insufficient(self):
        check = MTFAlignmentCheck()
        result = check.check("4h", {"4h": "up", "1d": "down"})
        assert result.passed is False


class TestRegimeConsistencyCheck:
    def test_mean_reversion_only_sideways(self):
        check = RegimeConsistencyCheck()
        result = check.check("MeanReversionAgent", "SIDEWAYS")
        assert result.passed is True

    def test_mean_reversion_rejected_in_trending(self):
        check = RegimeConsistencyCheck()
        result = check.check("MeanReversionAgent", "TRENDING_UP")
        assert result.passed is False

    def test_momentum_only_trending(self):
        check = RegimeConsistencyCheck()
        result = check.check("MomentumAgent", "TRENDING_UP")
        assert result.passed is True

    def test_momentum_rejected_in_sideways(self):
        check = RegimeConsistencyCheck()
        result = check.check("MomentumAgent", "SIDEWAYS")
        assert result.passed is False

    def test_unknown_agent_no_restriction(self):
        check = RegimeConsistencyCheck()
        result = check.check("UnknownAgent", "VOLATILE")
        assert result.passed is True


class TestFreshnessCheck:
    def test_fresh_data_passes(self):
        check = FreshnessCheck(max_age_ms=60000)
        result = check.check(datetime.now(timezone.utc))
        assert result.passed is True

    def test_stale_data_fails(self):
        check = FreshnessCheck(max_age_ms=100)
        stale_time = datetime.fromtimestamp(0, tz=timezone.utc)
        result = check.check(stale_time)
        assert result.passed is False


class TestConfidenceCalibrationCheck:
    def test_high_confidence_in_volatile(self):
        check = ConfidenceCalibrationCheck()
        # VOLATILE threshold is 0.85
        result = check.check(confidence=0.90, regime="VOLATILE")
        assert result.passed is True

    def test_low_confidence_in_volatile(self):
        check = ConfidenceCalibrationCheck()
        result = check.check(confidence=0.80, regime="VOLATILE")
        assert result.passed is False

    def test_moderate_confidence_in_trending(self):
        check = ConfidenceCalibrationCheck()
        # TRENDING threshold is 0.65
        result = check.check(confidence=0.70, regime="TRENDING_UP")
        assert result.passed is True


class TestMetaLabelerCheck:
    def test_high_prob_passes(self):
        check = MetaLabelerCheck(min_prob=0.75)
        result = check.check(0.85)
        assert result.passed is True

    def test_low_prob_fails(self):
        check = MetaLabelerCheck(min_prob=0.75)
        result = check.check(0.60)
        assert result.passed is False

    def test_none_prob_bypasses(self):
        check = MetaLabelerCheck(min_prob=0.75)
        result = check.check(None)
        assert result.passed is False  # reject when meta-labeler unavailable


class TestIndependentConfirmationCheck:
    def test_two_sources_passes(self):
        check = IndependentConfirmationCheck(min_sources=2)
        result = check.check({
            "technical": {"confirmed": True},
            "onchain": {"confirmed": True},
            "sentiment": {"confirmed": False},
        })
        assert result.passed is True

    def test_one_source_fails(self):
        check = IndependentConfirmationCheck(min_sources=2)
        result = check.check({
            "technical": {"confirmed": True},
            "onchain": {"confirmed": False},
        })
        assert result.passed is False


class TestSignalIntegrityGate:
    """Integration tests for the full gate."""

    @pytest.fixture
    def gate(self):
        return SignalIntegrityGate()

    def make_signal(self, overrides=None):
        """Helper to create a duck-typed signal object."""
        attrs = {
            "volume": 100.0,
            "avg_volume": 40.0,
            "entry_price": 1000.0,
            "stop_loss_pct": 0.06,
            "timeframe": "15m",
            "tf_directions": {"15m": "up", "1h": "up", "4h": "up"},
            "agent_type": "TrendAgent",
            "confidence": 0.80,
            "confirmations": {
                "technical": {"confirmed": True},
                "onchain": {"confirmed": True},
            },
        }
        if overrides:
            attrs.update(overrides)
        return type("Signal", (), attrs)()

    def make_market_data(self, overrides=None):
        attrs = {
            "timestamp": datetime.now(timezone.utc),
            "atr": 50.0,
            "price": 1000.0,
        }
        if overrides:
            attrs.update(overrides)
        return type("MarketData", (), attrs)()

    def test_valid_signal_passes(self, gate):
        signal = self.make_signal()
        md = self.make_market_data()
        result = gate.validate(signal, md, "TRENDING_UP", meta_labeler_prob=0.85)
        assert result.passed is True
        assert len(result.check_results) == 8

    def test_missing_required_attribute_rejected(self, gate):
        signal = self.make_signal({"volume": None})
        md = self.make_market_data()
        result = gate.validate(signal, md, "TRENDING_UP", meta_labeler_prob=0.85)
        assert result.passed is False
        assert result.rejected_by == "null_attribute"
        assert result.check_results[0].name == "null_attribute"

    def test_low_volume_rejected(self, gate):
        signal = self.make_signal({"volume": 10.0, "avg_volume": 100.0})
        md = self.make_market_data()
        result = gate.validate(signal, md, "TRENDING_UP", meta_labeler_prob=0.85)
        assert result.passed is False
        assert result.rejected_by == "volume"

    def test_wrong_regime_rejected(self, gate):
        signal = self.make_signal({"agent_type": "MeanReversionAgent"})
        md = self.make_market_data()
        result = gate.validate(signal, md, "TRENDING_UP", meta_labeler_prob=0.85)
        assert result.passed is False
        assert result.rejected_by == "regime"

    def test_stale_data_rejected(self, gate):
        signal = self.make_signal()
        md = self.make_market_data({"timestamp": datetime.fromtimestamp(0, tz=timezone.utc)})
        result = gate.validate(signal, md, "TRENDING_UP", meta_labeler_prob=0.85)
        assert result.passed is False
        assert result.rejected_by == "freshness"

    def test_low_meta_prob_rejected(self, gate):
        signal = self.make_signal()
        md = self.make_market_data()
        result = gate.validate(signal, md, "TRENDING_UP", meta_labeler_prob=0.50)
        assert result.passed is False
        assert result.rejected_by == "meta_labeler"

    def test_batch_validate(self, gate):
        signals = [self.make_signal(), self.make_signal({"volume": 1.0})]
        md = self.make_market_data()
        results = gate.batch_validate(signals, md, "TRENDING_UP", meta_labeler_prob=0.85)
        assert len(results) == 2
        assert results[0].passed is True
        assert results[1].passed is False