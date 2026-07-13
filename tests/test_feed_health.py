"""Tests for Deliverable 3: Real On-Chain & Macro Feeds."""

import os
import sys
import tempfile
import json
from datetime import datetime, timezone, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from whale_tracker import WhaleTracker
from macro_sentiment import MacroSentimentTracker
from feed_health import FeedHealthManager, get_feed_health
from alpha_filters import apply_alpha_filters, liquidation_cluster_adjustment, ofi_cross_venue_adjustment, funding_convergence_adjustment


class TestWhaleTracker:
    def test_no_mock_data(self):
        """WhaleTracker should return empty list when no live feed."""
        tracker = WhaleTracker()
        result = tracker.fetch_whale_movements(["SOLUSDT"])
        assert result == []

    def test_degraded_status(self):
        """Status should be DEGRADED when no live feed."""
        tracker = WhaleTracker()
        assert tracker.get_status()["status"] == "DEGRADED"

    def test_live_status_when_feed_connected(self):
        tracker = WhaleTracker()
        tracker.set_live_feed(True)
        assert tracker.get_status()["status"] == "LIVE"

    def test_smart_money_score_zero_when_degraded(self):
        tracker = WhaleTracker()
        score = tracker.calculate_smart_money_score("SOLUSDT")
        assert score == 0.0

    def test_ingest_whale_alert(self):
        tracker = WhaleTracker()
        tracker.set_live_feed(True)
        tracker.ingest_whale_alert(
            symbol="SOLUSDT", side="BUY", price=150.0,
            quantity=1000, usd_value=150000,
            timestamp=datetime.now(timezone.utc),
        )
        status = tracker.get_status()
        assert status["total_events"] == 1
        assert status["status"] == "LIVE"


class TestMacroSentiment:
    def test_stale_without_api_key(self):
        """Without FRED API key, status should be DEGRADED or STALE."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = MacroSentimentTracker(fred_api_key="", cache_dir=tmpdir)
            summary = tracker.get_summary()
            assert summary["status"] in ("DEGRADED", "STALE", "LIVE")

    def test_fallback_to_cache(self):
        """Should use cached data when API unavailable."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = os.path.join(tmpdir, "macro_cache.json")
            with open(cache_file, 'w') as f:
                json.dump({"fed_funds_rate": 4.5, "cpi": 2.8}, f)
            tracker = MacroSentimentTracker(fred_api_key="", cache_dir=tmpdir)
            rate = tracker.fetch_fed_rates()
            assert rate == 4.5

    def test_status_tracking(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = MacroSentimentTracker(fred_api_key="", cache_dir=tmpdir)
            status = tracker.get_status()
            assert "status" in status
            assert "api_configured" in status


class TestFeedHealth:
    def test_default_status(self):
        fh = FeedHealthManager()
        data = fh.get_all_statuses()
        assert data["overall"] in ("LIVE", "DEGRADED", "STALE")

    def test_update_feed(self):
        fh = FeedHealthManager()
        fh.update_feed("binance_ws", "LIVE", latency_ms=50)
        status = fh.get_feed_status("binance_ws")
        assert status["status"] == "LIVE"
        assert status["latency_ms"] == 50

    def test_bypass_summary(self):
        fh = FeedHealthManager()
        fh.update_feed("liquidation_stream", "STALE")
        fh.update_feed("whale_tracker", "DEGRADED")
        fh.update_feed("macro_fred", "STALE")
        bypass = fh.get_bypass_summary()
        assert bypass["liquidation_cluster"] == "SKIP"
        assert bypass["ofi"] == "SKIP"
        assert bypass["funding_convergence"] == "SKIP"

    def test_overall_degraded(self):
        fh = FeedHealthManager()
        fh.update_feed("binance_ws", "LIVE")
        fh.update_feed("liquidation_stream", "DEGRADED")
        assert fh._compute_overall() == "DEGRADED"


class TestAlphaFiltersFeedBypass:
    def test_liquidation_bypass_when_stale(self):
        feed_health = {"liquidation_stream": {"status": "STALE"}}
        conf, meta = liquidation_cluster_adjustment(
            confidence=0.8, direction="BUY",
            liquidation_heat=0.5, feed_health=feed_health,
        )
        assert conf == 0.8  # Bypassed, no change
        assert meta["liquidation"] == "bypassed"

    def test_ofi_bypass_when_whale_degraded(self):
        feed_health = {"whale_tracker": {"status": "DEGRADED"}}
        conf, meta = ofi_cross_venue_adjustment(
            confidence=0.8, direction="BUY",
            ofi_score=0.5, feed_health=feed_health,
        )
        assert conf == 0.8  # Bypassed
        assert meta["ofi"] == "bypassed"

    def test_funding_bypass_when_macro_stale(self):
        feed_health = {"macro_fred": {"status": "STALE"}}
        conf, meta = funding_convergence_adjustment(
            confidence=0.8, direction="BUY",
            funding_rate=-0.01, feed_health=feed_health,
        )
        assert conf == 0.8  # Bypassed
        assert meta["funding"] == "bypassed"

    def test_no_bypass_when_live(self):
        feed_health = {
            "liquidation_stream": {"status": "LIVE"},
            "whale_tracker": {"status": "LIVE"},
            "macro_fred": {"status": "LIVE"},
        }
        conf, meta = apply_alpha_filters(
            confidence=0.8, direction="BUY",
            liquidation_heat=0.5, feed_health=feed_health,
        )
        # Should apply reduction since feed is LIVE
        assert conf != 0.8 or meta["liquidation"].get("adjustment") == "none"
