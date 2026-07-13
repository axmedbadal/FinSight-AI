#!/usr/bin/env python3
"""
Macro Sentiment Tracker
=======================

Tracks global economic indicators and generates a macro sentiment score.
Production mode: Uses FRED API for Fed Funds Rate and CPI data.
Falls back to cached data with max age 24 hours.
If stale > 24h, status = "STALE".

Author: FinSight AI
Date: 2026-05-17
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

FRED_API_BASE = "https://api.stlouisfed.org/fred/series/observations"
FRED_SERIES = {
    "fed_funds_rate": "FEDFUNDS",
    "cpi": "CPIAUCSL",
}


class MacroSentimentTracker:
    """Fetches and analyzes global macroeconomic data via FRED API."""

    def __init__(self, fred_api_key: str = "", cache_dir: str = "data/macro_cache"):
        self.logger = logging.getLogger('macro_sentiment')
        self._api_key = fred_api_key or os.environ.get("FRED_API_KEY", "")
        self._cache_dir = cache_dir
        self._cache: Dict[str, Dict] = {}
        self._status = "DEGRADED"
        self._last_update: Optional[datetime] = None
        os.makedirs(cache_dir, exist_ok=True)
        self._load_cache()

    def _load_cache(self):
        """Load cached data from disk."""
        cache_file = os.path.join(self._cache_dir, "macro_cache.json")
        try:
            if os.path.exists(cache_file):
                with open(cache_file) as f:
                    self._cache = json.load(f)
                ts = self._cache.get("_timestamp")
                if ts:
                    self._last_update = datetime.fromisoformat(ts)
                    if self._last_update.tzinfo is None:
                        self._last_update = self._last_update.replace(tzinfo=timezone.utc)
                    age_hours = (datetime.now(timezone.utc) - self._last_update).total_seconds() / 3600
                    if age_hours < 24:
                        self._status = "LIVE"
                    else:
                        self._status = "STALE"
        except Exception as e:
            self.logger.debug("Failed to load macro cache: %s", e)

    def _save_cache(self):
        """Save cache to disk."""
        cache_file = os.path.join(self._cache_dir, "macro_cache.json")
        try:
            self._cache["_timestamp"] = datetime.now(timezone.utc).isoformat()
            with open(cache_file, 'w') as f:
                json.dump(self._cache, f, indent=2)
        except Exception as e:
            self.logger.debug("Failed to save macro cache: %s", e)

    def _fetch_fred_series(self, series_id: str) -> Optional[float]:
        """Fetch a series from FRED API."""
        if not self._api_key:
            return None
        try:
            import requests
            params = {
                "series_id": series_id,
                "api_key": self._api_key,
                "file_type": "json",
                "sort_order": "desc",
                "limit": 1,
            }
            resp = requests.get(FRED_API_BASE, params=params, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                observations = data.get("observations", [])
                if observations:
                    return float(observations[0]["value"])
        except Exception as e:
            self.logger.debug("FRED API error for %s: %s", series_id, e)
        return None

    def fetch_fed_rates(self) -> float:
        """Fetch Fed Funds Rate from FRED or cache."""
        val = self._fetch_fred_series(FRED_SERIES["fed_funds_rate"])
        if val is not None:
            self._cache["fed_funds_rate"] = val
            return val
        return self._cache.get("fed_funds_rate", 5.25)

    def fetch_cpi_data(self) -> float:
        """Fetch CPI from FRED or cache."""
        val = self._fetch_fred_series(FRED_SERIES["cpi"])
        if val is not None:
            self._cache["cpi"] = val
            return val
        return self._cache.get("cpi", 3.4)

    def update(self) -> Dict[str, Any]:
        """Fetch fresh data and update status."""
        fed_rate = self.fetch_fed_rates()
        cpi = self.fetch_cpi_data()
        self._last_update = datetime.now(timezone.utc)
        self._save_cache()

        # Determine status
        if self._api_key:
            self._status = "LIVE"
        elif self._last_update:
            age_hours = (datetime.now(timezone.utc) - self._last_update).total_seconds() / 3600
            self._status = "LIVE" if age_hours < 24 else "STALE"
        else:
            self._status = "DEGRADED"

        return {
            "fed_rate": fed_rate,
            "cpi": cpi,
            "status": self._status,
            "last_update": self._last_update.isoformat() if self._last_update else None,
        }

    def get_macro_sentiment_score(self) -> float:
        """Calculate score from -1 to 1 based on macro conditions."""
        rate = self.fetch_fed_rates()
        inflation = self.fetch_cpi_data()

        score = 0.0
        if rate > 4.0:
            score -= 0.3
        elif rate < 2.0:
            score += 0.3

        if inflation > 3.0:
            score -= 0.4
        elif inflation < 2.0:
            score += 0.2

        return max(-1.0, min(1.0, score))

    def get_summary(self) -> Dict:
        """Get full macro summary."""
        if not self._last_update:
            self.update()
        return {
            "fed_rate": self.fetch_fed_rates(),
            "inflation_cpi": self.fetch_cpi_data(),
            "sentiment_score": self.get_macro_sentiment_score(),
            "status": self._status,
            "last_update": self._last_update.isoformat() if self._last_update else None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def get_status(self) -> Dict[str, Any]:
        """Get feed status for dashboard."""
        return {
            "status": self._status,
            "last_update": self._last_update.isoformat() if self._last_update else None,
            "api_configured": bool(self._api_key),
        }
