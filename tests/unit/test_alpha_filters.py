"""Tests for Advanced Alpha Filters — Liquidation Cluster, OFI, Funding Convergence."""

import numpy as np
import pandas as pd

from alpha_filters import (
    apply_alpha_filters,
    funding_convergence_adjustment,
    liquidation_cluster_adjustment,
    ofi_cross_venue_adjustment,
)


class TestLiquidationCluster:
    def test_low_heat_no_reduction(self):
        conf, meta = liquidation_cluster_adjustment(0.8, "BUY", liquidation_heat=0.1)
        assert conf == 0.8
        assert meta["adjustment"] == "none"

    def test_high_heat_reduces_confidence(self):
        conf, _meta = liquidation_cluster_adjustment(0.8, "BUY", liquidation_heat=0.9)
        assert conf < 0.8
        assert conf > 0

    def test_high_heat_caps_at_30pct(self):
        conf, _meta = liquidation_cluster_adjustment(0.8, "BUY", liquidation_heat=2.0)
        assert conf >= 0.8 * 0.7

    def test_no_reduction_when_confidence_zero(self):
        conf, _meta = liquidation_cluster_adjustment(0.0, "BUY", liquidation_heat=0.9)
        assert conf == 0.0

    def test_reads_from_features(self):
        features = pd.DataFrame({"liquidation_heat": [0.85]}, index=[0])
        conf, _meta = liquidation_cluster_adjustment(0.8, "BUY", features=features)
        assert conf < 0.8


class TestOFI:
    def test_aligned_ofi_boosts_confidence(self):
        conf, _meta = ofi_cross_venue_adjustment(0.6, "BUY", ofi_score=0.5)
        assert conf > 0.6
        assert conf <= 1.0

    def test_contrary_ofi_reduces_confidence(self):
        conf, _meta = ofi_cross_venue_adjustment(0.6, "BUY", ofi_score=-0.5)
        assert conf < 0.6

    def test_neutral_ofi_no_change(self):
        conf, _meta = ofi_cross_venue_adjustment(0.6, "BUY", ofi_score=0.05)
        assert conf == 0.6

    def test_contrary_ofi_caps_reduction(self):
        conf, _meta = ofi_cross_venue_adjustment(0.6, "BUY", ofi_score=-2.0)
        assert conf >= 0.6 * 0.75

    def test_aligned_boost_capped(self):
        conf, _meta = ofi_cross_venue_adjustment(0.9, "BUY", ofi_score=2.0)
        assert conf >= 0.9
        assert conf <= 1.0


class TestFundingConvergence:
    def test_funding_diverge_buy_reduces(self):
        conf, _meta = funding_convergence_adjustment(0.7, "BUY", funding_rate=-0.008)
        assert conf < 0.7

    def test_funding_diverge_sell_reduces(self):
        conf, _meta = funding_convergence_adjustment(0.7, "SELL", funding_rate=0.008)
        assert conf < 0.7

    def test_funding_aligned_no_reduction(self):
        conf, _meta = funding_convergence_adjustment(0.7, "BUY", funding_rate=0.002)
        assert conf == 0.7

    def test_small_funding_no_adjustment(self):
        conf, _meta = funding_convergence_adjustment(0.7, "BUY", funding_rate=0.0005)
        assert conf == 0.7

    def test_confidence_zero_no_op(self):
        conf, _meta = funding_convergence_adjustment(0.0, "BUY", funding_rate=-0.01)
        assert conf == 0.0


class TestApplyAlphaFilters:
    def test_all_filters_applied(self):
        conf, meta = apply_alpha_filters(0.8, "BUY", liquidation_heat=0.5, ofi_score=0.3, funding_rate=0.001)
        assert conf <= 0.8
        assert "liquidation" in meta
        assert "ofi" in meta
        assert "funding" in meta
        assert "final_confidence" in meta

    def test_confidence_clamped_between_0_and_1(self):
        conf, _meta = apply_alpha_filters(1.0, "BUY", liquidation_heat=2.0, ofi_score=-2.0, funding_rate=-0.05)
        assert 0.0 <= conf <= 1.0

    def test_filters_from_features(self):
        features = pd.DataFrame({
            "liquidation_heat": [0.9],
            "funding_rate": [-0.01],
        }, index=[0])
        conf, _meta = apply_alpha_filters(0.9, "BUY", features=features, ofi_score=0.0, funding_rate=0.0)
        assert conf < 0.9

    def test_original_confidence_in_meta(self):
        _, meta = apply_alpha_filters(0.75, "SELL")
        assert meta["original_confidence"] == 0.75

    def test_no_crash_with_empty_args(self):
        conf, _meta = apply_alpha_filters(0.5, "NEUTRAL")
        assert 0.0 <= conf <= 1.0


class TestCouncilIntegration:
    def test_council_apply_alpha_filters_on_evaluate(self):
        from datetime import datetime, timezone

        from council_v2 import CouncilOrchestrator
        dates = pd.date_range(datetime.now(timezone.utc), periods=100, freq="15min")
        np.random.seed(42)
        base = 100.0 + np.cumsum(np.random.randn(100) * 0.5)
        features = pd.DataFrame({
            "close": base,
            "high": base + 0.5,
            "low": base - 0.5,
            "volume": np.random.uniform(1000, 2000, 100),
        }, index=dates)
        council = CouncilOrchestrator(symbols=["SOLUSDT"], timeframes=["1h"])
        result = council.evaluate("SOLUSDT", "1h", features, "SIDEWAYS")
        assert result.direction in ("BUY", "SELL", "NEUTRAL")
        assert 0 <= result.confidence <= 1.0
