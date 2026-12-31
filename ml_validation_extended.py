"""Extended research-only ML validation diagnostics (B6).

This module expands the research-only framework in ``ml_validation.py`` with:

* simple, leak-free baselines evaluated on exactly the same chronological
  expanding walk-forward splits (base rate, previous-bar persistence, trend
  follow, logistic regression, gradient boosting and random forest);
* a predefined out-of-sample acceptance policy that rejects models failing
  any criterion (Brier skill, accuracy uplift, calibration, fold consistency
  and VOLATILE-regime skill);
* cost/slippage/execution-delay sensitivity for a research-only SMA strategy.

It never feeds the live trading path, never changes production signals, sizing
or risk logic, and never places orders. No acceptance result here is a
production-model approval; every research output must remain HOLD until a
separate production model approval exists.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml_validation import (
    DIRECTIONAL_FEATURE_COLS,
    EvaluationResult,
    evaluate_oos_backtest,
    evaluate_walk_forward_calibrated_classifier,
    load_ohlcv_csv,
)

# Predefined before running the datasets in this investigation. A model must
# satisfy every criterion to be accepted as a research candidate. Acceptance
# is NOT production approval.
ACCEPTANCE_CRITERIA: dict[str, Any] = {
    "requires_real_history": True,
    "requires_calibration_gate": True,
    "min_oos_samples": 200,
    "max_ece": 0.05,
    "min_brier_skill_score": 0.01,
    "min_accuracy_uplift_vs_majority": 0.01,
    "min_positive_bss_fold_fraction": 0.75,
    "required_regimes": ["VOLATILE"],
    "min_regime_samples": 100,
    "min_regime_brier_skill_score": 0.0,
    "requires_positive_cost_aware_return": True,
    "cost_aware_gate_basis": (
        "Research-only SMA(5,20) OOS validation proxy under baseline_realistic "
        "costs; no production strategy or execution path is implied."
    ),
    "rationale": (
        "Predefined before evaluating the multi-symbol/additional-period "
        "matrix. BSS >= 0.01 matches the framework's existing marginal-skill "
        "warning threshold; accuracy must beat the test majority baseline by "
        "at least 1 percentage point; at least 75% of chronological OOS folds "
        "must have positive BSS; VOLATILE regime OOS BSS must be non-negative; "
        "and the research backtest must remain positive under baseline costs. "
        "Passing is only a research-candidate screen, never production approval."
    ),
}


class BaseRateModel:
    """Past-only base-rate baseline."""

    def fit(self, X: np.ndarray, y: np.ndarray) -> BaseRateModel:
        self.p = float(np.mean(y))
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p = np.full(len(X), self.p, dtype=float)
        return np.column_stack([1.0 - p, p])


class SignFeatureModel:
    """Past-only sign-conditioned probability baseline for one feature."""

    def __init__(self, feature_index: int) -> None:
        self.feature_index = int(feature_index)

    def fit(self, X: np.ndarray, y: np.ndarray) -> SignFeatureModel:
        self.base = float(np.mean(y))
        values = X[:, self.feature_index]
        pos = values >= 0
        self.p_pos = float(np.mean(y[pos])) if pos.any() else self.base
        self.p_neg = float(np.mean(y[~pos])) if (~pos).any() else self.base
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p = np.where(
            X[:, self.feature_index] >= 0,
            self.p_pos,
            self.p_neg,
        ).astype(float)
        return np.column_stack([1.0 - p, p])


def _logistic_factory() -> Any:
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=1000, C=1.0, solver="lbfgs", random_state=0),
    )


def _hgb_factory() -> Any:
    from sklearn.ensemble import HistGradientBoostingClassifier

    return HistGradientBoostingClassifier(
        max_iter=100,
        max_depth=3,
        learning_rate=0.05,
        min_samples_leaf=50,
        l2_regularization=1.0,
        random_state=0,
    )


def _rf_factory() -> Any:
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(
        n_estimators=100,
        max_depth=4,
        min_samples_leaf=50,
        random_state=0,
        n_jobs=1,
    )


def baseline_factories() -> dict[str, Callable[[], Any]]:
    """Return fresh baseline/model factories keyed by stable display name."""
    feature_index = {name: i for i, name in enumerate(DIRECTIONAL_FEATURE_COLS)}
    return {
        "base_rate": BaseRateModel,
        "persistence_ret_1": lambda: SignFeatureModel(feature_index["ret_1"]),
        "trend_follow_24": lambda: SignFeatureModel(feature_index["trend_24"]),
        "logistic_regression": _logistic_factory,
        "hist_gradient_boosting": _hgb_factory,
        "random_forest": _rf_factory,
    }


def evaluate_model_acceptance(
    result: EvaluationResult,
    *,
    criteria: dict[str, Any] | None = None,
    cost_aware_return: float | None = None,
) -> dict[str, Any]:
    """Apply the predefined OOS acceptance criteria to one evaluation result."""
    rules = dict(ACCEPTANCE_CRITERIA)
    if criteria:
        rules.update(criteria)

    metrics = result.metrics
    folds = [
        f
        for f in result.fold_metrics
        if "brier_skill_score" in f and "skipped" not in f
    ]
    positive_bss_folds = [f for f in folds if f["brier_skill_score"] > 0]
    fold_fraction = (
        len(positive_bss_folds) / len(folds) if folds else 0.0
    )
    bss = float(metrics.get("brier_skill_score", float("-inf")))
    accuracy = float(metrics.get("accuracy", 0.0))
    majority = float(metrics.get("majority_baseline_accuracy", 0.0))
    uplift = accuracy - majority
    ece = float(metrics.get("ece", float("inf")))
    n = int(metrics.get("n", 0))

    regime_checks: dict[str, Any] = {}
    for regime in rules["required_regimes"]:
        regime_metrics = result.regime_metrics.get(regime)
        if regime_metrics is None:
            regime_checks[regime] = {
                "present": False,
                "passed": False,
                "n": 0,
                "brier_skill_score": None,
            }
            continue
        regime_n = int(regime_metrics.get("n", 0))
        regime_bss = float(regime_metrics.get("brier_skill_score", float("-inf")))
        regime_checks[regime] = {
            "present": True,
            "n": regime_n,
            "brier_skill_score": regime_bss,
            "accuracy": float(regime_metrics.get("accuracy", 0.0)),
            "passed": bool(
                regime_n >= int(rules["min_regime_samples"])
                and regime_bss >= float(rules["min_regime_brier_skill_score"])
            ),
        }

    checks: dict[str, Any] = {
        "real_history": bool(result.real_history)
        if rules["requires_real_history"]
        else True,
        "calibration_gate_accepted": (
            bool(result.calibrated) if rules["requires_calibration_gate"] else True
        ),
        "oos_samples_sufficient": n >= int(rules["min_oos_samples"]),
        "ece_within_limit": ece <= float(rules["max_ece"]),
        "brier_skill_score_meets_min": bss >= float(rules["min_brier_skill_score"]),
        "accuracy_uplift_meets_min": uplift
        >= float(rules["min_accuracy_uplift_vs_majority"]),
        "positive_bss_fold_fraction_meets_min": fold_fraction
        >= float(rules["min_positive_bss_fold_fraction"]),
        "required_regimes_pass": all(
            check["passed"] for check in regime_checks.values()
        ),
    }
    if rules.get("requires_positive_cost_aware_return", True):
        checks["cost_aware_return_positive"] = bool(
            cost_aware_return is not None and cost_aware_return > 0.0
        )
    else:
        checks["cost_aware_return_positive"] = True

    failed = [name for name, passed in checks.items() if not passed]
    accepted = not failed
    return {
        "accepted_as_research_candidate": accepted,
        "production_model_approved": False,
        "paper_action": "HOLD",
        "checks": checks,
        "failed_criteria": failed,
        "observed": {
            "n": n,
            "accuracy": accuracy,
            "majority_baseline_accuracy": majority,
            "accuracy_uplift": uplift,
            "brier_skill_score": bss,
            "ece": ece,
            "positive_bss_folds": len(positive_bss_folds),
            "completed_folds": len(folds),
            "positive_bss_fold_fraction": fold_fraction,
            "required_regimes": regime_checks,
            "cost_aware_mean_return": cost_aware_return,
            "cost_aware_mean_return_source": (
                "research-only SMA(5,20) OOS validation proxy, "
                "baseline_realistic profile"
            ),
        },
        "criteria": rules,
        "decision_note": (
            "Research-candidate screen only. Even an accepted model would "
            "remain HOLD until a separate production model approval exists; "
            "models failing any criterion are rejected."
        ),
    }


class ValidationSMAStrategy:
    """Research-only SMA strategy used for cost sensitivity, not production."""

    def __init__(self, short: int = 5, long: int = 20) -> None:
        self.name = f"sma_{short}_{long}"
        self.short = int(short)
        self.long = int(long)

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        short_ma = data["close"].rolling(self.short).mean()
        long_ma = data["close"].rolling(self.long).mean()
        return (short_ma > long_ma).astype(float).fillna(0.0)

    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        return signals * capital * 0.5


COST_PROFILES: dict[str, dict[str, Any]] = {
    "zero_cost_next_bar": {
        "commission": 0.0,
        "base_bps": 0.0,
        "impact_factor": 0.0,
        "max_slippage_bps": 0.0,
        "execution_delay_bars": 1,
        "description": "No commission/slippage, next-bar open fill (execution-delay only).",
    },
    "baseline_realistic": {
        "commission": 0.001,
        "base_bps": 5.0,
        "impact_factor": 10.0,
        "max_slippage_bps": 50.0,
        "execution_delay_bars": 1,
        "description": "0.1% commission + 5 bps base slippage + size impact, next-bar fill.",
    },
    "elevated_stress": {
        "commission": 0.002,
        "base_bps": 15.0,
        "impact_factor": 25.0,
        "max_slippage_bps": 100.0,
        "execution_delay_bars": 2,
        "description": "0.2% commission + 15 bps base slippage + higher impact, two-bar delay.",
    },
}


def summarize_cost_result(result: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    folds = result["folds"]
    returns = [float(f["total_return"]) for f in folds]
    costs = [float(f["total_transaction_cost"]) for f in folds]
    trades = [int(f["trades"]) for f in folds]
    mean_return = float(result["mean_total_return"])
    return {
        "provenance": result["provenance"],
        "real_history": result["real_history"],
        "profitability_claim": False,
        "assumptions": dict(profile),
        "folds": folds,
        "mean_total_return": mean_return,
        "min_fold_return": float(min(returns)) if returns else None,
        "max_fold_return": float(max(returns)) if returns else None,
        "total_trades": int(result["total_trades"]),
        "total_transaction_cost": float(sum(costs)),
        "mean_transaction_cost_per_fold": float(np.mean(costs)) if costs else None,
        "fold_trade_counts": trades,
        "positive_cost_aware_return": bool(mean_return > 0.0 and result["total_trades"] > 0),
        "note": (
            "Research-only OOS backtest with an SMA validation strategy. "
            "Not a production strategy and not evidence of live profitability."
        ),
    }


def evaluate_cost_sensitivity(
    ohlcv: pd.DataFrame,
    *,
    n_folds: int = 4,
    provenance: str = "synthetic_fixture",
    real_history: bool = False,
    profiles: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate identical chronological OOS folds across cost/slippage profiles."""
    selected = profiles or COST_PROFILES
    per_profile: dict[str, Any] = {}
    for name, profile in selected.items():
        kwargs = {
            k: profile[k]
            for k in (
                "commission",
                "base_bps",
                "impact_factor",
                "max_slippage_bps",
                "execution_delay_bars",
            )
        }
        raw = evaluate_oos_backtest(
            ohlcv,
            lambda: ValidationSMAStrategy(5, 20),
            n_folds=n_folds,
            provenance=provenance,
            real_history=real_history,
            **kwargs,
        )
        per_profile[name] = summarize_cost_result(raw, profile)
    return {
        "strategy": "sma_5_20_research_validation_only",
        "n_folds": int(n_folds),
        "profiles": per_profile,
    }


def evaluate_dataset_matrix(
    dataset_specs: list[dict[str, Any]],
    *,
    n_folds: int = 4,
    horizon: int = 1,
    criteria: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run baselines/acceptance/cost sensitivity on each verified dataset."""
    from datetime import datetime, timezone
    import hashlib
    import json

    from ml_validation import build_directional_dataset

    datasets_out: list[dict[str, Any]] = []
    factories = baseline_factories()
    for spec in dataset_specs:
        csv_path = Path(spec["csv"])
        manifest_path = Path(spec["manifest"]) if spec.get("manifest") else None
        if not csv_path.exists():
            raise FileNotFoundError(csv_path)
        if manifest_path is not None and not manifest_path.exists():
            raise FileNotFoundError(manifest_path)

        actual_sha = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        manifest = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_path is not None
            else None
        )
        expected_sha = None
        sha_match = None
        if manifest is not None:
            expected_sha = str(
                manifest.get("canonical_csv_sha256", "")
            ).replace("-", "").lower()
            sha_match = bool(expected_sha == actual_sha)

        ohlcv, quality = load_ohlcv_csv(csv_path)
        frame, feature_quality = build_directional_dataset(ohlcv, horizon=horizon)
        provenance = spec.get(
            "provenance",
            "binance_public_archive" if manifest is not None else "local_raw_csv",
        )
        real_history = provenance != "synthetic_fixture"

        cost = evaluate_cost_sensitivity(
            ohlcv,
            n_folds=n_folds,
            provenance=provenance,
            real_history=real_history,
        )
        baseline_cost_return = cost["profiles"]["baseline_realistic"][
            "mean_total_return"
        ]

        models_out: dict[str, Any] = {}
        split_signatures: dict[str, list[tuple[Any, Any]]] = {}
        for model_name, factory in factories.items():
            result = evaluate_walk_forward_calibrated_classifier(
                frame,
                feature_cols=DIRECTIONAL_FEATURE_COLS,
                label_col="label",
                regime_col="regime",
                model_factory=factory,
                n_folds=n_folds,
                threshold=0.5,
                calibration_fraction=0.25,
                min_calibration_size=50,
                min_oos_samples=200,
                max_ece_for_calibration=0.05,
                provenance=provenance,
                real_history=real_history,
            )
            split_signatures[model_name] = [
                (f.get("test_start"), f.get("test_end"))
                for f in result.fold_metrics
                if "skipped" not in f
            ]
            acceptance = evaluate_model_acceptance(
                result,
                criteria=criteria,
                cost_aware_return=baseline_cost_return,
            )
            models_out[model_name] = {
                "overall": result.metrics,
                "raw_overall": result.raw_metrics,
                "uncertainty": result.uncertainty,
                "calibration": result.calibration,
                "regimes": result.regime_metrics,
                "folds": result.fold_metrics,
                "calibrated": result.calibrated,
                "profitability_claim": result.profitability_claim,
                "warnings": result.warnings,
                "acceptance": acceptance,
            }

        signatures = list(split_signatures.values())
        identical_splits = all(sig == signatures[0] for sig in signatures)
        datasets_out.append(
            {
                "name": spec.get("name", csv_path.stem),
                "symbol": spec.get("symbol"),
                "interval": spec.get("interval", "1h"),
                "csv": str(csv_path),
                "manifest": str(manifest_path) if manifest_path else None,
                "provenance": provenance,
                "real_history": real_history,
                "sha256": actual_sha,
                "manifest_sha256": expected_sha,
                "manifest_sha256_match": sha_match,
                "quality": quality,
                "feature_quality": feature_quality,
                "model_split_signatures": split_signatures,
                "identical_chronological_splits_across_models": identical_splits,
                "models": models_out,
                "cost_sensitivity": cost,
            }
        )

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "research_only": True,
        "live_order_execution": False,
        "production_model_approved": False,
        "recommended_status": "HOLD",
        "acceptance_criteria_predefined": dict(ACCEPTANCE_CRITERIA),
        "datasets": datasets_out,
        "summary": {
            "datasets_evaluated": len(datasets_out),
            "models_tested": sorted(factories.keys()),
            "model_evaluations": sum(len(d["models"]) for d in datasets_out),
            "accepted_as_research_candidate": sum(
                1
                for d in datasets_out
                for m in d["models"].values()
                if m["acceptance"]["accepted_as_research_candidate"]
            ),
            "all_models_rejected": all(
                not m["acceptance"]["accepted_as_research_candidate"]
                for d in datasets_out
                for m in d["models"].values()
            ),
            "all_splits_identical_across_models": all(
                d["identical_chronological_splits_across_models"]
                for d in datasets_out
            ),
            "all_manifests_verified": all(
                d["manifest_sha256_match"] is True for d in datasets_out
            ),
            "production_model_approved": False,
            "recommended_status": "HOLD",
        },
        "note": (
            "Research-only B6 diagnostics on public historical data. No "
            "profitability or production-readiness claim is made. HOLD remains "
            "mandatory because no approved production model exists."
        ),
    }
