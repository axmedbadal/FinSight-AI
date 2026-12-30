#!/usr/bin/env python3
"""Run the research-only B6 validation framework.

Examples:
    python scripts/run_ml_validation.py --output ml_validation_evidence.json
    python scripts/run_ml_validation.py --csv data/raw/20251218_164237_BTCUSDT_1h_20251218_164237.csv \
        --provenance local_raw_csv

Default input is a deterministic synthetic fixture explicitly labelled as such.
No production trading code is invoked and no order is placed.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml_validation import (  # noqa: E402
    DatasetQualityError,
    decide_paper_action,
    evaluate_oos_backtest,
    evaluate_walk_forward_classifier,
    load_ohlcv_csv,
)


class _DeterministicModel:
    def fit(self, X: np.ndarray, y: np.ndarray):
        Xc = X - X.mean(axis=0)
        yc = y.astype(float) - y.mean()
        self.weights = (Xc.T @ yc) / (np.sum(Xc**2, axis=0) + 1e-6)
        self.bias = float(y.mean())
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        prob = 1.0 / (1.0 + np.exp(-(X @ self.weights + self.bias)))
        return np.column_stack([1.0 - prob, prob])


class _SMAValidationStrategy:
    def __init__(self, short: int = 5, long: int = 20) -> None:
        self.name = f"sma_{short}_{long}"
        self.short = short
        self.long = long

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        short_ma = data["close"].rolling(self.short).mean()
        long_ma = data["close"].rolling(self.long).mean()
        return (short_ma > long_ma).astype(float).fillna(0.0)

    def get_position_size(self, data, signals, capital: float) -> pd.Series:
        return signals * capital * 0.5


def _synthetic_frame(rows: int) -> pd.DataFrame:
    rng = np.random.default_rng(2026)
    ts = pd.date_range("2025-01-01", periods=rows, freq="h", tz="UTC")
    x1 = rng.normal(size=rows)
    x2 = rng.normal(size=rows)
    prob = 1.0 / (1.0 + np.exp(-(0.8 * x1 - 0.4 * x2)))
    y = (rng.random(rows) < prob).astype(int)
    regime = np.where(x1 >= 0, "TRENDING_UP", "SIDEWAYS")
    return pd.DataFrame(
        {"timestamp": ts, "f1": x1, "f2": x2, "label": y, "regime": regime}
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Optional OHLCV CSV for data quality / OOS backtest")
    parser.add_argument(
        "--provenance",
        default="synthetic_fixture",
        help="Label for output provenance (e.g. synthetic_fixture or local_raw_csv)",
    )
    parser.add_argument("--output", type=Path, help="Optional JSON output path")
    args = parser.parse_args()

    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "research_only": True,
        "live_order_execution": False,
        "note": (
            "Validation mechanics and data quality only. No profitability or "
            "production-readiness claim is made."
        ),
    }

    if args.csv:
        try:
            ohlcv, quality = load_ohlcv_csv(args.csv)
        except DatasetQualityError as exc:
            report["error"] = str(exc)
            print(json.dumps(report, indent=2))
            return 1
        report["dataset"] = {
            "path": str(args.csv),
            "provenance": args.provenance,
            "quality": quality,
        }
        if len(ohlcv) >= 40:
            try:
                report["oos_backtest"] = evaluate_oos_backtest(
                    ohlcv,
                    lambda: _SMAValidationStrategy(5, 20),
                    n_folds=4,
                    provenance=args.provenance,
                    real_history=args.provenance != "synthetic_fixture",
                )
            except Exception as exc:
                report["oos_backtest_error"] = f"{type(exc).__name__}: {exc}"
        else:
            report["oos_backtest_error"] = "insufficient rows (<40)"
    else:
        frame = _synthetic_frame(400)
        result = evaluate_walk_forward_classifier(
            frame,
            feature_cols=["f1", "f2"],
            label_col="label",
            regime_col="regime",
            model_factory=_DeterministicModel,
            n_folds=4,
            provenance="synthetic_fixture",
            real_history=False,
        )
        report["dataset"] = {
            "provenance": "synthetic_fixture",
            "rows": int(len(frame)),
            "real_history": False,
        }
        report["walk_forward"] = {
            "overall": result.metrics,
            "folds": result.fold_metrics,
            "regimes": result.regime_metrics,
            "calibrated": result.calibrated,
            "profitability_claim": result.profitability_claim,
        }
        # Calibration is not claimed for this synthetic demo; outputs must HOLD.
        report["decision_policy_check"] = {
            "uncalibrated": decide_paper_action(
                0.9, calibrated=False, model_version=0
            ).__dict__,
        }

    text = json.dumps(report, indent=2, default=str)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
