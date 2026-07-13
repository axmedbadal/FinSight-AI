"""Tests for SeasonalityAgent — session overlap and day-of-week patterns."""

import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

from finsight_ai.agents.seasonality_agent import (
    SeasonalityAgent,
    compute_seasonality,
    get_active_session,
    session_volatility_multiplier,
    funding_rate_cycle_adjustment,
    token_unlock_adjustment,
    SESSION_OVERLAPS,
    WEEKLY_SEASONAL_BIAS,
    FUNDING_RESET_HOURS,
    TOKEN_UNLOCK_CALENDAR,
)
from finsight_ai.agents.base_agent import AgentSignalType


class TestSessionDetection:
    def test_london_ny_overlap(self):
        assert get_active_session(14) == "london_ny_overlap"

    def test_asia_open(self):
        assert get_active_session(1) == "asia_open"

    def test_ny_close(self):
        assert get_active_session(21) == "ny_close"

    def test_no_session_at_midnight(self):
        assert get_active_session(3) is None

    def test_vol_mult_london_ny(self):
        assert session_volatility_multiplier("london_ny_overlap") == 1.4

    def test_vol_mult_asia(self):
        assert session_volatility_multiplier("asia_open") == 0.9

    def test_vol_mult_unknown(self):
        assert session_volatility_multiplier("unknown") == 1.0


class TestComputeSeasonality:
    def test_bullish_monday_london_open(self):
        dt = datetime(2026, 6, 22, 8, 0, tzinfo=timezone.utc)
        assert dt.weekday() == 0
        direction, conf, meta = compute_seasonality(dt, WEEKLY_SEASONAL_BIAS)
        assert direction == "BUY"
        assert conf > 0.3

    def test_thursday_mild_bearish(self):
        dt = datetime(2026, 6, 25, 14, 0, tzinfo=timezone.utc)
        assert dt.weekday() == 3
        direction, conf, meta = compute_seasonality(dt, WEEKLY_SEASONAL_BIAS)
        assert direction == "SELL"
        assert conf > 0.3

    def test_wednesday_low_activity(self):
        dt = datetime(2026, 6, 24, 3, 0, tzinfo=timezone.utc)
        assert dt.weekday() == 2
        direction, conf, meta = compute_seasonality(dt, WEEKLY_SEASONAL_BIAS)
        assert direction == "NEUTRAL"
        assert conf == 0.0

    def test_saturday_bullish(self):
        dt = datetime(2026, 6, 27, 14, 0, tzinfo=timezone.utc)
        assert dt.weekday() == 5
        direction, conf, meta = compute_seasonality(dt, WEEKLY_SEASONAL_BIAS)
        assert direction == "BUY"
        assert conf > 0.3

    def test_high_vol_session_trend_following(self):
        dt = datetime(2026, 6, 22, 14, 0, tzinfo=timezone.utc)
        direction, conf, meta = compute_seasonality(dt, WEEKLY_SEASONAL_BIAS, price_trend=0.02)
        assert direction in ("BUY", "SELL")
        assert conf > 0.3

    def test_meta_contains_session(self):
        dt = datetime(2026, 6, 22, 14, 0, tzinfo=timezone.utc)
        _, _, meta = compute_seasonality(dt, WEEKLY_SEASONAL_BIAS)
        assert "session" in meta
        assert meta["weekday_name"] == "Monday"

    def test_confidence_capped_at_one(self):
        dt = datetime(2026, 6, 22, 14, 0, tzinfo=timezone.utc)
        high_bias = {0: 0.9}
        _, conf, _ = compute_seasonality(dt, high_bias, price_trend=0.05)
        assert conf <= 1.0


class TestSeasonalityAgent:
    def _make_features(self, symbol="BTCUSDT", n=100):
        np.random.seed(42)
        base = np.cumsum(np.random.randn(n)) + 100
        dates = pd.date_range(datetime.now(timezone.utc), periods=n, freq="15min")
        return pd.DataFrame({
            "symbol": [symbol] * n,
            "open": base - 0.2,
            "high": base + 0.5,
            "low": base - 0.5,
            "close": base,
            "volume": np.random.uniform(1000, 2000, n),
        }, index=dates)

    def test_init(self):
        agent = SeasonalityAgent()
        assert agent.name == "SeasonalityExpert"

    def test_neutral_when_no_features(self):
        agent = SeasonalityAgent()
        signal = agent.generate_signal(None)
        assert signal.signal_type == AgentSignalType.NEUTRAL

    def test_empty_features(self):
        agent = SeasonalityAgent()
        signal = agent.generate_signal(pd.DataFrame())
        assert signal.signal_type == AgentSignalType.NEUTRAL

    def test_generates_signal_with_features(self):
        agent = SeasonalityAgent()
        df = self._make_features()
        signal = agent.generate_signal(df, market_regime="SIDEWAYS")
        assert signal.signal_type in (AgentSignalType.BUY, AgentSignalType.SELL, AgentSignalType.NEUTRAL)
        assert 0.0 <= signal.confidence <= 1.0
        assert signal.agent_name == "SeasonalityExpert"

    def test_returns_symbol(self):
        agent = SeasonalityAgent()
        df = self._make_features("SOLUSDT")
        signal = agent.generate_signal(df)
        assert signal.symbol == "SOLUSDT"

    def test_metadata_contains_hour_and_weekday(self):
        agent = SeasonalityAgent()
        df = self._make_features()
        signal = agent.generate_signal(df)
        if signal.metadata:
            assert any(k in signal.metadata for k in ("hour", "weekday"))


class TestFundingRateCycle:
    def test_near_reset_detected(self):
        dt = datetime(2026, 6, 22, 7, 55, tzinfo=timezone.utc)
        adj, boost, note = funding_rate_cycle_adjustment(dt, 0.0)
        assert boost == 1.15

    def test_far_from_reset(self):
        dt = datetime(2026, 6, 22, 10, 0, tzinfo=timezone.utc)
        adj, boost, note = funding_rate_cycle_adjustment(dt, 0.0)
        assert boost == 1.0

    def test_high_funding_reduces_confidence(self):
        dt = datetime(2026, 6, 22, 8, 0, tzinfo=timezone.utc)
        adj, boost, note = funding_rate_cycle_adjustment(dt, 0.008)
        assert adj < 0
        assert note is not None

    def test_negative_funding_boosts_confidence(self):
        dt = datetime(2026, 6, 22, 8, 0, tzinfo=timezone.utc)
        adj, boost, note = funding_rate_cycle_adjustment(dt, -0.006)
        assert adj > 0
        assert note is not None

    def test_zero_funding_no_adjustment(self):
        dt = datetime(2026, 6, 22, 8, 0, tzinfo=timezone.utc)
        adj, boost, note = funding_rate_cycle_adjustment(dt, 0.0)
        assert adj == 0.0
        assert note is None


class TestTokenUnlock:
    def test_unlock_in_3_days_reduces(self):
        dt = datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc)
        adj, note = token_unlock_adjustment(dt, "SUIUSDT")
        assert adj < 0
        assert note is not None

    def test_no_unlock_nearby(self):
        dt = datetime(2026, 6, 22, 12, 0, tzinfo=timezone.utc)
        adj, note = token_unlock_adjustment(dt, "SOLUSDT")
        assert adj == 0.0
        assert note is None

    def test_unknown_symbol_no_adjustment(self):
        dt = datetime(2026, 6, 22, 12, 0, tzinfo=timezone.utc)
        adj, note = token_unlock_adjustment(dt, "UNKNOWN")
        assert adj == 0.0
        assert note is None

    def test_recent_unlock_small_reduction(self):
        dt = datetime(2026, 7, 2, 12, 0, tzinfo=timezone.utc)
        adj, note = token_unlock_adjustment(dt, "SOLUSDT")
        assert adj < 0

    def test_compute_seasonality_includes_funding_and_unlock(self):
        dt = datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc)
        direction, conf, meta = compute_seasonality(
            dt, WEEKLY_SEASONAL_BIAS,
            price_trend=0.01, funding_rate=0.006, symbol="SUIUSDT",
        )
        assert "funding_adjustment" in meta
        assert "unlock_adjustment" in meta
        assert meta["unlock_adjustment"] < 0


class TestCouncilIntegration:
    def test_seasonality_signal_returns_tuple(self):
        from council_v2 import CouncilOrchestrator
        dates = pd.date_range(datetime.now(timezone.utc), periods=50, freq="15min")
        np.random.seed(42)
        base = 100.0 + np.cumsum(np.random.randn(50) * 0.5)
        features = pd.DataFrame({
            "close": base,
            "high": base + 0.5,
            "low": base - 0.5,
            "volume": np.random.uniform(1000, 2000, 50),
        }, index=dates)
        council = CouncilOrchestrator(symbols=["BTCUSDT"], timeframes=["1h"])
        direction, confidence = council._seasonality_signal(
            features["close"], features["high"], features["low"],
            features["volume"], features, 0.0, "TRENDING_UP",
        )
        assert direction in ("BUY", "SELL", "NEUTRAL")
        assert 0.0 <= confidence <= 1.0

    def test_seasonality_evaluate_does_not_crash(self):
        from council_v2 import CouncilOrchestrator
        dates = pd.date_range(datetime.now(timezone.utc), periods=100, freq="15min")
        np.random.seed(42)
        base = 100.0 + np.cumsum(np.random.randn(100) * 0.5)
        features = pd.DataFrame({
            "close": base,
            "high": base + 0.5,
            "low": base - 0.5,
            "volume": np.random.uniform(1000, 2000, 100),
        }, index=dates)
        council = CouncilOrchestrator(symbols=["BTCUSDT"], timeframes=["1h"])
        result = council.evaluate("BTCUSDT", "1h", features, "SIDEWAYS")
        assert result.direction in ("BUY", "SELL", "NEUTRAL")
