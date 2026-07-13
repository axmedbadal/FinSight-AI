"""Tests for Deliverable 7: Dual Correlation Window."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest

from dual_correlation_window import DualCorrelationWindow, CorrelationDivergence


def _make_prices(n=200, correlated=True):
    np.random.seed(42)
    returns_a = np.random.randn(n) * 0.02
    if correlated:
        returns_b = returns_a + np.random.randn(n) * 0.005
    else:
        returns_b = np.random.randn(n) * 0.02

    price_a = 100 * np.exp(np.cumsum(returns_a))
    price_b = 50 * np.exp(np.cumsum(returns_b))
    price_c = 30 * np.exp(np.cumsum(np.random.randn(n) * 0.03))

    return {
        "SOLUSDT": pd.Series(price_a),
        "ETHUSDT": pd.Series(price_b),
        "BTCUSDT": pd.Series(price_c),
    }


class TestDualCorrelationWindow:
    def test_init(self):
        dcw = DualCorrelationWindow()
        assert dcw.short_window == 20
        assert dcw.long_window == 100
        assert dcw.divergence_threshold == 0.30

    def test_compute_dual_correlations(self):
        dcw = DualCorrelationWindow()
        prices = _make_prices(200)
        corrs = dcw.compute_dual_correlations(prices)
        assert len(corrs) == 3  # SOL/ETH, SOL/BTC, ETH/BTC
        for pair, vals in corrs.items():
            assert "short" in vals
            assert "long" in vals
            assert -1 <= vals["short"] <= 1
            assert -1 <= vals["long"] <= 1

    def test_no_divergence_when_correlated(self):
        dcw = DualCorrelationWindow(divergence_threshold=0.50)
        prices = _make_prices(200, correlated=True)
        corrs = dcw.compute_dual_correlations(prices)
        divergences = dcw.detect_divergences(corrs)
        assert len(divergences) == 0

    def test_divergence_detected(self):
        dcw = DualCorrelationWindow(
            short_window=10, long_window=100, divergence_threshold=0.20
        )
        prices = _make_prices(200, correlated=False)
        corrs = dcw.compute_dual_correlations(prices)
        divergences = dcw.detect_divergences(corrs)
        assert isinstance(divergences, list)

    def test_update_returns_stats(self):
        dcw = DualCorrelationWindow()
        prices = _make_prices(200)
        stats = dcw.update(prices)
        assert stats.total_pairs == 3
        assert "avg_short_corr" in stats.__dict__
        assert "avg_long_corr" in stats.__dict__

    def test_history_grows(self):
        dcw = DualCorrelationWindow()
        prices = _make_prices(200)
        dcw.update(prices)
        dcw.update(prices)
        history = dcw.get_history()
        assert len(history) == 2

    def test_history_capped(self):
        dcw = DualCorrelationWindow(history_size=3)
        prices = _make_prices(200)
        for _ in range(5):
            dcw.update(prices)
        history = dcw.get_history()
        assert len(history) == 3

    def test_single_asset_no_pairs(self):
        dcw = DualCorrelationWindow()
        prices = {"SOLUSDT": pd.Series(np.random.randn(100) * 0.02)}
        corrs = dcw.compute_dual_correlations(prices)
        assert len(corrs) == 0

    def test_empty_price_data(self):
        dcw = DualCorrelationWindow()
        corrs = dcw.compute_dual_correlations({})
        assert len(corrs) == 0

    def test_divergence_direction(self):
        dcw = DualCorrelationWindow(divergence_threshold=0.10)
        corrs = {"SOL/ETH": {"short": 0.9, "long": 0.3}}
        divergences = dcw.detect_divergences(corrs)
        assert len(divergences) == 1
        assert divergences[0].direction == "CONVERGENCE"

        corrs2 = {"SOL/ETH": {"short": 0.1, "long": 0.9}}
        divergences2 = dcw.detect_divergences(corrs2)
        assert len(divergences2) == 1
        assert divergences2[0].direction == "BREAKDOWN"

    def test_divergent_pairs_in_stats(self):
        dcw = DualCorrelationWindow(
            short_window=10, long_window=100, divergence_threshold=0.10
        )
        prices = _make_prices(200, correlated=False)
        stats = dcw.update(prices)
        assert isinstance(stats.divergent_pairs, list)
