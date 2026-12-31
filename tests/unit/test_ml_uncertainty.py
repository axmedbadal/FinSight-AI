"""ML-1 regression tests: trained uncertainty, calibration metrics and OOS guards.

Covers:
- Gaussian NLL objective updating/driving the uncertainty heads.
- Chronological OOS validation split marker and ordering.
- Ensemble evaluation metrics: NLL, coverage, coverage error, interval Brier,
  multi-level calibration error, mean std, sample count.
- Refusal to evaluate a non-chronological loader by default.
- ModelCalibrator Brier/ECE evaluation.
- HeterogeneousEnsemble chronological meta-train/calibration split (no
  in-sample conformal residuals from the Ridge meta-learner).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from torch.utils.data import DataLoader, TensorDataset

import heterogeneous_ensemble as het_mod
from heterogeneous_ensemble import HeterogeneousEnsemble
from ml_trainer import (
    DEFAULT_COVERAGE_LEVELS,
    LOG_VAR_MAX,
    LOG_VAR_MIN,
    DataPreprocessor,
    EnsemblePredictor,
    ModelCalibrator,
    ModelConfig,
    ModelTrainer,
    PricePredictionModel,
    _normal_z_score,
    brier_score,
    clamp_log_variance,
    expected_calibration_error,
    gaussian_nll_loss,
)


def _features_frame(rows: int = 140) -> Any:
    import pandas as pd

    rng = np.random.default_rng(7)
    t = np.arange(rows, dtype=float)
    close = 100.0 + 0.25 * t + np.sin(t / 7.0) * 0.8
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=rows, freq="h"),
            "f1": close + rng.normal(0, 0.1, rows),
            "f2": np.sin(t / 10.0),
            "f3": np.cos(t / 15.0),
            "close": close,
        }
    )


def _tiny_config(**overrides) -> ModelConfig:
    settings = dict(
        model_type="lstm",
        input_features=3,
        sequence_length=5,
        hidden_dim=8,
        num_layers=1,
        dropout=0.0,
        attention_dim=4,
        num_heads=2,
        batch_size=8,
        learning_rate=0.01,
        num_epochs=2,
        patience=10,
        min_delta=0.0,
        prediction_horizons=[1],
        confidence_interval=0.95,
    )
    settings.update(overrides)
    return ModelConfig(**settings)


@pytest.mark.unit
class TestUncertaintyLoss:
    def test_gaussian_nll_matches_manual_formula(self) -> None:
        pred = torch.tensor([1.0, 2.0, 3.0])
        target = torch.tensor([1.5, 1.0, 4.0])
        log_var = torch.tensor([0.0, -1.0, 1.0])

        loss = gaussian_nll_loss(pred, target, log_var)

        np_pred = pred.numpy()
        np_target = target.numpy()
        np_log_var = log_var.numpy()
        expected = 0.5 * np.mean(
            np.log(2.0 * np.pi)
            + np_log_var
            + np.exp(-np_log_var) * (np_target - np_pred) ** 2
        )
        assert float(loss) == pytest.approx(float(expected), rel=1e-6)

    def test_gaussian_nll_is_finite_for_extreme_log_variance(self) -> None:
        loss = gaussian_nll_loss(
            torch.zeros(4),
            torch.ones(4),
            torch.tensor([-1000.0, -100.0, 100.0, 1000.0]),
        )
        assert torch.isfinite(loss)

    def test_clamp_log_variance_bounds(self) -> None:
        clamped = clamp_log_variance(torch.tensor([-1000.0, 0.5, 1000.0]))
        assert float(clamped[0]) == pytest.approx(LOG_VAR_MIN)
        assert float(clamped[1]) == pytest.approx(0.5)
        assert float(clamped[2]) == pytest.approx(LOG_VAR_MAX)

    def test_gaussian_nll_gradients_reach_uncertainty_head(self) -> None:
        model = PricePredictionModel(_tiny_config())
        x = torch.randn(4, 5, 3)
        output = model(x)
        pred = output["predictions"]["1"].reshape(-1)
        target = torch.randn(4)
        log_var = output["uncertainties"]["1"]["log_var"].reshape(-1)

        loss = gaussian_nll_loss(pred, target, log_var)
        loss.backward()

        grads = [
            p.grad for p in model.uncertainty_heads["1"].parameters() if p.grad is not None
        ]
        assert grads, "uncertainty head must receive gradients from NLL"
        assert any(float(g.abs().sum()) > 0 for g in grads)
        assert all(torch.isfinite(g).all() for g in grads)

    def test_training_updates_uncertainty_head_and_reports_nll_coverage(self, tmp_path) -> None:
        config = _tiny_config()
        trainer = ModelTrainer(config, model_dir=str(tmp_path))
        df = _features_frame()
        train_loader, val_loader = trainer.prepare_data(df)
        model = trainer.create_model()
        unc_before = [
            p.detach().clone() for p in model.uncertainty_heads["1"].parameters()
        ]

        metrics = trainer.train_single_model(train_loader, val_loader, model)

        unc_after = list(model.uncertainty_heads["1"].parameters())
        assert any(
            not torch.allclose(before, after.detach())
            for before, after in zip(unc_before, unc_after)
        ), "uncertainty head parameters must be updated during training"
        assert np.isfinite(metrics.final_val_metrics["horizon_1_nll"])
        assert 0.0 <= metrics.final_val_metrics["horizon_1_coverage"] <= 1.0
        assert "horizon_1_nll" in metrics.val_metrics
        assert len(metrics.val_metrics["horizon_1_coverage"]) == metrics.epoch_completed


@pytest.mark.unit
class TestCalibrationMetricHelpers:
    def test_normal_z_score(self) -> None:
        assert _normal_z_score(0.95) == pytest.approx(1.9599639845, rel=1e-6)
        assert _normal_z_score(0.80) == pytest.approx(1.2815515655, rel=1e-6)
        assert _normal_z_score(0.0) == pytest.approx(1.96)
        assert _normal_z_score(1.0) == pytest.approx(1.96)
        assert _normal_z_score("bad") == pytest.approx(1.96)

    def test_brier_score(self) -> None:
        probs = np.array([0.9, 0.1, 0.6])
        outcomes = np.array([1, 0, 0])
        expected = float(np.mean([0.01, 0.01, 0.36]))
        assert brier_score(probs, outcomes) == pytest.approx(expected)
        assert brier_score([], []) == 0.0
        assert brier_score([0.5], [1, 0]) == 0.0

    def test_expected_calibration_error(self) -> None:
        assert expected_calibration_error(
            np.array([1.0, 0.0]), np.array([1, 0])
        ) == pytest.approx(0.0)
        assert expected_calibration_error(
            np.array([0.8, 0.2]), np.array([0, 1])
        ) == pytest.approx(0.8)
        assert expected_calibration_error([], []) == 0.0


@pytest.mark.unit
class TestChronologicalHoldout:
    def test_prepare_data_marks_chronological_holdout(self, tmp_path) -> None:
        trainer = ModelTrainer(
            _tiny_config(input_features=1), model_dir=str(tmp_path)
        )
        import pandas as pd

        df = pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=120, freq="h"),
                "x": np.arange(120, dtype=float),
                "close": 100.0 + np.arange(120, dtype=float) * 0.5,
            }
        )
        _, val_loader = trainer.prepare_data(df)

        assert getattr(val_loader, "_finsight_chronological_oos", False) is True
        split_meta = trainer._last_split
        assert split_meta["chronological_oos"] is True
        assert split_meta["train_rows"] == int(len(df) * 0.8)
        assert split_meta["validation_sequences"] > 0
        assert split_meta["train_sequences"] + split_meta["validation_sequences"] == len(df) - 5

        # Validation targets must be in chronological (monotone) order.
        targets = []
        for batch in val_loader:
            targets.extend(batch[1].reshape(-1).tolist())
        diffs = np.diff(np.asarray(targets, dtype=float))
        assert np.all(diffs >= -1e-6)


@pytest.mark.unit
class TestEvaluateEnsemble:
    def _setup(self, tmp_path):
        config = _tiny_config()
        trainer = ModelTrainer(config, model_dir=str(tmp_path))
        df = _features_frame(150)
        _, val_loader = trainer.prepare_data(df)
        models = [trainer.create_model(), trainer.create_model()]
        predictor = EnsemblePredictor(models, config)
        return trainer, predictor, val_loader

    def test_metrics_include_uncertainty_and_are_consistent(self, tmp_path) -> None:
        trainer, predictor, val_loader = self._setup(tmp_path)

        performance = trainer.evaluate_ensemble(predictor, val_loader)
        metrics = performance["1"]

        for key in (
            "mae",
            "rmse",
            "r2_score",
            "mape",
            "nll",
            "coverage",
            "coverage_error",
            "interval_brier",
            "uncertainty_ece",
            "multi_level_calibration_error",
            "mean_std",
            "n_samples",
            "chronological_oos",
        ):
            assert key in metrics, key
        for nominal in DEFAULT_COVERAGE_LEVELS:
            assert f"coverage_{int(round(nominal * 100))}" in metrics

        assert np.isfinite(metrics["nll"])
        assert 0.0 <= metrics["coverage"] <= 1.0
        assert 0.0 <= metrics["coverage_error"] <= 1.0
        assert 0.0 <= metrics["interval_brier"] <= 1.0
        assert 0.0 <= metrics["uncertainty_ece"] <= 1.0
        assert metrics["multi_level_calibration_error"] >= metrics["uncertainty_ece"] - 1e-12
        assert metrics["multi_level_calibration_error"] <= 1.0
        assert metrics["mean_std"] > 0.0
        assert metrics["chronological_oos"] == 1.0
        assert metrics["coverage_95"] == pytest.approx(metrics["coverage"])

        # Manually recompute coverage/NLL from the same loader & predictor.
        preds, stds, targets = [], [], []
        for batch in val_loader:
            out = predictor.predict(batch[0])
            preds.extend(np.asarray(out["predictions"]["1"]).reshape(-1))
            stds.extend(np.asarray(out["uncertainties"]["1"]["total_std"]).reshape(-1))
            targets.extend(batch[1].detach().cpu().numpy().reshape(-1))
        pred_actual = trainer.preprocessor.inverse_transform_target(np.array(preds))
        target_actual = trainer.preprocessor.inverse_transform_target(np.array(targets))
        std_actual = trainer.preprocessor.inverse_transform_target_std(np.array(stds))

        z = _normal_z_score(0.95)
        expected_cov = float(
            np.mean(np.abs(target_actual - pred_actual) <= z * std_actual)
        )
        assert metrics["coverage"] == pytest.approx(expected_cov)
        assert metrics["n_samples"] == float(len(pred_actual))

        expected_nll = float(
            0.5
            * np.mean(
                np.log(2.0 * np.pi)
                + 2.0 * np.log(np.maximum(std_actual, 1e-9))
                + ((target_actual - pred_actual) / np.maximum(std_actual, 1e-9)) ** 2
            )
        )
        assert metrics["nll"] == pytest.approx(expected_nll)

    def test_ensemble_uncertainty_std_matches_prediction_shape(self, tmp_path) -> None:
        config = _tiny_config()
        trainer = ModelTrainer(config, model_dir=str(tmp_path / "shapes"))
        models = [trainer.create_model(), trainer.create_model()]
        predictor = EnsemblePredictor(models, config)
        x = torch.randn(7, 5, 3)

        output = predictor.predict(x)

        preds = output["predictions"]["1"]
        std = output["uncertainties"]["1"]["total_std"]
        assert preds.shape == (7, 1)
        assert std.shape == preds.shape
        assert np.all(std >= 0)
        lower, upper = output["uncertainties"]["1"]["confidence_interval"]
        assert lower.shape == preds.shape == upper.shape
        assert np.allclose(lower, preds - _normal_z_score(0.95) * std)
        assert np.allclose(upper, preds + _normal_z_score(0.95) * std)

    def test_non_chronological_loader_is_rejected_by_default(self, tmp_path) -> None:
        trainer, predictor, _val_loader = self._setup(tmp_path)
        unmarked = DataLoader(
            TensorDataset(torch.randn(8, 5, 3), torch.randn(8)),
            batch_size=4,
            shuffle=False,
        )

        with pytest.raises(ValueError, match="chronological"):
            trainer.evaluate_ensemble(predictor, unmarked)

        # Explicit opt-out still works for callers that manage the split.
        performance = trainer.evaluate_ensemble(
            predictor, unmarked, require_chronological_oos=False
        )
        assert performance["1"]["chronological_oos"] == 0.0


def test_inverse_transform_target_std_scales_with_target_range() -> None:
    config = _tiny_config()
    pre = DataPreprocessor(config)
    values = np.linspace(100.0, 200.0, 50).reshape(-1, 1)
    pre.target_scaler.fit(values)
    std = pre.inverse_transform_target_std(np.array([0.1, 0.2]))
    assert np.allclose(std, np.array([0.1, 0.2]) * 100.0)


@pytest.mark.unit
class TestModelCalibratorEvaluation:
    def test_evaluate_reports_brier_and_ece(self) -> None:
        scores = np.linspace(-1.0, 1.0, 100)
        outcomes = (scores > 0).astype(int)
        calibrator = ModelCalibrator()
        calibrator.fit(scores, outcomes)

        metrics = calibrator.evaluate(scores, outcomes)

        assert metrics["n_samples"] == 100.0
        assert 0.0 <= metrics["brier_score"] <= 1.0
        assert 0.0 <= metrics["ece"] <= 1.0
        assert metrics["accuracy"] > 0.9
        assert 0.0 <= metrics["mean_probability"] <= 1.0
        assert metrics["base_rate"] == pytest.approx(0.5)

    def test_evaluate_empty_inputs_returns_zeros(self) -> None:
        metrics = ModelCalibrator().evaluate([], [])
        assert metrics["n_samples"] == 0.0
        assert metrics["brier_score"] == 0.0
        assert metrics["ece"] == 0.0


class _FakeLearner:
    """Deterministic constant predictor for fast ensemble-split tests."""

    def fit(self, X, y):
        self._value = float(np.mean(y))
        return self

    def predict(self, X):
        return np.full(X.shape[0], self._value)


class _FakeRidge:
    def __init__(self, alpha=1.0):
        self.alpha = alpha
        self.fit_rows = 0
        self.coef_ = None
        self._value = 0.0

    def fit(self, X, y):
        self.fit_rows = int(len(X))
        self.coef_ = np.zeros(X.shape[1])
        self._value = float(np.mean(y))
        return self

    def predict(self, X):
        return np.full(len(X), self._value)


@pytest.mark.unit
class TestHeterogeneousCalibrationSplit:
    def test_meta_learner_fit_only_on_earlier_slice_and_residuals_out_of_sample(
        self, tmp_path, monkeypatch
    ) -> None:
        if het_mod.Ridge is None:
            pytest.skip("scikit-learn not available")
        monkeypatch.setattr(het_mod, "Ridge", _FakeRidge)

        n = 140
        rng = np.random.default_rng(11)
        X = rng.normal(size=(n, 5, 3)).astype(np.float32)
        y = (X[:, -1, 0] * 0.5 + 0.2 * np.arange(n) / n).astype(np.float64)

        ens = HeterogeneousEnsemble(
            model_dir=str(tmp_path),
            walk_forward_rounds=5,
            calibration_fraction=0.25,
        )
        ens._base_learners = {"A": _FakeLearner()}
        monkeypatch.setattr(ens, "_create_fresh_learner", lambda _name: _FakeLearner())

        # Independent walk-forward pass to know the exact valid OOF rows.
        oof, _ = ens._walk_forward_cv(X, y)
        valid = ~np.isnan(oof).any(axis=1)
        y_valid = y[valid]
        n_valid = int(valid.sum())
        expected_cal = int(round(n_valid * 0.25))
        expected_meta = n_valid - expected_cal

        result = ens.train(X, y)

        assert result["trained"] is True
        assert result["meta_train_size"] == expected_meta
        assert result["calibration_size"] == expected_cal
        assert result["calibration_holdout_size"] == expected_cal
        assert result["calibration_holdout_chronological"] is True
        assert ens._meta_learner.fit_rows == expected_meta
        assert expected_meta + expected_cal == n_valid

        # Residuals must come from the held-out tail, not from rows the
        # meta-learner was fit on (which would leak in-sample errors).
        cal_mean = float(np.mean(y_valid[:expected_meta]))
        expected_residuals = np.abs(y_valid[expected_meta:] - cal_mean)
        assert np.allclose(ens._calibration_residuals, expected_residuals)

        status = ens.get_status()
        assert status["meta_train_size"] == expected_meta
        assert status["calibration_holdout_size"] == expected_cal
        assert status["calibration_holdout_chronological"] is True

    def test_invalid_calibration_fraction_falls_back(self, tmp_path) -> None:
        ens = HeterogeneousEnsemble(model_dir=str(tmp_path), calibration_fraction=0.0)
        assert ens._calibration_fraction == pytest.approx(0.2)
