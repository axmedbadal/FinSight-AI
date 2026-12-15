"""
Signal Replay Validator — logs every Council signal for manual TradingView validation.

Pipeline hook: after CouncilSignal → Risk gate, before PaperTradingEngine.
Writes to SQLite table `signal_validation_log` and exports JSONL daily.

Usage:
    validator = SignalReplayValidator(db_path="data/monitoring.db")
    validator.log_signal(signal, entry_price, stop_price, atr_value, regime, agents)
    pending = validator.get_unvalidated_signals(limit=50)
    validator.record_validation(signal_id, tv_entry, tv_stop, tv_exit)
"""

import json
import logging
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SignalValidationRecord:
    signal_id: str
    timestamp: str
    symbol: str
    timeframe: str
    direction: str
    entry_price: float
    stop_price: float
    atr_value: float
    atr_multiplier: float
    regime: str
    council_confidence: float
    agents: list[dict[str, Any]]
    predicted_slippage: float
    predicted_commission: float
    tv_validated: bool = False
    tv_actual_entry: float | None = None
    tv_actual_stop: float | None = None
    tv_actual_exit: float | None = None
    tv_win: bool | None = None
    divergence_pct: float | None = None


# Language: Python
# Path: signal_replay_validator.py


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS signal_validation_log (
    signal_id TEXT PRIMARY KEY,
    timestamp TEXT,
    symbol TEXT,
    timeframe TEXT,
    direction TEXT,
    entry_price REAL,
    stop_price REAL,
    atr_value REAL,
    atr_multiplier REAL,
    regime TEXT,
    council_confidence REAL,
    agents TEXT,
    predicted_slippage REAL,
    predicted_commission REAL,
    tv_validated INTEGER DEFAULT 0,
    tv_actual_entry REAL,
    tv_actual_stop REAL,
    tv_actual_exit REAL,
    tv_win INTEGER,
    divergence_pct REAL
)
"""


class SignalReplayValidator:
    """Logs every Council signal for TradingView validation."""

    def __init__(self, db_path: str = "data/monitoring.db", export_dir: str = "data/validation_logs"):
        self._db_path = db_path
        self._export_dir = export_dir
        self._conn = None
        self._ensure_tables()
        self._ensure_export_dir()

    def _get_conn(self):
        if self._conn is None:
            import sqlite3
            self._conn = sqlite3.connect(
                self._db_path, timeout=30.0, check_same_thread=False
            )
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
        return self._conn

    def _ensure_tables(self):
        try:
            conn = self._get_conn()
            conn.execute(CREATE_TABLE_SQL)
            conn.commit()
        except Exception as e:
            logger.error("Failed to create signal_validation_log table: %s", e)

    def _ensure_export_dir(self):
        Path(self._export_dir).mkdir(parents=True, exist_ok=True)

    def log_signal(
        self,
        symbol: str,
        timeframe: str,
        direction: str,
        entry_price: float,
        stop_price: float,
        atr_value: float,
        atr_multiplier: float,
        regime: str,
        council_confidence: float,
        agents: list[dict[str, Any]],
        predicted_slippage: float = 0.0005,
        predicted_commission: float = 0.001,
    ) -> str:
        """Log a signal before execution. Returns signal_id."""
        signal_id = str(uuid.uuid4())
        record = SignalValidationRecord(
            signal_id=signal_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            symbol=symbol,
            timeframe=timeframe,
            direction=direction,
            entry_price=entry_price,
            stop_price=stop_price,
            atr_value=atr_value,
            atr_multiplier=atr_multiplier,
            regime=regime,
            council_confidence=council_confidence,
            agents=agents,
            predicted_slippage=predicted_slippage,
            predicted_commission=predicted_commission,
        )

        try:
            conn = self._get_conn()
            conn.execute(
                """INSERT INTO signal_validation_log
                   (signal_id, timestamp, symbol, timeframe, direction, entry_price,
                    stop_price, atr_value, atr_multiplier, regime, council_confidence,
                    agents, predicted_slippage, predicted_commission, tv_validated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (
                    record.signal_id, record.timestamp, record.symbol, record.timeframe,
                    record.direction, record.entry_price, record.stop_price, record.atr_value,
                    record.atr_multiplier, record.regime, record.council_confidence,
                    json.dumps(record.agents), record.predicted_slippage, record.predicted_commission,
                ),
            )
            conn.commit()
            self._export_jsonl(record)
            logger.info("Signal logged: %s %s %s conf=%.2f regime=%s", symbol, timeframe, direction, council_confidence, regime)
        except Exception as e:
            logger.error("Failed to log signal: %s", e)

        return signal_id

    def record_validation(
        self,
        signal_id: str,
        tv_actual_entry: float,
        tv_actual_stop: float,
        tv_actual_exit: float,
    ) -> bool:
        """Record TradingView validation results. Returns True if updated."""
        try:
            conn = self._get_conn()
            cursor = conn.execute(
                "SELECT entry_price, direction FROM signal_validation_log WHERE signal_id = ?",
                (signal_id,),
            )
            row = cursor.fetchone()
            if not row:
                logger.warning("Signal not found: %s", signal_id)
                return False

            predicted_entry = row[0]
            direction = row[1]

            if predicted_entry > 0:
                divergence_pct = abs(tv_actual_entry - predicted_entry) / predicted_entry * 100
            else:
                divergence_pct = 0.0

            if direction == "BUY":
                tv_win = tv_actual_exit > tv_actual_entry
            else:
                tv_win = tv_actual_exit < tv_actual_entry

            conn.execute(
                """UPDATE signal_validation_log
                   SET tv_validated = 1, tv_actual_entry = ?, tv_actual_stop = ?,
                       tv_actual_exit = ?, tv_win = ?, divergence_pct = ?
                   WHERE signal_id = ?""",
                (tv_actual_entry, tv_actual_stop, tv_actual_exit, int(tv_win), divergence_pct, signal_id),
            )
            conn.commit()
            logger.info("Validation recorded: %s div=%.2f%% win=%s", signal_id, divergence_pct, tv_win)
            return True
        except Exception as e:
            logger.error("Failed to record validation: %s", e)
            return False

    def get_unvalidated_signals(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get signals pending TradingView validation."""
        try:
            conn = self._get_conn()
            cursor = conn.execute(
                """SELECT signal_id, timestamp, symbol, timeframe, direction,
                          entry_price, stop_price, atr_value, atr_multiplier,
                          regime, council_confidence, agents, divergence_pct
                   FROM signal_validation_log
                   WHERE tv_validated = 0
                   ORDER BY timestamp DESC
                   LIMIT ?""",
                (limit,),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                results.append({
                    "signal_id": row[0],
                    "timestamp": row[1],
                    "symbol": row[2],
                    "timeframe": row[3],
                    "direction": row[4],
                    "entry_price": row[5],
                    "stop_price": row[6],
                    "atr_value": row[7],
                    "atr_multiplier": row[8],
                    "regime": row[9],
                    "council_confidence": row[10],
                    "agents": json.loads(row[11]) if row[11] else [],
                    "divergence_pct": row[12],
                })
            return results
        except Exception as e:
            logger.error("Failed to get unvalidated signals: %s", e)
            return []

    def get_divergence_stats(
        self, symbol: str = "", timeframe: str = "", regime: str = ""
    ) -> dict[str, Any]:
        """Get divergence statistics filtered by symbol/timeframe/regime."""
        try:
            conn = self._get_conn()
            where_clauses = ["tv_validated = 1", "divergence_pct IS NOT NULL"]
            params: list = []

            if symbol:
                where_clauses.append("symbol = ?")
                params.append(symbol)
            if timeframe:
                where_clauses.append("timeframe = ?")
                params.append(timeframe)
            if regime:
                where_clauses.append("regime = ?")
                params.append(regime)

            where_sql = " AND ".join(where_clauses)

            cursor = conn.execute(
                f"""SELECT symbol, timeframe, regime, divergence_pct, tv_win
                    FROM signal_validation_log
                    WHERE {where_sql}
                    ORDER BY timestamp DESC""",
                params,
            )
            rows = cursor.fetchall()

            if not rows:
                return {"total": 0, "avg_divergence": 0, "win_rate": 0, "by_symbol": {}, "by_regime": {}}

            total = len(rows)
            avg_div = sum(r[3] for r in rows) / total
            wins = sum(1 for r in rows if r[4] == 1)
            win_rate = wins / total if total > 0 else 0

            by_symbol: dict[str, list] = {}
            by_regime: dict[str, list] = {}
            for r in rows:
                by_symbol.setdefault(r[0], []).append(r[3])
                by_regime.setdefault(r[2], []).append(r[3])

            return {
                "total": total,
                "avg_divergence": round(avg_div, 4),
                "win_rate": round(win_rate, 4),
                "by_symbol": {k: round(sum(v) / len(v), 4) for k, v in by_symbol.items()},
                "by_regime": {k: round(sum(v) / len(v), 4) for k, v in by_regime.items()},
            }
        except Exception as e:
            logger.error("Failed to get divergence stats: %s", e)
            return {"total": 0, "avg_divergence": 0, "win_rate": 0, "by_symbol": {}, "by_regime": {}}

    def get_drift_summary(self) -> dict[str, Any]:
        """Get drift summary for overview banner."""
        try:
            conn = self._get_conn()
            cursor = conn.execute(
                """SELECT symbol, AVG(divergence_pct), COUNT(*)
                   FROM signal_validation_log
                   WHERE tv_validated = 1 AND divergence_pct IS NOT NULL
                   GROUP BY symbol"""
            )
            rows = cursor.fetchall()

            drift_alerts = []
            for row in rows:
                sym, avg_div, count = row
                if avg_div is not None and avg_div > 0.15:
                    drift_alerts.append({
                        "symbol": sym,
                        "avg_divergence": round(avg_div, 4),
                        "sample_size": count,
                        "severity": "high" if avg_div > 0.3 else "medium",
                    })

            return {
                "alerts": drift_alerts,
                "overall_status": "DEGRADED" if drift_alerts else "OK",
            }
        except Exception as e:
            logger.error("Failed to get drift summary: %s", e)
            return {"alerts": [], "overall_status": "ERROR"}

    def _export_jsonl(self, record: SignalValidationRecord):
        """Export signal to daily JSONL file."""
        try:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            filepath = os.path.join(self._export_dir, f"{today}.jsonl")
            with open(filepath, "a") as f:
                f.write(json.dumps(asdict(record)) + "\n")
        except Exception as e:
            logger.error("Failed to export JSONL: %s", e)

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
