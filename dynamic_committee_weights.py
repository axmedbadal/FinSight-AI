"""
Dynamic Committee Weights — regime-adaptive committee weighting.

Adjusts TECHNICAL / EXECUTION / ML / SENTIMENT committee weights based on:
  1. Recent win rate per committee (trailing 50 signals)
  2. Market regime (trending → higher TECHNICAL weight; sideways → higher ML/SENTIMENT)
  3. Committee diversity (low entropy → penalise weight)
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_WEIGHTS: Dict[str, float] = {
    "TECHNICAL": 1.0,
    "EXECUTION": 0.8,
    "ML": 0.9,
    "SENTIMENT": 0.6,
}

REGIME_BIASES: Dict[str, Dict[str, float]] = {
    "TRENDING_UP": {"TECHNICAL": 1.2, "EXECUTION": 1.0, "ML": 0.9, "SENTIMENT": 0.7},
    "TRENDING_DOWN": {"TECHNICAL": 1.1, "EXECUTION": 1.0, "ML": 0.9, "SENTIMENT": 0.6},
    "SIDEWAYS": {"TECHNICAL": 0.8, "EXECUTION": 0.9, "ML": 1.1, "SENTIMENT": 0.8},
    "VOLATILE": {"TECHNICAL": 0.9, "EXECUTION": 1.1, "ML": 1.0, "SENTIMENT": 0.5},
}


@dataclass
class CommitteePerformance:
    name: str
    wins: int = 0
    total: int = 0
    recent_outcomes: deque = field(default_factory=lambda: deque(maxlen=50))

    @property
    def win_rate(self) -> float:
        if not self.recent_outcomes:
            return 0.5
        return sum(self.recent_outcomes) / len(self.recent_outcomes)


@dataclass
class WeightSnapshot:
    timestamp: str
    base_weights: Dict[str, float]
    adjusted_weights: Dict[str, float]
    regime: str
    performance_factors: Dict[str, float]
    diversity_factors: Dict[str, float]


class DynamicCommitteeWeights:
    """Compute regime-adaptive committee weights."""

    def __init__(
        self,
        performance_weight: float = 0.3,
        regime_weight: float = 0.4,
        diversity_weight: float = 0.3,
    ):
        self.performance_weight = performance_weight
        self.regime_weight = regime_weight
        self.diversity_weight = diversity_weight

        self.committees: Dict[str, CommitteePerformance] = {
            name: CommitteePerformance(name=name) for name in DEFAULT_WEIGHTS
        }
        self._history: deque = deque(maxlen=288)

    def record_outcome(
        self, committee: str, won: bool, regime: str = "SIDEWAYS"
    ) -> None:
        """Record a signal outcome for a committee."""
        if committee in self.committees:
            self.committees[committee].recent_outcomes.append(1 if won else 0)
            self.committees[committee].total += 1
            if won:
                self.committees[committee].wins += 1

    def compute_weights(
        self,
        regime: str = "SIDEWAYS",
        diversity_scores: Optional[Dict[str, float]] = None,
    ) -> Dict[str, float]:
        """Compute adjusted weights for all committees."""
        perf_factors = self._performance_factors()
        regime_factors = self._regime_factors(regime)
        div_factors = self._diversity_factors(diversity_scores or {})

        adjusted = {}
        for name in DEFAULT_WEIGHTS:
            base = DEFAULT_WEIGHTS[name]
            pf = perf_factors.get(name, 1.0)
            rf = regime_factors.get(name, 1.0)
            df = div_factors.get(name, 1.0)

            combined = (
                self.performance_weight * pf
                + self.regime_weight * rf
                + self.diversity_weight * df
            )
            adjusted[name] = round(base * combined, 4)

        snapshot = WeightSnapshot(
            timestamp=datetime.now(timezone.utc).isoformat(),
            base_weights=dict(DEFAULT_WEIGHTS),
            adjusted_weights=adjusted,
            regime=regime,
            performance_factors=perf_factors,
            diversity_factors=div_factors,
        )
        self._history.append(snapshot)

        return adjusted

    def get_history(self, last_n: int = 10) -> list:
        return list(self._history)[-last_n:]

    def _performance_factors(self) -> Dict[str, float]:
        factors = {}
        for name, perf in self.committees.items():
            wr = perf.win_rate
            factors[name] = 0.7 + 0.6 * wr
        return factors

    def _regime_factors(self, regime: str) -> Dict[str, float]:
        return REGIME_BIASES.get(regime, DEFAULT_WEIGHTS)

    def _diversity_factors(
        self, diversity_scores: Dict[str, float]
    ) -> Dict[str, float]:
        factors = {}
        for name in DEFAULT_WEIGHTS:
            score = diversity_scores.get(name, 0.5)
            factors[name] = 0.8 + 0.4 * score
        return factors
