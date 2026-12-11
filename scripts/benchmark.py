#!/usr/bin/env python3
"""Reproducible micro-benchmarks for FinSight AI.

Every number printed here is measured on the machine that runs the script.
Results are indicative, not a guarantee: CPU, Python and library versions all
change the outcome. Run with::

    python scripts/benchmark.py
    python scripts/benchmark.py --json performance_report.json

The suite deliberately avoids network calls so it can run in CI or offline.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd


def _timeit(fn, repeats: int = 5) -> dict[str, float]:
    samples: list[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000.0)
    return {
        "runs": repeats,
        "mean_ms": round(statistics.mean(samples), 3),
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "max_ms": round(max(samples), 3),
    }


def _synthetic_ohlcv(rows: int = 1000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    drift = rng.normal(0, 0.0008, rows)
    close = 100 * np.exp(np.cumsum(drift))
    spread = np.abs(rng.normal(0, 0.004, rows)) + 0.001
    high = close * (1 + spread)
    low = close * (1 - spread)
    open_ = np.concatenate([[close[0]], close[:-1]])
    volume = rng.integers(1_000, 100_000, rows).astype(float)
    index = pd.date_range("2024-01-01", periods=rows, freq="h")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=index,
    )


def bench_feature_engineering() -> dict:
    from feature_engineer import FeatureEngineer

    data = _synthetic_ohlcv(1000)
    engineer = FeatureEngineer()
    return _timeit(lambda: engineer.calculate_all_indicators(data.copy()), repeats=5)


def bench_backtest() -> dict:
    from backtester import SMAStrategy, Backtester, BacktestConfig

    data = _synthetic_ohlcv(1000)
    backtester = Backtester(BacktestConfig())
    strategy = SMAStrategy(short_window=10, long_window=30)

    def run() -> None:
        backtester.run_backtest(data.copy(), strategy)

    return _timeit(run, repeats=3)


def bench_risk_check() -> dict:
    from risk_manager import RiskManager

    manager = RiskManager()
    signal = {
        "symbol": "BTCUSDT",
        "signal_type": "BUY",
        "confidence": 0.8,
        "entry_price": 50000.0,
        "stop_loss": 48500.0,
        "take_profit": 53000.0,
        "timestamp": pd.Timestamp.utcnow().to_pydatetime(),
    }
    return _timeit(
        lambda: manager.check_risk([signal], portfolio_value=100000.0, positions={}),
        repeats=20,
    )


def bench_council() -> dict:
    from council_v2 import CouncilOrchestrator

    features = _synthetic_ohlcv(120)
    council = CouncilOrchestrator(symbols=["BTCUSDT"], timeframes=["1h"])
    return _timeit(
        lambda: council.evaluate(
            symbol="BTCUSDT",
            timeframe="1h",
            features=features.copy(),
            regime="trending",
            sentiment=0.1,
        ),
        repeats=5,
    )


def bench_database() -> dict:
    import asyncio
    import tempfile

    from db_layer import DatabaseConfig, DatabaseManager

    db_path = Path(tempfile.mkdtemp()) / "bench.db"
    manager = DatabaseManager(DatabaseConfig(backend="sqlite", db_path=str(db_path)))

    async def scenario() -> float:
        await manager.connect()
        await manager.execute(
            "CREATE TABLE IF NOT EXISTS bench (id INTEGER PRIMARY KEY, value REAL)"
        )
        start = time.perf_counter()
        for i in range(200):
            await manager.execute("INSERT INTO bench (value) VALUES (?)", (float(i),))
        await manager.fetch("SELECT * FROM bench")
        elapsed = (time.perf_counter() - start) * 1000.0
        await manager.disconnect()
        return elapsed

    return {"insert_200_and_fetch_ms": round(asyncio.run(scenario()), 3)}


def bench_api() -> dict:
    from monitoring_system.monitoring_api import API_TOKEN, app

    headers = {"Authorization": f"Bearer {API_TOKEN}"}
    with app.test_client() as client:
        return _timeit(
            lambda: client.get("/api/monitoring/system-health", headers=headers),
            repeats=20,
        )


def bench_import_time() -> dict:
    import subprocess

    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-c", "import main"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    elapsed = (time.perf_counter() - start) * 1000.0
    return {
        "import_main_ms": round(elapsed, 3),
        "returncode": proc.returncode,
    }


def _memory_mb() -> float | None:
    try:
        import psutil
    except ImportError:
        return None
    return round(psutil.Process().memory_info().rss / (1024 * 1024), 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", metavar="PATH", help="Write results as JSON")
    parser.add_argument("--skip-backtest", action="store_true")
    args = parser.parse_args(argv)

    results: dict[str, object] = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "memory_after_import_mb": _memory_mb(),
    }

    benchmarks = [
        ("feature_engineering_1000_rows", bench_feature_engineering),
        ("risk_check", bench_risk_check),
        ("council_evaluate_120_rows", bench_council),
        ("database_sqlite", bench_database),
        ("api_system_health", bench_api),
        ("import_main", bench_import_time),
    ]
    if not args.skip_backtest:
        benchmarks.insert(1, ("backtest_1000_rows", bench_backtest))

    for name, fn in benchmarks:
        print(f"Running {name} …", flush=True)
        try:
            results[name] = fn()
        except Exception as exc:  # noqa: BLE001 - a benchmark may be optional
            results[name] = {"error": f"{type(exc).__name__}: {exc}"}
            print(f"  {name} failed: {exc}", file=sys.stderr)

    print(json.dumps(results, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
