"""Tests for Phase 2 infrastructure: heterogeneous ensemble, conformal prediction,
SHAP explainability, sentiment providers, and database abstraction layer."""

import tempfile

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Heterogeneous Ensemble
# ---------------------------------------------------------------------------

class TestHeterogeneousEnsemble:
    def _make_data(self, n=150, input_dim=5, seed=42):
        np.random.seed(seed)
        X = np.random.randn(n, 10, input_dim).astype(np.float32)
        y = (X[:, -1, 0] * 0.5 + X[:, -1, 1] * 0.3 + np.random.randn(n) * 0.1).astype(np.float32)
        return X, y

    def test_init(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble
        ens = HeterogeneousEnsemble(model_dir=tempfile.mkdtemp())
        assert ens._wf_rounds == 30
        assert ens._confidence_level == 0.95

    def test_base_learners_initialized(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble
        ens = HeterogeneousEnsemble(model_dir=tempfile.mkdtemp())
        # At least XGBoost should be available
        if not ens._base_learners:
            pytest.skip("No base learners available (need torch/xgboost)")
        assert len(ens._base_learners) >= 1

    def test_untrained_predict_returns_zeros(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble
        ens = HeterogeneousEnsemble(model_dir=tempfile.mkdtemp())
        X = np.random.randn(1, 10, 5).astype(np.float32)
        pred = ens.predict(X)
        assert pred.point_prediction == 0.0
        assert pred.model_version == 0

    def test_train_with_sufficient_data(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble

        # Keep the walk-forward/stacking path covered while bounding runtime:
        # the production defaults (50 epochs, 200 trees) make this single test
        # exceed the CI per-test timeout on slower CPUs.
        ens = HeterogeneousEnsemble(
            model_dir=tempfile.mkdtemp(),
            walk_forward_rounds=3,
            lstm_config={"hidden_dim": 16, "num_layers": 1, "epochs": 5},
            xgb_config={"n_estimators": 10, "max_depth": 3},
            tabnet_config={"max_epochs": 5},
        )
        X, y = self._make_data(n=120)
        if not ens._base_learners:
            pytest.skip("No base learners available")
        result = ens.train(X, y)
        # Should either train successfully or fail gracefully
        assert "trained" in result
        if result["trained"]:
            assert "version" in result
            assert "base_learners" in result
            assert "meta_weights" in result
            assert "walk_forward_rounds" in result

    def test_get_status(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble
        ens = HeterogeneousEnsemble(model_dir=tempfile.mkdtemp())
        status = ens.get_status()
        assert "trained" in status
        assert "version" in status
        assert "base_learners" in status
        assert "confidence_level" in status

    def test_walk_forward_results(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble
        ens = HeterogeneousEnsemble(model_dir=tempfile.mkdtemp())
        results = ens.get_walk_forward_results()
        assert isinstance(results, list)

    def test_30_rounds_configured(self):
        from heterogeneous_ensemble import HeterogeneousEnsemble
        ens = HeterogeneousEnsemble(model_dir=tempfile.mkdtemp())
        assert ens._wf_rounds == 30


class TestBaseLearners:
    def test_xgboost_base_learner(self):
        import importlib.util

        from heterogeneous_ensemble import XGBoostBaseLearner
        if importlib.util.find_spec("xgboost") is None:
            pytest.skip("XGBoost not installed")

        learner = XGBoostBaseLearner(n_estimators=10, max_depth=3, learning_rate=0.1)
        X = np.random.randn(50, 10, 5).astype(np.float32)
        y = np.random.randn(50).astype(np.float32)
        learner.fit(X, y)
        preds = learner.predict(X[:5])
        assert preds.shape == (5,)

    def test_lstm_base_learner(self):
        import importlib.util

        from heterogeneous_ensemble import LSTMBaseLearner
        if importlib.util.find_spec("torch") is None:
            pytest.skip("PyTorch not installed")

        learner = LSTMBaseLearner(input_dim=5, hidden_dim=16, num_layers=1, epochs=5)
        X = np.random.randn(50, 10, 5).astype(np.float32)
        y = np.random.randn(50).astype(np.float32)
        learner.fit(X, y)
        preds = learner.predict(X[:5])
        assert preds.shape == (5,)

    def test_tabnet_base_learner(self):
        import importlib.util

        from heterogeneous_ensemble import TabNetBaseLearner
        if importlib.util.find_spec("pytorch_tabnet") is None:
            pytest.skip("pytorch_tabnet not installed")

        learner = TabNetBaseLearner(max_epochs=5)
        X = np.random.randn(50, 10, 5).astype(np.float32)
        y = np.random.randn(50).astype(np.float32)
        learner.fit(X, y)
        preds = learner.predict(X[:5])
        assert preds.shape == (5,)


# ---------------------------------------------------------------------------
# Conformal Prediction
# ---------------------------------------------------------------------------

class TestConformalPredictor:
    def test_init(self):
        from conformal_prediction import ConformalPredictor
        cp = ConformalPredictor(confidence_level=0.95)
        assert cp._confidence_level == 0.95
        assert cp._alpha == pytest.approx(0.05)

    def test_invalid_confidence_level(self):
        from conformal_prediction import ConformalPredictor
        with pytest.raises(ValueError):
            ConformalPredictor(confidence_level=0.0)
        with pytest.raises(ValueError):
            ConformalPredictor(confidence_level=1.0)

    def test_fit_and_predict(self):
        from conformal_prediction import ConformalPredictor
        cp = ConformalPredictor(confidence_level=0.9)
        residuals = np.abs(np.random.randn(100))
        cp.fit(residuals)
        interval = cp.predict(0.5)
        assert interval.lower < 0.5 < interval.upper
        assert interval.width > 0
        assert interval.confidence_level == 0.9
        assert interval.method == "split_conformal"
        assert interval.n_calibration == 100

    def test_unfitted_returns_degenerate_interval(self):
        from conformal_prediction import ConformalPredictor
        cp = ConformalPredictor()
        interval = cp.predict(1.0)
        assert interval.lower == 1.0
        assert interval.upper == 1.0

    def test_coverage_check(self):
        from conformal_prediction import ConformalPredictor
        np.random.seed(42)
        y_true = np.random.randn(200)
        y_pred = y_true + np.random.randn(200) * 0.5
        cal_residuals = np.abs(y_true[:100] - y_pred[:100])
        cp = ConformalPredictor(confidence_level=0.9)
        cp.fit(cal_residuals)
        coverage = cp.coverage_check(y_true[100:], y_pred[100:])
        # Coverage should be close to 0.9
        assert coverage > 0.7  # generous bound for small sample

    def test_get_status(self):
        from conformal_prediction import ConformalPredictor
        cp = ConformalPredictor(confidence_level=0.95)
        status = cp.get_status()
        assert status["fitted"] is False
        assert status["confidence_level"] == 0.95
        assert status["method"] == "split_conformal"


class TestCVPlusConformalPredictor:
    def test_init(self):
        from conformal_prediction import CVPlusConformalPredictor
        cp = CVPlusConformalPredictor(confidence_level=0.9)
        assert cp._confidence_level == 0.9

    def test_fit_and_predict(self):
        from conformal_prediction import CVPlusConformalPredictor
        cp = CVPlusConformalPredictor(confidence_level=0.9)
        oof = np.random.randn(100)
        y = np.random.randn(100)
        cp.fit(oof, y)
        interval = cp.predict(0.5)
        assert interval.lower <= 0.5 <= interval.upper
        assert interval.method == "cv_plus"

    def test_empty_data(self):
        from conformal_prediction import CVPlusConformalPredictor
        cp = CVPlusConformalPredictor()
        interval = cp.predict(1.0)
        assert interval.lower == 1.0
        assert interval.upper == 1.0


# ---------------------------------------------------------------------------
# SHAP Explainer
# ---------------------------------------------------------------------------

class TestShapExplainer:
    def test_init(self):
        from shap_explainer import ShapExplainer
        explainer = ShapExplainer(n_background_samples=20)
        assert explainer._n_background == 20
        assert explainer._fitted is False

    def test_fit(self):
        from shap_explainer import ShapExplainer
        X = np.random.randn(100, 10)
        explainer = ShapExplainer(n_background_samples=20)
        explainer.fit(X, feature_names=[f"f{i}" for i in range(10)])
        assert explainer._fitted is True
        assert len(explainer._feature_names) == 10
        assert len(explainer._background) == 20

    def test_explain_unfitted_returns_zeros(self):
        from shap_explainer import ShapExplainer
        explainer = ShapExplainer()
        result = explainer.explain(None, np.random.randn(5))
        assert all(v == 0.0 for v in result.values())

    def test_explain_by_ablation(self):
        from shap_explainer import ShapExplainer
        X = np.random.randn(100, 5)
        explainer = ShapExplainer(n_background_samples=20)
        explainer.fit(X, feature_names=[f"f{i}" for i in range(5)])

        # Use a simple model
        from sklearn.linear_model import LinearRegression
        y = X[:, 0] * 2 + X[:, 1] * 0.5
        model = LinearRegression()
        model.fit(X, y)

        shap_values = explainer.explain(model, X[:1], model_type="linear")
        assert isinstance(shap_values, dict)
        assert len(shap_values) == 5
        # Feature 0 should have the largest SHAP value (coefficient 2)
        assert abs(shap_values["f0"]) >= abs(shap_values["f1"])

    def test_explain_ensemble_aggregation(self):
        from shap_explainer import ShapExplainer
        explainer = ShapExplainer()
        base_shap = {
            "LSTM": {"f0": 0.1, "f1": 0.2, "f2": 0.0},
            "XGBoost": {"f0": 0.3, "f1": 0.1, "f2": 0.05},
            "TabNet": {"f0": 0.2, "f1": 0.15, "f2": 0.02},
        }
        meta_weights = {"LSTM": 0.3, "XGBoost": 0.5, "TabNet": 0.2}
        aggregated = explainer.explain_ensemble(base_shap, meta_weights)
        assert "f0" in aggregated
        assert "f1" in aggregated
        # f0 should have the highest aggregated value
        assert aggregated["f0"] > aggregated["f1"]

    def test_format_shap_for_api(self):
        from shap_explainer import format_shap_for_api
        shap_values = {"f0": 0.5, "f1": -0.3, "f2": 0.1, "f3": -0.05}
        formatted = format_shap_for_api(shap_values, top_n=2)
        assert "top_positive" in formatted
        assert "top_negative" in formatted
        assert "summary" in formatted
        assert len(formatted["top_positive"]) <= 2
        assert len(formatted["top_negative"]) <= 2
        assert formatted["top_positive"][0]["feature"] == "f0"

    def test_get_status(self):
        from shap_explainer import ShapExplainer
        explainer = ShapExplainer()
        status = explainer.get_status()
        assert "fitted" in status
        assert "shap_available" in status


# ---------------------------------------------------------------------------
# Sentiment Providers
# ---------------------------------------------------------------------------

class TestSentimentProviders:
    def test_lunarcrush_provider_init(self):
        from sentiment_providers import LunarCrushProvider
        p = LunarCrushProvider(api_key="test_key")
        assert p.name == "lunarcrush"
        assert p.category == "social"
        assert p._enabled is True

    def test_lunarcrush_disabled_without_key(self):
        from sentiment_providers import LunarCrushProvider
        p = LunarCrushProvider(api_key="")
        assert p._enabled is False

    def test_santiment_provider_init(self):
        from sentiment_providers import SantimentProvider
        p = SantimentProvider(api_key="test_key")
        assert p.name == "santiment"
        assert p.category == "onchain"

    def test_santiment_symbol_to_slug(self):
        from sentiment_providers import SantimentProvider
        p = SantimentProvider(api_key="test")
        assert p._symbol_to_slug("SOLUSDT") == "solana"
        assert p._symbol_to_slug("XRPUSDT") == "ripple"
        assert p._symbol_to_slug("ADAUSDT") == "cardano"

    def test_cryptopanic_provider_init(self):
        from sentiment_providers import CryptoPanicProvider
        p = CryptoPanicProvider(auth_token="test_token")
        assert p.name == "cryptopanic"
        assert p.category == "news"

    def test_cryptopanic_disabled_without_token(self):
        from sentiment_providers import CryptoPanicProvider
        p = CryptoPanicProvider(auth_token="")
        assert p._enabled is False


class TestProviderManager:
    def test_init_empty_config(self):
        from sentiment_providers import ProviderManager
        pm = ProviderManager(config={})
        # Free providers (CoinGecko, Fear&Greed, RSS, CryptoCompare) load by default
        assert len(pm._providers) >= 4  # 4 free providers
        assert "coingecko" in pm._providers
        assert "fear_greed" in pm._providers
        assert "rss_news" in pm._providers
        assert "cryptocompare" in pm._providers

    def test_init_with_providers(self):
        from sentiment_providers import ProviderManager
        config = {
            "sentiment_providers": {
                "lunarcrush": {"enabled": True, "api_key": "test"},
                "cryptopanic": {"enabled": True, "auth_token": "test"},
            }
        }
        pm = ProviderManager(config=config)
        assert "lunarcrush" in pm._providers
        assert "cryptopanic" in pm._providers

    def test_get_status(self):
        from sentiment_providers import ProviderManager
        pm = ProviderManager(config={})
        status = pm.get_status()
        assert "providers" in status
        assert "provider_health" in status
        assert "data_gaps" in status


class TestDataGapMonitor:
    def test_record_and_check(self):
        from sentiment_providers import DataGapMonitor
        monitor = DataGapMonitor(expected_interval_seconds=300, max_gap_pct=0.005)
        # Record 200 successes and 1 failure = 0.5% gap
        for _ in range(200):
            monitor.record_fetch("SOLUSDT", "news", True)
        monitor.record_fetch("SOLUSDT", "news", False)
        gap_pct = monitor.get_gap_pct("SOLUSDT", "news")
        assert gap_pct == pytest.approx(1/201, abs=0.01)
        # 1/201 ≈ 0.5% which is at the threshold boundary
        # Now test with a clear failure: 10 failures out of 100 = 10% >> 0.5%
        monitor2 = DataGapMonitor(expected_interval_seconds=300, max_gap_pct=0.005)
        for _ in range(90):
            monitor2.record_fetch("SOLUSDT", "news", True)
        for _ in range(10):
            monitor2.record_fetch("SOLUSDT", "news", False)
        assert not monitor2.is_within_threshold("SOLUSDT", "news")  # 10% > 0.5%

    def test_no_data_returns_zero_gap(self):
        from sentiment_providers import DataGapMonitor
        monitor = DataGapMonitor()
        assert monitor.get_gap_pct("SOLUSDT", "news") == 0.0

    def test_get_status(self):
        from sentiment_providers import DataGapMonitor
        monitor = DataGapMonitor()
        monitor.record_fetch("SOLUSDT", "news", True)
        status = monitor.get_status()
        assert "monitored_keys" in status
        assert "gaps" in status
        assert "SOLUSDT:news" in status["monitored_keys"]


# ---------------------------------------------------------------------------
# Database Abstraction Layer
# ---------------------------------------------------------------------------

class TestDatabaseManager:
    def test_sqlite_backend(self):
        import os
        import tempfile

        from db_layer import DatabaseConfig, DatabaseManager
        db_path = os.path.join(tempfile.mkdtemp(), "test.db")
        config = DatabaseConfig(backend="sqlite", db_path=db_path)
        dm = DatabaseManager(config)
        assert dm.backend_name == "sqlite"
        assert dm.is_connected() is False

    def test_timescaledb_fallback_to_sqlite(self):
        from db_layer import DatabaseConfig, DatabaseManager
        # Without asyncpg installed, should fall back to SQLite
        config = DatabaseConfig(backend="timescaledb", database_url="postgresql://localhost/test")
        dm = DatabaseManager(config)
        import importlib.util
        # If asyncpg is not installed, it falls back
        if importlib.util.find_spec("asyncpg") is not None:
            # asyncpg is installed — should use timescaledb
            assert dm.backend_name == "timescaledb"
        else:
            assert dm.backend_name == "sqlite"

    def test_get_status(self):
        from db_layer import DatabaseManager
        dm = DatabaseManager()
        status = dm.get_status()
        assert "backend" in status
        assert "connected" in status
        assert "asyncpg_available" in status

    def test_factory_function(self):
        from db_layer import get_database_manager
        dm = get_database_manager({"backend": "sqlite", "db_path": "data/test.db"})
        assert dm.backend_name == "sqlite"

    def test_hypertable_list(self):
        from db_layer import HYPERTABLES
        assert "metrics" in HYPERTABLES
        assert "alerts" in HYPERTABLES
        assert "signal_performance" in HYPERTABLES
