#!/usr/bin/env python3
"""Import smoke test: prove the core modules import in a clean environment.

This catches broken imports, missing transitive dependencies and syntax errors
before the much slower test suite runs. It intentionally does not touch the
network or start any background services.

Usage: python scripts/import_smoke.py
"""

from __future__ import annotations

import importlib
import sys
import traceback
from pathlib import Path

# Make the repository root importable when this file is run as a script.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CORE_MODULES = [
    "main",
    "db_layer",
    "config_schema",
    "logging_config",
    "feature_engineer",
    "signal_generator",
    "signal_integrity_gate",
    "signal_preprocessor",
    "council_v2",
    "hierarchical_consensus_manager",
    "risk_manager",
    "order_executor",
    "backtester",
    "meta_labeler",
    "regime_detector",
    "portfolio_optimizer",
    "correlation_manager",
    "slippage_model",
    "circuit_breakers",
    "feed_health",
]

OPTIONAL_MODULES = [
    # Heavy / optional ML stack. Report but don't fail the smoke test when an
    # optional dependency is absent in a minimal deployment.
    "ml_trainer",
    "heterogeneous_ensemble",
    "shap_explainer",
    "conformal_prediction",
]


def _try_import(name: str) -> str | None:
    try:
        importlib.import_module(name)
        return None
    except Exception:  # noqa: BLE001 - report every import failure
        return traceback.format_exc()


def main() -> int:
    failures: list[tuple[str, str]] = []
    optional_failures: list[tuple[str, str]] = []

    for name in CORE_MODULES:
        error = _try_import(name)
        if error:
            failures.append((name, error))

    for name in OPTIONAL_MODULES:
        error = _try_import(name)
        if error:
            optional_failures.append((name, error))

    if optional_failures:
        print("Optional modules that could not be imported:")
        for name, error in optional_failures:
            print(f"  - {name}: {error.strip().splitlines()[-1]}")

    if failures:
        print(f"\n{len(failures)} core module(s) failed to import:", file=sys.stderr)
        for name, error in failures:
            print(f"\n=== {name} ===\n{error}", file=sys.stderr)
        return 1

    print(f"Import smoke OK: {len(CORE_MODULES)} core modules imported.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
