"""
Dual Correlation Window — short-term vs. long-term correlation monitor.

Tracks correlation breakdowns between assets using two time windows.
Divergences signal regime shifts or mean-reversion opportunities.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class CorrelationDivergence:
    asset_pair: str
    short_corr: float
    long_corr: float
    divergence: float
    direction: str  # "BREAKDOWN" or "CONVERGENCE"
    timestamp: str = ""


@dataclass
class DualWindowStats:
    total_pairs: int = 0
    divergences: int = 0
    avg_short_corr: float = 0.0
    avg_long_corr: float = 0.0
    divergent_pairs: List[Dict[str, Any]] = field(default_factory=list)


class DualCorrelationWindow:
    """Track correlations across two time windows and detect divergences."""

    def __init__(
        self,
        short_window: int = 20,
        long_window: int = 100,
        divergence_threshold: float = 0.30,
        history_size: int = 288,
    ):
        self.short_window = short_window
        self.long_window = long_window
        self.divergence_threshold = divergence_threshold
        self._history: deque = deque(maxlen=history_size)
        self._last_correlations: Dict[str, Dict[str, float]] = {}

    def compute_dual_correlations(
        self, price_data: Dict[str, pd.Series]
    ) -> Dict[str, Dict[str, float]]:
        """Compute short and long window correlations for all asset pairs."""
        if len(price_data) < 2:
            return {}

        symbols = sorted(price_data.keys())
        returns = {}
        for sym in symbols:
            series = price_data[sym]
            returns[sym] = series.pct_change().dropna()

        min_len = max(self.short_window, self.long_window)
        result = {}
        for i, sym_a in enumerate(symbols):
            for sym_b in symbols[i + 1 :]:
                pair_key = f"{sym_a}/{sym_b}"
                ret_a = returns[sym_a]
                ret_b = returns[sym_b]
                aligned = pd.concat([ret_a, ret_b], axis=1).dropna()
                if len(aligned) < min_len:
                    result[pair_key] = {"short": 0.0, "long": 0.0}
                    continue

                short_corr = float(
                    aligned.iloc[-self.short_window :].iloc[:, 0].corr(
                        aligned.iloc[-self.short_window :].iloc[:, 1]
                    )
                )
                long_corr = float(
                    aligned.iloc[-self.long_window :].iloc[:, 0].corr(
                        aligned.iloc[-self.long_window :].iloc[:, 1]
                    )
                )

                result[pair_key] = {
                    "short": round(short_corr, 4),
                    "long": round(long_corr, 4),
                }

        self._last_correlations = result
        return result

    def detect_divergences(
        self, correlations: Optional[Dict[str, Dict[str, float]]] = None
    ) -> List[CorrelationDivergence]:
        """Detect pairs where short-term and long-term correlations diverge."""
        corrs = correlations or self._last_correlations
        divergences = []

        for pair, vals in corrs.items():
            short_corr = vals.get("short", 0.0)
            long_corr = vals.get("long", 0.0)
            div = abs(short_corr - long_corr)

            if div >= self.divergence_threshold:
                direction = (
                    "BREAKDOWN" if short_corr < long_corr else "CONVERGENCE"
                )
                div_obj = CorrelationDivergence(
                    asset_pair=pair,
                    short_corr=short_corr,
                    long_corr=long_corr,
                    divergence=round(div, 4),
                    direction=direction,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                divergences.append(div_obj)
                logger.info(
                    "Correlation divergence: %s | short=%.3f long=%.3f div=%.3f (%s)",
                    pair, short_corr, long_corr, div, direction,
                )

        return divergences

    def update(
        self, price_data: Dict[str, pd.Series]
    ) -> DualWindowStats:
        """Full update: compute correlations, detect divergences, record."""
        corrs = self.compute_dual_correlations(price_data)
        divergences = self.detect_divergences(corrs)

        stats = self._compute_stats(corrs, divergences)
        self._history.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "correlations": corrs,
                "divergences": [
                    {
                        "pair": d.asset_pair,
                        "short": d.short_corr,
                        "long": d.long_corr,
                        "direction": d.direction,
                    }
                    for d in divergences
                ],
            }
        )
        return stats

    def get_history(self, last_n: int = 10) -> List[Dict[str, Any]]:
        """Return the last N snapshots."""
        return list(self._history)[-last_n:]

    def _compute_stats(
        self,
        corrs: Dict[str, Dict[str, float]],
        divergences: List[CorrelationDivergence],
    ) -> DualWindowStats:
        if not corrs:
            return DualWindowStats()

        short_vals = [v["short"] for v in corrs.values()]
        long_vals = [v["long"] for v in corrs.values()]

        return DualWindowStats(
            total_pairs=len(corrs),
            divergences=len(divergences),
            avg_short_corr=round(np.mean(short_vals), 4),
            avg_long_corr=round(np.mean(long_vals), 4),
            divergent_pairs=[
                {
                    "pair": d.asset_pair,
                    "short_corr": d.short_corr,
                    "long_corr": d.long_corr,
                    "divergence": d.divergence,
                    "direction": d.direction,
                }
                for d in divergences
            ],
        )
