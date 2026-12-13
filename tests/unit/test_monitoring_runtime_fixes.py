"""Regression tests for runtime bugs found while the dashboard was live."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from monitoring_system.monitoring_manager import SignalMonitor


@pytest.mark.unit
def test_signal_monitor_handles_string_timestamps():
    """signal_history is loaded from SQLite as ISO strings.

    get_recent_signals used to compare a str to a datetime and raise
    "'>' not supported between instances of 'str' and 'datetime.datetime'".
    """
    monitor = SignalMonitor.__new__(SignalMonitor)
    now = datetime.now()
    monitor.signal_history = [
        {"type": "BUY", "symbol": "BTCUSDT", "timestamp": (now - timedelta(days=1)).isoformat()},
        {"type": "SELL", "symbol": "ETHUSDT", "timestamp": now.isoformat()},
        {"type": "NEUTRAL", "symbol": "SOLUSDT", "timestamp": now},
    ]

    recent = monitor.get_recent_signals(minutes=5)

    assert len(recent) == 2
    assert {s["symbol"] for s in recent} == {"ETHUSDT", "SOLUSDT"}


@pytest.mark.unit
def test_signal_monitor_ignores_unparseable_timestamps():
    monitor = SignalMonitor.__new__(SignalMonitor)
    monitor.signal_history = [
        {"type": "BUY", "symbol": "BTCUSDT", "timestamp": "not-a-date"},
        {"type": "BUY", "symbol": "XRPUSDT"},  # missing timestamp
    ]

    assert monitor.get_recent_signals(minutes=5) == []
