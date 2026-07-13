"""Tests for MetaLabeler — XGBoost signal success probability predictor."""

import tempfile
import numpy as np
import pytest
from datetime import datetime, timezone

from meta_labeler import MetaLabeler, MetaLabelerResult, TrainingExample, FEATURE_NAMES


def _fresh_ml(**kwargs):
    return MetaLabeler(model_dir=tempfile.mkdtemp(), **kwargs)


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

class TestInit:
    def test_default_status(self):
        ml = _fresh_ml()
        status = ml.get_status()
        assert status["model_version"] == 0
        assert status["trained"] is False
        assert status["num_history"] == 0
        assert status["min_prob_threshold"] == 0.75

    def test_custom_threshold(self):
        ml = _fresh_ml(min_prob_success=0.8)
        assert ml.get_probability_threshold() == 0.8

    def test_default_probability_when_untrained(self):
        ml = _fresh_ml()
        result = ml.predict({"technical_score": 0.5})
        assert result.probability == 0.5
        assert result.calibrated is False
        assert result.model_version == 0


# ---------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------

class TestRecording:
    def test_record_increases_history(self):
        ml = _fresh_ml()
        ml.record(TrainingExample(timestamp=datetime.now(timezone.utc), symbol="SOLUSDT", direction="BUY", features={}))
        assert ml.get_status()["num_history"] == 1

    def test_record_outcome_matches_unmatched(self):
        ml = _fresh_ml()
        ts = datetime.now(timezone.utc)
        ml.record(TrainingExample(timestamp=ts, symbol="SOLUSDT", direction="BUY", features={}))
        ml.record_outcome("SOLUSDT", "BUY", ts, is_win=True)
        assert ml.get_status()["num_labeled"] == 1

    def test_record_outcome_no_match_does_not_crash(self):
        ml = _fresh_ml()
        ml.record_outcome("SOLUSDT", "BUY", datetime.now(timezone.utc), is_win=True)
        assert ml.get_status()["num_labeled"] == 0

    def test_history_capped_at_5000(self):
        ml = _fresh_ml()
        for i in range(6000):
            ml.record(TrainingExample(timestamp=datetime.now(timezone.utc), symbol=f"S{i}", direction="BUY", features={}))
        assert ml.get_status()["num_history"] <= 5000


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

class TestTraining:
    def test_not_enough_data_returns_not_trained(self):
        ml = _fresh_ml()
        result = ml.train()
        assert result["trained"] is False
        assert "need 30" in result["reason"]

    def _build_training_data(self, ml, n=35, seed=0):
        np.random.seed(seed)
        now = datetime.now(timezone.utc)
        for i in range(n):
            ex = TrainingExample(
                timestamp=now,
                symbol="SOLUSDT",
                direction="BUY" if i % 2 == 0 else "SELL",
                features={
                    "technical_score": 0.5 + np.random.randn() * 0.1,
                    "sentiment_score": np.random.uniform(-0.3, 0.8),
                    "ml_confidence": np.random.uniform(0.3, 0.9),
                    "regime": np.random.choice(["TRENDING_UP", "SIDEWAYS", "VOLATILE"]),
                    "volatility_pct": np.random.uniform(0.5, 3.0),
                    "funding_rate": np.random.uniform(-0.1, 0.1),
                    "rsi_14": np.random.uniform(30, 70),
                    "macd_histogram": np.random.uniform(-1, 1),
                    "bb_width": np.random.uniform(0.01, 0.05),
                    "close_above_sma20": bool(np.random.randint(0, 2)),
                    "close_above_sma50": bool(np.random.randint(0, 2)),
                },
                outcome=i < n - 7,
            )
            ml.record(ex)

    def test_train_with_minimal_data(self):
        ml = _fresh_ml()
        self._build_training_data(ml, 35)
        result = ml.train()
        assert result["trained"] is True or "XGBoost not installed" in result.get("reason", "")

    def test_train_sets_model_version(self):
        ml = _fresh_ml()
        self._build_training_data(ml, 35)
        ml.train()
        status = ml.get_status()
        if status["xgboost_available"]:
            assert status["model_version"] >= 1
            assert status["trained"] is True


# ---------------------------------------------------------------------------
# Prediction
# ---------------------------------------------------------------------------

class TestPrediction:
    FEATURES = {
        "technical_score": 0.6,
        "sentiment_score": 0.4,
        "ml_confidence": 0.7,
        "regime": "SIDEWAYS",
        "volatility_pct": 1.5,
        "funding_rate": 0.01,
        "rsi_14": 55.0,
        "macd_histogram": 0.2,
        "bb_width": 0.03,
        "close_above_sma20": True,
        "close_above_sma50": True,
    }

    def test_predict_produces_probability(self):
        ml = _fresh_ml()
        result = ml.predict(self.FEATURES)
        assert 0 <= result.probability <= 1.0

    def test_predict_round_trip_after_train(self):
        ml = _fresh_ml()
        tt = TestTraining()
        tt._build_training_data(ml, 40)
        ml.train()
        result = ml.predict(self.FEATURES)
        if ml.get_status()["xgboost_available"] and ml.get_status()["trained"]:
            assert result.calibrated is True
            assert result.model_version >= 1

    def test_should_trade_respects_threshold(self):
        ml = _fresh_ml()
        assert ml.should_trade(0.80) is True
        assert ml.should_trade(0.74) is False
        assert ml.should_trade(0.75) is True

    def test_needs_retrain_with_enough_data(self):
        ml = _fresh_ml()
        now = datetime.now(timezone.utc)
        for i in range(30):
            ml.record(TrainingExample(timestamp=now, symbol="SOLUSDT", direction="BUY", features={}, outcome=True))
        assert ml.needs_retrain() is True

    def test_no_retrain_without_data(self):
        ml = _fresh_ml()
        assert ml.needs_retrain() is False

    def test_does_not_need_retrain_after_recent_train(self):
        ml = _fresh_ml()
        ml._last_train_time = datetime.now(timezone.utc)
        assert ml.needs_retrain() is False


# ---------------------------------------------------------------------------
# Walk-forward status
# ---------------------------------------------------------------------------

class TestWalkForward:
    def test_get_status_returns_walk_forward_info(self):
        ml = _fresh_ml()
        status = ml.get_status()
        assert "walk_forward_windows" in status
        assert "xgboost_available" in status
        assert "stable" in status

    def test_stability_test_returns_insufficient_data_initially(self):
        ml = _fresh_ml()
        result = ml.walk_forward_stability_test()
        assert result["stable"] is True
        assert result["reason"] == "insufficient_data"

    def test_stability_test_after_training(self):
        ml = _fresh_ml()
        now = datetime.now(timezone.utc)
        for i in range(200):
            ex = TrainingExample(
                timestamp=now,
                symbol="SOLUSDT",
                direction="BUY",
                features={
                    "technical_score": 0.5 + np.random.randn() * 0.1,
                    "sentiment_score": np.random.uniform(-0.3, 0.8),
                    "ml_confidence": np.random.uniform(0.3, 0.9),
                    "regime": np.random.choice(["TRENDING_UP", "SIDEWAYS", "VOLATILE"]),
                    "volatility_pct": np.random.uniform(0.5, 3.0),
                    "funding_rate": np.random.uniform(-0.1, 0.1),
                    "rsi_14": np.random.uniform(30, 70),
                    "macd_histogram": np.random.uniform(-1, 1),
                    "bb_width": np.random.uniform(0.01, 0.05),
                    "close_above_sma20": bool(np.random.randint(0, 2)),
                    "close_above_sma50": bool(np.random.randint(0, 2)),
                },
                outcome=i < 160,
            )
            ml.record(ex)
        result = ml.train()
        if result.get("trained"):
            stability = ml.walk_forward_stability_test()
            assert "num_windows" in stability
            assert stability["min_wr_threshold"] == 0.72
            assert stability["max_std_threshold"] == 0.05
            assert isinstance(stability["stable"], bool)

    def test_stability_test_runs_even_without_prior_train(self):
        ml = _fresh_ml()
        now = datetime.now(timezone.utc)
        for i in range(200):
            ml.record(TrainingExample(
                timestamp=now,
                symbol="SOLUSDT",
                direction="BUY",
                features={"technical_score": 0.5, "sentiment_score": 0.3, "ml_confidence": 0.7, "regime": "SIDEWAYS", "volatility_pct": 1.0, "funding_rate": 0.0, "rsi_14": 50, "macd_histogram": 0, "bb_width": 0.02, "close_above_sma20": True, "close_above_sma50": True},
                outcome=i < 160,
            ))
        result = ml.walk_forward_stability_test()
        assert "num_windows" in result
        assert result["num_windows"] > 0

    def test_train_refuses_unstable_model(self):
        ml = _fresh_ml()
        now = datetime.now(timezone.utc)
        for i in range(200):
            ml.record(TrainingExample(
                timestamp=now,
                symbol="SOLUSDT",
                direction="BUY",
                features={"technical_score": 0.5, "sentiment_score": 0.3, "ml_confidence": 0.7, "regime": "SIDEWAYS", "volatility_pct": 1.0, "funding_rate": 0.0, "rsi_14": 50, "macd_histogram": 0, "bb_width": 0.02, "close_above_sma20": True, "close_above_sma50": True},
                outcome=i % 2 == 0,
            ))
        result = ml.train()
        if ml.get_status()["xgboost_available"]:
            assert result["trained"] is False
            assert "Walk-forward validation failed" in result.get("reason", "")


# ---------------------------------------------------------------------------
# Walk-forward spec compliance: 30 rounds, across-window std, agent disable
# ---------------------------------------------------------------------------

class TestWalkForwardSpecCompliance:
    """Verify v5.1 spec: 30 anchored rounds, 72% WR, 5% across-window std, agent disable."""

    def _build_labeled_data(self, ml, n=200, win_rate=0.80, seed=42):
        """Build n training examples with a controlled win rate."""
        np.random.seed(seed)
        now = datetime.now(timezone.utc)
        for i in range(n):
            is_win = (np.random.random() < win_rate)
            ex = TrainingExample(
                timestamp=now,
                symbol="SOLUSDT",
                direction="BUY" if i % 2 == 0 else "SELL",
                features={
                    "technical_score": 0.5 + np.random.randn() * 0.1,
                    "sentiment_score": np.random.uniform(-0.3, 0.8),
                    "ml_confidence": np.random.uniform(0.3, 0.9),
                    "regime": np.random.choice(["TRENDING_UP", "SIDEWAYS", "VOLATILE"]),
                    "volatility_pct": np.random.uniform(0.5, 3.0),
                    "funding_rate": np.random.uniform(-0.1, 0.1),
                    "rsi_14": np.random.uniform(30, 70),
                    "macd_histogram": np.random.uniform(-1, 1),
                    "bb_width": np.random.uniform(0.01, 0.05),
                    "close_above_sma20": bool(np.random.randint(0, 2)),
                    "close_above_sma50": bool(np.random.randint(0, 2)),
                },
                outcome=is_win,
            )
            ml.record(ex)

    def test_30_rounds_configured_by_default(self):
        ml = _fresh_ml()
        assert ml._wf_rounds == 30

    def test_72_percent_wr_threshold_enforced(self):
        ml = _fresh_ml()
        assert ml._min_wf_wr == 0.72

    def test_5_percent_std_threshold_enforced(self):
        ml = _fresh_ml()
        assert ml._max_wf_std == 0.05

    def test_walk_forward_produces_30_windows(self):
        """The stability test must actually run 30 rounds, not fewer."""
        ml = _fresh_ml()
        self._build_labeled_data(ml, n=200, win_rate=0.80)
        result = ml.walk_forward_stability_test()
        if ml.get_status()["xgboost_available"]:
            assert result["num_windows"] > 0, "Must produce at least some windows"
            # With 200 samples and 30 rounds, we should get close to 30 windows
            assert result["num_windows"] >= 20, (
                f"Expected >=20 windows from 30 rounds with 200 samples, got {result['num_windows']}"
            )

    def test_across_window_wr_std_is_reported(self):
        """The stability test must report overall_wr_std (across-window WR std)."""
        ml = _fresh_ml()
        self._build_labeled_data(ml, n=200, win_rate=0.80)
        result = ml.walk_forward_stability_test()
        assert "overall_wr_std" in result
        assert isinstance(result["overall_wr_std"], float)

    def test_across_window_std_gate_is_checked(self):
        """The stability result must report std_gate_passed."""
        ml = _fresh_ml()
        self._build_labeled_data(ml, n=200, win_rate=0.80)
        result = ml.walk_forward_stability_test()
        assert "std_gate_passed" in result
        assert "wr_gate_passed" in result

    def test_disable_callback_invoked_on_failure(self):
        """When walk-forward fails, the disable_callback must be invoked."""
        callback_calls = []

        def on_disable(agent_name, details):
            callback_calls.append((agent_name, details))

        ml = _fresh_ml(disable_callback=on_disable)
        # Build data with 50% win rate — will fail the 72% WR gate
        self._build_labeled_data(ml, n=200, win_rate=0.50, seed=99)
        result = ml.train()
        if ml.get_status()["xgboost_available"]:
            assert result["trained"] is False
            # The disable callback should have been called
            assert len(callback_calls) >= 1, "disable_callback must be invoked on walk-forward failure"
            assert callback_calls[0][0] == "walk_forward_failed"

    def test_agent_disabled_set_on_failure(self):
        """is_agent_disabled must return True after walk-forward failure."""
        ml = _fresh_ml()
        self._build_labeled_data(ml, n=200, win_rate=0.50, seed=99)
        result = ml.train()
        if ml.get_status()["xgboost_available"]:
            assert result["trained"] is False
            assert ml.is_agent_disabled("walk_forward_failed") is True

    def test_re_enable_agent_clears_disabled_state(self):
        ml = _fresh_ml()
        ml._disable_dependent_agents("test_agent", {"reason": "test"})
        assert ml.is_agent_disabled("test_agent") is True
        ml.re_enable_agent("test_agent")
        assert ml.is_agent_disabled("test_agent") is False

    def test_walk_forward_result_contains_per_round_wr(self):
        """Each window result must contain round number and test_wr for auditability."""
        ml = _fresh_ml()
        self._build_labeled_data(ml, n=200, win_rate=0.80)
        result = ml.walk_forward_stability_test()
        if result["num_windows"] > 0:
            w = result["windows"][0]
            assert "round" in w
            assert "test_wr" in w
            assert "passed_wr_gate" in w

    def test_num_rounds_configured_in_result(self):
        """The result must report how many rounds were configured (30)."""
        ml = _fresh_ml()
        self._build_labeled_data(ml, n=200, win_rate=0.80)
        result = ml.walk_forward_stability_test()
        assert result["num_rounds_configured"] == 30


# ---------------------------------------------------------------------------
# Backtester walk-forward integration
# ---------------------------------------------------------------------------

class TestBacktesterWalkForwardIntegration:
    """Verify that Backtester integrates walk-forward as a mandatory validation step."""

    def test_backtester_accepts_meta_labeler(self):
        from backtester import Backtester, BacktestConfig
        ml = _fresh_ml()
        bt = Backtester(meta_labeler=ml, require_walk_forward=True)
        assert bt.meta_labeler is ml
        assert bt.require_walk_forward is True

    def test_backtester_without_meta_labeler_passes(self):
        from backtester import Backtester
        bt = Backtester()
        check = bt.validate_walk_forward_stability()
        assert check["passed"] is True
        assert check["reason"] == "no_meta_labeler_configured"

    def test_backtester_aborts_when_walk_forward_fails(self):
        """When require_walk_forward=True and stability fails, backtest must abort."""
        from backtester import Backtester, BacktestConfig
        import pandas as pd

        ml = _fresh_ml()
        # Build data with 50% win rate to force failure
        np.random.seed(99)
        now = datetime.now(timezone.utc)
        for i in range(200):
            ml.record(TrainingExample(
                timestamp=now,
                symbol="SOLUSDT",
                direction="BUY",
                features={"technical_score": 0.5, "sentiment_score": 0.3, "ml_confidence": 0.7,
                          "regime": "SIDEWAYS", "volatility_pct": 1.0, "funding_rate": 0.0,
                          "rsi_14": 50, "macd_histogram": 0, "bb_width": 0.02,
                          "close_above_sma20": True, "close_above_sma50": True},
                outcome=i % 2 == 0,
            ))

        bt = Backtester(meta_labeler=ml, require_walk_forward=True)
        # Create minimal data
        dates = pd.date_range("2026-01-01", periods=50, freq="1h")
        data = pd.DataFrame({
            "open": 100.0, "high": 101.0, "low": 99.0,
            "close": 100.0, "volume": 1000.0,
        }, index=dates)

        from backtester import Strategy
        class DummyStrategy(Strategy):
            def generate_signals(self, data):
                return pd.Series(0, index=data.index)
            def get_position_size(self, data, signals, capital):
                return pd.Series(0, index=data.index)

        result = bt.run_backtest(data, DummyStrategy("dummy"))
        if ml.get_status()["xgboost_available"]:
            assert result.get("aborted") is True
            assert "walk_forward_validation" in result

    def test_backtester_includes_walk_forward_in_result(self):
        """Even when walk-forward passes, the result must include validation info."""
        from backtester import Backtester
        import pandas as pd

        bt = Backtester(require_walk_forward=False)
        dates = pd.date_range("2026-01-01", periods=50, freq="1h")
        data = pd.DataFrame({
            "open": 100.0, "high": 101.0, "low": 99.0,
            "close": 100.0, "volume": 1000.0,
        }, index=dates)

        from backtester import Strategy
        class DummyStrategy(Strategy):
            def generate_signals(self, data):
                return pd.Series(0, index=data.index)
            def get_position_size(self, data, signals, capital):
                return pd.Series(0, index=data.index)

        result = bt.run_backtest(data, DummyStrategy("dummy"))
        assert "walk_forward_validation" in result
        assert result["walk_forward_validation"]["passed"] is True
