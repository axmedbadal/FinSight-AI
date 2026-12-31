"""Research-only ML validation framework (B6).

This module does not feed the live trading path. It provides leak-free
chronological splits, expanding walk-forward evaluation, calibration and
classification metrics, regime breakdowns, and cost-aware backtest helpers so
validation evidence can be reproduced and clearly labelled.

Synthetic fixtures are never equivalent to real market history; every report
carries a ``provenance`` marker and explicitly states that profitability is not
established. Uncalibrated model outputs always map to ``HOLD``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd


class LeakageError(ValueError):
    """Raised when a split would mix future information into training rows."""


class DatasetQualityError(ValueError):
    """Raised when an OHLCV dataset is structurally unusable."""


@dataclass(frozen=True)
class Split:
    train: np.ndarray
    validation: np.ndarray
    test: np.ndarray


@dataclass(frozen=True)
class WalkForwardFold:
    fold: int
    train: np.ndarray
    test: np.ndarray


@dataclass(frozen=True)
class TrainCalibrationTestSplit:
    train: np.ndarray
    calibration: np.ndarray
    test: np.ndarray


@dataclass(frozen=True)
class TradeDecision:
    action: str
    reason: str
    probability: float | None = None


@dataclass
class EvaluationResult:
    provenance: str
    real_history: bool
    metrics: dict[str, Any]
    fold_metrics: list[dict[str, Any]] = field(default_factory=list)
    regime_metrics: dict[str, dict[str, Any]] = field(default_factory=dict)
    calibrated: bool = False
    profitability_claim: bool = False
    raw_metrics: dict[str, Any] | None = None
    uncertainty: dict[str, Any] = field(default_factory=dict)
    calibration: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def load_ohlcv_csv(path: str | Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load an OHLCV CSV and return (frame, quality_report).

    Timestamps are parsed as UTC and sorted chronologically. The quality report
    exposes row counts, duplicates, invalid rows, gaps and coverage so callers
    can judge suitability instead of assuming data quality.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise DatasetQualityError(f"Dataset not found: {csv_path}")
    frame = pd.read_csv(csv_path)
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    missing = required - set(frame.columns)
    if missing:
        raise DatasetQualityError(
            f"Dataset missing required columns: {sorted(missing)}"
        )
    frame = frame.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    if frame["timestamp"].isna().any():
        raise DatasetQualityError("Dataset contains unparseable timestamps")
    if frame["timestamp"].duplicated().any():
        dup_count = int(frame["timestamp"].duplicated().sum())
    else:
        dup_count = 0
    frame = frame.sort_values("timestamp").drop_duplicates(
        subset=["timestamp"], keep="last"
    )
    frame = frame.reset_index(drop=True)

    for col in ("open", "high", "low", "close", "volume"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    price_cols = ["open", "high", "low", "close"]
    invalid_mask = (
        frame[price_cols + ["volume"]].isna().any(axis=1)
        | (frame[price_cols] <= 0).any(axis=1)
        | (frame["volume"] < 0)
        | (frame["high"] < frame["low"])
    )
    invalid_rows = int(invalid_mask.sum())
    clean = frame.loc[~invalid_mask].reset_index(drop=True)

    if len(clean) >= 2:
        deltas = clean["timestamp"].diff().dropna()
        median_gap = deltas.median()
        max_gap = deltas.max()
        gap_ratio = float(max_gap / median_gap) if median_gap > pd.Timedelta(0) else None
    else:
        median_gap = None
        max_gap = None
        gap_ratio = None

    report = {
        "rows_raw": int(len(frame)),
        "rows_clean": int(len(clean)),
        "duplicates_removed": dup_count,
        "invalid_rows_removed": invalid_rows,
        "start": clean["timestamp"].iloc[0].isoformat() if len(clean) else None,
        "end": clean["timestamp"].iloc[-1].isoformat() if len(clean) else None,
        "median_gap_seconds": (
            float(median_gap.total_seconds()) if median_gap is not None else None
        ),
        "max_gap_seconds": (
            float(max_gap.total_seconds()) if max_gap is not None else None
        ),
        "max_gap_to_median_ratio": gap_ratio,
    }
    return clean, report


DIRECTIONAL_FEATURE_COLS = [
    "ret_1",
    "ret_3",
    "vol_12",
    "range_pct",
    "volume_z",
    "trend_24",
]


def build_directional_dataset(
    ohlcv: pd.DataFrame,
    *,
    horizon: int = 1,
    timestamp_col: str = "timestamp",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build leak-free directional features, labels and regimes from OHLCV.

    Every feature and regime label at bar ``t`` uses only bars up to and
    including ``t`` (trailing windows). The binary label uses the future close
    at ``t + horizon`` versus the close at ``t``; rows without a complete
    warm-up window or future label are dropped. This is research data prep and
    is not wired into any production signal path.
    """
    if not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    if not isinstance(ohlcv, pd.DataFrame):
        raise DatasetQualityError("OHLCV input must be a pandas DataFrame")
    data = ohlcv.copy()
    if timestamp_col in data.columns:
        ts = pd.to_datetime(data[timestamp_col], utc=True, errors="coerce")
        if ts.isna().any():
            raise DatasetQualityError("OHLCV contains unparseable timestamps")
        if not ts.is_monotonic_increasing:
            raise LeakageError(
                "OHLCV timestamps must be sorted chronologically before feature build"
            )
        if ts.duplicated().any():
            raise DatasetQualityError("OHLCV contains duplicate timestamps")
        data.index = pd.DatetimeIndex(ts)
    else:
        if not isinstance(data.index, pd.DatetimeIndex):
            raise LeakageError(
                "OHLCV needs a monotonic DatetimeIndex or a timestamp column"
            )
        idx = data.index.tz_localize("UTC") if data.index.tz is None else data.index.tz_convert("UTC")
        if not idx.is_monotonic_increasing:
            raise LeakageError(
                "OHLCV timestamps must be sorted chronologically before feature build"
            )
        if idx.duplicated().any():
            raise DatasetQualityError("OHLCV contains duplicate timestamps")
        data.index = idx
    required = {"open", "high", "low", "close", "volume"}
    missing = required - set(data.columns)
    if missing:
        raise DatasetQualityError(f"OHLCV missing columns: {sorted(missing)}")
    for col in required:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    close = data["close"]
    ret_1 = close.pct_change(1)
    ret_3 = close.pct_change(3)
    vol_12 = ret_1.rolling(12, min_periods=12).std()
    range_pct = (data["high"] - data["low"]) / close
    volume_mean = data["volume"].rolling(24, min_periods=24).mean()
    volume_std = data["volume"].rolling(24, min_periods=24).std().replace(0.0, np.nan)
    volume_z = (data["volume"] - volume_mean) / volume_std
    trend_24 = close.pct_change(24)
    ma_24 = close.rolling(24, min_periods=24).mean()
    ma_72 = close.rolling(72, min_periods=72).mean()
    vol_median = vol_12.rolling(72, min_periods=24).median()

    future_return = close.shift(-horizon) / close - 1.0
    label = (future_return > 0).astype(float).where(future_return.notna(), np.nan)

    volatile = vol_12 > vol_median
    trend_up = (close > ma_72) & (ma_24 > ma_72)
    trend_down = (close < ma_72) & (ma_24 < ma_72)
    regime = pd.Series(
        np.select(
            [volatile.fillna(False), trend_up.fillna(False), trend_down.fillna(False)],
            ["VOLATILE", "TRENDING_UP", "TRENDING_DOWN"],
            default="SIDEWAYS",
        ),
        index=data.index,
    )
    regime = regime.where(ma_72.notna() & vol_12.notna())

    frame = pd.DataFrame(
        {
            "ret_1": ret_1,
            "ret_3": ret_3,
            "vol_12": vol_12,
            "range_pct": range_pct,
            "volume_z": volume_z,
            "trend_24": trend_24,
            "label": label,
            "regime": regime,
        },
        index=data.index,
    )
    feature_mask = frame[DIRECTIONAL_FEATURE_COLS].apply(pd.to_numeric, errors="coerce")
    valid = (
        feature_mask.notna().all(axis=1)
        & frame["label"].notna()
        & frame["regime"].notna()
        & np.isfinite(feature_mask.to_numpy(dtype=float)).all(axis=1)
    )
    clean = frame.loc[valid].copy()
    clean["label"] = clean["label"].astype(int)
    clean.insert(0, "timestamp", clean.index)
    clean = clean.reset_index(drop=True)
    report = {
        "rows_input": int(len(ohlcv)),
        "rows_output": int(len(clean)),
        "rows_dropped_warmup_or_missing": int(len(ohlcv) - len(clean)),
        "start": clean["timestamp"].iloc[0].isoformat() if len(clean) else None,
        "end": clean["timestamp"].iloc[-1].isoformat() if len(clean) else None,
        "horizon_bars": horizon,
        "feature_cols": list(DIRECTIONAL_FEATURE_COLS),
        "label_positive_rate": (
            float(clean["label"].mean()) if len(clean) else None
        ),
        "regime_counts": (
            {str(k): int(v) for k, v in clean["regime"].value_counts().items()}
            if len(clean)
            else {}
        ),
        "leakage_note": (
            "Features and regimes use trailing windows only; labels use the "
            "future close at t+horizon and are never used as features."
        ),
    }
    return clean, report


def _validate_monotonic_timestamps(timestamps: Sequence[Any] | np.ndarray | pd.Series) -> pd.DatetimeIndex:
    idx = pd.DatetimeIndex(pd.to_datetime(list(timestamps), utc=True))
    if idx.isna().any():
        raise LeakageError("Timestamps contain NaT values")
    if len(idx) > 1 and not idx.is_monotonic_increasing:
        raise LeakageError(
            "Timestamps must be sorted in non-decreasing chronological order; "
            "shuffle/reordering would leak future information"
        )
    return idx


def chronological_split(
    timestamps: Sequence[Any] | np.ndarray | pd.Series,
    *,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> Split:
    """Split indices into ordered train/validation/test blocks."""
    if not (0 < train_fraction < 1):
        raise ValueError("train_fraction must be between 0 and 1")
    if not (0 < validation_fraction < 1):
        raise ValueError("validation_fraction must be between 0 and 1")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train_fraction + validation_fraction must be < 1")
    idx = _validate_monotonic_timestamps(timestamps)
    n = len(idx)
    if n < 5:
        raise LeakageError("At least 5 samples are required for a chronological split")

    train_end = max(1, int(n * train_fraction))
    val_end = min(n - 1, train_end + max(1, int(n * validation_fraction)))
    if val_end <= train_end or val_end >= n:
        raise LeakageError("Not enough samples to form non-empty chronological splits")

    split = Split(
        train=np.arange(0, train_end),
        validation=np.arange(train_end, val_end),
        test=np.arange(val_end, n),
    )
    _assert_split_order(idx, split)
    return split


def _assert_split_order(idx: pd.DatetimeIndex, split: Split) -> None:
    train_ts = idx[split.train]
    val_ts = idx[split.validation]
    test_ts = idx[split.test]
    if len(train_ts) == 0 or len(val_ts) == 0 or len(test_ts) == 0:
        raise LeakageError("Split blocks must not be empty")
    if not (train_ts.max() <= val_ts.min() and val_ts.max() <= test_ts.min()):
        raise LeakageError("Chronological ordering violated across split blocks")


def chronological_train_calibration_test_split(
    timestamps: Sequence[Any] | np.ndarray | pd.Series,
    *,
    train_fraction: float = 0.5,
    calibration_fraction: float = 0.25,
) -> TrainCalibrationTestSplit:
    """Split indices into ordered train / calibration / test blocks."""
    if not (0 < train_fraction < 1):
        raise ValueError("train_fraction must be between 0 and 1")
    if not (0 < calibration_fraction < 1):
        raise ValueError("calibration_fraction must be between 0 and 1")
    if train_fraction + calibration_fraction >= 1:
        raise ValueError("train_fraction + calibration_fraction must be < 1")
    idx = _validate_monotonic_timestamps(timestamps)
    n = len(idx)
    if n < 7:
        raise LeakageError(
            "At least 7 samples are required for a chronological "
            "train/calibration/test split"
        )
    train_end = max(1, int(n * train_fraction))
    calibration_end = min(n - 1, train_end + max(1, int(n * calibration_fraction)))
    if calibration_end <= train_end or calibration_end >= n:
        raise LeakageError(
            "Not enough samples to form non-empty train/calibration/test blocks"
        )
    split = TrainCalibrationTestSplit(
        train=np.arange(0, train_end),
        calibration=np.arange(train_end, calibration_end),
        test=np.arange(calibration_end, n),
    )
    train_ts = idx[split.train]
    cal_ts = idx[split.calibration]
    test_ts = idx[split.test]
    if not (train_ts.max() <= cal_ts.min() and cal_ts.max() <= test_ts.min()):
        raise LeakageError(
            "Chronological ordering violated across train/calibration/test blocks"
        )
    return split


def expanding_walk_forward_splits(
    timestamps: Sequence[Any] | np.ndarray | pd.Series,
    *,
    n_folds: int = 4,
    min_train_size: int | None = None,
    test_size: int | None = None,
) -> list[WalkForwardFold]:
    """Return expanding-window walk-forward folds with non-overlapping tests."""
    idx = _validate_monotonic_timestamps(timestamps)
    n = len(idx)
    if n_folds < 1:
        raise ValueError("n_folds must be >= 1")
    if min_train_size is None:
        min_train_size = max(5, n // 3)
    if test_size is None:
        remaining = n - min_train_size
        test_size = max(1, remaining // n_folds) if remaining > 0 else 0
    if test_size < 1 or min_train_size < 1:
        raise LeakageError("Not enough samples for walk-forward validation")
    if min_train_size + test_size > n:
        raise LeakageError("Not enough samples for requested walk-forward folds")

    folds: list[WalkForwardFold] = []
    step = test_size
    for fold in range(n_folds):
        test_start = min_train_size + fold * step
        test_end = test_start + test_size
        if test_end > n:
            break
        train = np.arange(0, test_start)
        test = np.arange(test_start, test_end)
        if idx[train].max() > idx[test].min():
            raise LeakageError("Walk-forward fold leaks future timestamps")
        if fold > 0 and np.intersect1d(folds[-1].test, test).size:
            raise LeakageError("Walk-forward test windows overlap")
        folds.append(WalkForwardFold(fold=fold, train=train, test=test))
    if not folds:
        raise LeakageError("No walk-forward folds could be produced")
    return folds


def _as_1d_float(values: Sequence[float] | np.ndarray) -> np.ndarray:
    arr = np.asarray(values, dtype=float).reshape(-1)
    return arr


def brier_score(y_true: Sequence[int] | np.ndarray, y_prob: Sequence[float] | np.ndarray) -> float:
    y = _as_1d_float(y_true)
    p = _as_1d_float(y_prob)
    if y.size == 0 or y.size != p.size:
        raise ValueError("y_true and y_prob must be non-empty and equal length")
    return float(np.mean((p - y) ** 2))


def expected_calibration_error(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    *,
    n_bins: int = 10,
) -> float:
    """Equal-width expected calibration error (lower is better)."""
    y = _as_1d_float(y_true)
    p = _as_1d_float(y_prob)
    if y.size == 0 or y.size != p.size:
        raise ValueError("y_true and y_prob must be non-empty and equal length")
    if not np.all(np.isfinite(p)) or np.any(p < 0) or np.any(p > 1):
        raise ValueError("Probabilities must be finite and within [0, 1]")
    bins = np.clip(np.floor(p * n_bins).astype(int), 0, n_bins - 1)
    ece = 0.0
    n = len(p)
    for b in range(n_bins):
        mask = bins == b
        count = int(mask.sum())
        if count == 0:
            continue
        avg_conf = float(p[mask].mean())
        avg_acc = float(y[mask].mean())
        ece += (count / n) * abs(avg_conf - avg_acc)
    return float(ece)


def classification_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    *,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Precision/recall/F1/accuracy plus calibration error and Brier score."""
    y = _as_1d_float(y_true)
    p = _as_1d_float(y_prob)
    if y.size == 0 or y.size != p.size:
        raise ValueError("y_true and y_prob must be non-empty and equal length")
    pred = (p >= threshold).astype(int)
    tp = int(np.sum((pred == 1) & (y == 1)))
    fp = int(np.sum((pred == 1) & (y == 0)))
    fn = int(np.sum((pred == 0) & (y == 1)))
    tn = int(np.sum((pred == 0) & (y == 0)))
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    accuracy = (tp + tn) / len(y)
    positive_rate = float(np.mean(y))
    brier = brier_score(y, p)
    baseline_brier = positive_rate * (1.0 - positive_rate)
    brier_skill_score = (
        1.0 - brier / baseline_brier if baseline_brier > 0 else 0.0
    )
    return {
        "n": int(len(y)),
        "threshold": float(threshold),
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "positive_rate": positive_rate,
        "majority_baseline_accuracy": float(max(positive_rate, 1.0 - positive_rate)),
        "brier": brier,
        "brier_skill_score": float(brier_skill_score),
        "ece": expected_calibration_error(y, p),
    }


def classification_uncertainty(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    *,
    threshold: float = 0.5,
    confidence: float = 0.95,
    bootstrap_samples: int = 500,
    seed: int = 2026,
) -> dict[str, Any]:
    """Report confidence/uncertainty diagnostics for predicted probabilities."""
    y = _as_1d_float(y_true)
    p = _as_1d_float(y_prob)
    if y.size == 0 or y.size != p.size:
        raise ValueError("y_true and y_prob must be non-empty and equal length")
    if not np.all(np.isfinite(p)) or np.any(p < 0) or np.any(p > 1):
        raise ValueError("Probabilities must be finite and within [0, 1]")
    if not (0 < confidence < 1):
        raise ValueError("confidence must be between 0 and 1")
    if bootstrap_samples < 1:
        raise ValueError("bootstrap_samples must be >= 1")
    pred = (p >= threshold).astype(int)
    correct = (pred == y).astype(float)
    n = int(len(y))
    z = NormalDist().inv_cdf(0.5 + confidence / 2.0)
    accuracy = float(correct.mean())
    denom = 1.0 + z * z / n
    centre = accuracy + z * z / (2.0 * n)
    margin = z * math.sqrt((accuracy * (1.0 - accuracy) + z * z / (4.0 * n)) / n)
    wilson_low = max(0.0, min(accuracy, (centre - margin) / denom))
    wilson_high = min(1.0, max(accuracy, (centre + margin) / denom))

    rng = np.random.default_rng(seed)
    indices = rng.integers(0, n, size=(bootstrap_samples, n))
    boot_accuracy = correct[indices].mean(axis=1)
    boot_brier = ((p[indices] - y[indices]) ** 2).mean(axis=1)
    alpha = (1.0 - confidence) / 2.0
    brier_boot_low, brier_boot_high = np.quantile(boot_brier, [alpha, 1.0 - alpha])
    acc_boot_low, acc_boot_high = np.quantile(boot_accuracy, [alpha, 1.0 - alpha])
    clipped = np.clip(p, 1e-12, 1.0 - 1e-12)
    entropy = -(
        clipped * np.log(clipped) + (1.0 - clipped) * np.log(1.0 - clipped)
    )
    return {
        "n": n,
        "confidence_level": float(confidence),
        "accuracy": accuracy,
        "accuracy_wilson_ci": [float(wilson_low), float(wilson_high)],
        "accuracy_bootstrap_ci": [float(acc_boot_low), float(acc_boot_high)],
        "brier_bootstrap_ci": [float(brier_boot_low), float(brier_boot_high)],
        "bootstrap_samples": int(bootstrap_samples),
        "mean_probability": float(p.mean()),
        "probability_std": float(p.std()),
        "mean_abs_confidence_margin": float(np.mean(np.abs(p - 0.5))),
        "fraction_near_threshold": float(np.mean(np.abs(p - threshold) <= 0.1)),
        "mean_binary_entropy": float(entropy.mean()),
    }


def regime_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    regimes: Sequence[str],
    *,
    threshold: float = 0.5,
) -> dict[str, dict[str, Any]]:
    """Compute classification/calibration metrics per regime label."""
    y = _as_1d_float(y_true)
    p = _as_1d_float(y_prob)
    reg = np.asarray(regimes, dtype=object).reshape(-1)
    if not (len(y) == len(p) == len(reg)):
        raise ValueError("y_true, y_prob and regimes must have equal length")
    out: dict[str, dict[str, Any]] = {}
    for label in sorted({str(r) for r in reg}):
        mask = np.array([str(r) == label for r in reg])
        out[label] = classification_metrics(
            y[mask], p[mask], threshold=threshold
        )
    return out


def decide_paper_action(
    probability: float | None,
    *,
    calibrated: bool,
    model_version: int = 0,
    threshold: float = 0.75,
) -> TradeDecision:
    """Fail closed to HOLD whenever a model output is uncalibrated/untrusted.

    Returns ``PAPER_SIGNAL`` only for a calibrated model with a positive version
    and a finite probability above threshold. This never authorizes live orders.
    """
    if not calibrated:
        return TradeDecision("HOLD", "uncalibrated_model", probability)
    if model_version <= 0:
        return TradeDecision("HOLD", "invalid_model_version", probability)
    if probability is None or not math.isfinite(float(probability)):
        return TradeDecision("HOLD", "invalid_probability", probability)
    prob = float(probability)
    if prob < 0.0 or prob > 1.0:
        return TradeDecision("HOLD", "probability_out_of_range", prob)
    if prob < threshold:
        return TradeDecision("HOLD", "below_threshold", prob)
    return TradeDecision("PAPER_SIGNAL", "calibrated_above_threshold", prob)


def evaluate_walk_forward_classifier(
    frame: pd.DataFrame,
    *,
    feature_cols: Sequence[str],
    label_col: str,
    timestamp_col: str = "timestamp",
    regime_col: str | None = None,
    model_factory: Callable[[], Any],
    n_folds: int = 4,
    threshold: float = 0.5,
    provenance: str = "synthetic_fixture",
    real_history: bool = False,
) -> EvaluationResult:
    """Fit per-fold models on the past and score only future out-of-sample rows."""
    if timestamp_col not in frame.columns:
        raise LeakageError(f"Missing timestamp column: {timestamp_col}")
    for col in feature_cols:
        if col not in frame.columns:
            raise LeakageError(f"Missing feature column: {col}")
    if label_col not in frame.columns:
        raise LeakageError(f"Missing label column: {label_col}")

    idx = _validate_monotonic_timestamps(frame[timestamp_col])
    if len(idx) != len(frame):
        raise LeakageError("Frame has rows without valid timestamps")
    folds = expanding_walk_forward_splits(idx, n_folds=n_folds)

    oos_true: list[float] = []
    oos_prob: list[float] = []
    fold_metrics: list[dict[str, Any]] = []
    for split in folds:
        train_df = frame.iloc[split.train]
        test_df = frame.iloc[split.test]
        x_train = train_df[list(feature_cols)].to_numpy(dtype=float)
        y_train = train_df[label_col].to_numpy(dtype=float)
        x_test = test_df[list(feature_cols)].to_numpy(dtype=float)
        y_test = test_df[label_col].to_numpy(dtype=float)

        if len(np.unique(y_train)) < 2:
            fold_metrics.append(
                {
                    "fold": split.fold,
                    "skipped": "single_class_training_window",
                    "train_size": int(len(train_df)),
                    "test_size": int(len(test_df)),
                }
            )
            continue
        model = model_factory()
        model.fit(x_train, y_train.astype(int))
        prob = np.asarray(model.predict_proba(x_test))[:, 1]
        oos_true.extend(y_test.tolist())
        oos_prob.extend(prob.tolist())
        fm = classification_metrics(y_test, prob, threshold=threshold)
        fm.update(
            {
                "fold": split.fold,
                "train_size": int(len(train_df)),
                "test_size": int(len(test_df)),
                "train_end": idx[split.train[-1]].isoformat(),
                "test_start": idx[split.test[0]].isoformat(),
                "test_end": idx[split.test[-1]].isoformat(),
            }
        )
        fold_metrics.append(fm)

    if not oos_true:
        raise LeakageError("No fold produced out-of-sample predictions")

    overall = classification_metrics(oos_true, oos_prob, threshold=threshold)
    regime_out: dict[str, dict[str, Any]] = {}
    if regime_col and regime_col in frame.columns:
        # Reconstruct regime labels matching the scored OOS rows.
        oos_regimes: list[str] = []
        for split in folds:
            test_df = frame.iloc[split.test]
            train_df = frame.iloc[split.train]
            if len(np.unique(train_df[label_col].to_numpy(dtype=float))) < 2:
                continue
            oos_regimes.extend(test_df[regime_col].astype(str).tolist())
        if len(oos_regimes) == len(oos_true):
            regime_out = regime_metrics(
                oos_true, oos_prob, oos_regimes, threshold=threshold
            )

    warnings: list[str] = []
    if not real_history:
        warnings.append(
            "Synthetic fixture: metrics demonstrate mechanics only and are not "
            "evidence of predictive skill or profitability."
        )
    if overall["n"] < 100:
        warnings.append(
            "Small out-of-sample sample (<100 rows); confidence intervals are wide."
        )
    return EvaluationResult(
        provenance=provenance,
        real_history=real_history,
        metrics=overall,
        fold_metrics=fold_metrics,
        regime_metrics=regime_out,
        calibrated=False,
        profitability_claim=False,
    )


def _fit_platt_scaler(
    raw_prob: Sequence[float] | np.ndarray,
    y_true: Sequence[int] | np.ndarray,
) -> Any:
    """Fit Platt scaling on a chronological calibration slice."""
    from sklearn.linear_model import LogisticRegression

    p = np.clip(_as_1d_float(raw_prob), 1e-6, 1.0 - 1e-6)
    z = np.log(p / (1.0 - p)).reshape(-1, 1)
    scaler = LogisticRegression(
        C=1.0, solver="lbfgs", max_iter=1000, random_state=0
    )
    scaler.fit(z, _as_1d_float(y_true).astype(int))
    return scaler


def _apply_platt_scaler(
    scaler: Any, raw_prob: Sequence[float] | np.ndarray
) -> np.ndarray:
    p = np.clip(_as_1d_float(raw_prob), 1e-6, 1.0 - 1e-6)
    z = np.log(p / (1.0 - p)).reshape(-1, 1)
    return np.asarray(scaler.predict_proba(z)[:, 1], dtype=float)


def evaluate_walk_forward_calibrated_classifier(
    frame: pd.DataFrame,
    *,
    feature_cols: Sequence[str],
    label_col: str,
    timestamp_col: str = "timestamp",
    regime_col: str | None = None,
    model_factory: Callable[[], Any],
    n_folds: int = 4,
    threshold: float = 0.5,
    calibration_fraction: float = 0.25,
    min_calibration_size: int = 50,
    min_oos_samples: int = 200,
    max_ece_for_calibration: float = 0.05,
    provenance: str = "synthetic_fixture",
    real_history: bool = False,
) -> EvaluationResult:
    """Walk-forward evaluation with chronological fit/calibration/test slices.

    Each expanding fold fits the model on the earliest part of its training
    window, fits Platt scaling on the immediately following calibration slice,
    and scores only strictly future test rows. A calibrated flag is granted only
    when every completed fold had both calibration classes, OOS sample size is
    sufficient, and OOS ECE meets ``max_ece_for_calibration``. Calibration is
    never a profitability claim, and uncalibrated results must map to HOLD.
    """
    if timestamp_col not in frame.columns:
        raise LeakageError(f"Missing timestamp column: {timestamp_col}")
    for col in feature_cols:
        if col not in frame.columns:
            raise LeakageError(f"Missing feature column: {col}")
    if label_col not in frame.columns:
        raise LeakageError(f"Missing label column: {label_col}")
    if not (0 < calibration_fraction < 1):
        raise ValueError("calibration_fraction must be between 0 and 1")
    idx = _validate_monotonic_timestamps(frame[timestamp_col])
    if len(idx) != len(frame):
        raise LeakageError("Frame has rows without valid timestamps")
    folds = expanding_walk_forward_splits(idx, n_folds=n_folds)

    oos_true: list[float] = []
    oos_raw: list[float] = []
    oos_calibrated: list[float] = []
    oos_regimes: list[str] = []
    fold_metrics: list[dict[str, Any]] = []
    completed_folds = 0
    for split in folds:
        train_idx = split.train
        test_idx = split.test
        cal_size = max(min_calibration_size, int(len(train_idx) * calibration_fraction))
        if len(train_idx) <= cal_size + 20:
            fold_metrics.append(
                {
                    "fold": split.fold,
                    "skipped": "insufficient_train_or_calibration_window",
                    "train_size": int(len(train_idx)),
                    "test_size": int(len(test_idx)),
                }
            )
            continue
        fit_idx = train_idx[:-cal_size]
        cal_idx = train_idx[-cal_size:]
        fit_df = frame.iloc[fit_idx]
        cal_df = frame.iloc[cal_idx]
        test_df = frame.iloc[test_idx]
        x_fit = fit_df[list(feature_cols)].to_numpy(dtype=float)
        y_fit = fit_df[label_col].to_numpy(dtype=float)
        x_cal = cal_df[list(feature_cols)].to_numpy(dtype=float)
        y_cal = cal_df[label_col].to_numpy(dtype=float)
        x_test = test_df[list(feature_cols)].to_numpy(dtype=float)
        y_test = test_df[label_col].to_numpy(dtype=float)
        if len(np.unique(y_fit)) < 2:
            fold_metrics.append(
                {
                    "fold": split.fold,
                    "skipped": "single_class_fit_window",
                    "train_size": int(len(fit_idx)),
                    "calibration_size": int(len(cal_idx)),
                    "test_size": int(len(test_df)),
                }
            )
            continue
        if len(np.unique(y_cal)) < 2:
            fold_metrics.append(
                {
                    "fold": split.fold,
                    "skipped": "single_class_calibration_window",
                    "train_size": int(len(fit_idx)),
                    "calibration_size": int(len(cal_idx)),
                    "test_size": int(len(test_df)),
                }
            )
            continue

        model = model_factory()
        model.fit(x_fit, y_fit.astype(int))
        raw_cal = np.asarray(model.predict_proba(x_cal))[:, 1]
        raw_test = np.asarray(model.predict_proba(x_test))[:, 1]
        scaler = _fit_platt_scaler(raw_cal, y_cal)
        cal_test = _apply_platt_scaler(scaler, raw_test)
        oos_true.extend(y_test.tolist())
        oos_raw.extend(raw_test.tolist())
        oos_calibrated.extend(cal_test.tolist())
        if regime_col and regime_col in frame.columns:
            oos_regimes.extend(test_df[regime_col].astype(str).tolist())
        calibrated_fold = classification_metrics(y_test, cal_test, threshold=threshold)
        raw_fold = classification_metrics(y_test, raw_test, threshold=threshold)
        calibrated_fold.update(
            {
                "fold": split.fold,
                "train_size": int(len(fit_idx)),
                "calibration_size": int(len(cal_idx)),
                "test_size": int(len(test_df)),
                "train_end": idx[fit_idx[-1]].isoformat(),
                "calibration_start": idx[cal_idx[0]].isoformat(),
                "calibration_end": idx[cal_idx[-1]].isoformat(),
                "test_start": idx[test_idx[0]].isoformat(),
                "test_end": idx[test_idx[-1]].isoformat(),
                "calibration": {
                    "method": "platt_scaling",
                    "intercept": float(scaler.intercept_[0]),
                    "slope": float(scaler.coef_[0][0]),
                    "calibration_rows": int(len(cal_idx)),
                },
                "raw_metrics": raw_fold,
            }
        )
        fold_metrics.append(calibrated_fold)
        completed_folds += 1

    if not oos_true:
        raise LeakageError(
            "No fold had enough chronological train/calibration/test data"
        )

    overall = classification_metrics(oos_true, oos_calibrated, threshold=threshold)
    raw_overall = classification_metrics(oos_true, oos_raw, threshold=threshold)
    uncertainty = classification_uncertainty(
        oos_true, oos_calibrated, threshold=threshold
    )
    regime_out: dict[str, dict[str, Any]] = {}
    if regime_col and regime_col in frame.columns and len(oos_regimes) == len(oos_true):
        regime_out = regime_metrics(
            oos_true, oos_calibrated, oos_regimes, threshold=threshold
        )

    reasons: list[str] = []
    if completed_folds == 0:
        reasons.append("no_completed_folds")
    if overall["n"] < min_oos_samples:
        reasons.append("insufficient_oos_samples")
    if overall["ece"] > max_ece_for_calibration:
        reasons.append("ece_exceeds_threshold")
    calibrated = not reasons
    warnings: list[str] = []
    if not real_history:
        warnings.append(
            "Synthetic fixture: metrics demonstrate mechanics only and are not "
            "evidence of predictive skill or profitability."
        )
    if overall["n"] < 100:
        warnings.append(
            "Small out-of-sample sample (<100 rows); confidence intervals are wide."
        )
    if overall["n"] < min_oos_samples:
        warnings.append(
            f"Out-of-sample sample ({overall['n']}) is below the calibration gate "
            f"minimum ({min_oos_samples}); decision policy must HOLD."
        )
    if reasons:
        warnings.append(
            "Calibration gate not met (" + ", ".join(reasons) + "); decision policy must HOLD."
        )
    if overall.get("brier_skill_score", 0.0) < 0.01:
        warnings.append(
            "Marginal or no Brier skill vs the base-rate baseline; calibrated "
            "probabilities do not establish predictive edge or profitability."
        )
    calibration_summary = {
        "method": "platt_scaling_on_chronological_calibration_slice",
        "fold_count_requested": int(n_folds),
        "fold_count_completed": int(completed_folds),
        "skipped_folds": int(len(fold_metrics) - completed_folds),
        "calibration_fraction": float(calibration_fraction),
        "min_calibration_size": int(min_calibration_size),
        "min_oos_samples": int(min_oos_samples),
        "max_ece_for_calibration": float(max_ece_for_calibration),
        "ece": float(overall["ece"]),
        "brier_skill_score": float(overall.get("brier_skill_score", 0.0)),
        "majority_baseline_accuracy": float(
            overall.get("majority_baseline_accuracy", 0.0)
        ),
        "accepted": bool(calibrated),
        "accepted_means": (
            "OOS probability calibration gate only; not predictive skill, "
            "profitability, or production-model approval."
        ),
        "reasons_not_accepted": reasons,
    }
    return EvaluationResult(
        provenance=provenance,
        real_history=real_history,
        metrics=overall,
        fold_metrics=fold_metrics,
        regime_metrics=regime_out,
        calibrated=bool(calibrated),
        profitability_claim=False,
        raw_metrics=raw_overall,
        uncertainty=uncertainty,
        calibration=calibration_summary,
        warnings=warnings,
    )


def cost_aware_backtest(
    ohlcv: pd.DataFrame,
    strategy: Any,
    *,
    initial_capital: float = 100_000.0,
    commission: float = 0.001,
    base_bps: float = 5.0,
    impact_factor: float = 10.0,
    max_slippage_bps: float = 50.0,
    execution_delay_bars: int = 1,
) -> dict[str, Any]:
    """Run the existing backtester with explicit realistic cost assumptions.

    Fills occur on the next bar's open (``execution_delay_bars=1``) and charge
    commission plus volume/order-size-aware slippage on both legs.
    """
    from backtester import BacktestConfig, Backtester

    config = BacktestConfig(
        initial_capital=initial_capital,
        commission=commission,
        base_bps=base_bps,
        impact_factor=impact_factor,
        max_slippage_bps=max_slippage_bps,
        execution_delay_bars=execution_delay_bars,
    )
    backtester = Backtester(config)
    result = backtester.run_backtest(ohlcv, strategy)
    metrics = result["performance_metrics"]
    trades = result["trades"]
    return {
        "assumptions": {
            "commission": commission,
            "base_bps": base_bps,
            "impact_factor": impact_factor,
            "max_slippage_bps": max_slippage_bps,
            "execution_delay_bars": execution_delay_bars,
        },
        "trades": int(len(trades)),
        "total_transaction_cost": (
            float(trades["transaction_cost"].sum()) if len(trades) else 0.0
        ),
        "total_return": float(metrics.total_return),
        "max_drawdown": float(metrics.max_drawdown),
        "sharpe_ratio": float(metrics.sharpe_ratio),
        "profitability_claim": False,
    }


def evaluate_oos_backtest(
    ohlcv: pd.DataFrame,
    strategy_factory: Callable[[], Any],
    *,
    timestamp_col: str = "timestamp",
    n_folds: int = 4,
    provenance: str = "synthetic_fixture",
    real_history: bool = False,
    **cost_kwargs: Any,
) -> dict[str, Any]:
    """Run cost-aware backtests on chronological out-of-sample folds."""
    if timestamp_col in ohlcv.columns:
        idx = _validate_monotonic_timestamps(ohlcv[timestamp_col])
        data = ohlcv.copy()
        data.index = pd.DatetimeIndex(idx)
        data = data.drop(columns=[timestamp_col])
    else:
        data = ohlcv.copy()
        if not isinstance(data.index, pd.DatetimeIndex) or not data.index.is_monotonic_increasing:
            raise LeakageError(
                "OHLCV data needs a monotonic DatetimeIndex or timestamp column"
            )
    folds = expanding_walk_forward_splits(data.index, n_folds=n_folds)
    fold_results: list[dict[str, Any]] = []
    for split in folds:
        test_slice = data.iloc[split.test]
        if len(test_slice) < 3:
            continue
        res = cost_aware_backtest(test_slice, strategy_factory(), **cost_kwargs)
        res["fold"] = split.fold
        res["test_start"] = data.index[split.test[0]].isoformat()
        res["test_end"] = data.index[split.test[-1]].isoformat()
        fold_results.append(res)
    if not fold_results:
        raise LeakageError("No out-of-sample folds had enough bars for backtesting")
    return {
        "provenance": provenance,
        "real_history": real_history,
        "folds": fold_results,
        "mean_total_return": float(np.mean([f["total_return"] for f in fold_results])),
        "total_trades": int(sum(f["trades"] for f in fold_results)),
        "profitability_claim": False,
        "note": (
            "Backtest results are research evidence only, not live profitability; "
            "provenance must be checked before interpreting."
        ),
    }
