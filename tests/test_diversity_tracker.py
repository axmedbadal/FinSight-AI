"""Tests for Deliverable 5: Council Ensemble Diversity Tracker."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from ensemble_diversity_tracker import EnsembleDiversityTracker


class TestDiversityTracker:
    def _make_signals(self, buy=5, sell=3, neutral=7):
        signals = {}
        idx = 0
        for _ in range(buy):
            signals[f"Agent{idx}"] = {"direction": "BUY", "gate_passed": True}
            idx += 1
        for _ in range(sell):
            signals[f"Agent{idx}"] = {"direction": "SELL", "gate_passed": True}
            idx += 1
        for _ in range(neutral):
            signals[f"Agent{idx}"] = {"direction": "NEUTRAL", "gate_passed": True}
            idx += 1
        return signals

    def test_initial_state(self):
        tracker = EnsembleDiversityTracker()
        summary = tracker.get_summary()
        assert summary["total_checks"] == 0
        assert summary["herding_events"] == 0

    def test_balanced_votes(self):
        tracker = EnsembleDiversityTracker()
        signals = self._make_signals(buy=5, sell=5, neutral=5)
        snap = tracker.record(signals)
        assert snap.entropy > 0.9  # Near-max entropy
        assert snap.herding is False
        assert snap.agreement_pct == pytest.approx(5 / 15, abs=0.01)

    def test_herding_detected(self):
        tracker = EnsembleDiversityTracker(herding_threshold=0.70)
        signals = self._make_signals(buy=12, sell=1, neutral=2)
        snap = tracker.record(signals)
        assert snap.herding is True
        assert snap.agreement_pct >= 0.70
        assert tracker.get_summary()["herding_events"] == 1

    def test_low_entropy(self):
        tracker = EnsembleDiversityTracker(low_entropy_threshold=0.80)
        signals = self._make_signals(buy=14, sell=0, neutral=1)
        snap = tracker.record(signals)
        assert snap.entropy < 0.80
        assert tracker.get_summary()["low_entropy_events"] >= 1

    def test_no_herding_with_few_agents(self):
        tracker = EnsembleDiversityTracker(herding_threshold=0.70)
        signals = self._make_signals(buy=2, sell=0, neutral=0)
        snap = tracker.record(signals)
        assert snap.herding is False  # < 3 agents voting

    def test_rejected_agents_excluded(self):
        tracker = EnsembleDiversityTracker()
        signals = self._make_signals(buy=5, sell=5, neutral=5)
        signals["RejectedAgent"] = {"direction": "BUY", "gate_passed": False}
        snap = tracker.record(signals)
        assert snap.agents_voting == 15
        assert "RejectedAgent" not in str(snap.direction_counts.values())

    def test_committee_internal_agreement(self):
        tracker = EnsembleDiversityTracker()
        signals = {
            "MomentumAgent": {"direction": "BUY", "gate_passed": True},
            "MeanReversionAgent": {"direction": "BUY", "gate_passed": True},
            "VolBreakoutAgent": {"direction": "SELL", "gate_passed": True},
            "ScalperAgent": {"direction": "BUY", "gate_passed": True},
            "PatternRecogAgent": {"direction": "BUY", "gate_passed": True},
            "SeasonalityAgent": {"direction": "BUY", "gate_passed": True},
            "SentimentAgent": {"direction": "NEUTRAL", "gate_passed": True},
        }
        snap = tracker.record(signals)
        assert "TECHNICAL" in snap.committee_internal_agreement
        assert snap.committee_internal_agreement["TECHNICAL"] >= 0.5

    def test_multiple_rounds_rolling_window(self):
        tracker = EnsembleDiversityTracker(window_size=5)
        for _ in range(10):
            tracker.record(self._make_signals(buy=5, sell=5, neutral=5))
        summary = tracker.get_summary()
        assert summary["total_checks"] == 10
        assert len(summary["recent_snapshots"]) == 5  # window capped

    def test_summary_fields(self):
        tracker = EnsembleDiversityTracker()
        tracker.record(self._make_signals(buy=5, sell=5, neutral=5))
        summary = tracker.get_summary()
        assert "total_checks" in summary
        assert "herding_events" in summary
        assert "avg_entropy" in summary
        assert "avg_agreement" in summary
        assert "herding_rate" in summary
        assert "recent_snapshots" in summary

    def test_direction_counts(self):
        tracker = EnsembleDiversityTracker()
        signals = self._make_signals(buy=6, sell=4, neutral=5)
        snap = tracker.record(signals)
        assert snap.direction_counts["BUY"] == 6
        assert snap.direction_counts["SELL"] == 4
        assert snap.direction_counts["NEUTRAL"] == 5

    def test_majority_direction(self):
        tracker = EnsembleDiversityTracker()
        signals = self._make_signals(buy=10, sell=2, neutral=3)
        snap = tracker.record(signals)
        assert snap.majority_direction == "BUY"
