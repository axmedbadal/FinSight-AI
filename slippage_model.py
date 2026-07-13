"""
Regime-Aware Slippage Model — replaces flat 0.05% with dynamic per-pair, per-regime slippage.

Regime mapping:
- TRENDING_UP / TRENDING_DOWN: 0.05% (0.0005)
- SIDEWAYS: 0.07% (0.0007)
- VOLATILE: SOL/SUI = 0.15% (0.0015), XRP/ADA/XLM/DOT = 0.10% (0.0010)

Auto-retrains weekly from validated trade data.

Usage:
    model = SlippageModel(db_path="data/monitoring.db")
    slippage = model.get("SOLUSDT", "VOLATILE")
    model.record_observation("SOLUSDT", "VOLATILE", predicted=0.0015, actual=0.0012)
    model.retrain()
"""

import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Default regime slippage multipliers
DEFAULT_REGIME_MULTIPLIERS: Dict[str, Dict[str, float]] = {
    "SOLUSDT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0015},
    "XRPUSDT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0010},
    "SUIUSDT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0015},
    "DOTUSDT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0010},
    "ADAUSDT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0010},
    "XLMUSDT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0010},
    "_DEFAULT": {"TRENDING_UP": 0.0005, "TRENDING_DOWN": 0.0005, "SIDEWAYS": 0.0007, "VOLATILE": 0.0010},
}


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS slippage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id TEXT,
    symbol TEXT,
    regime TEXT,
    predicted REAL,
    actual REAL,
    delta REAL,
    timestamp TEXT
)
"""


class SlippageModel:
    """Dynamic slippage model that adjusts by pair and regime."""

    def __init__(self, db_path: str = "data/monitoring.db", config_path: str = "config.json"):
        self._db_path = db_path
        self._config_path = config_path
        self._multipliers = self._load_multipliers()
        self._conn = None
        self._ensure_table()
        self._last_retrain = self._load_last_retrain()

    def _get_conn(self):
        if self._conn is None:
            self._conn = sqlite3.connect(self._db_path, timeout=30.0)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
        return self._conn

    def _ensure_table(self):
        try:
            conn = self._get_conn()
            conn.execute(CREATE_TABLE_SQL)
            conn.commit()
        except Exception as e:
            logger.error("Failed to create slippage_log table: %s", e)

    def _load_multipliers(self) -> Dict[str, Dict[str, float]]:
        """Load multipliers from config.json, falling back to defaults."""
        multipliers = dict(DEFAULT_REGIME_MULTIPLIERS)
        try:
            if os.path.exists(self._config_path):
                with open(self._config_path) as f:
                    config = json.load(f)
                overrides = config.get("slippage_regime_multipliers", {})
                for sym, regimes in overrides.items():
                    if sym not in multipliers:
                        multipliers[sym] = dict(DEFAULT_REGIME_MULTIPLIERS["_DEFAULT"])
                    for regime, val in regimes.items():
                        multipliers[sym][regime] = float(val)
        except Exception as e:
            logger.warning("Failed to load slippage config, using defaults: %s", e)
        return multipliers

    def _load_last_retrain(self) -> Optional[str]:
        try:
            conn = self._get_conn()
            cursor = conn.execute(
                "SELECT MAX(timestamp) FROM slippage_log WHERE actual IS NOT NULL"
            )
            row = cursor.fetchone()
            return row[0] if row and row[0] else None
        except Exception:
            return None

    def get(self, symbol: str, regime: str) -> float:
        """Get predicted slippage for a symbol in a given regime."""
        symbol_multipliers = self._multipliers.get(symbol, self._multipliers.get("_DEFAULT", {}))
        return symbol_multipliers.get(regime, 0.0005)

    def record_observation(
        self, symbol: str, regime: str, predicted: float, actual: float, signal_id: str = ""
    ):
        """Record a predicted vs actual slippage observation."""
        try:
            delta = abs(actual - predicted)
            conn = self._get_conn()
            conn.execute(
                """INSERT INTO slippage_log (signal_id, symbol, regime, predicted, actual, delta, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (signal_id, symbol, regime, predicted, actual, delta, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
            logger.debug("Slippage observation: %s %s pred=%.4f act=%.4f delta=%.4f", symbol, regime, predicted, actual, delta)
        except Exception as e:
            logger.error("Failed to record slippage observation: %s", e)

    def retrain(self) -> Dict[str, Any]:
        """Retrain slippage model from last 50 validated trades per (pair, regime)."""
        try:
            conn = self._get_conn()
            cursor = conn.execute(
                """SELECT symbol, regime, AVG(actual), COUNT(*)
                   FROM slippage_log
                   WHERE actual IS NOT NULL
                   GROUP BY symbol, regime
                   HAVING COUNT(*) >= 3"""
            )
            rows = cursor.fetchall()

            updated = 0
            for symbol, regime, avg_actual, count in rows:
                if symbol not in self._multipliers:
                    self._multipliers[symbol] = dict(DEFAULT_REGIME_MULTIPLIERS.get("_DEFAULT", {}))
                old_val = self._multipliers[symbol].get(regime, 0.0005)
                # Smooth update: 70% old, 30% new average
                new_val = old_val * 0.7 + avg_actual * 0.3
                # Clamp: min 0.0001, max 0.005
                new_val = max(0.0001, min(0.005, new_val))
                self._multipliers[symbol][regime] = round(new_val, 6)
                updated += 1
                logger.info("Slippage retrained: %s %s %.4f -> %.4f (n=%d)", symbol, regime, old_val, new_val, count)

            self._last_retrain = datetime.now(timezone.utc).isoformat()
            self._save_multipliers_to_config()

            return {
                "success": True,
                "updated": updated,
                "timestamp": self._last_retrain,
                "multipliers": self._multipliers,
            }
        except Exception as e:
            logger.error("Slippage retrain failed: %s", e)
            return {"success": False, "error": str(e)}

    def _save_multipliers_to_config(self):
        """Persist updated multipliers to config.json."""
        try:
            config = {}
            if os.path.exists(self._config_path):
                with open(self._config_path) as f:
                    config = json.load(f)
            config["slippage_regime_multipliers"] = {
                sym: {regime: val for regime, val in regimes.items() if regime != "_DEFAULT"}
                for sym, regimes in self._multipliers.items()
                if sym != "_DEFAULT"
            }
            with open(self._config_path, "w") as f:
                json.dump(config, f, indent=2)
        except Exception as e:
            logger.warning("Failed to save slippage config: %s", e)

    def is_stale(self, threshold_hours: float = 168) -> bool:
        """Check if model is stale (default: 7 days = 168 hours)."""
        if not self._last_retrain:
            return True
        try:
            last = datetime.fromisoformat(self._last_retrain)
            now = datetime.now(timezone.utc)
            hours = (now - last).total_seconds() / 3600
            return hours > threshold_hours
        except Exception:
            return True

    def get_status(self) -> Dict[str, Any]:
        """Get model status for dashboard."""
        return {
            "multipliers": self._multipliers,
            "last_retrain": self._last_retrain,
            "is_stale": self.is_stale(),
            "stale_threshold_hours": 168,
        }

    def get_observation_stats(self) -> Dict[str, Any]:
        """Get observation statistics for dashboard."""
        try:
            conn = self._get_conn()
            cursor = conn.execute(
                """SELECT symbol, regime, AVG(delta), MAX(delta), COUNT(*)
                   FROM slippage_log WHERE actual IS NOT NULL
                   GROUP BY symbol, regime"""
            )
            rows = cursor.fetchall()
            stats = {}
            for symbol, regime, avg_delta, max_delta, count in rows:
                if symbol not in stats:
                    stats[symbol] = {}
                stats[symbol][regime] = {
                    "avg_delta": round(avg_delta, 6),
                    "max_delta": round(max_delta, 6),
                    "observations": count,
                }
            return {"stats": stats, "total_observations": sum(r[4] for r in rows)}
        except Exception as e:
            return {"stats": {}, "total_observations": 0, "error": str(e)}

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
