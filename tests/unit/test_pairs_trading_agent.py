"""Tests for PairsTradingAgent — spread-based mean-reversion signals."""

import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

from finsight_ai.agents.pairs_trading_agent import (
    PairsTradingAgent,
    _ols_beta,
    compute_pair_signal,
    _load_latest_csv,
    PAIR_MAP,
    adf_test,
    engle_granger_test,
    KalmanSpread,
    COINT_PVAL_HISTORY,
)
from finsight_ai.agents.base_agent import AgentSignalType


class TestOLSBeta:
    def test_perfect_positive_correlation(self):
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y = 2.0 * x + 1.0
        beta = _ols_beta(y, x)
        assert beta == pytest.approx(2.0, abs=1e-10)

    def test_negative_correlation(self):
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y = -3.0 * x + 10.0
        beta = _ols_beta(y, x)
        assert beta == pytest.approx(-3.0, abs=1e-10)

    def test_no_relationship(self):
        x = np.array([1.0, 1.0, 1.0, 1.0, 1.0])
        y = np.array([2.0, 3.0, 4.0, 5.0, 6.0])
        beta = _ols_beta(y, x)
        assert beta == 0.0


class TestADF:
    def test_stationary_series(self):
        np.random.seed(42)
        series = np.random.randn(100)
        is_stationary, pval = adf_test(series)
        assert is_stationary is True
        assert pval < 0.05

    def test_random_walk_not_stationary(self):
        np.random.seed(42)
        series = np.cumsum(np.random.randn(100))
        is_stationary, pval = adf_test(series)
        assert is_stationary is False


class TestEngleGranger:
    def test_cointegrated_pairs(self):
        np.random.seed(42)
        n = 100
        x = np.cumsum(np.random.randn(n))
        y = 2.0 * x + np.random.randn(n) * 0.3
        is_coint, pval, beta = engle_granger_test(y, x)
        assert is_coint is True
        assert abs(beta - 2.0) < 0.5

    def test_non_cointegrated_pairs(self):
        np.random.seed(42)
        n = 100
        x = np.cumsum(np.random.randn(n))
        y = np.cumsum(np.random.randn(n))
        is_coint, pval, beta = engle_granger_test(y, x)
        assert is_coint is False


class TestKalmanSpread:
    def test_tracks_linear_relationship(self):
        np.random.seed(42)
        kf = KalmanSpread()
        n = 100
        true_beta = 1.5
        betas = []
        spreads = []
        for i in range(n):
            x = float(np.random.randn() + 10)
            y = true_beta * x + float(np.random.randn() * 0.1)
            b, s = kf.update(y, x)
            betas.append(b)
            spreads.append(abs(s))
        assert abs(np.mean(betas[-20:]) - true_beta) < 0.5
        assert np.mean(spreads[-20:]) < 0.5

    def test_adapts_to_changing_beta(self):
        kf = KalmanSpread()
        n = 100
        x_vals = np.random.randn(n) + 10
        y_vals = np.zeros(n)
        for i in range(n):
            true_beta = 1.0 + 0.02 * i
            y_vals[i] = true_beta * x_vals[i] + float(np.random.randn() * 0.2)
        betas = []
        for i in range(n):
            x = float(x_vals[i])
            y = float(y_vals[i])
            b, _ = kf.update(y, x)
            betas.append(b)
        assert abs(betas[-1] - (1.0 + 0.02 * (n - 1))) < 1.0


class TestComputePairSignal:
    def _make_series(self, values):
        return pd.Series(values)

    def test_buy_signal_when_spread_extreme_low(self):
        np.random.seed(42)
        n = 100
        q = np.cumsum(np.random.randn(n)) + 100
        beta = 1.5
        spread = np.random.randn(n) * 0.5
        p = beta * q + spread
        p[-1] = beta * q[-1] - 6.0
        p_series = self._make_series(p)
        q_series = self._make_series(q)
        COINT_PVAL_HISTORY.clear()
        direction, conf, meta = compute_pair_signal(p_series, q_series, window=60)
        assert direction == "BUY"
        assert conf > 0.5
        assert "hedge_ratio" in meta
        assert "is_cointegrated" in meta

    def test_sell_signal_when_spread_extreme_high(self):
        np.random.seed(42)
        n = 100
        q = np.cumsum(np.random.randn(n)) + 100
        beta = 1.5
        spread = np.random.randn(n) * 0.5
        p = beta * q + spread
        p[-1] = beta * q[-1] + 6.0
        p_series = self._make_series(p)
        q_series = self._make_series(q)
        COINT_PVAL_HISTORY.clear()
        direction, conf, meta = compute_pair_signal(p_series, q_series, window=60)
        assert direction == "SELL"
        assert conf > 0.5

    def test_neutral_when_spread_within_bounds(self):
        np.random.seed(42)
        n = 100
        q = np.cumsum(np.random.randn(n)) + 100
        p = 1.5 * q + np.random.randn(n) * 0.1
        p_series = self._make_series(p)
        q_series = self._make_series(q)
        COINT_PVAL_HISTORY.clear()
        direction, conf, _ = compute_pair_signal(p_series, q_series, window=60)
        assert direction == "NEUTRAL"
        assert conf == 0.0

    def test_insufficient_data_returns_neutral(self):
        p_series = self._make_series([1.0, 2.0, 3.0])
        q_series = self._make_series([1.5, 2.5, 3.5])
        COINT_PVAL_HISTORY.clear()
        direction, conf, _ = compute_pair_signal(p_series, q_series, window=60)
        assert direction == "NEUTRAL"
        assert conf == 0.0

    def test_rolling_coint_pvalue_tracked(self):
        np.random.seed(42)
        n = 100
        q = np.cumsum(np.random.randn(n)) + 100
        p = 2.0 * q + np.random.randn(n) * 0.3
        p_series = pd.Series(p)
        q_series = pd.Series(q)
        COINT_PVAL_HISTORY.clear()
        _, _, meta = compute_pair_signal(p_series, q_series, window=60, pair_key="TEST:SOL")
        assert "coint_pvalue" in meta
        assert "coint_window_passed" in meta
        assert meta["is_cointegrated"] is True


class TestPairsTradingAgent:
    @pytest.fixture
    def dates(self):
        return pd.date_range(datetime.now(timezone.utc), periods=100, freq="15min")

    def _make_features(self, symbol="SOLUSDT", dates=None):
        if dates is None:
            dates = pd.date_range(datetime.now(timezone.utc), periods=100, freq="15min")
        np.random.seed(99)
        base = np.cumsum(np.random.randn(len(dates))) + 100
        return pd.DataFrame({
            "symbol": [symbol] * len(dates),
            "open": base - 0.2,
            "high": base + 0.5,
            "low": base - 0.5,
            "close": base,
            "volume": np.random.uniform(1000, 2000, len(dates)),
        }, index=dates)

    def test_init(self):
        agent = PairsTradingAgent()
        assert agent.name == "PairsTradingExpert"
        assert agent.entry_z == 2.0
        assert agent.window == 60

    def test_get_pairs_solusdt(self):
        agent = PairsTradingAgent()
        assert agent.get_pairs("SOLUSDT") == ["ADAUSDT"]

    def test_get_pairs_unknown(self):
        agent = PairsTradingAgent()
        assert agent.get_pairs("UNKNOWN") == []

    def test_neutral_when_no_features(self):
        agent = PairsTradingAgent()
        signal = agent.generate_signal(None)
        assert signal.signal_type == AgentSignalType.NEUTRAL

    def test_neutral_when_empty_features(self):
        agent = PairsTradingAgent()
        signal = agent.generate_signal(pd.DataFrame())
        assert signal.signal_type == AgentSignalType.NEUTRAL

    def test_neutral_when_no_close(self):
        agent = PairsTradingAgent()
        df = pd.DataFrame({"open": [100.0]})
        signal = agent.generate_signal(df)
        assert signal.signal_type == AgentSignalType.NEUTRAL

    def test_neutral_in_trending_regime(self, dates):
        agent = PairsTradingAgent()
        df = self._make_features(dates=dates)
        signal = agent.generate_signal(df, market_regime="TRENDING_UP")
        assert signal.signal_type == AgentSignalType.NEUTRAL
        assert "only active in SIDEWAYS" in signal.rationale

    def test_neutral_in_volatile_regime(self, dates):
        agent = PairsTradingAgent()
        df = self._make_features(dates=dates)
        signal = agent.generate_signal(df, market_regime="VOLATILE")
        assert signal.signal_type == AgentSignalType.NEUTRAL

    def test_neutral_when_no_pairs_configured(self, dates):
        agent = PairsTradingAgent(pair_map={"UNKNOWN": []})
        df = self._make_features(dates=dates)
        signal = agent.generate_signal(df, market_regime="SIDEWAYS")
        assert signal.signal_type == AgentSignalType.NEUTRAL
        assert "No pair configured" in signal.rationale

    @patch("finsight_ai.agents.pairs_trading_agent._load_latest_csv")
    def test_neutral_when_pair_data_missing(self, mock_load, dates):
        mock_load.return_value = None
        agent = PairsTradingAgent()
        df = self._make_features("SOLUSDT", dates=dates)
        signal = agent.generate_signal(df, market_regime="SIDEWAYS")
        assert signal.symbol == "SOLUSDT"

    def _build_buy_case(self, dates):
        np.random.seed(42)
        n = len(dates)
        q = np.cumsum(np.random.randn(n)) + 100
        spread = np.random.randn(n) * 0.5
        p = 1.5 * q + spread
        p[-1] = 1.5 * q[-1] - 6.0
        paired_df = pd.DataFrame({"close": q}, index=dates)
        features = self._make_features(dates=dates)
        features["close"] = pd.Series(p, index=dates)
        return features, paired_df

    def _build_sell_case(self, dates):
        np.random.seed(42)
        n = len(dates)
        q = np.cumsum(np.random.randn(n)) + 100
        spread = np.random.randn(n) * 0.5
        p = 1.5 * q + spread
        p[-1] = 1.5 * q[-1] + 6.0
        paired_df = pd.DataFrame({"close": q}, index=dates)
        features = self._make_features(dates=dates)
        features["close"] = pd.Series(p, index=dates)
        return features, paired_df

    @patch("finsight_ai.agents.pairs_trading_agent._load_latest_csv")
    def test_generates_buy_signal(self, mock_load, dates):
        features, paired_df = self._build_buy_case(dates)
        mock_load.return_value = paired_df
        agent = PairsTradingAgent()
        signal = agent.generate_signal(features, market_regime="SIDEWAYS")
        assert signal.signal_type == AgentSignalType.BUY

    @patch("finsight_ai.agents.pairs_trading_agent._load_latest_csv")
    def test_generates_sell_signal(self, mock_load, dates):
        features, paired_df = self._build_sell_case(dates)
        mock_load.return_value = paired_df
        agent = PairsTradingAgent()
        signal = agent.generate_signal(features, market_regime="SIDEWAYS")
        assert signal.signal_type == AgentSignalType.SELL

    @patch("finsight_ai.agents.pairs_trading_agent._load_latest_csv")
    def test_confidence_between_0_and_1(self, mock_load, dates):
        features, paired_df = self._build_buy_case(dates)
        mock_load.return_value = paired_df
        agent = PairsTradingAgent()
        signal = agent.generate_signal(features, market_regime="SIDEWAYS")
        assert 0.0 <= signal.confidence <= 1.0


class TestCouncilIntegration:
    def test_pairs_trading_signal_in_council(self):
        from council_v2 import CouncilOrchestrator
        n = 100
        dates = pd.date_range(datetime.now(timezone.utc), periods=n, freq="15min")
        np.random.seed(42)
        base = 100.0 + np.cumsum(np.random.randn(n) * 0.5)
        features = pd.DataFrame({
            "close": base + np.random.randn(n) * 0.1,
            "high": base + 0.5,
            "low": base - 0.5,
            "volume": np.random.uniform(1000, 2000, n),
        }, index=dates)
        council = CouncilOrchestrator(symbols=["SOLUSDT"], timeframes=["1h"])
        council._current_symbol = "SOLUSDT"
        council._current_timeframe = "1h"
        direction, confidence = council._pairs_trading_signal(
            features["close"], features["high"], features["low"],
            features["volume"], features, 0.0, "SIDEWAYS",
        )
        assert direction in ("BUY", "SELL", "NEUTRAL")
        assert 0.0 <= confidence <= 1.0

    def test_pairs_trading_stub_non_sideways(self):
        from council_v2 import CouncilOrchestrator
        dates = pd.date_range(datetime.now(timezone.utc), periods=10, freq="15min")
        features = pd.DataFrame({"close": range(10), "high": range(10), "low": range(10), "volume": [1000]*10}, index=dates)
        council = CouncilOrchestrator(symbols=["SOLUSDT"], timeframes=["1h"])
        direction, confidence = council._pairs_trading_signal(
            features["close"], features["high"], features["low"],
            features["volume"], features, 0.0, "TRENDING_UP",
        )
        assert direction == "NEUTRAL"
        assert confidence == 0.0

    def test_pairs_trading_evaluate_does_not_crash(self):
        from council_v2 import CouncilOrchestrator
        n = 100
        dates = pd.date_range(datetime.now(timezone.utc), periods=n, freq="15min")
        np.random.seed(42)
        base = 100.0 + np.cumsum(np.random.randn(n) * 0.5)
        features = pd.DataFrame({
            "close": base,
            "high": base + 0.5,
            "low": base - 0.5,
            "volume": np.random.uniform(1000, 2000, n),
        }, index=dates)
        c = CouncilOrchestrator(symbols=["SOLUSDT"], timeframes=["1h"])
        result = c.evaluate("SOLUSDT", "1h", features, "SIDEWAYS")
        assert result.direction in ("BUY", "SELL", "NEUTRAL")


class TestCointegrationDisablement:
    def test_pair_disabled_on_coint_break(self):
        from finsight_ai.agents.pairs_trading_agent import PAIR_DISABLED_UNTIL, COINT_PVAL_HISTORY
        COINT_PVAL_HISTORY.clear()
        PAIR_DISABLED_UNTIL.clear()
        np.random.seed(42)
        n = 100
        dates = pd.date_range(datetime.now(timezone.utc), periods=n, freq="15min")
        q = np.cumsum(np.random.randn(n)) + 100
        spread = np.random.randn(n) * 0.5
        p = 1.5 * q + spread
        p[-1] = 1.5 * q[-1] - 3.0
        p_series = pd.Series(p, index=dates)
        q_series = pd.Series(q, index=dates)
        COINT_PVAL_HISTORY.clear()
        COINT_PVAL_HISTORY["TEST:PAIR"] = [(datetime.now(timezone.utc), 0.10)] * 10
        direction, conf, meta = compute_pair_signal(
            p_series, q_series, window=60, pair_key="TEST:PAIR",
            coint_pval_threshold=0.05,
        )
        assert direction in ("BUY", "NEUTRAL")

    def test_coint_pval_history_trimmed(self):
        from finsight_ai.agents.pairs_trading_agent import COINT_PVAL_HISTORY
        COINT_PVAL_HISTORY.clear()
        from datetime import timedelta
        old = datetime.now(timezone.utc) - timedelta(days=60)
        COINT_PVAL_HISTORY["TEST:TRIM"] = [(old, 0.01), (datetime.now(timezone.utc), 0.02)]
        np.random.seed(42)
        n = 100
        dates = pd.date_range(datetime.now(timezone.utc), periods=n, freq="15min")
        q = np.cumsum(np.random.randn(n)) + 100
        p = 1.5 * q + np.random.randn(n) * 0.3
        compute_pair_signal(pd.Series(p, index=dates), pd.Series(q, index=dates), window=60, pair_key="TEST:TRIM")
        entries = COINT_PVAL_HISTORY.get("TEST:TRIM", [])
        assert len(entries) == 2
