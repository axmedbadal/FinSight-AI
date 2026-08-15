#!/usr/bin/env python3
"""
cProfile benchmark for FinSight AI hot paths (Phase 3.4).

Profiles the indicator pipeline and council evaluation on synthetic market
data so we can identify hotspots before/after performance work.

Usage:
    python tests/profile_hot_paths.py [--top 25]

Outputs cumulative time by function (pstats) to stdout and writes a
cumulative dump to ``profiling_results.prof`` in the current directory.
"""

import argparse
import cProfile
import io
import pstats
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_synthetic_ohlcv(n: int = 5000) -> pd.DataFrame:
    """Deterministic OHLCV frame for benchmarking."""
    rng = np.random.default_rng(0)
    idx = pd.date_range("2025-01-01", periods=n, freq="1min")
    close = 100 + np.cumsum(rng.normal(0, 0.4, n))
    high = close + rng.uniform(0.1, 0.8, n)
    low = close - rng.uniform(0.1, 0.8, n)
    open_ = close + rng.normal(0, 0.3, n)
    volume = rng.integers(100, 5000, n).astype(float)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


def profile_indicators(df: pd.DataFrame) -> None:
    """Profile the canonical indicator computations (Phase 2.1 hot path)."""
    from finsight_ai.core import indicators

    for _ in range(10):
        indicators.calculate_rsi(df["close"])
        indicators.calculate_macd(df["close"])
        indicators.calculate_bollinger_bands(df["close"])
        indicators.calculate_atr(df["high"], df["low"], df["close"])
        indicators.calculate_vwap(df["high"], df["low"], df["close"], df["volume"])
        indicators.detect_rsi_divergence(df["close"], df["high"], df["low"])


def profile_feature_engineering(df: pd.DataFrame) -> None:
    """Profile full feature engineering pipeline."""
    from feature_engineer import FeatureEngineer

    fe = FeatureEngineer(output_dir="data/processed/features")
    for _ in range(5):
        fe.calculate_all_indicators(df.copy())


def profile_council(df: pd.DataFrame) -> None:
    """Profile council-of-experts evaluation on a single symbol/timeframe."""
    from council_v2 import CouncilOrchestrator

    council = CouncilOrchestrator(symbols=["BTCUSDT"], timeframes=["1h"])
    for _ in range(5):
        council.evaluate("BTCUSDT", "1h", df, regime="TRENDING_UP")


def profile_vectorized_scoring(df: pd.DataFrame) -> None:
    """Profile vectorized vs scalar technical scoring (Phase 3.3)."""
    from feature_engineer import FeatureEngineer
    from signal_generator import SignalGenerator

    gen = SignalGenerator.__new__(SignalGenerator)
    fe = FeatureEngineer(output_dir="data/processed/features")
    features = fe.calculate_all_indicators(df.copy())

    for _ in range(10):
        gen._calculate_technical_score_vectorized(features)


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile FinSight AI hot paths")
    parser.add_argument("--top", type=int, default=25, help="Top N functions to show")
    parser.add_argument("--rows", type=int, default=5000, help="Synthetic OHLCV rows")
    args = parser.parse_args()

    df = make_synthetic_ohlcv(args.rows)
    print(f"Synthetic data: {df.shape[0]} rows")

    profiler = cProfile.Profile()

    def _run_all():
        profile_indicators(df)
        profile_feature_engineering(df)
        profile_council(df)
        profile_vectorized_scoring(df)

    profiler.runcall(_run_all)
    profiler.disable()

    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream).sort_stats("cumulative")
    stats.print_stats(args.top)
    print(stream.getvalue())

    out = Path("profiling_results.prof")
    profiler.dump_stats(str(out))
    print(f"Dump written to {out}")


if __name__ == "__main__":
    main()
