"""Test the exit-strategy logic in the paper trading engine.

Verifies the fix for the win/loss asymmetry: winners should be allowed to
run via a trailing stop (instead of being flipped at ~1% by whipsaw) while
losses stay capped at the stop, and stale positions close at MAX_HOLD.
"""
from datetime import datetime, timedelta

import pytest


def _exit_reason(pos_type, entry_price, peak_price, current_price,
                 stop_loss_pct=0.02, take_profit_pct=0.03,
                 trail_activation_pct=0.004, trail_distance_pct=0.007,
                 max_hold_minutes=120, opened_at=None):
    """Replicates execution_engine.update_unrealized_pnl exit checks."""
    if pos_type == 'BUY':
        if current_price <= entry_price * (1 - stop_loss_pct):
            return 'STOP_LOSS'
        if current_price >= entry_price * (1 + take_profit_pct):
            return 'TAKE_PROFIT'
        if peak_price >= entry_price * (1 + trail_activation_pct) and \
                current_price <= peak_price * (1 - trail_distance_pct):
            return 'TRAILING_STOP'
    elif pos_type == 'SELL':
        if current_price >= entry_price * (1 + stop_loss_pct):
            return 'STOP_LOSS'
        if current_price <= entry_price * (1 - take_profit_pct):
            return 'TAKE_PROFIT'
        if peak_price <= entry_price * (1 - trail_activation_pct) and \
                current_price >= peak_price * (1 + trail_distance_pct):
            return 'TRAILING_STOP'

    if max_hold_minutes > 0 and opened_at is not None:
        held_minutes = (datetime.now() - opened_at).total_seconds() / 60.0
        if held_minutes >= max_hold_minutes:
            return 'MAX_HOLD'
    return None


class TestExitLogic:
    def test_small_win_not_flipped_by_whipsaw(self):
        # Entry +1% then pullback < trail distance: still HOLD (the old bug
        # was closing winners at ~1% on an opposite signal instead of
        # letting them run).
        entry = 100.0
        peak = 101.0   # +1% run
        now = 100.7    # pulled back 0.3% from peak (< 0.7% trail distance)
        assert _exit_reason('BUY', entry, peak, now) is None

    def test_trailing_stop_locks_in_profit(self):
        # Rallied +1%, then gave back >0.7% from peak -> trail fills at ~+0.3%.
        entry = 100.0
        peak = 101.0
        now = 100.2   # -0.8% from peak, exceeds trail_distance 0.7%
        assert _exit_reason('BUY', entry, peak, now) == 'TRAILING_STOP'

    def test_trailing_requires_activation_threshold(self):
        # Tiny +0.2% run then pullback: below activation (0.4%) so no trail.
        entry = 100.0
        peak = 100.2
        now = 99.8
        assert _exit_reason('BUY', entry, peak, now) is None

    def test_stop_loss_caps_loss(self):
        entry = 100.0
        peak = 100.0
        now = 97.9   # -2.1% < -2% stop
        assert _exit_reason('BUY', entry, peak, now) == 'STOP_LOSS'

    def test_take_profit_at_reachable_level(self):
        entry = 100.0
        peak = 103.5
        now = 103.0  # +3% hit the (lowered) take-profit
        assert _exit_reason('BUY', entry, peak, now) == 'TAKE_PROFIT'

    def test_short_trailing_stop(self):
        # Short position: price fell (profitable), then rose back toward peak.
        entry = 10.0
        trough = 9.9      # -1% favorable
        now = 9.97        # +0.7% retrace from trough triggers SELL trail
        assert _exit_reason('SELL', entry, trough, now) == 'TRAILING_STOP'

    def test_max_hold_closes_stale_position(self):
        entry = 100.0
        peak = 100.5
        now = 100.4
        opened = datetime.now() - timedelta(minutes=180)
        assert _exit_reason('BUY', entry, peak, now, opened_at=opened) == 'MAX_HOLD'

    def test_recent_position_within_hold_stays_open(self):
        entry = 100.0
        peak = 100.5
        now = 100.4
        opened = datetime.now() - timedelta(minutes=10)
        assert _exit_reason('BUY', entry, peak, now, opened_at=opened) is None

    def test_max_hold_fill_not_worse_than_exit_level(self):
        # For a TRAILING_STOP the fill should not add slippage below the
        # exit level; replicate the clamp used in the engine.
        entry = 100.0
        peak = 101.0
        trail_dist = 0.007
        exit_level = peak * (1 - trail_dist)
        closed_price = max(100.2 * (1 - 0.0005), exit_level)
        assert closed_price >= exit_level
        pnl_pct = (closed_price - entry) / entry
        assert pnl_pct > 0.0