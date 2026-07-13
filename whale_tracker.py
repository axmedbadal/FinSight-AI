#!/usr/bin/env python3
"""
Whale & On-Chain Tracker
========================

Monitors large cryptocurrency transactions (whales) and exchange flows.
Detects significant "Smart Money" movements to identify potential
market shifts before they are reflected in price.

Production mode: Uses Binance WS aggTrade stream for whale detection.
If no live feed available, status = "DEGRADED" (no mock data).

Author: FinSight AI
Date: 2026-05-17
"""

import logging
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any
from pathlib import Path

logger = logging.getLogger(__name__)


class WhaleTracker:
    """
    Tracks large wallet movements and exchange inflows/outflows.
    In production, uses live Binance WS data from OnchainDataClient.
    Falls back to DEGRADED status if no live feed available.
    """

    def __init__(self,
                 config: Optional[Dict] = None,
                 data_dir: str = "data"):
        self.config = config or {}
        self.data_dir = Path(data_dir)
        self.logger = logging.getLogger('whale_tracker')
        self.whale_events: List[Dict[str, Any]] = []
        self.thresholds = self.config.get('whale_thresholds', {
            'BTC': 500, 'ETH': 5000, 'USDT': 10000000
        })
        self._status = "DEGRADED"
        self._last_event_time: Optional[datetime] = None
        self._live_feed_connected = False

    def set_live_feed(self, connected: bool):
        """Called by OnchainDataClient when WS connects/disconnects."""
        self._live_feed_connected = connected
        if connected:
            self._status = "LIVE"
        elif not self.whale_events:
            self._status = "DEGRADED"
        else:
            self._status = "STALE"

    def ingest_whale_alert(self, symbol: str, side: str, price: float,
                           quantity: float, usd_value: float, timestamp: datetime):
        """Ingest a real whale alert from OnchainDataClient."""
        event = {
            'symbol': symbol,
            'amount': quantity,
            'amount_usd': usd_value,
            'type': 'exchange_outflow' if side == 'BUY' else 'exchange_inflow',
            'timestamp': timestamp.isoformat(),
            'from_address': '',
            'to_address': '',
            'transaction_hash': '',
        }
        self.whale_events.append(event)
        self.whale_events = self.whale_events[-100:]
        self._last_event_time = timestamp
        self._status = "LIVE"

    def fetch_whale_movements(self, symbols: List[str]) -> List[Dict[str, Any]]:
        """Fetch recent whale movements. Returns empty list if no live feed."""
        if not self._live_feed_connected:
            self.logger.debug("WhaleTracker: no live feed, returning empty")
            return []
        return [e for e in self.whale_events if e['symbol'] in symbols]

    def calculate_smart_money_score(self, symbol: str, lookback_hours: int = 24) -> float:
        """Calculate sentiment score (-1 to 1) from real whale movements."""
        if not self._live_feed_connected:
            return 0.0

        cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
        relevant_events = [
            e for e in self.whale_events
            if e['symbol'] == symbol and datetime.fromisoformat(e['timestamp']).replace(tzinfo=timezone.utc) > cutoff
        ]

        if not relevant_events:
            return 0.0

        score = 0.0
        total_volume = 0.0

        for event in relevant_events:
            weight = event['amount_usd']
            total_volume += weight
            if event['type'] == 'exchange_outflow':
                score += weight * 1.0
            elif event['type'] == 'exchange_inflow':
                score -= weight * 1.2
            elif event['type'] == 'wallet_to_wallet':
                score += weight * 0.2

        if total_volume == 0:
            return 0.0

        normalized_score = score / total_volume
        return max(-1.0, min(1.0, normalized_score))

    def get_summary(self) -> Dict[str, Any]:
        """Return summary of recent whale activity."""
        return {
            'total_events': len(self.whale_events),
            'latest_events': self.whale_events[-5:] if self.whale_events else [],
            'by_symbol': {},
            'status': self._status,
            'last_event': self._last_event_time.isoformat() if self._last_event_time else None,
        }

    def get_status(self) -> Dict[str, Any]:
        """Get feed status for dashboard."""
        return {
            'status': self._status,
            'last_event': self._last_event_time.isoformat() if self._last_event_time else None,
            'total_events': len(self.whale_events),
            'live_feed_connected': self._live_feed_connected,
        }
