"""
Hierarchical Consensus Manager — two-level aggregation engine.

Level 1: Per-committee weighted voting (TECHNICAL, EXECUTION, ML, SENTIMENT)
Level 2: Council-level weighted vote across committees → final trading decision.
"""

import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

DIRECTION_VALUES = {"SELL": -1.0, "NEUTRAL": 0.0, "BUY": 1.0}
DIRECTION_NAMES = {-1: "SELL", 0: "NEUTRAL", 1: "BUY"}

COMMITTEE_CONFIG: Dict[str, Dict[str, Any]] = {
    "TECHNICAL": {"weight": 1.0, "agents": ["MomentumAgent", "MeanReversionAgent", "VolBreakoutAgent", "ScalperAgent", "PatternRecogAgent", "SeasonalityAgent"]},
    "EXECUTION": {"weight": 0.8, "agents": ["SmartRouterAgent", "MarketMakerAgent", "TWAPAgent", "VWAPAgent"]},
    "ML": {"weight": 0.9, "agents": ["PairsTradingAgent", "DLAnalysisAgent", "DRLAgent", "AdaptiveGAAgent"]},
    "SENTIMENT": {"weight": 0.6, "agents": ["SentimentAgent"]},
}

COMMITTEE_BY_AGENT: Dict[str, str] = {}
for _committee, _cfg in COMMITTEE_CONFIG.items():
    for _a in _cfg["agents"]:
        COMMITTEE_BY_AGENT[_a] = _committee


@dataclass
class CommitteeVote:
    direction: str = "NEUTRAL"
    confidence: float = 0.0
    weight: float = 1.0
    agent_count: int = 0
    agreeing_agents: int = 0


@dataclass
class ConsensusResult:
    direction: str = "NEUTRAL"
    confidence: float = 0.0
    agreement_pct: float = 0.0
    committee_votes: Dict[str, CommitteeVote] = field(default_factory=dict)
    timestamp: str = ""


class HierarchicalConsensusManager:
    def __init__(self, committee_config: Optional[Dict[str, Dict[str, Any]]] = None):
        self._config = committee_config or COMMITTEE_CONFIG
        self._build_index()
        self._stats: Dict[str, int] = {"total_rounds": 0, "consensus_buy": 0, "consensus_sell": 0, "consensus_neutral": 0}

    def _build_index(self) -> None:
        self._committee_agent_map: Dict[str, List[str]] = {}
        self._agent_committee_map: Dict[str, str] = {}
        for comm, cfg in self._config.items():
            agents = cfg.get("agents", [])
            self._committee_agent_map[comm] = agents
            for a in agents:
                self._agent_committee_map[a] = comm

    def get_committee(self, agent_name: str) -> str:
        return self._agent_committee_map.get(agent_name, "UNKNOWN")

    def aggregate(
        self,
        validated_signals: Dict[str, Tuple[str, float]],
        votes_cast: Dict[str, str],
    ) -> ConsensusResult:
        validated_signals: Dict[str, Tuple[str, float]] = {a: (d, c) for a, (d, c) in validated_signals.items() if c > 0}
        committee_signals: Dict[str, List[Tuple[str, float]]] = {}
        for agent_name, (direction, confidence) in validated_signals.items():
            committee = self.get_committee(agent_name)
            committee_signals.setdefault(committee, []).append((direction, confidence))

        committee_votes: Dict[str, CommitteeVote] = {}

        for comm, cfg in self._config.items():
            signals = committee_signals.get(comm, [])
            if not signals:
                committee_votes[comm] = CommitteeVote(weight=cfg["weight"])
                continue
            weighted_sum = 0.0
            total_confidence = 0.0
            tally: Dict[str, int] = {"BUY": 0, "SELL": 0, "NEUTRAL": 0}
            for direction, confidence in signals:
                weighted_sum += DIRECTION_VALUES.get(direction, 0) * confidence
                total_confidence += confidence
                tally[direction] = tally.get(direction, 0) + 1

            raw_score = weighted_sum / total_confidence if total_confidence > 0 else 0
            avg_conf = total_confidence / len(signals)
            if raw_score > 0.1:
                comm_dir = "BUY"
            elif raw_score < -0.1:
                comm_dir = "SELL"
            else:
                comm_dir = "NEUTRAL"

            agreeing = max(tally.values()) if tally else 0
            committee_votes[comm] = CommitteeVote(
                direction=comm_dir,
                confidence=avg_conf,
                weight=cfg["weight"],
                agent_count=len(signals),
                agreeing_agents=agreeing,
            )

        council_score = 0.0
        total_weight = 0.0
        buy_weight = 0.0
        sell_weight = 0.0
        for comm, vote in committee_votes.items():
            w = vote.weight
            total_weight += w
            dir_val = DIRECTION_VALUES.get(vote.direction, 0)
            council_score += dir_val * vote.confidence * w
            if vote.direction == "BUY":
                buy_weight += w
            elif vote.direction == "SELL":
                sell_weight += w

        if total_weight > 0:
            normalized = council_score / total_weight
            if normalized > 0.05:
                direction = "BUY"
            elif normalized < -0.05:
                direction = "SELL"
            else:
                direction = "NEUTRAL"
            confidence = abs(normalized)
        else:
            direction = "NEUTRAL"
            confidence = 0.0

        total_committees_with_votes = sum(1 for v in committee_votes.values() if v.agent_count > 0)
        agreeing_committees = sum(1 for v in committee_votes.values() if v.direction == direction and v.agent_count > 0)
        agreement_pct = agreeing_committees / total_committees_with_votes if total_committees_with_votes > 0 else 0.0

        self._stats["total_rounds"] += 1
        self._stats[f"consensus_{direction.lower()}"] += 1

        return ConsensusResult(
            direction=direction,
            confidence=min(confidence, 1.0),
            agreement_pct=agreement_pct,
            committee_votes=committee_votes,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def get_stats(self) -> Dict[str, Any]:
        return dict(self._stats)

    def reset_stats(self) -> None:
        for k in self._stats:
            self._stats[k] = 0
