"""B6 ML validation framework tests (research-only, synthetic fixtures)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml_validation import (
    DIRECTIONAL_FEATURE_COLS,
    LeakageError,
    brier_score,
    build_directional_dataset,
    chronological_split,
    chronological_train_calibration_test_split,
    classification_metrics,
    classification_uncertainty,
    cost_aware_backtest,
    decide_paper_action,
    evaluate_oos_backtest,
    evaluate_walk_forward_calibrated_classifier,
    evaluate_walk_forward_classifier,
    expanding_walk_forward_splits,
    expected_calibration_error,
    load_ohlcv_csv,
    regime_metrics,
)

ROOT = Path(__file__).resolve().parent.parent.parent


def _synthetic_frame(rows: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    ts = pd.date_range("2025-01-01", periods=rows, freq="h", tz="UTC")
    x1 = rng.normal(size=rows)
    x2 = rng.normal(size=rows)
    logit = 1.2 * x1 - 0.7 * x2
    prob = 1.0 / (1.0 + np.exp(-logit))
    y = (rng.random(rows) < prob).astype(int)
    regime = np.where(x1 >= 0, "TRENDING_UP", "SIDEWAYS")
    return pd.DataFrame(
        {"timestamp": ts, "f1": x1, "f2": x2, "label": y, "regime": regime}
    )


class _DeterministicModel:
    """Simple sklearn-compatible logistic-ish scorer for fold tests."""

    def __init__(self) -> None:
        self.weights: np.ndarray | None = None
        self.bias = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray):
        # One-step linear discriminant proxy: correlation with labels.
        Xc = X - X.mean(axis=0)
        yc = y.astype(float) - y.mean()
        denom = np.sum(Xc**2, axis=0) + 1e-6
        self.weights = (Xc.T @ yc) / denom
        self.bias = float(y.mean())
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        assert self.weights is not None
        score = X @ self.weights + self.bias
        prob = 1.0 / (1.0 + np.exp(-score))
        prob = np.clip(prob, 0.0, 1.0)
        return np.column_stack([1.0 - prob, prob])


@pytest.mark.unit
class TestChronologicalSplits:
    def test_split_is_ordered_and_disjoint(self) -> None:
        ts = pd.date_range("2025-01-01", periods=100, freq="h", tz="UTC")
        split = chronological_split(ts)
        assert split.train.max() < split.validation.min()
        assert split.validation.max() < split.test.min()
        assert len(set(split.train) | set(split.validation) | set(split.test)) == 100

    def test_unsorted_timestamps_rejected(self) -> None:
        ts = list(pd.date_range("2025-01-01", periods=10, freq="h", tz="UTC"))
        ts[3], ts[7] = ts[7], ts[3]
        with pytest.raises(LeakageError):
            chronological_split(ts)

    def test_walk_forward_folds_train_precedes_test_and_no_overlap(self) -> None:
        ts = pd.date_range("2025-01-01", periods=100, freq="h", tz="UTC")
        folds = expanding_walk_forward_splits(ts, n_folds=4, min_train_size=40, test_size=10)
        assert len(folds) == 4
        seen: set[int] = set()
        for fold in folds:
            assert ts[fold.train].max() < ts[fold.test].min()
            assert not (set(fold.test) & seen)
            seen.update(fold.test.tolist())
            assert fold.train[0] == 0  # expanding window

    def test_walk_forward_rejects_unsorted(self) -> None:
        ts = pd.date_range("2025-01-01", periods=50, freq="h", tz="UTC")
        with pytest.raises(LeakageError):
            expanding_walk_forward_splits(ts[::-1])

    def test_walk_forward_insufficient_samples(self) -> None:
        ts = pd.date_range("2025-01-01", periods=5, freq="h", tz="UTC")
        with pytest.raises(LeakageError):
            expanding_walk_forward_splits(ts, n_folds=4, min_train_size=4, test_size=2)


@pytest.mark.unit
class TestCalibrationAndMetrics:
    def test_ece_hand_calculated(self) -> None:
        y = [1, 1, 0, 0]
        p = [0.9, 0.8, 0.2, 0.1]
        ece = expected_calibration_error(y, p, n_bins=2)
        # Bin [0.0,0.5): y=[0,0] p=[0.2,0.1] => |0.15-0|=0.15
        # Bin [0.5,1.0]: y=[1,1] p=[0.9,0.8] => |0.85-1|=0.15
        assert ece == pytest.approx(0.15)

    def test_brier_score_hand_calculated(self) -> None:
        assert brier_score([1, 0], [0.8, 0.2]) == pytest.approx((0.04 + 0.04) / 2)

    def test_ece_rejects_invalid_probabilities(self) -> None:
        with pytest.raises(ValueError):
            expected_calibration_error([0, 1], [0.5, 1.2])

    def test_precision_recall_hand_calculated(self) -> None:
        y = [1, 1, 0, 0, 1]
        p = [0.9, 0.6, 0.7, 0.2, 0.1]
        metrics = classification_metrics(y, p, threshold=0.5)
        # Predictions: [1,1,1,0,0] -> tp=2, fp=1, fn=1, tn=1
        assert metrics["precision"] == pytest.approx(2 / 3)
        assert metrics["recall"] == pytest.approx(2 / 3)
        assert metrics["f1"] == pytest.approx(2 / 3)
        assert metrics["accuracy"] == pytest.approx(3 / 5)
        assert metrics["confusion"] == {"tp": 2, "fp": 1, "fn": 1, "tn": 1}
        assert 0.0 <= metrics["ece"] <= 1.0
        assert 0.0 <= metrics["brier"] <= 1.0

    def test_regime_breakdown(self) -> None:
        y = [1, 0, 1, 1]
        p = [0.8, 0.3, 0.7, 0.9]
        regimes = ["TRENDING_UP", "TRENDING_UP", "SIDEWAYS", "SIDEWAYS"]
        out = regime_metrics(y, p, regimes, threshold=0.5)
        assert set(out) == {"TRENDING_UP", "SIDEWAYS"}
        assert out["TRENDING_UP"]["n"] == 2
        assert out["SIDEWAYS"]["n"] == 2
        assert out["SIDEWAYS"]["recall"] == pytest.approx(1.0)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"calibrated": False, "model_version": 3, "probability": 0.99},
            {"calibrated": True, "model_version": 0, "probability": 0.99},
            {"calibrated": True, "model_version": 1, "probability": float("nan")},
            {"calibrated": True, "model_version": 1, "probability": 0.4},
            {"calibrated": True, "model_version": 1, "probability": None},
        ],
    )
    def test_untrusted_or_low_probability_outputs_hold(self, kwargs) -> None:
        decision = decide_paper_action(**kwargs)
        assert decision.action == "HOLD"

    def test_calibrated_high_probability_is_paper_signal_only(self) -> None:
        decision = decide_paper_action(
            0.85, calibrated=True, model_version=2, threshold=0.75
        )
        assert decision.action == "PAPER_SIGNAL"
        assert decision.action != "LIVE_ORDER"


@pytest.mark.unit
class TestWalkForwardEvaluation:
    def test_walk_forward_produces_oos_metrics_and_flags_synthetic(self) -> None:
        frame = _synthetic_frame(120)
        result = evaluate_walk_forward_classifier(
            frame,
            feature_cols=["f1", "f2"],
            label_col="label",
            regime_col="regime",
            model_factory=_DeterministicModel,
            n_folds=4,
            threshold=0.5,
            provenance="synthetic_fixture",
            real_history=False,
        )
        assert result.provenance == "synthetic_fixture"
        assert result.real_history is False
        assert result.profitability_claim is False
        assert result.calibrated is False
        assert result.metrics["n"] > 0
        assert 0.0 <= result.metrics["ece"] <= 1.0
        assert 0.0 <= result.metrics["precision"] <= 1.0
        assert 0.0 <= result.metrics["recall"] <= 1.0
        assert len(result.fold_metrics) == 4
        assert set(result.regime_metrics) <= {"TRENDING_UP", "SIDEWAYS"}
        # Each fold's test rows begin strictly after its training rows.
        for fm in result.fold_metrics:
            assert fm["test_start"] > fm["train_end"]

    def test_non_monotonic_frame_rejected(self) -> None:
        frame = _synthetic_frame(60)
        frame = frame.sample(frac=1.0, random_state=3).reset_index(drop=True)
        with pytest.raises(LeakageError):
            evaluate_walk_forward_classifier(
                frame,
                feature_cols=["f1", "f2"],
                label_col="label",
                model_factory=_DeterministicModel,
                n_folds=2,
            )

    def test_missing_feature_rejected(self) -> None:
        frame = _synthetic_frame(60)
        with pytest.raises(LeakageError):
            evaluate_walk_forward_classifier(
                frame,
                feature_cols=["does_not_exist"],
                label_col="label",
                model_factory=_DeterministicModel,
                n_folds=2,
            )


@pytest.mark.unit
class TestCalibrationAndLeakFreeRealDataPrep:
    def test_train_calibration_test_split_is_ordered_and_disjoint(self) -> None:
        ts = pd.date_range("2025-01-01", periods=100, freq="h", tz="UTC")
        split = chronological_train_calibration_test_split(ts)
        assert ts[split.train].max() < ts[split.calibration].min()
        assert ts[split.calibration].max() < ts[split.test].min()
        assert len(set(split.train) | set(split.calibration) | set(split.test)) == 100

    def test_train_calibration_test_rejects_unsorted_and_small(self) -> None:
        ts = pd.date_range("2025-01-01", periods=10, freq="h", tz="UTC")
        with pytest.raises(LeakageError):
            chronological_train_calibration_test_split(ts[::-1])
        with pytest.raises(LeakageError):
            chronological_train_calibration_test_split(ts[:5])

    def test_directional_features_do_not_change_when_future_changes(self) -> None:
        rows = 180
        rng = np.random.default_rng(7)
        ts = pd.date_range("2025-01-01", periods=rows, freq="h", tz="UTC")
        close = 100.0 + np.cumsum(rng.normal(scale=0.5, size=rows))
        # Make the final bar's close clearly lower than the prior bar so the
        # original label at t-1 is 0 and a modified future close flips it to 1.
        close = close.copy()
        close[-1] = close[-2] * 0.5
        base = pd.DataFrame(
            {
                "timestamp": ts,
                "open": close + rng.normal(scale=0.1, size=rows),
                "high": close + 0.8,
                "low": close - 0.8,
                "close": close,
                "volume": 1000.0 + rng.normal(scale=50, size=rows).clip(min=0),
            }
        )
        frame_a, quality = build_directional_dataset(base, horizon=1)
        assert quality["rows_output"] > 100
        assert set(DIRECTIONAL_FEATURE_COLS).issubset(frame_a.columns)
        assert frame_a["label"].isin([0, 1]).all()
        assert frame_a["timestamp"].is_monotonic_increasing
        assert frame_a["timestamp"].iloc[0] > base["timestamp"].iloc[0]

        modified = base.copy()
        last_idx = len(modified) - 1
        modified.loc[last_idx, "close"] = modified.loc[last_idx, "close"] * 3.0
        modified.loc[last_idx, "high"] = modified.loc[last_idx, "close"] + 1.0
        frame_b, _ = build_directional_dataset(modified, horizon=1)
        # Every feature/regime at earlier bars must be identical; only labels
        # that reference the modified future close may differ.
        earlier_a = frame_a[frame_a["timestamp"] < ts[last_idx]]
        earlier_b = frame_b[frame_b["timestamp"] < ts[last_idx]]
        pd.testing.assert_series_equal(earlier_a["timestamp"], earlier_b["timestamp"])
        for col in DIRECTIONAL_FEATURE_COLS:
            np.testing.assert_allclose(
                earlier_a[col].to_numpy(), earlier_b[col].to_numpy()
            )
        assert list(earlier_a["regime"]) == list(earlier_b["regime"])
        # The bar immediately before the modified last close has a flipped label.
        row_before = frame_a[frame_a["timestamp"] == ts[last_idx - 1]]
        row_before_mod = frame_b[frame_b["timestamp"] == ts[last_idx - 1]]
        assert row_before["label"].iloc[0] == 0
        assert row_before_mod["label"].iloc[0] == 1

    def test_directional_dataset_rejects_unsorted_and_duplicate_timestamps(self) -> None:
        frame = _ohlcv(150).reset_index().rename(columns={"index": "timestamp"})
        with pytest.raises(LeakageError):
            build_directional_dataset(frame.iloc[::-1])
        duplicated = pd.concat([frame, frame.iloc[[10]]], ignore_index=True)
        with pytest.raises(Exception):
            build_directional_dataset(duplicated)

    def test_classification_uncertainty_is_bounded_and_deterministic(self) -> None:
        y = [1, 0, 1, 1, 0, 1, 0, 0]
        p = [0.8, 0.3, 0.7, 0.9, 0.2, 0.6, 0.4, 0.1]
        first = classification_uncertainty(y, p, bootstrap_samples=100)
        second = classification_uncertainty(y, p, bootstrap_samples=100)
        assert first == second
        assert 0.0 <= first["accuracy_wilson_ci"][0] <= first["accuracy"] <= 1.0
        assert first["accuracy"] <= first["accuracy_wilson_ci"][1] <= 1.0
        brier = brier_score(y, p)
        assert first["brier_bootstrap_ci"][0] <= brier <= first["brier_bootstrap_ci"][1]
        assert 0.0 <= first["fraction_near_threshold"] <= 1.0
        assert 0.0 <= first["mean_binary_entropy"] <= np.log(2) + 1e-9

    def test_calibrated_walk_forward_orders_calibration_and_holds_when_insufficient(
        self,
    ) -> None:
        frame = _synthetic_frame(400)
        result = evaluate_walk_forward_calibrated_classifier(
            frame,
            feature_cols=["f1", "f2"],
            label_col="label",
            regime_col="regime",
            model_factory=_DeterministicModel,
            n_folds=4,
            min_calibration_size=20,
            min_oos_samples=100,
            provenance="synthetic_fixture",
            real_history=False,
        )
        assert result.real_history is False
        assert result.profitability_claim is False
        assert result.metrics["n"] >= 100
        assert "brier_skill_score" in result.metrics
        assert result.raw_metrics is not None
        assert result.uncertainty["n"] == result.metrics["n"]
        assert result.calibration["fold_count_completed"] == 4
        assert result.calibration["skipped_folds"] == 0
        for fold in result.fold_metrics:
            assert fold["train_end"] < fold["calibration_start"]
            assert fold["calibration_end"] < fold["test_start"]
            assert fold["calibration"]["method"] == "platt_scaling"

        insufficient = evaluate_walk_forward_calibrated_classifier(
            frame,
            feature_cols=["f1", "f2"],
            label_col="label",
            model_factory=_DeterministicModel,
            n_folds=4,
            min_calibration_size=20,
            min_oos_samples=100_000,
        )
        assert insufficient.calibrated is False
        decision = decide_paper_action(
            0.99, calibrated=insufficient.calibrated, model_version=1
        )
        assert decision.action == "HOLD"
        assert decision.reason == "uncalibrated_model"
        assert any("below the calibration gate" in w for w in insufficient.warnings)

    def test_calibrated_walk_forward_raises_when_no_fold_has_enough_data(self) -> None:
        frame = _synthetic_frame(60)
        with pytest.raises(LeakageError):
            evaluate_walk_forward_calibrated_classifier(
                frame,
                feature_cols=["f1", "f2"],
                label_col="label",
                model_factory=_DeterministicModel,
                n_folds=4,
                min_calibration_size=50,
            )

    def test_tracked_validation_dataset_manifest_and_hash(self) -> None:
        csv_path = ROOT / "validation_data" / "BTCUSDT_1h_2025.csv"
        manifest_path = ROOT / "validation_data" / "BTCUSDT_1h_2025.manifest.json"
        assert csv_path.exists() and manifest_path.exists()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        actual_sha = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        expected_sha = manifest["canonical_csv_sha256"].replace("-", "").lower()
        assert expected_sha == actual_sha
        assert len(expected_sha) == 64
        assert manifest["real_history"] is True and manifest["synthetic"] is False
        assert manifest["rows"] == 8760
        assert manifest["start"] == "2025-01-01T00:00:00Z"
        assert manifest["end"] == "2025-12-31T23:00:00Z"
        assert len(manifest["source_archive_checksums_sha256"]) == 12
        _, quality = load_ohlcv_csv(csv_path)
        assert quality["rows_clean"] == 8760
        assert quality["duplicates_removed"] == 0
        assert quality["invalid_rows_removed"] == 0
        assert quality["max_gap_seconds"] == 3600.0


class _ScriptedStrategy:
    """Minimal strategy for cost-aware backtest framework tests."""

    def __init__(self, buy_index: int = 2, flat_index: int = 5) -> None:
        self.name = "scripted-validation"
        self.buy_index = buy_index
        self.flat_index = flat_index

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        signals = pd.Series(0.0, index=data.index)
        if len(data) > self.buy_index:
            signals.iloc[self.buy_index] = 1.0
        if len(data) > self.flat_index:
            signals.iloc[self.flat_index] = 0.0
        return signals

    def get_position_size(
        self, data: pd.DataFrame, signals: pd.Series, capital: float
    ) -> pd.Series:
        return signals * capital * 0.5


def _ohlcv(rows: int = 60) -> pd.DataFrame:
    ts = pd.date_range("2025-01-01", periods=rows, freq="h", tz="UTC")
    opens = 100.0 + np.arange(rows) * 0.2
    closes = opens + 0.1
    return pd.DataFrame(
        {
            "open": opens,
            "high": np.maximum(opens, closes) + 0.3,
            "low": np.minimum(opens, closes) - 0.3,
            "close": closes,
            "volume": np.full(rows, 1000.0),
        },
        index=ts,
    )


@pytest.mark.unit
class TestCostAwareBacktests:
    def test_backtest_charges_costs_and_marks_no_profitability_claim(self) -> None:
        result = cost_aware_backtest(_ohlcv(), _ScriptedStrategy(2, 5))
        assert result["trades"] >= 1
        assert result["total_transaction_cost"] > 0
        assert result["assumptions"]["execution_delay_bars"] == 1
        assert result["assumptions"]["commission"] == pytest.approx(0.001)
        assert result["profitability_claim"] is False

    def test_higher_costs_reduce_return(self) -> None:
        ohlcv = _ohlcv()
        cheap = cost_aware_backtest(
            ohlcv, _ScriptedStrategy(2, 8), commission=0.0001, base_bps=1.0, impact_factor=1.0
        )
        expensive = cost_aware_backtest(
            ohlcv, _ScriptedStrategy(2, 8), commission=0.01, base_bps=25.0, impact_factor=25.0
        )
        assert expensive["total_return"] < cheap["total_return"]

    def test_oos_backtest_runs_per_fold_and_flags_provenance(self) -> None:
        ohlcv = _ohlcv(80)
        ohlcv_with_ts = ohlcv.reset_index().rename(columns={"index": "timestamp"})
        result = evaluate_oos_backtest(
            ohlcv_with_ts,
            lambda: _ScriptedStrategy(1, 3),
            n_folds=3,
            provenance="synthetic_fixture",
            real_history=False,
        )
        assert result["provenance"] == "synthetic_fixture"
        assert result["real_history"] is False
        assert result["profitability_claim"] is False
        assert len(result["folds"]) == 3
        assert result["total_trades"] > 0


@pytest.mark.unit
class TestDatasetQuality:
    def test_csv_quality_report_detects_bad_rows_and_duplicates(self, tmp_path) -> None:
        path = tmp_path / "sample.csv"
        pd.DataFrame(
            {
                "timestamp": [
                    "2025-01-01 00:00:00",
                    "2025-01-01 01:00:00",
                    "2025-01-01 01:00:00",
                    "2025-01-01 03:00:00",
                ],
                "open": [100.0, 101.0, 101.5, -1.0],
                "high": [101.0, 102.0, 102.5, 1.0],
                "low": [99.0, 100.0, 100.5, -2.0],
                "close": [100.5, 101.5, 101.8, 0.5],
                "volume": [10.0, 11.0, 12.0, 13.0],
            }
        ).to_csv(path, index=False)

        frame, report = load_ohlcv_csv(path)
        assert report["duplicates_removed"] == 1
        assert report["invalid_rows_removed"] == 1
        assert report["rows_clean"] == 2
        assert report["max_gap_seconds"] == 3600.0
        assert frame["timestamp"].is_monotonic_increasing

    def test_missing_columns_rejected(self, tmp_path) -> None:
        path = tmp_path / "bad.csv"
        pd.DataFrame({"timestamp": ["2025-01-01"], "close": [1.0]}).to_csv(
            path, index=False
        )
        from ml_validation import DatasetQualityError

        with pytest.raises(DatasetQualityError):
            load_ohlcv_csv(path)

    def test_production_meta_labeler_without_model_is_uncalibrated_and_holds(
        self,
    ) -> None:
        from meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        result = labeler.predict({"volatility_regime": 0.2}, timestamp=datetime.now(timezone.utc))
        assert result.calibrated is False
        assert result.model_version == 0
        decision = decide_paper_action(
            result.probability,
            calibrated=result.calibrated,
            model_version=result.model_version,
        )
        assert decision.action == "HOLD"
