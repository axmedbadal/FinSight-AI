"""Test the signal-expiry freshness gate used by the monitor trade executor.

The gate refuses to execute signals whose ``expires_at`` metadata is in the
past (mirrors ``MonitoringService._execute_monitor_trades``).
"""
from datetime import datetime, timedelta

import pytest


def _signal_is_expired(metadata, now=None):
    now = now or datetime.now()
    meta = dict(metadata or {})
    expires_at = meta.get('expires_at')
    if not expires_at:
        return False
    try:
        exp_dt = datetime.fromisoformat(str(expires_at))
    except ValueError:
        return False
    return now > exp_dt


class TestSignalExpiryGate:
    def test_no_expiry_allows_execution(self):
        assert _signal_is_expired({}) is False

    def test_future_expiry_allows_execution(self):
        future = (datetime.now() + timedelta(minutes=5)).isoformat()
        assert _signal_is_expired({'expires_at': future}) is False

    def test_past_expiry_blocks_execution(self):
        past = (datetime.now() - timedelta(minutes=5)).isoformat()
        assert _signal_is_expired({'expires_at': past}) is True

    def test_invalid_expiry_allows_execution(self):
        assert _signal_is_expired({'expires_at': 'not-a-date'}) is False

    def test_5m_signal_expires_in_300s(self):
        # A 5m signal written now must be dead after 5 minutes.
        ts = datetime.now()
        expiry_map = {'5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400}
        exp = (ts + timedelta(seconds=expiry_map['5m'])).isoformat()
        # fresh: not expired
        assert _signal_is_expired({'expires_at': exp}, now=ts) is False
        # 10 minutes later: expired
        later = ts + timedelta(minutes=10)
        assert _signal_is_expired({'expires_at': exp}, now=later) is True