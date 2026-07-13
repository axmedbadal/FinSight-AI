"""
HMM Regime Benchmark — independent regime classifier for A/B comparison.

Uses a 5-state HMM with different features (momentum + volume) vs. the
primary 4-state detector (returns + volatility). Tracks disagreement rate
and provides comparison metrics.
"""

from __future__ import annotations

import logging
import warnings
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=UserWarning)

try:
    from hmmlearn.hmm import GaussianHMM

    HMM_AVAILABLE = True
except ImportError:
    HMM_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class BenchmarkResult:
    primary_regime: str
    benchmark_regime: str
    disagreement: bool
    primary_confidence: float
    benchmark_confidence: float
    timestamp: str = ""


@dataclass
class BenchmarkStats:
    total_comparisons: int = 0
    disagreements: int = 0
    disagreement_rate: float = 0.0
    accuracy_vs_outcome: float = 0.0
    recent_comparisons: List[Dict[str, Any]] = field(default_factory=list)


class HMMRegimeBenchmark:
    """Independent 5-state HMM regime benchmark for A/B comparison."""

    def __init__(
        self,
        n_states: int = 5,
        window_size: int = 288,
        retrain_interval: int = 1440,
    ):
        self.n_states = n_states
        self.window_size = window_size
        self.retrain_interval = retrain_interval

        self.model = None
        self.state_mapping: Dict[int, str] = {}
        self._last_train_bar = 0
        self._bars_since_train = 0

        self._comparisons: deque = deque(maxlen=window_size)
        self._outcomes: deque = deque(maxlen=window_size)

    def prepare_features(self, df: pd.DataFrame) -> np.ndarray:
        """Prepare features: momentum + volume + volatility."""
        if "close" not in df.columns:
            raise ValueError("DataFrame must contain 'close' column")

        df = df.copy()
        df["momentum"] = df["close"].pct_change(5)
        df["volatility"] = df["close"].pct_change().rolling(20).std()
        df["volume_ratio"] = (
            df["volume"] / df["volume"].rolling(50).mean()
            if "volume" in df.columns
            else 1.0
        )

        features = df[["momentum", "volatility", "volume_ratio"]].dropna()
        return features.values

    def train(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Train the benchmark HMM."""
        if not HMM_AVAILABLE:
            return {"trained": False, "error": "hmmlearn not installed"}

        try:
            X = self.prepare_features(df)
            if len(X) < 50:
                return {"trained": False, "error": "insufficient data", "bars": len(X)}

            self.model = GaussianHMM(
                n_components=self.n_states,
                covariance_type="diag",
                n_iter=500,
                random_state=42,
            )
            self.model.fit(X)
            self._map_states(X)
            self._last_train_bar = len(df)
            self._bars_since_train = 0

            logger.info(
                "Benchmark HMM trained: %d bars, %d states", len(X), self.n_states
            )
            return {"trained": True, "bars": len(X), "states": self.n_states}
        except Exception as e:
            logger.error("Benchmark HMM train failed: %s", e)
            return {"trained": False, "error": str(e)}

    def detect(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Detect regime from benchmark HMM."""
        if self.model is None:
            return {"regime": "UNKNOWN", "confidence": 0.0, "trained": False}

        try:
            X = self.prepare_features(df)
            if len(X) < 1:
                return {"regime": "UNKNOWN", "confidence": 0.0, "trained": True}

            state = self.model.predict(X[-1:])[0]
            probs = self.model.predict_proba(X[-1:])[0]
            regime = self.state_mapping.get(state, "UNKNOWN")
            confidence = float(probs[state])

            return {"regime": regime, "confidence": confidence, "trained": True}
        except Exception as e:
            logger.error("Benchmark detect failed: %s", e)
            return {"regime": "UNKNOWN", "confidence": 0.0, "trained": True}

    def compare(
        self,
        primary_regime: str,
        primary_confidence: float,
        df: pd.DataFrame,
    ) -> BenchmarkResult:
        """Compare primary regime against benchmark."""
        benchmark = self.detect(df)

        result = BenchmarkResult(
            primary_regime=primary_regime,
            benchmark_regime=benchmark["regime"],
            disagreement=primary_regime != benchmark["regime"],
            primary_confidence=primary_confidence,
            benchmark_confidence=benchmark["confidence"],
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

        self._comparisons.append(result)
        return result

    def record_outcome(self, actual_regime: str) -> None:
        """Record the actual outcome for accuracy tracking."""
        self._outcomes.append(actual_regime)

    def get_stats(self) -> Dict[str, Any]:
        """Get comparison statistics."""
        if not self._comparisons:
            return {
                "total_comparisons": 0,
                "disagreements": 0,
                "disagreement_rate": 0.0,
                "recent_comparisons": [],
            }

        disagreements = sum(1 for c in self._comparisons if c.disagreement)
        total = len(self._comparisons)

        primary_correct = sum(
            1
            for c, o in zip(self._comparisons, self._outcomes)
            if c.primary_regime == o
        )
        benchmark_correct = sum(
            1
            for c, o in zip(self._comparisons, self._outcomes)
            if c.benchmark_regime == o
        )

        recent = list(self._comparisons)[-10:]
        return {
            "total_comparisons": total,
            "disagreements": disagreements,
            "disagreement_rate": round(disagreements / max(total, 1), 4),
            "primary_accuracy": round(
                primary_correct / max(len(self._outcomes), 1), 4
            ),
            "benchmark_accuracy": round(
                benchmark_correct / max(len(self._outcomes), 1), 4
            ),
            "recent_comparisons": [
                {
                    "timestamp": c.timestamp,
                    "primary": c.primary_regime,
                    "benchmark": c.benchmark_regime,
                    "disagreement": c.disagreement,
                }
                for c in recent
            ],
        }

    def _map_states(self, X: np.ndarray) -> None:
        """Map HMM states to regime labels based on statistics."""
        states = self.model.predict(X)
        means = self.model.means_

        state_stats = []
        for i in range(self.n_states):
            mask = states == i
            if mask.sum() == 0:
                state_stats.append(
                    {"index": i, "mean_return": 0, "avg_vol": 0, "count": 0}
                )
                continue
            state_stats.append(
                {
                    "index": i,
                    "mean_return": float(means[i][0]),
                    "avg_vol": float(means[i][1]),
                    "count": int(mask.sum()),
                }
            )

        sorted_by_return = sorted(state_stats, key=lambda x: x["mean_return"])

        self.state_mapping = {}
        if len(sorted_by_return) >= 2:
            self.state_mapping[sorted_by_return[0]["index"]] = "TRENDING_DOWN"
            self.state_mapping[sorted_by_return[-1]["index"]] = "TRENDING_UP"

        remaining = [
            s
            for s in state_stats
            if s["index"] not in self.state_mapping
        ]
        sorted_by_vol = sorted(remaining, key=lambda x: x["avg_vol"])

        if sorted_by_vol:
            self.state_mapping[sorted_by_vol[0]["index"]] = "SIDEWAYS"
        if len(sorted_by_vol) > 1:
            self.state_mapping[sorted_by_vol[-1]["index"]] = "VOLATILE"

        for i in range(self.n_states):
            if i not in self.state_mapping:
                self.state_mapping[i] = "UNKNOWN"
