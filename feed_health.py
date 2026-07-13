"""
Feed Health Manager — tracks status of all data feeds for the dashboard.

Monitors:
- Binance WS (liquidation stream)
- Whale Tracker
- Macro/FRED
Each feed reports status: LIVE, STALE, or DEGRADED.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class FeedHealthManager:
    """Centralized feed health tracking."""

    def __init__(self):
        self._feeds: Dict[str, Dict[str, Any]] = {
            "binance_ws": {"status": "DEGRADED", "last_message": None, "latency_ms": 0},
            "liquidation_stream": {"status": "DEGRADED", "last_message": None, "latency_ms": 0},
            "whale_tracker": {"status": "DEGRADED", "last_message": None, "latency_ms": 0},
            "macro_fred": {"status": "DEGRADED", "last_message": None, "latency_ms": 0},
        }

    def update_feed(self, name: str, status: str, last_message: Optional[str] = None, latency_ms: int = 0):
        """Update a feed's status."""
        if name in self._feeds:
            self._feeds[name] = {
                "status": status,
                "last_message": last_message or datetime.now(timezone.utc).isoformat(),
                "latency_ms": latency_ms,
            }

    def get_feed_status(self, name: str) -> Dict[str, Any]:
        """Get a single feed's status."""
        return self._feeds.get(name, {"status": "UNKNOWN", "last_message": None, "latency_ms": 0})

    def get_all_statuses(self) -> Dict[str, Any]:
        """Get all feed statuses for dashboard."""
        return {
            "feeds": dict(self._feeds),
            "overall": self._compute_overall(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _compute_overall(self) -> str:
        """Compute overall system status."""
        statuses = [f["status"] for f in self._feeds.values()]
        if all(s == "LIVE" for s in statuses):
            return "LIVE"
        if any(s == "DEGRADED" for s in statuses):
            return "DEGRADED"
        return "STALE"

    def get_bypass_summary(self) -> Dict[str, str]:
        """Return which alpha filters should be bypassed."""
        return {
            "liquidation_cluster": "SKIP" if self._feeds["liquidation_stream"]["status"] != "LIVE" else "APPLY",
            "ofi": "SKIP" if self._feeds["whale_tracker"]["status"] == "DEGRADED" else "APPLY",
            "funding_convergence": "SKIP" if self._feeds["macro_fred"]["status"] == "STALE" else "APPLY",
        }


# Singleton
_feed_health = None

def get_feed_health() -> FeedHealthManager:
    global _feed_health
    if _feed_health is None:
        _feed_health = FeedHealthManager()
    return _feed_health
