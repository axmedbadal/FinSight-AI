"""Tests for per-pair backtest report generator."""

import json
import os
import tempfile
import pytest
from dataclasses import dataclass
from pair_report_generator import (
    compute_pair_metrics,
    aggregate_pair_metrics,
    generate_pair_report,
    PairMetrics,
)


@dataclass
class FakePerfMetrics:
    total_return: float = 0.15
    annualized_return: float = 0.12
    volatility: float = 0.20
    sharpe_ratio: float = 0.60
    sortino_ratio: float = 0.90
    max_drawdown: float = -0.10
    win_rate: float = 0.55
    profit_factor: float = 1.5
    var_95: float = -0.02
    var_99: float = -0.04


import pandas as pd
import numpy as np


class TestComputePairMetrics:
    def test_basic_metrics(self):
        perf = FakePerfMetrics()
        trades = pd.DataFrame({
            "type": ["BUY", "SELL", "BUY", "SELL"],
            "pnl": [0.0, 100.0, 0.0, -50.0],
            "holding_period": [2.0, 3.0, 1.0, 2.0],
        })
        pair = compute_pair_metrics("SOLUSDT", perf, trades)
        assert pair.symbol == "SOLUSDT"
        assert pair.total_return == 0.15
        assert pair.sharpe_ratio == 0.60
        assert pair.total_trades == 2
        assert pair.avg_profit_per_trade == 25.0

    def test_no_trades(self):
        perf = FakePerfMetrics()
        trades = pd.DataFrame()
        pair = compute_pair_metrics("BTCUSDT", perf, trades)
        assert pair.total_trades == 0
        assert pair.avg_profit_per_trade == 0.0

    def test_no_close_trades(self):
        perf = FakePerfMetrics()
        trades = pd.DataFrame({"type": ["BUY", "BUY"], "pnl": [0.0, 0.0]})
        pair = compute_pair_metrics("ETHUSDT", perf, trades)
        assert pair.total_trades == 0


class TestAggregatePairMetrics:
    def test_aggregates_correctly(self):
        pairs = [
            PairMetrics("A", 0.2, 0.15, 0.2, 1.0, 0.8, -0.05, 0.6, 2.0, 10, 5.0, 2.0),
            PairMetrics("B", 0.1, 0.10, 0.25, 0.5, 0.6, -0.15, 0.5, 1.5, 8, -2.0, 3.0),
        ]
        agg = aggregate_pair_metrics(pairs)
        assert abs(agg.total_return_mean - 0.15) < 1e-10
        assert abs(agg.sharpe_mean - 0.75) < 1e-10
        assert abs(agg.win_rate_mean - 0.55) < 1e-10
        assert abs(agg.max_drawdown_worst - (-0.15)) < 1e-10
        assert agg.best_pair == "A"
        assert agg.worst_pair == "B"

    def test_empty_list(self):
        agg = aggregate_pair_metrics([])
        assert agg.total_return_mean == 0.0
        assert agg.best_pair == ""
        assert agg.worst_pair == ""


class TestGeneratePairReport:
    def test_generates_json_and_html(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            perf = FakePerfMetrics()
            trades = pd.DataFrame({
                "type": ["BUY", "SELL"],
                "pnl": [0.0, 100.0],
                "holding_period": [2.0, 3.0],
            })
            results = {
                "SOLUSDT": {"performance_metrics": perf, "trades": trades},
                "BTCUSDT": {"performance_metrics": perf, "trades": trades},
            }
            json_path = generate_pair_report(results, output_dir=tmpdir)
            assert os.path.exists(json_path)
            with open(json_path) as f:
                data = json.load(f)
            assert data["num_pairs"] == 2
            assert data["report_type"] == "per_pair_backtest"
            assert data["aggregated"]["best_pair"] in ("SOLUSDT", "BTCUSDT")

    def test_handles_missing_metrics_gracefully(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            results = {"SOLUSDT": {"performance_metrics": None, "trades": None}}
            json_path = generate_pair_report(results, output_dir=tmpdir)
            with open(json_path) as f:
                data = json.load(f)
            assert data["num_pairs"] == 0

    def test_empty_results_dict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = generate_pair_report({}, output_dir=tmpdir)
            with open(json_path) as f:
                data = json.load(f)
            assert data["num_pairs"] == 0

    def test_generates_html(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            perf = FakePerfMetrics()
            trades = pd.DataFrame({
                "type": ["BUY", "SELL"],
                "pnl": [0.0, 50.0],
                "holding_period": [1.0, 2.0],
            })
            results = {"XRPUSDT": {"performance_metrics": perf, "trades": trades}}
            json_path = generate_pair_report(results, output_dir=tmpdir)
            html_path = json_path.replace(".json", ".html")
            assert os.path.exists(html_path)
            with open(html_path) as f:
                content = f.read()
            assert "Per-Pair Backtest Report" in content
            assert "XRPUSDT" in content
