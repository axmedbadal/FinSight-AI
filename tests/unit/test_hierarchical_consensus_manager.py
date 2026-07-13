"""Tests for HierarchicalConsensusManager."""

import pytest
from hierarchical_consensus_manager import (
    HierarchicalConsensusManager,
    CommitteeVote,
    ConsensusResult,
    COMMITTEE_CONFIG,
    COMMITTEE_BY_AGENT,
)


# ---------------------------------------------------------------------------
# Standalone unit: committee / agent mapping
# ---------------------------------------------------------------------------

class TestCommitteeMapping:
    def test_all_15_agents_mapped(self):
        assert len(COMMITTEE_BY_AGENT) == 15

    def test_four_committees(self):
        assert set(COMMITTEE_CONFIG.keys()) == {"TECHNICAL", "EXECUTION", "ML", "SENTIMENT"}

    def test_known_agent_resolved(self):
        assert COMMITTEE_BY_AGENT["MomentumAgent"] == "TECHNICAL"
        assert COMMITTEE_BY_AGENT["SentimentAgent"] == "SENTIMENT"
        assert COMMITTEE_BY_AGENT["DRLAgent"] == "ML"
        assert COMMITTEE_BY_AGENT["VWAPAgent"] == "EXECUTION"

    def test_unknown_agent_returns_unknown(self, manager):
        assert manager.get_committee("GhostAgent") == "UNKNOWN"


# ---------------------------------------------------------------------------
# Consensus: hierarchical aggregation
# ---------------------------------------------------------------------------

@pytest.fixture
def manager():
    return HierarchicalConsensusManager()


class TestAggregate:
    def test_empty_signals_returns_neutral(self, manager):
        result = manager.aggregate({}, {})
        assert result.direction == "NEUTRAL"
        assert result.confidence == 0.0

    def test_single_buy_signal(self, manager):
        signals = {"SentimentAgent": ("BUY", 0.8)}
        result = manager.aggregate(signals, {})
        assert result.direction == "BUY"
        assert result.confidence > 0
        assert result.committee_votes["SENTIMENT"].direction == "BUY"

    def test_single_sell_signal(self, manager):
        signals = {"MomentumAgent": ("SELL", 0.7)}
        result = manager.aggregate(signals, {})
        assert result.direction == "SELL"
        assert result.confidence > 0

    def test_all_buy_signals(self, manager):
        signals = {
            "MomentumAgent": ("BUY", 0.6),
            "MeanReversionAgent": ("BUY", 0.5),
            "SentimentAgent": ("BUY", 0.8),
        }
        result = manager.aggregate(signals, {})
        assert result.direction == "BUY"
        assert result.agreement_pct == 1.0

    def test_mixed_signals_neutral_council(self, manager):
        signals = {
            "MomentumAgent": ("BUY", 0.6),
            "MeanReversionAgent": ("SELL", 0.6),
            "SentimentAgent": ("BUY", 0.01),
        }
        result = manager.aggregate(signals, {})
        assert result.direction == "NEUTRAL"
        assert result.confidence < 0.1

    def test_low_confidence_signals_are_ignored(self, manager):
        signals = {
            "MomentumAgent": ("BUY", 0.6),
            "SentimentAgent": ("BUY", 0.0),
            "VWAPAgent": ("SELL", 0.0),
        }
        result = manager.aggregate(signals, {})
        assert result.direction == "BUY"
        assert "SENTIMENT" in result.committee_votes
        assert result.committee_votes["SENTIMENT"].agent_count == 0

    def test_committee_weights_affect_council(self, manager):
        signals = {
            "SentimentAgent": ("SELL", 0.9),
            "MomentumAgent": ("BUY", 0.6),
        }
        result = manager.aggregate(signals, {})
        assert "SENTIMENT" in result.committee_votes
        assert "TECHNICAL" in result.committee_votes

    def test_confidence_capped_at_one(self, manager):
        signals = {"MomentumAgent": ("BUY", 2.0)}
        result = manager.aggregate(signals, {})
        assert result.confidence <= 1.0

    def test_committee_vote_structure(self, manager):
        signals = {
            "MomentumAgent": ("BUY", 0.7),
            "MeanReversionAgent": ("BUY", 0.5),
            "ScalperAgent": ("SELL", 0.6),
        }
        result = manager.aggregate(signals, {})
        tech = result.committee_votes["TECHNICAL"]
        assert tech.agent_count == 3
        assert tech.agreeing_agents == 2  # 2 BUY out of 3
        assert tech.weight == 1.0


class TestGetCommittee:
    def test_known_agent(self, manager):
        assert manager.get_committee("MomentumAgent") == "TECHNICAL"

    def test_unknown_agent(self, manager):
        assert manager.get_committee("Ghost") == "UNKNOWN"

    def test_case_sensitive(self, manager):
        assert manager.get_committee("momentumagent") == "UNKNOWN"


class TestStats:
    def test_initial_stats_zero(self, manager):
        stats = manager.get_stats()
        assert stats["total_rounds"] == 0

    def test_stats_increment_on_aggregate(self, manager):
        manager.aggregate({"SentimentAgent": ("BUY", 0.8)}, {})
        stats = manager.get_stats()
        assert stats["total_rounds"] == 1
        assert stats["consensus_buy"] == 1

    def test_stats_multiple_rounds(self, manager):
        manager.aggregate({"SentimentAgent": ("BUY", 0.8)}, {})
        manager.aggregate({"MomentumAgent": ("SELL", 0.7)}, {})
        manager.aggregate({}, {})
        stats = manager.get_stats()
        assert stats["total_rounds"] == 3
        assert stats["consensus_buy"] == 1
        assert stats["consensus_sell"] == 1
        assert stats["consensus_neutral"] == 1

    def test_reset_stats(self, manager):
        manager.aggregate({"SentimentAgent": ("BUY", 0.8)}, {})
        manager.reset_stats()
        stats = manager.get_stats()
        assert stats["total_rounds"] == 0


class TestCustomConfig:
    def test_custom_committee_weights(self):
        config = {
            "ALPHA": {"weight": 2.0, "agents": ["AlphaAgent"]},
            "BETA": {"weight": 0.5, "agents": ["BetaAgent"]},
        }
        mgr = HierarchicalConsensusManager(committee_config=config)
        assert mgr.get_committee("AlphaAgent") == "ALPHA"
        assert mgr.get_committee("BetaAgent") == "BETA"

    def test_committee_unknown_with_custom_config(self):
        mgr = HierarchicalConsensusManager(committee_config={})
        assert mgr.get_committee("Anything") == "UNKNOWN"
