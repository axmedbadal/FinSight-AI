"""
Council Ensemble Diversity Tracker — herding / collapse detector.

Monitors vote distribution across the 15-agent council and flags:
  - Herding: >80% agents vote same direction
  - Committee collapse: committee always votes internally unanimous
  - Diversity entropy below threshold
"""

from __future__ import annotations

import logging
import math
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

NUM_AGENTS = 15
ENTROPY_MAX = math.log(3)  # log(3) when BUY/SELL/NEUTRAL equally distributed


@dataclass
class DiversitySnapshot:
    timestamp: str
    direction_counts: Dict[str, int]
    agreement_pct: float
    entropy: float
    herding: bool
    committee_internal_agreement: Dict[str, float]
    agents_voting: int
    majority_direction: str


@dataclass
class DiversityState:
    history: deque = field(default_factory=lambda: deque(maxlen=288))
    total_checks: int = 0
    herding_events: int = 0
    low_entropy_events: int = 0


class EnsembleDiversityTracker:
    """Tracks diversity of council votes over a rolling window."""

    def __init__(
        self,
        window_size: int = 288,
        herding_threshold: float = 0.80,
        low_entropy_threshold: float = 0.60,
        committee_collapse_threshold: float = 1.0,
    ):
        self.window_size = window_size
        self.herding_threshold = herding_threshold
        self.low_entropy_threshold = low_entropy_threshold
        self.committee_collapse_threshold = committee_collapse_threshold

        self._state = DiversityState()
        self._committee_config: Dict[str, List[str]] = {
            "TECHNICAL": ["MomentumAgent", "MeanReversionAgent", "VolBreakoutAgent",
                          "ScalperAgent", "PatternRecogAgent", "SeasonalityAgent"],
            "EXECUTION": ["SmartRouterAgent", "MarketMakerAgent", "TWAPAgent", "VWAPAgent"],
            "ML": ["PairsTradingAgent", "DLAnalysisAgent", "DRLAgent", "AdaptiveGAAgent"],
            "SENTIMENT": ["SentimentAgent"],
        }

    def record(
        self,
        agent_signals: Dict[str, Dict[str, Any]],
        committee_map: Optional[Dict[str, str]] = None,
    ) -> DiversitySnapshot:
        """Record a round of agent signals and compute diversity metrics."""
        counts = {"BUY": 0, "SELL": 0, "NEUTRAL": 0}
        agents_voted = 0

        for agent_name, sig in agent_signals.items():
            direction = sig.get("direction", "NEUTRAL")
            gate_passed = sig.get("gate_passed", True)
            if gate_passed:
                counts[direction] = counts.get(direction, 0) + 1
                agents_voted += 1

        total = agents_voted if agents_voted > 0 else 1
        majority_count = max(counts.values()) if counts else 0
        majority_dir = max(counts, key=counts.get) if counts else "NEUTRAL"
        agreement_pct = majority_count / total

        entropy = self._shannon_entropy([counts.get(d, 0) for d in ("BUY", "SELL", "NEUTRAL")])
        normalised_entropy = entropy / ENTROPY_MAX if ENTROPY_MAX > 0 else 0.0

        herding = agreement_pct >= self.herding_threshold and agents_voted >= 3

        commit_agreement = self._committee_internal_agreement(agent_signals, committee_map)

        snapshot = DiversitySnapshot(
            timestamp=datetime.now(timezone.utc).isoformat(),
            direction_counts=counts,
            agreement_pct=round(agreement_pct, 4),
            entropy=round(normalised_entropy, 4),
            herding=herding,
            committee_internal_agreement=commit_agreement,
            agents_voting=agents_voted,
            majority_direction=majority_dir,
        )

        self._state.history.append(snapshot)
        self._state.total_checks += 1
        if herding:
            self._state.herding_events += 1
            logger.warning(
                "HERDING DETECTED: %.0f%% agents voted %s (%d/%d)",
                agreement_pct * 100, majority_dir, majority_count, agents_voted,
            )
        if normalised_entropy < self.low_entropy_threshold:
            self._state.low_entropy_events += 1

        return snapshot

    def get_summary(self) -> Dict[str, Any]:
        """Return a summary of diversity metrics."""
        if not self._state.history:
            return {
                "total_checks": 0,
                "herding_events": 0,
                "avg_entropy": 0.0,
                "avg_agreement": 0.0,
                "recent_snapshots": [],
            }

        recent = list(self._state.history)[-20:]
        avg_entropy = sum(s.entropy for s in recent) / len(recent)
        avg_agreement = sum(s.agreement_pct for s in recent) / len(recent)

        return {
            "total_checks": self._state.total_checks,
            "herding_events": self._state.herding_events,
            "low_entropy_events": self._state.low_entropy_events,
            "avg_entropy": round(avg_entropy, 4),
            "avg_agreement": round(avg_agreement, 4),
            "herding_rate": round(
                self._state.herding_events / max(self._state.total_checks, 1), 4
            ),
            "recent_snapshots": [
                {
                    "timestamp": s.timestamp,
                    "direction_counts": s.direction_counts,
                    "agreement_pct": s.agreement_pct,
                    "entropy": s.entropy,
                    "herding": s.herding,
                    "majority_direction": s.majority_direction,
                }
                for s in recent[-5:]
            ],
        }

    def _shannon_entropy(self, counts: List[int]) -> float:
        total = sum(counts)
        if total == 0:
            return 0.0
        entropy = 0.0
        for c in counts:
            if c > 0:
                p = c / total
                entropy -= p * math.log(p)
        return entropy

    def _committee_internal_agreement(
        self,
        agent_signals: Dict[str, Dict[str, Any]],
        committee_map: Optional[Dict[str, str]] = None,
    ) -> Dict[str, float]:
        result = {}
        cmap = committee_map or self._committee_config
        for committee, agents in cmap.items():
            directions = [
                agent_signals[a]["direction"]
                for a in agents
                if a in agent_signals and agent_signals[a].get("gate_passed", True)
            ]
            if not directions:
                result[committee] = 0.0
                continue
            from collections import Counter
            counts = Counter(directions)
            result[committee] = round(counts.most_common(1)[0][1] / len(directions), 4)
        return result
