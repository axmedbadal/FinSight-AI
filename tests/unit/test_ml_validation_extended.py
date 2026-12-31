"""Tests for extended B6 ML validation diagnostics (research-only)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml_validation import (
    DIRECTIONAL_FEATURE_COLS,
    EvaluationResult,
    evaluate_walk_forward_calibrated_classifier,
)
from ml_validation_extended import (
    ACCEPTANCE_CRITERIA,
    BaseRateModel,
    SignFeatureModel,
    ValidationSMAStrategy,
    baseline_factories,
    evaluate_cost_sensitivity,
    evaluate_model_acceptance,
    summarize_cost_result,
)


def _strong_result(**overrides) -> EvaluationResult:
    metrics = {
        "n": 2000,
        "accuracy": 0.60,
        "majority_baseline_accuracy": 0.50,
        "brier_skill_score": 0.05,
        "ece": 0.02,
    }
    folds = [
        {"fold": i, "brier_skill_score": 0.04, "n": 500} for i in range(4)
    ]
    regimes = {
        "VOLATILE": {
            "n": 1000,
            "accuracy": 0.59,
            "brier_skill_score": 0.03,
        }
    }
    kwargs = {
        "provenance": "binance_public_archive",
        "real_history": True,
        "metrics": metrics,
        "fold_metrics": folds,
        "regime_metrics": regimes,
        "calibrated": True,
        "profitability_claim": False,
    }
    kwargs.update(overrides)
    return EvaluationResult(**kwargs)


def _marginal_result(**overrides) -> EvaluationResult:
    metrics = {
        "n": 5792,
        "accuracy": 0.51899,
        "majority_baseline_accuracy": 0.50432,
        "brier_skill_score": 0.00066,
        "ece": 0.00423,
    }
    folds = [
        {"fold": 0, "brier_skill_score": 0.00069, "n": 1448},
        {"fold": 1, "brier_skill_score": 0.00259, "n": 1448},
        {"fold": 2, "brier_skill_score": -0.00199, "n": 1448},
        {"fold": 3, "brier_skill_score": 0.00131, "n": 1448},
    ]
    regimes = {
        "VOLATILE": {
            "n": 3011,
            "accuracy": 0.51212,
            "brier_skill_score": -0.00181,
        }
    }
    kwargs = {
        "provenance": "binance_public_archive",
        "real_history": True,
        "metrics": metrics,
        "fold_metrics": folds,
        "regime_metrics": regimes,
        "calibrated": True,
        "profitability_claim": False,
    }
    kwargs.update(overrides)
    return EvaluationResult(**kwargs)


@pytest.mark.unit
def test_acceptance_rejects_marginal_result_and_keeps_hold() -> None:
    decision = evaluate_model_acceptance(
        _marginal_result(), cost_aware_return=-0.3791
    )
    assert decision["accepted_as_research_candidate"] is False
    assert decision["production_model_approved"] is False
    assert decision["paper_action"] == "HOLD"
    assert decision["checks"]["calibration_gate_accepted"] is True
    assert decision["checks"]["brier_skill_score_meets_min"] is False
    # The marginal model beats majority accuracy by ~1.47pp, so that single
    # criterion passes while skill/fold/regime criteria fail.
    assert decision["checks"]["accuracy_uplift_meets_min"] is True
    # 3 of 4 folds have positive BSS (exactly 0.75), so that criterion passes;
    # pooled BSS, accuracy uplift, VOLATILE regime and cost gates still fail.
    assert decision["checks"]["positive_bss_fold_fraction_meets_min"] is True
    assert decision["checks"]["required_regimes_pass"] is False
    assert decision["checks"]["cost_aware_return_positive"] is False
    assert "brier_skill_score_meets_min" in decision["failed_criteria"]
    assert "required_regimes_pass" in decision["failed_criteria"]


@pytest.mark.unit
def test_acceptance_can_accept_strong_research_candidate_but_still_hold() -> None:
    decision = evaluate_model_acceptance(
        _strong_result(), cost_aware_return=0.05
    )
    assert decision["accepted_as_research_candidate"] is True
    assert decision["production_model_approved"] is False
    assert decision["paper_action"] == "HOLD"
    assert decision["failed_criteria"] == []
    assert decision["observed"]["positive_bss_folds"] == 4
    assert decision["observed"]["required_regimes"]["VOLATILE"]["passed"] is True


@pytest.mark.unit
def test_acceptance_requires_real_history_and_calibration() -> None:
    synthetic = evaluate_model_acceptance(
        _strong_result(provenance="synthetic_fixture", real_history=False),
        cost_aware_return=0.05,
    )
    assert synthetic["accepted_as_research_candidate"] is False
    assert "real_history" in synthetic["failed_criteria"]

    uncalibrated = evaluate_model_acceptance(
        _strong_result(calibrated=False), cost_aware_return=0.05
    )
    assert uncalibrated["accepted_as_research_candidate"] is False
    assert "calibration_gate_accepted" in uncalibrated["failed_criteria"]


@pytest.mark.unit
def test_acceptance_criteria_include_volatile_regime_and_min_skill() -> None:
    assert ACCEPTANCE_CRITERIA["required_regimes"] == ["VOLATILE"]
    assert ACCEPTANCE_CRITERIA["min_brier_skill_score"] >= 0.01
    assert ACCEPTANCE_CRITERIA["min_accuracy_uplift_vs_majority"] >= 0.01
    assert ACCEPTANCE_CRITERIA["requires_positive_cost_aware_return"] is True


@pytest.mark.unit
def test_baseline_factories_fit_and_predict_valid_probabilities() -> None:
    rng = np.random.default_rng(7)
    X = rng.normal(size=(240, len(DIRECTIONAL_FEATURE_COLS)))
    y = (X[:, 0] > 0).astype(int)
    factories = baseline_factories()
    assert set(factories) == {
        "base_rate",
        "persistence_ret_1",
        "trend_follow_24",
        "logistic_regression",
        "hist_gradient_boosting",
        "random_forest",
    }
    for name, factory in factories.items():
        model = factory()
        model.fit(X[:180], y[:180])
        proba = np.asarray(model.predict_proba(X[180:]))
        assert proba.shape == (60, 2), name
        assert np.all(np.isfinite(proba)), name
        assert np.all(proba >= 0.0) and np.all(proba <= 1.0), name
        assert np.allclose(proba.sum(axis=1), 1.0), name

    base = BaseRateModel().fit(X[:180], y[:180])
    expected = float(np.mean(y[:180]))
    assert np.allclose(base.predict_proba(X[180:])[:, 1], expected)

    sign = SignFeatureModel(0).fit(X[:180], y[:180])
    assert sign.predict_proba(X[180:])[:, 1].min() >= 0.0
    assert sign.predict_proba(X[180:])[:, 1].max() <= 1.0


@pytest.mark.unit
def test_synthetic_signal_separates_baseline_from_logistic() -> None:
    rng = np.random.default_rng(2026)
    rows = 1200
    ts = pd.date_range("2025-01-01", periods=rows, freq="h", tz="UTC")
    strength = rng.normal(size=rows)
    prob = 1.0 / (1.0 + np.exp(-(2.5 * strength)))
    label = (rng.random(rows) < prob).astype(int)
    frame = pd.DataFrame(
        {
            "timestamp": ts,
            "f1": strength,
            "label": label,
            "regime": np.where(strength >= 0, "TRENDING_UP", "VOLATILE"),
        }
    )
    common = dict(
        feature_cols=["f1"],
        label_col="label",
        regime_col="regime",
        n_folds=4,
        calibration_fraction=0.25,
        min_calibration_size=40,
        min_oos_samples=100,
        provenance="synthetic_fixture",
        real_history=False,
    )
    base = evaluate_walk_forward_calibrated_classifier(
        frame, model_factory=BaseRateModel, **common
    )
    logit = evaluate_walk_forward_calibrated_classifier(
        frame, model_factory=baseline_factories()["logistic_regression"], **common
    )
    assert base.metrics["brier_skill_score"] < 0.01
    assert logit.metrics["brier_skill_score"] > base.metrics["brier_skill_score"]
    # Synthetic provenance must never pass acceptance even with a learned signal.
    decision = evaluate_model_acceptance(logit, cost_aware_return=0.05)
    assert decision["accepted_as_research_candidate"] is False
    assert "real_history" in decision["failed_criteria"]
    assert decision["paper_action"] == "HOLD"


@pytest.mark.unit
def test_cost_sensitivity_profiles_are_ordered_and_identical_folds() -> None:
    rng = np.random.default_rng(11)
    rows = 360
    ts = pd.date_range("2025-01-01", periods=rows, freq="h", tz="UTC")
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, size=rows)))
    ohlcv = pd.DataFrame(
        {
            "timestamp": ts,
            "open": close,
            "high": close * 1.003,
            "low": close * 0.997,
            "close": close,
            "volume": rng.uniform(10.0, 100.0, size=rows),
        }
    )
    result = evaluate_cost_sensitivity(
        ohlcv, n_folds=3, provenance="synthetic_fixture", real_history=False
    )
    profiles = result["profiles"]
    assert set(profiles) == {
        "zero_cost_next_bar",
        "baseline_realistic",
        "elevated_stress",
    }
    for prof in profiles.values():
        assert prof["profitability_claim"] is False
        assert len(prof["folds"]) == 3
        assert prof["total_trades"] >= 0
    zero = profiles["zero_cost_next_bar"]
    base = profiles["baseline_realistic"]
    stressed = profiles["elevated_stress"]
    assert zero["total_transaction_cost"] == 0.0
    assert base["total_transaction_cost"] >= zero["total_transaction_cost"]
    assert stressed["total_transaction_cost"] >= base["total_transaction_cost"]
    assert stressed["mean_total_return"] <= zero["mean_total_return"]
    # Same chronological fold boundaries across cost profiles.
    assert [f["test_start"] for f in zero["folds"]] == [
        f["test_start"] for f in stressed["folds"]
    ]
    assert isinstance(ValidationSMAStrategy(), object)
    summary = summarize_cost_result(
        {
            "folds": zero["folds"],
            "mean_total_return": zero["mean_total_return"],
            "total_trades": zero["total_trades"],
            "provenance": "synthetic_fixture",
            "real_history": False,
        },
        {"commission": 0.0},
    )
    assert summary["positive_cost_aware_return"] is (
        zero["mean_total_return"] > 0.0 and zero["total_trades"] > 0
    )
