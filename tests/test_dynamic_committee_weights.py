"""Tests for Deliverable 8: Dynamic Committee Weights."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from dynamic_committee_weights import DEFAULT_WEIGHTS, DynamicCommitteeWeights


class TestDynamicCommitteeWeights:
    def test_init(self):
        dcw = DynamicCommitteeWeights()
        assert dcw.performance_weight == 0.3
        assert dcw.regime_weight == 0.4
        assert dcw.diversity_weight == 0.3

    def test_default_weights(self):
        assert DEFAULT_WEIGHTS["TECHNICAL"] == 1.0
        assert DEFAULT_WEIGHTS["EXECUTION"] == 0.8
        assert DEFAULT_WEIGHTS["ML"] == 0.9
        assert DEFAULT_WEIGHTS["SENTIMENT"] == 0.6

    def test_compute_weights_returns_all(self):
        dcw = DynamicCommitteeWeights()
        weights = dcw.compute_weights(regime="TRENDING_UP")
        assert len(weights) == 4
        assert "TECHNICAL" in weights
        assert "EXECUTION" in weights
        assert "ML" in weights
        assert "SENTIMENT" in weights

    def test_weights_positive(self):
        dcw = DynamicCommitteeWeights()
        weights = dcw.compute_weights()
        for w in weights.values():
            assert w > 0

    def test_record_outcome(self):
        dcw = DynamicCommitteeWeights()
        dcw.record_outcome("TECHNICAL", won=True, regime="TRENDING_UP")
        dcw.record_outcome("TECHNICAL", won=True, regime="TRENDING_UP")
        dcw.record_outcome("TECHNICAL", won=False, regime="TRENDING_UP")
        assert dcw.committees["TECHNICAL"].wins == 2
        assert dcw.committees["TECHNICAL"].total == 3
        assert dcw.committees["TECHNICAL"].win_rate == pytest.approx(2 / 3)

    def test_performance_affects_weights(self):
        dcw = DynamicCommitteeWeights(performance_weight=1.0, regime_weight=0.0, diversity_weight=0.0)
        for _ in range(20):
            dcw.record_outcome("ML", won=True)
        for _ in range(20):
            dcw.record_outcome("SENTIMENT", won=False)

        weights = dcw.compute_weights()
        assert weights["ML"] > weights["SENTIMENT"]

    def test_regime_affects_weights(self):
        dcw = DynamicCommitteeWeights(performance_weight=0.0, regime_weight=1.0, diversity_weight=0.0)
        trending_weights = dcw.compute_weights(regime="TRENDING_UP")
        sideways_weights = dcw.compute_weights(regime="SIDEWAYS")
        assert trending_weights["TECHNICAL"] != sideways_weights["TECHNICAL"]

    def test_diversity_affects_weights(self):
        dcw = DynamicCommitteeWeights(performance_weight=0.0, regime_weight=0.0, diversity_weight=1.0)
        w_high_div = dcw.compute_weights(diversity_scores={"TECHNICAL": 1.0})
        w_low_div = dcw.compute_weights(diversity_scores={"TECHNICAL": 0.0})
        assert w_high_div["TECHNICAL"] > w_low_div["TECHNICAL"]

    def test_history_grows(self):
        dcw = DynamicCommitteeWeights()
        dcw.compute_weights()
        dcw.compute_weights()
        assert len(dcw.get_history()) == 2

    def test_history_capped(self):
        dcw = DynamicCommitteeWeights()
        for _ in range(300):
            dcw.compute_weights()
        assert len(dcw.get_history(500)) == 288

    def test_unknown_regime_uses_defaults(self):
        dcw = DynamicCommitteeWeights(performance_weight=0.0, regime_weight=1.0, diversity_weight=0.0)
        weights = dcw.compute_weights(regime="UNKNOWN_REGIME")
        for name in DEFAULT_WEIGHTS:
            expected = DEFAULT_WEIGHTS[name] * DEFAULT_WEIGHTS[name]
            assert weights[name] == pytest.approx(expected, abs=0.01)
