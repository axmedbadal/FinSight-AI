"""Tests for Deliverable 6: HMM Regime Benchmark."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest

from hmm_regime_benchmark import BenchmarkResult, HMMRegimeBenchmark


def _make_ohlcv(n=200):
    np.random.seed(42)
    returns = np.random.randn(n) * 0.02
    close = 100 * np.exp(np.cumsum(returns))
    df = pd.DataFrame(
        {
            "open": close * (1 + np.random.randn(n) * 0.005),
            "high": close * (1 + abs(np.random.randn(n) * 0.01)),
            "low": close * (1 - abs(np.random.randn(n) * 0.01)),
            "close": close,
            "volume": np.random.randint(1000, 10000, n).astype(float),
        }
    )
    return df


class TestHMMRegimeBenchmark:
    def test_init(self):
        bench = HMMRegimeBenchmark()
        assert bench.n_states == 5
        assert bench.model is None

    def test_prepare_features(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(100)
        X = bench.prepare_features(df)
        assert X.shape[1] == 3  # momentum, volatility, volume_ratio
        assert len(X) > 0

    def test_detect_without_model(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(100)
        result = bench.detect(df)
        assert result["regime"] == "UNKNOWN"
        assert result["trained"] is False

    def test_train_and_detect(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(200)
        train_result = bench.train(df)
        assert train_result["trained"] is True

        detect_result = bench.detect(df)
        assert detect_result["trained"] is True
        assert detect_result["regime"] in [
            "TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE", "UNKNOWN"
        ]
        assert 0 <= detect_result["confidence"] <= 1

    def test_compare(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(200)
        bench.train(df)

        result = bench.compare("TRENDING_UP", 0.8, df)
        assert isinstance(result, BenchmarkResult)
        assert result.primary_regime == "TRENDING_UP"
        assert result.benchmark_regime in [
            "TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE", "UNKNOWN"
        ]

    def test_compare_disagreement(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(200)
        bench.train(df)

        result = bench.compare("TRENDING_UP", 0.8, df)
        assert isinstance(result.disagreement, bool)

    def test_get_stats_empty(self):
        bench = HMMRegimeBenchmark()
        stats = bench.get_stats()
        assert stats["total_comparisons"] == 0
        assert stats["disagreement_rate"] == 0.0

    def test_get_stats_after_comparisons(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(200)
        bench.train(df)

        for _ in range(5):
            bench.compare("TRENDING_UP", 0.7, df)

        stats = bench.get_stats()
        assert stats["total_comparisons"] == 5
        assert "disagreement_rate" in stats
        assert "recent_comparisons" in stats

    def test_record_outcome(self):
        bench = HMMRegimeBenchmark()
        bench.record_outcome("TRENDING_UP")
        bench.record_outcome("SIDEWAYS")
        stats = bench.get_stats()
        assert stats["total_comparisons"] == 0  # no comparisons yet

    def test_insufficient_data(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(10)
        result = bench.train(df)
        assert result["trained"] is False

    def test_missing_close_column(self):
        bench = HMMRegimeBenchmark()
        df = pd.DataFrame({"open": [1, 2], "volume": [100, 200]})
        with pytest.raises(ValueError):
            bench.prepare_features(df)

    def test_state_mapping_after_train(self):
        bench = HMMRegimeBenchmark()
        df = _make_ohlcv(200)
        bench.train(df)
        assert len(bench.state_mapping) > 0
