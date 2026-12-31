#!/usr/bin/env python3
"""Run the extended research-only B6 validation matrix.

Evaluates leak-free baseline models on identical chronological walk-forward
splits across verified public-historical datasets, applies predefined OOS
acceptance criteria, diagnoses the VOLATILE regime, and measures
cost/slippage/execution-delay sensitivity for a research-only SMA strategy.

No production trading code is invoked, no order is placed, and every model
remains HOLD unless a separate production approval exists.

Example:
    python scripts/run_ml_validation_matrix.py \
        --output ml_validation_matrix_evidence.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml_validation_extended import evaluate_dataset_matrix  # noqa: E402


def _dataset_specs(paths: list[Path]) -> list[dict]:
    specs = []
    for csv_path in paths:
        manifest = csv_path.with_suffix(".manifest.json")
        match = re.match(r"([A-Z0-9]+)_(\d+[mhd])_(\d{4})", csv_path.stem)
        symbol = match.group(1) if match else None
        interval = match.group(2) if match else None
        year = match.group(3) if match else None
        specs.append(
            {
                "name": csv_path.stem,
                "csv": str(csv_path),
                "manifest": str(manifest) if manifest.exists() else None,
                "symbol": symbol,
                "interval": interval,
                "year": year,
                "provenance": "binance_public_archive" if manifest.exists() else "local_raw_csv",
            }
        )
    return specs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--csv",
        type=Path,
        action="append",
        dest="csvs",
        help="Dataset CSV to evaluate (repeatable). Defaults to validation_data/*.csv",
    )
    parser.add_argument("--n-folds", type=int, default=4)
    parser.add_argument("--horizon", type=int, default=1)
    parser.add_argument("--output", type=Path, help="Write JSON report to this path")
    args = parser.parse_args()

    if args.csvs:
        paths = [p for p in args.csvs]
    else:
        paths = sorted((ROOT / "validation_data").glob("*.csv"))
    if not paths:
        print("No datasets found", file=sys.stderr)
        return 2
    for path in paths:
        if not path.exists():
            print(f"Dataset not found: {path}", file=sys.stderr)
            return 2

    report = evaluate_dataset_matrix(
        _dataset_specs(paths),
        n_folds=args.n_folds,
        horizon=args.horizon,
    )
    text = json.dumps(report, indent=2, default=str)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {args.output}")
        print(json.dumps(report["summary"], indent=2))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
