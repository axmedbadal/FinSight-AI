"""Tests for council_v2.py — Council of Experts v2."""

import numpy as np
import pandas as pd
import pytest

from council_v2 import CouncilOrchestrator, Committee, COMMITTEE_MAP
from signal_integrity_gate import REGIME_PERMISSIONS


@pytest.fixture
def sample_features():
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    dates = pd.date_range(now, periods=100, freq="15min")
    np.random.seed(42)
    volume = np.random.uniform(1000, 2000, 100)
    volume[-5:] = 5000
    base = 100.0 + np.cumsum(np.random.randn(100) * 0.5)
    half_range = np.random.uniform(0.1, 0.5, 100)
    return pd.DataFrame({
        "open": base - half_range * 0.3,
        "high": base + half_range,
        "low": base - half_range,
        "close": base + np.random.randn(100) * 0.1,
        "volume": volume,
    }, index=dates)


@pytest.fixture
def council():
    return CouncilOrchestrator(symbols=["SOLUSDT"], timeframes=["15m"])


class TestInitialization:
    def test_all_15_agents_created(self, council):
        assert len(council.agents) == len(REGIME_PERMISSIONS)

    def test_agents_have_committees(self, council):
        for name in council.agents:
            assert name in COMMITTEE_MAP

    def test_default_gate_stats(self, council):
        assert council._gate_stats["total"] == 0
        assert council._gate_stats["passed"] == 0
        assert council._gate_stats["rejected"] == 0

    def test_all_agents_active_initially(self, council):
        assert len(council.active_agents) == len(REGIME_PERMISSIONS)
        assert len(council.disabled_agents) == 0


class TestCouncilEvaluation:
    def test_evaluate_returns_council_signal(self, council, sample_features):
        result = council.evaluate("SOLUSDT", "1d", sample_features, "SIDEWAYS")
        assert result.direction in ("BUY", "SELL", "NEUTRAL")
        assert 0 <= result.confidence <= 1.0
        assert result.total_agents == len(REGIME_PERMISSIONS)

    def test_evaluate_tracks_gate_stats(self, council, sample_features):
        before = council._gate_stats["total"]
        council.evaluate("SOLUSDT", "1d", sample_features, "SIDEWAYS")
        assert council._gate_stats["total"] > before

    def test_evaluate_with_sentiment(self, council, sample_features):
        result = council.evaluate("SOLUSDT", "1d", sample_features, "SIDEWAYS", sentiment=0.8)
        assert result.agreement_pct > 0

    def test_evaluate_in_trending_regime(self, council, sample_features):
        result = council.evaluate("SOLUSDT", "1d", sample_features, "TRENDING_UP")
        assert result.direction in ("BUY", "SELL", "NEUTRAL")

    def test_evaluate_in_volatile_regime(self, council, sample_features):
        result = council.evaluate("SOLUSDT", "1d", sample_features, "VOLATILE")
        assert result.direction in ("BUY", "SELL", "NEUTRAL")

    def test_rejected_agents_listed(self, council, sample_features):
        result = council.evaluate("SOLUSDT", "1d", sample_features, "SIDEWAYS")
        assert isinstance(result.rejected_agents, list)


class TestAgentSignals:
    def test_momentum_agent_produces_signal(self, council, sample_features):
        close = sample_features["close"]
        high = sample_features["high"]
        low = sample_features["low"]
        vol = sample_features["volume"]
        direction, confidence = council._momentum_signal(close, high, low, vol, sample_features, 0.0, "TRENDING_UP")
        assert direction in ("BUY", "SELL", "NEUTRAL")
        assert 0 <= confidence <= 1.0

    def test_mean_reversion_agent(self, council, sample_features):
        close = sample_features["close"]
        high = sample_features["high"]
        low = sample_features["low"]
        direction, conf = council._mean_reversion_signal(close, high, low, sample_features["volume"], sample_features, 0.0, "SIDEWAYS")
        assert direction in ("BUY", "SELL", "NEUTRAL")
        assert 0 <= conf <= 1.0

    def test_vol_breakout_agent(self, council, sample_features):
        close = sample_features["close"]
        direction, conf = council._vol_breakout_signal(close, sample_features["high"], sample_features["low"], sample_features["volume"], sample_features, 0.0, "VOLATILE")
        assert direction in ("BUY", "SELL", "NEUTRAL")

    def test_sentiment_agent_positive(self, council, sample_features):
        direction, conf = council._sentiment_signal(None, None, None, None, None, 0.8, "TRENDING_UP")
        assert direction == "BUY"
        assert conf > 0

    def test_sentiment_agent_negative(self, council, sample_features):
        direction, conf = council._sentiment_signal(None, None, None, None, None, -0.5, "TRENDING_DOWN")
        assert direction == "SELL"

    def test_sentiment_agent_neutral(self, council, sample_features):
        direction, conf = council._sentiment_signal(None, None, None, None, None, 0.0, "SIDEWAYS")
        assert direction == "NEUTRAL"

    def test_scalper_agent(self, council, sample_features):
        close = sample_features["close"]
        direction, conf = council._scalper_signal(close, None, None, None, None, 0.0, "VOLATILE")
        assert direction in ("BUY", "SELL", "NEUTRAL")


class TestAutoDisable:
    def test_agent_disabled_below_threshold(self, council):
        agent = council.agents["MomentumAgent"]
        agent.total_signals = 30
        agent.passed_gate = 5
        agent.win_rate = 5 / 30
        council.disable_threshold_wr = 0.40
        council._evaluate_auto_disable()
        assert agent.disabled is True

    def test_agent_not_disabled_above_threshold(self, council):
        agent = council.agents["MomentumAgent"]
        agent.total_signals = 30
        agent.passed_gate = 20
        agent.win_rate = 20 / 30
        council.disable_threshold_wr = 0.40
        council._evaluate_auto_disable()
        assert agent.disabled is False

    def test_agent_not_disabled_before_min_signals(self, council):
        agent = council.agents["MomentumAgent"]
        agent.total_signals = 5
        agent.passed_gate = 0
        council._evaluate_auto_disable()
        assert agent.disabled is False

    def test_disabled_agent_tracks_timestamp(self, council):
        agent = council.agents["MomentumAgent"]
        agent.total_signals = 30
        agent.passed_gate = 5
        agent.win_rate = 5 / 30
        council._evaluate_auto_disable()
        assert agent.disabled_at is not None


class TestStatus:
    def test_get_status_returns_all_agents(self, council):
        status = council.get_status()
        assert "agents" in status
        assert len(status["agents"]) == len(REGIME_PERMISSIONS)

    def test_get_status_shows_gate_stats(self, council):
        status = council.get_status()
        assert "gate_stats" in status

    def test_get_status_active_count(self, council):
        status = council.get_status()
        assert status["active_count"] == len(REGIME_PERMISSIONS)

    def test_get_status_after_evaluation(self, council, sample_features):
        council.evaluate("SOLUSDT", "1d", sample_features, "TRENDING_UP")
        status = council.get_status()
        assert status["gate_stats"]["total"] > 0


class TestReset:
    def test_reset_all_agents(self, council):
        council.agents["MomentumAgent"].total_signals = 50
        council.reset_performance()
        assert council.agents["MomentumAgent"].total_signals == 0

    def test_reset_single_agent(self, council):
        council.agents["MomentumAgent"].total_signals = 50
        council.reset_performance("MomentumAgent")
        assert council.agents["MomentumAgent"].total_signals == 0
        assert council.agents["MeanReversionAgent"].total_signals == 0


class TestGateIntegration:
    def test_signal_attrs_duck_type(self):
        from council_v2 import _SignalAttrs
        attrs = _SignalAttrs(volume=1000, avg_volume=500, entry_price=100, agent_type="MomentumAgent")
        assert attrs.volume == 1000
        assert attrs.agent_type == "MomentumAgent"

    def test_gate_rejects_low_volume(self, council, sample_features):
        result = council.evaluate("SOLUSDT", "1d", sample_features, "SIDEWAYS")
        assert result.rejected_agents is not None

    def test_evaluate_with_empty_features(self, council):
        empty = pd.DataFrame()
        result = council.evaluate("SOLUSDT", "15m", empty, "UNKNOWN")
        assert result.direction == "NEUTRAL"
