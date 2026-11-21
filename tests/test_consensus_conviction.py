"""Regression tests for agreement-weighted council conviction (AUDIT_FIXES §18).

The old council confidence was `abs(weighted_score / total_weight)` — a mean
across ALL experts, so NEUTRAL abstentions diluted the denominator. A confident
majority could be dragged below the 0.5 execution gate (config.json
`trading.min_confidence`), making the gate either unreachable or only
accidentally passable. Confidence is now the voting experts' own weighted mean
scaled by the share of the council that actually voted.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from finsight_ai.agents.base_agent import (
    AgentSignal,
    AgentSignalType,
    TradingAgent,
)
from finsight_ai.agents.consensus_manager import ConsensusManager


class _MockAgent(TradingAgent):
    def generate_signal(self, features_df, sentiment_score=0.0,
                        market_regime="UNKNOWN", ml_score=0.0):
        pass


def _signal(name, signal_type, confidence=0.9):
    return AgentSignal(
        agent_name=name,
        symbol="BTCUSDT",
        signal_type=signal_type,
        confidence=confidence,
        rationale="test",
        metadata={},
    )


def _manager(neutral_weight=1.0):
    """Council of 4 voters + 2 neutrals; neutrals optionally weight-inflated."""
    names = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
    config = {"agent_weights": {n: neutral_weight for n in names[4:]}}
    agents = [_MockAgent(name=n, config=config) for n in names]
    return ConsensusManager(agents)


def test_confident_majority_clears_gate_despite_heavy_neutrals():
    """4 BUY voters vs 2 weight-inflated NEUTRALs.

    Old formula: 3.6 / (4*1 + 2*2) = 0.45 -> below the 0.5 gate.
    New conviction: mean(voters) 0.9 * share 4/6 = 0.60 -> clears the gate.
    """
    cm = _manager(neutral_weight=2.0)
    signals = [
        _signal(n, AgentSignalType.BUY) for n in ("Alpha", "Bravo", "Charlie", "Delta")
    ] + [
        _signal(n, AgentSignalType.NEUTRAL) for n in ("Echo", "Foxtrot")
    ]

    result = cm.aggregate_signals(signals, market_regime="UNKNOWN")

    assert result["consensus"] == AgentSignalType.BUY
    assert result["confidence"] == pytest.approx(0.60)
    assert result["confidence"] >= 0.5  # gate reachable by a real majority
    # Sanity: the diluted all-expert mean must NOT be returned.
    assert result["confidence"] != pytest.approx(0.45)


def test_lone_voter_cannot_clear_gate():
    """A single BUY voter out of 6 must stay below the execution gate."""
    cm = _manager()
    signals = [_signal("Alpha", AgentSignalType.BUY, confidence=1.0)] + [
        _signal(n, AgentSignalType.NEUTRAL) for n in ("Bravo", "Charlie", "Delta", "Echo", "Foxtrot")
    ]

    result = cm.aggregate_signals(signals, market_regime="UNKNOWN")

    assert result["consensus"] == AgentSignalType.BUY
    # 1.0 * (1/6) — abstentions scale conviction down, never inflate it.
    assert result["confidence"] == pytest.approx(1.0 / 6.0)
    assert result["confidence"] < 0.5


def test_unanimous_council_confidence_reflects_voter_mean():
    """All 6 voting: conviction equals the voters' mean confidence."""
    cm = _manager()
    signals = [_signal(n, AgentSignalType.BUY, confidence=0.8) for n in
               ("Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot")]

    result = cm.aggregate_signals(signals, market_regime="UNKNOWN")

    assert result["consensus"] == AgentSignalType.BUY
    assert result["confidence"] == pytest.approx(0.8)
    assert result["agreement"] == pytest.approx(1.0)


def test_empty_signals_return_zero_confidence():
    cm = _manager()
    result = cm.aggregate_signals([])
    assert result["confidence"] == 0.0
