"""Tests for SignalReplayValidator — Deliverable 1."""

import json
import os
import sqlite3
import tempfile
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from signal_replay_validator import SignalReplayValidator, SignalValidationRecord


@pytest.fixture
def tmp_db():
    """Create a temp DB for testing."""
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    yield path
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def tmp_export(tmp_db):
    """Create a temp export dir."""
    d = tempfile.mkdtemp()
    yield d
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def validator(tmp_db, tmp_export):
    """Create a validator with temp DB and export dir."""
    v = SignalReplayValidator(db_path=tmp_db, export_dir=tmp_export)
    yield v
    v.close()


class TestSignalReplayValidator:
    def test_log_signal_creates_record(self, validator):
        signal_id = validator.log_signal(
            symbol="SOLUSDT",
            timeframe="15m",
            direction="BUY",
            entry_price=150.0,
            stop_price=148.0,
            atr_value=2.0,
            atr_multiplier=2.5,
            regime="TRENDING_UP",
            council_confidence=0.75,
            agents=[{"name": "TrendAgent", "direction": "BUY", "confidence": 0.8}],
        )
        assert signal_id is not None
        assert len(signal_id) == 36  # UUID
        records = validator.get_unvalidated_signals()
        assert len(records) == 1
        assert records[0]["symbol"] == "SOLUSDT"
        assert records[0]["direction"] == "BUY"
        assert records[0]["entry_price"] == 150.0

    def test_record_validation_updates(self, validator):
        signal_id = validator.log_signal(
            symbol="XRPUSDT", timeframe="1h", direction="SELL",
            entry_price=0.50, stop_price=0.52, atr_value=0.02,
            atr_multiplier=2.5, regime="SIDEWAYS", council_confidence=0.65,
            agents=[], predicted_slippage=0.001, predicted_commission=0.001,
        )
        success = validator.record_validation(
            signal_id=signal_id,
            tv_actual_entry=0.501,
            tv_actual_stop=0.521,
            tv_actual_exit=0.49,
        )
        assert success is True
        pending = validator.get_unvalidated_signals()
        assert len(pending) == 0

    def test_record_validation_calculates_divergence(self, validator):
        signal_id = validator.log_signal(
            symbol="SOLUSDT", timeframe="15m", direction="BUY",
            entry_price=150.0, stop_price=148.0, atr_value=2.0,
            atr_multiplier=2.5, regime="TRENDING_UP", council_confidence=0.75,
            agents=[],
        )
        validator.record_validation(signal_id, tv_actual_entry=150.5, tv_actual_stop=148.5, tv_actual_exit=152.0)
        stats = validator.get_divergence_stats(symbol="SOLUSDT")
        assert stats["total"] == 1
        assert stats["avg_divergence"] > 0

    def test_record_validation_calculates_win(self, validator):
        signal_id = validator.log_signal(
            symbol="SOLUSDT", timeframe="15m", direction="BUY",
            entry_price=150.0, stop_price=148.0, atr_value=2.0,
            atr_multiplier=2.5, regime="TRENDING_UP", council_confidence=0.75,
            agents=[],
        )
        validator.record_validation(signal_id, tv_actual_entry=150.0, tv_actual_stop=148.0, tv_actual_exit=152.0)
        stats = validator.get_divergence_stats()
        assert stats["win_rate"] == 1.0

    def test_get_unvalidated_signals_limit(self, validator):
        for i in range(5):
            validator.log_signal(
                symbol="SOLUSDT", timeframe="15m", direction="BUY",
                entry_price=150.0, stop_price=148.0, atr_value=2.0,
                atr_multiplier=2.5, regime="TRENDING_UP", council_confidence=0.75,
                agents=[],
            )
        result = validator.get_unvalidated_signals(limit=3)
        assert len(result) == 3

    def test_get_divergence_stats_by_regime(self, validator):
        sid1 = validator.log_signal(
            symbol="SOLUSDT", timeframe="15m", direction="BUY",
            entry_price=150.0, stop_price=148.0, atr_value=2.0,
            atr_multiplier=2.5, regime="TRENDING_UP", council_confidence=0.75,
            agents=[],
        )
        sid2 = validator.log_signal(
            symbol="SOLUSDT", timeframe="15m", direction="BUY",
            entry_price=150.0, stop_price=148.0, atr_value=2.0,
            atr_multiplier=2.5, regime="SIDEWAYS", council_confidence=0.75,
            agents=[],
        )
        validator.record_validation(sid1, tv_actual_entry=150.0, tv_actual_stop=148.0, tv_actual_exit=152.0)
        validator.record_validation(sid2, tv_actual_entry=151.0, tv_actual_stop=149.0, tv_actual_exit=153.0)
        stats = validator.get_divergence_stats(regime="SIDEWAYS")
        assert stats["total"] == 1
        assert "SIDEWAYS" in stats["by_regime"]

    def test_drift_summary_ok(self, validator):
        summary = validator.get_drift_summary()
        assert summary["overall_status"] == "OK"
        assert len(summary["alerts"]) == 0

    def test_jsonl_export(self, validator, tmp_export):
        validator.log_signal(
            symbol="SOLUSDT", timeframe="15m", direction="BUY",
            entry_price=150.0, stop_price=148.0, atr_value=2.0,
            atr_multiplier=2.5, regime="TRENDING_UP", council_confidence=0.75,
            agents=[],
        )
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filepath = os.path.join(tmp_export, f"{today}.jsonl")
        assert os.path.exists(filepath)
        with open(filepath) as f:
            lines = f.readlines()
        assert len(lines) == 1
        data = json.loads(lines[0])
        assert data["symbol"] == "SOLUSDT"

    def test_table_created(self, tmp_db):
        v = SignalReplayValidator(db_path=tmp_db)
        conn = sqlite3.connect(tmp_db)
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='signal_validation_log'")
        assert cursor.fetchone() is not None
        conn.close()
        v.close()

    def test_record_validation_nonexistent_signal(self, validator):
        result = validator.record_validation("nonexistent-id", 100.0, 99.0, 101.0)
        assert result is False
