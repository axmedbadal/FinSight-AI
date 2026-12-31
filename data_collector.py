#!/usr/bin/env python3
"""
Comprehensive Financial Market Data Collector

This module provides functionality to collect financial market data from multiple sources:
- Binance API (cryptocurrency data)
- Yahoo Finance (stocks, ETFs, commodities, indices)
- Alpha Vantage (forex, additional crypto, economic indicators)

Features:
- Async data collection with aiohttp
- Rate limiting and error handling
- Data validation and cleaning
- Comprehensive logging
- Multiple timeframes support
- Retry logic with exponential backoff
"""

import asyncio
import json
import logging
import os
import random
import sys
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import (
    Any,
)

import aiohttp
import pandas as pd

# Configure logging. A fresh clone has no logs/ directory, so create it first.
Path('logs').mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/data_collector.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Thread-safe rate limiter for controlling API call frequency.

    This class implements a token bucket-like algorithm to limit the rate of API calls.
    It tracks call timestamps and enforces rate limits by pausing execution when necessary.

    The rate limiter works by:
    1. Tracking timestamps of all API calls
    2. Removing calls that fall outside the time window
    3. Blocking if the maximum number of calls has been reached within the window

    Example:
        ```python
        limiter = RateLimiter(max_calls=20, time_window=60)  # 20 calls per minute

        async with limiter:
            response = await make_api_call()
        ```

    Args:
        max_calls: Maximum number of API calls allowed within the time window
        time_window: Time window in seconds for rate limiting

    Attributes:
        max_calls (int): Maximum number of calls allowed per time window
        time_window (int): Time window duration in seconds
        calls (List[float]): List of timestamps for recent API calls
    """

    def __init__(self, max_calls: int, time_window: int) -> None:
        """
        Initialize the rate limiter.

        Args:
            max_calls: Maximum number of API calls allowed within the time window
            time_window: Time window duration in seconds

        Example:
            ```python
            # Allow 10 calls per 30 seconds
            limiter = RateLimiter(max_calls=10, time_window=30)
            ```
        """
        self.max_calls: int = max_calls
        self.time_window: int = time_window
        self.calls: list[float] = []

    async def wait(self) -> 'str':
        """
        Wait if necessary to respect rate limits, then reserve a slot.

        Returns a token that should be passed to :meth:`release` on error so
        the failed call does not consume capacity. Successful calls do not
        need to release.

            token = await limiter.wait()
            try:
                response = await client.get(url)
            except Exception:
                limiter.release(token)
                raise
        """
        now: float = time.time()

        # Drop expired entries
        self.calls = [call_time for call_time in self.calls if call_time > now - self.time_window]

        if len(self.calls) >= self.max_calls:
            sleep_time: float = self.time_window - (now - self.calls[0])
            if sleep_time > 0:
                logger.info(f"Rate limit reached ({self.max_calls} calls per {self.time_window}s), "
                          f"sleeping for {sleep_time:.2f} seconds")
                await asyncio.sleep(sleep_time)

        token: str = f"{now}-{len(self.calls)}"
        self.calls.append(now)
        return token

    def release(self, token: 'str') -> None:
        """Release a slot reserved by :meth:`wait`. Call on failure only."""
        if not self.calls:
            return
        # Pop the most recent matching call (FIFO). Tokens are unique per
        # acquisition so we match on the timestamp prefix.
        try:
            ts = float(token.split('-', 1)[0])
        except (ValueError, AttributeError):
            return
        for i in range(len(self.calls) - 1, -1, -1):
            if abs(self.calls[i] - ts) < 0.001:
                self.calls.pop(i)
                return


class DataCollector:
    """
    Comprehensive financial market data collector from multiple sources.

    This class provides a unified interface for collecting financial data from various sources
    including Binance API for cryptocurrency data, Yahoo Finance for stocks and indices,
    and Alpha Vantage for forex and economic indicators.

    Features:
    - Asynchronous data collection with concurrent request handling
    - Rate limiting and retry logic with exponential backoff
    - Data validation and cleaning with pandas
    - Automatic data storage in CSV and JSON formats
    - Comprehensive logging and error handling
    - Support for multiple timeframes and data types

    Example:
        ```python
        async def collect_data():
            collector = DataCollector(max_concurrent_requests=5)

            # Collect crypto data
            crypto_files = await collector.collect_crypto_data(['BTCUSDT'])

            # Collect stock data
            stock_files = await collector.collect_stock_data(['AAPL', 'GOOGL'])

            # Collect forex data
            forex_files = await collector.collect_forex_data(['EUR/USD'])

            # Clean up
            await collector.cleanup()

        asyncio.run(collect_data())
        ```

    Note:
        - Uses aiohttp for efficient async HTTP requests
        - Implements rate limiting (20 requests/minute) and retry logic
        - Saves data to /workspace/data/raw/ with timestamps
        - Includes built-in data validation to handle missing/invalid data

    Attributes:
        max_concurrent_requests: Maximum number of concurrent API requests
        rate_limiter: RateLimiter instance for controlling API call frequency
        base_urls: Dictionary of base URLs for different data sources
        semaphore: asyncio.Semaphore for limiting concurrent requests
        session: aiohttp.ClientSession for HTTP requests
        data_dir: Path to directory for saving collected data
        crypto_symbols: Predefined list of popular cryptocurrency symbols
        forex_pairs: Predefined list of major forex currency pairs
        stock_symbols: Predefined list of popular stock symbols
        index_symbols: Predefined list of major market index symbols
    """

    def __init__(self, max_concurrent_requests: int = 10, data_dir: str | None = None, max_workers: int | None = None, enable_yahoo_finance: bool | None = None, ws_streamer: Any | None = None) -> None:
        """..."""
        # Track consecutive Yahoo Finance 429s globally so we can back off
        self._yahoo_consecutive_failures = 0
        self._yahoo_circuit_open_until = 0.0
        self._ws_streamer = ws_streamer
        # DATA-1/DATA-2: WebSocket lifecycle + REST fallback state. Feed health
        # defaults to DEGRADED in FeedHealthManager until a WS/LIVE or REST
        # outcome explicitly updates it (fail-safe).
        self.ws_rest_fallback_active = False
        self._ws_user_callback: Callable | None = None
        self._last_ws_candle: dict[str, float] = {}
        """
        Initialize the DataCollector with configuration and predefined symbol sets.

        This method sets up the data collector with rate limiting, HTTP session management,
        and predefined symbol lists for different asset classes. It also creates the
        necessary directories for data storage.

        Args:
            max_concurrent_requests: Maximum number of concurrent API requests allowed.
                This controls how many requests can be made simultaneously to avoid
                overwhelming the APIs. Default is 10.

        Raises:
            OSError: If unable to create data directory

        Example:
            ```python
            # Default initialization
            collector = DataCollector()  # Uses 10 concurrent requests

            # Custom concurrent requests limit
            collector = DataCollector(max_concurrent_requests=20)

            # For high-volume collection
            collector = DataCollector(max_concurrent_requests=50)
            ```

        Note:
            - The rate limiter is set to 20 requests per minute globally
            - Data directory is created at /workspace/data/raw/
            - All predefined symbol lists are initialized for convenience

        Time Complexity:
            O(1) for initialization

        Space Complexity:
            O(n) where n is the total number of predefined symbols
        """
        # Handle max_workers parameter (map to max_concurrent_requests if provided)
        if max_workers is not None:
            max_concurrent_requests = max_workers

        self.max_concurrent_requests: int = max_concurrent_requests
        # Global safety net. Kept high enough that normal multi-symbol /
        # multi-timeframe refreshes (7 symbols x 5 TFs = 35 calls) complete
        # within one cycle; per-source buckets below enforce the real limits
        # (Binance weight 1200/min, Alpha Vantage 5/min, Yahoo 5/min, ...).
        self.rate_limiter: RateLimiter = RateLimiter(120, 60)
        # Dedicated Yahoo rate limiter: ~5 req / 60s (more conservative to avoid 429)
        self._yahoo_rate_limiter: RateLimiter = RateLimiter(5, 60)
        # Per-source rate limiters (spec 2.1.B): separate limits per data provider.
        # The global limiter remains as a safety net; source limiters gate each provider.
        self._source_limiters: dict[str, RateLimiter] = {
            'binance': RateLimiter(1200, 60),          # 1200 req/min (weight-based)
            'yahoo': RateLimiter(2000, 3600),          # 2000 req/hour
            'alpha_vantage': RateLimiter(5, 60),       # 5 req/min (free tier)
            'coingecko': RateLimiter(30, 60),          # 30 req/min
        }
        self.base_urls: dict[str, str] = {
            'binance': 'https://api.binance.com/api/v3',
            'binance_futures': 'https://fapi.binance.com/fapi/v1',
            'binance_us': 'https://api.binance.us/api/v3',
            'alpha_vantage': 'https://www.alphavantage.co/query'
        }
        self.semaphore: asyncio.Semaphore = asyncio.Semaphore(max_concurrent_requests)
        self.session: aiohttp.ClientSession | None = None

        # Check config.json for enable_yahoo_finance if not passed
        self.enable_yahoo_finance = True
        if enable_yahoo_finance is not None:
            self.enable_yahoo_finance = enable_yahoo_finance
        else:
            try:
                config_paths = [Path('config.json'), Path('optimized_config.json'), Path('../config.json')]
                for path in config_paths:
                    if path.exists():
                        with open(path, 'r') as f:
                            config_data = json.load(f)
                            if 'enable_yahoo_finance' in config_data:
                                self.enable_yahoo_finance = config_data['enable_yahoo_finance']
                                break
            except Exception as e:
                logger.warning(f"Could not load config to check enable_yahoo_finance: {e}")

        # Initialize Yahoo Finance caches
        self._yahoo_quote_cache: dict[str, dict[str, Any]] = {}
        self._yahoo_history_cache: dict[tuple[str, str, str], pd.DataFrame] = {}

        # Data source health + freshness tracking (spec 2.1.A.5-6)
        self.data_source: str = "unknown"          # "binance" | "yahoo" | "unknown"
        self._last_ohclv_fetch: dict[tuple[str, str], float] = {}  # (symbol, interval) -> epoch
        self._fetch_failures: dict[tuple[str, str], int] = {}
        self._ws_health: dict[str, Any] = {
            "connected": False,
            "reconnect_count": 0,
            "last_event_ts": 0.0,
        }

        # Create data directories
        if data_dir is not None:
            self.data_dir: Path = Path(data_dir) / 'raw'
        else:
            self.data_dir: Path = Path('data/raw')
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # Approved cryptocurrency universe (v5.1 spec: 6 pairs only)
        self.crypto_symbols: list[str] = [
            'SOLUSDT', 'XRPUSDT', 'SUIUSDT', 'DOTUSDT', 'ADAUSDT', 'XLMUSDT'
        ]

        # Major forex currency pairs
        self.forex_pairs: list[str] = [
            'EUR/USD', 'GBP/USD', 'USD/JPY', 'USD/CHF', 'AUD/USD',
            'USD/CAD', 'NZD/USD', 'EUR/GBP', 'EUR/JPY', 'GBP/JPY'
        ]

        # Popular stock symbols (major tech and consumer companies)
        self.stock_symbols: list[str] = [
            'AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA',
            'NVDA', 'META', 'NFLX', 'ADBE', 'CRM'
        ]

        # Major market indices
        self.index_symbols: list[str] = [
            '^GSPC', '^IXIC', '^DJI', '^RUT', '^VIX'
        ]

        logger.info(f"DataCollector initialized with max_concurrent_requests={max_concurrent_requests}, enable_yahoo_finance={self.enable_yahoo_finance}")

    @asynccontextmanager
    async def get_session(self):
        """
        Get or create aiohttp session with connection pooling and proper configuration.

        This method provides a context manager for managing aiohttp ClientSession instances.
        It implements connection pooling for efficient HTTP request handling and includes
        proper timeout and connection limit configuration.

        The session is cached and reused across multiple requests to improve performance
        and reduce connection overhead. The session is not automatically closed to allow
        for reuse in subsequent requests.

        Returns:
            AsyncContextManager yielding a configured aiohttp ClientSession

        Raises:
            RuntimeError: If unable to create session (rare, usually due to system limits)

        Example:
            ```python
            # Using the context manager
            async with collector.get_session() as session:
                async with session.get('https://api.binance.com/api/v3/ticker/price') as response:
                    data = await response.json()
            ```

        Note:
            - Session timeout: 30 seconds total, 10 seconds for connection
            - Connection pool: 100 total connections, 10 per host
            - Session is reused across multiple get_session() calls
            - Clean up manually using close_session() when done

        Time Complexity:
            O(1) for session retrieval, O(n) for initial session creation where n is connection setup

        Space Complexity:
            O(1) for session storage
        """
        # Create session if it doesn't exist or has been closed
        if self.session is None or self.session.closed:
            timeout: aiohttp.ClientTimeout = aiohttp.ClientTimeout(total=30, connect=10)
            connector: aiohttp.TCPConnector = aiohttp.TCPConnector(
                limit=100,    # Total connection pool size
                limit_per_host=10  # Connections per host
            )
            self.session = aiohttp.ClientSession(timeout=timeout, connector=connector)

        try:
            # Yield the session for use within context
            yield self.session
        finally:
            # Session is not closed to allow reuse across multiple calls
            # Call close_session() manually when cleanup is needed
            pass

    async def close_session(self) -> None:
        """
        Close the aiohttp session and clean up connection resources.

        This method properly closes the HTTP session to release connection resources
        and prevent memory leaks. It should be called when the DataCollector is no longer
        needed or during cleanup operations.

        The method is safe to call multiple times - it will only close the session once
        and ignore subsequent calls if the session is already closed.

        Note:
            After calling this method, subsequent requests will automatically create
            a new session when get_session() is called again.

        Example:
            ```python
            # After collecting data
            await collector.close_session()
            ```

        Time Complexity:
            O(1) for session closure check and cleanup

        Space Complexity:
            O(1) for session state management

        See Also:
            get_session: For creating and managing the session lifecycle
        """
        if self.session and not self.session.closed:
            await self.session.close()
            logger.info("HTTP session closed and resources released")

    @staticmethod
    def _source_for_url(url: str) -> str:
        """Return the data-source key for a URL (binance/yahoo/alpha_vantage/coingecko)."""
        if 'binance.com' in url:
            return 'binance'
        if 'yahoo.com' in url or 'yfinance' in url:
            return 'yahoo'
        if 'alphavantage.co' in url:
            return 'alpha_vantage'
        if 'coingecko.com' in url or 'api.coingecko' in url:
            return 'coingecko'
        return 'binance'

    async def check_data_source_health(self, timeout: float = 5.0) -> str:
        """Probe Binance REST ping and set the active data source flag.

        If Binance /api/v3/ping responds within ``timeout`` seconds, mark
        ``self.data_source = "binance"`` and disable the Yahoo fallback
        preference. Otherwise mark ``"yahoo"`` so callers route through
        Yahoo. Logs the decision at WARNING level when falling back.
        """
        import socket as _socket

        logger.info("Checking data source health: probing Binance /api/v3/ping")
        try:
            sock = _socket.create_connection(('api.binance.com', 443), timeout=timeout)
            sock.close()
        except OSError as e:
            logger.warning(f"Binance ping failed ({e!s}); falling back to Yahoo Finance")
            self.data_source = "yahoo"
            return self.data_source
        try:
            async with (
                self.get_session() as session,
                session.get(
                    f"{self.base_urls['binance']}/ping", timeout=aiohttp.ClientTimeout(total=timeout)
                ) as resp,
            ):
                    if resp.status == 200:
                        logger.info("Binance REST ping OK — using Binance as primary data source")
                        self.data_source = "binance"
                        return self.data_source
                    logger.warning(f"Binance ping HTTP {resp.status}; falling back to Yahoo Finance")
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            logger.warning(f"Binance ping error ({e!s}); falling back to Yahoo Finance")
        self.data_source = "yahoo"
        return self.data_source

    def record_fetch(self, symbol: str, interval: str) -> None:
        """Record the timestamp of a successful OHLCV fetch for a symbol/interval."""
        self._last_ohclv_fetch[(symbol, interval)] = time.time()
        self._fetch_failures[(symbol, interval)] = 0

    def record_fetch_failure(self, symbol: str, interval: str) -> int:
        """Record a failed fetch and return the consecutive failure count."""
        key = (symbol, interval)
        self._fetch_failures[key] = self._fetch_failures.get(key, 0) + 1
        return self._fetch_failures[key]

    def is_symbol_stale(self, symbol: str, interval: str,
                        max_age_seconds: int = 300) -> bool:
        """True if the most recent successful fetch for symbol/interval is
        older than ``max_age_seconds`` (spec 2.1.A.6: 5-minute freshness)."""
        last = self._last_ohclv_fetch.get((symbol, interval))
        if last is None:
            return True
        return (time.time() - last) > max_age_seconds

    def freshness_report(self, symbols: list[str],
                         intervals: list[str] | None = None) -> dict[str, Any]:
        """Return per-symbol freshness info for the System Health view."""
        if intervals is None:
            intervals = ['5m', '15m', '1h', '4h', '1d']
        report: dict[str, Any] = {}
        for symbol in symbols:
            entries = {}
            for interval in intervals:
                last = self._last_ohclv_fetch.get((symbol, interval))
                entries[interval] = {
                    'last_fetch_ts': last,
                    'stale': self.is_symbol_stale(symbol, interval),
                    'failures': self._fetch_failures.get((symbol, interval), 0),
                }
            report[symbol] = entries
        return report

    def _yahoo_circuit_open(self) -> bool:
        """Return True if the Yahoo Finance circuit breaker is currently open
        (i.e. we recently received several 429s and should stop hammering)."""
        import time as _t
        return _t.time() < self._yahoo_circuit_open_until

    def _yahoo_trip_circuit(self, seconds: float = 60.0) -> None:
        """Open the Yahoo Finance circuit breaker for `seconds`."""
        import time as _t
        self._yahoo_consecutive_failures += 1
        # 3 consecutive failures -> back off for 60s, 5+ -> 180s
        if self._yahoo_consecutive_failures >= 5:
            self._yahoo_circuit_open_until = _t.time() + 180.0
        elif self._yahoo_consecutive_failures >= 3:
            self._yahoo_circuit_open_until = _t.time() + 60.0
        else:
            self._yahoo_circuit_open_until = _t.time() + 15.0

    def _yahoo_reset_circuit(self) -> None:
        self._yahoo_consecutive_failures = 0
        self._yahoo_circuit_open_until = 0.0

    def _release_tokens(self, token, yahoo_token) -> None:
        """Best-effort release of rate-limit tokens after a failure."""
        try:
            if token is not None:
                self.rate_limiter.release(token)
        except Exception as e:
            logger.debug(f"Failed to release primary rate-limit token: {e}")
        try:
            if yahoo_token is not None:
                self._yahoo_rate_limiter.release(yahoo_token)
        except Exception as e:
            logger.debug(f"Failed to release yahoo rate-limit token: {e}")

    async def make_request(self, url: str, params: dict[str, Any] | None = None,
                          retry_count: int = 3) -> dict[str, Any] | None:
        """
        Make HTTP request with comprehensive retry logic and error handling.

        This method implements robust HTTP request handling with:
        - Rate limiting via RateLimiter
        - Exponential backoff retry logic
        - Proper error handling for various HTTP status codes
        - Timeout handling for slow connections
        - Detailed logging for debugging and monitoring

        The retry logic uses exponential backoff with jitter to avoid overwhelming
        APIs and improve chances of success. For rate limit errors (429), the
        wait time increases more aggressively.

        Args:
            url: The complete URL to make the request to. Should be a fully qualified URL.
            params: Optional query parameters to include in the request. Dictionary
                of key-value pairs that will be URL-encoded.
            retry_count: Number of retry attempts for failed requests. Should be
                a positive integer. Default is 3.

        Returns:
            Optional[Dict[str, Any]]: Parsed JSON response data as a dictionary if successful,
            None if all retry attempts failed. The specific structure depends on the API endpoint.

        Raises:
            aiohttp.ClientError: For network-related errors (handled internally, not raised)
            ValueError: If retry_count is negative (validated before processing)

        Example:
            ```python
            # Basic request
            data = await collector.make_request(
                'https://api.binance.com/api/v3/ticker/price',
                {'symbol': 'BTCUSDT'}
            )

            # Request with custom retry count
            data = await collector.make_request(
                'https://api.example.com/data',
                params={'key': 'value'},
                retry_count=5
            )

            if data:
                print(f"Received data: {data}")
            else:
                print("All requests failed")
            ```

        Note:
            - Uses the global rate limiter (20 requests/minute)
            - For 429 status (rate limit), waits longer between retries
            - For other errors, uses exponential backoff: 1s, 2s, 4s, etc.
            - Logs detailed information for debugging and monitoring
            - Adds random jitter to retry delays to prevent thundering herd

        Time Complexity:
            O(retry_count * (request_time + retry_delay))
            Where retry_delay increases exponentially with each attempt

        Space Complexity:
            O(1) for request handling, O(response_size) for returned data

        See Also:
            RateLimiter.wait: For rate limiting mechanism
            get_session: For HTTP session management
        """
        # Input validation
        if retry_count < 0:
            raise ValueError(f"retry_count must be non-negative, got {retry_count}")

        # Initialize default parameters
        if params is None:
            params = {}

        is_yahoo = 'yahoo.com' in url or 'yfinance' in url
        for attempt in range(retry_count):
            token = None
            yahoo_token = None
            source_token = None
            try:
                # Check the circuit breaker before consuming any rate-limit
                # tokens; a skipped request must not leak limiter capacity.
                if is_yahoo and self._yahoo_circuit_open():
                    logger.warning(f"Yahoo Finance circuit breaker open, skipping request to {url}")
                    return None
                # Wait for rate limit if necessary
                token = await self.rate_limiter.wait()
                # Per-source token bucket (spec 2.1.B): Binance 1200/min,
                # Yahoo 2000/h, Alpha Vantage 5/min, CoinGecko 30/min.
                source = self._source_for_url(url)
                source_limiter = self._source_limiters.get(source)
                if source_limiter is not None and source_limiter is not self.rate_limiter:
                    source_token = await source_limiter.wait()
                if is_yahoo:
                    # Use dedicated, more conservative Yahoo rate limiter
                    yahoo_token = await self._yahoo_rate_limiter.wait()

                # Browser-like headers to avoid 429 from Yahoo Finance and other APIs
                # Rotating UA strings make the request look less like a bot.
                _user_agents = [
                    ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                     'AppleWebKit/537.36 (KHTML, like Gecko) '
                     'Chrome/124.0.0.0 Safari/537.36'),
                    ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                     'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'),
                    ('Mozilla/5.0 (X11; Linux x86_64) '
                     'AppleWebKit/537.36 (KHTML, like Gecko) '
                     'Chrome/125.0.0.0 Safari/537.36'),
                ]
                _ua = _user_agents[attempt % len(_user_agents)]
                _browser_headers = {
                    'User-Agent': _ua,
                    'Accept': 'application/json, text/plain, */*',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Cache-Control': 'no-cache',
                    'Pragma': 'no-cache',
                    'Sec-Ch-Ua': '"Chromium";v="124", "Not-A.Brand";v="99"',
                    'Sec-Ch-Ua-Mobile': '?0',
                    'Sec-Ch-Ua-Platform': '"Windows"',
                    'Sec-Fetch-Dest': 'empty',
                    'Sec-Fetch-Mode': 'cors',
                    'Sec-Fetch-Site': 'same-site',
                    'Referer': 'https://finance.yahoo.com/',
                }
                async with (
                    self.get_session() as session,
                    session.get(url, params=params, headers=_browser_headers) as response,
                ):
                        if response.status == 200:
                            # Successful request - parse and return JSON data
                            data = await response.json()
                            logger.debug(f"Successful request to {url} (attempt {attempt + 1})")
                            if is_yahoo:
                                self._yahoo_reset_circuit()
                            return data

                        # Non-2xx response: release the slot so we don't burn
                        # capacity on requests the server never accepted.
                        self.rate_limiter.release(token)
                        if source_token is not None:
                            source_limiter.release(source_token)
                        if yahoo_token is not None:
                            self._yahoo_rate_limiter.release(yahoo_token)
                        token = None
                        yahoo_token = None
                        source_token = None

                        if response.status == 429:
                            # Rate limit exceeded - wait longer before retry
                            # Use exponential backoff with additional buffer time
                            if is_yahoo:
                                self._yahoo_trip_circuit()
                                wait_time = (3 ** attempt) + random.uniform(2, 5)
                            else:
                                wait_time = (2 ** attempt) + random.uniform(0, 1)
                            logger.warning(f"Rate limit exceeded (HTTP 429) for {url}, "
                                         f"waiting {wait_time:.2f}s before retry {attempt + 1}/{retry_count}")
                            await asyncio.sleep(wait_time)
                            continue

                        elif 500 <= response.status < 600:
                            # Server error - retry with exponential backoff
                            wait_time = 2 ** attempt + random.uniform(0, 1)
                            logger.warning(f"Server error {response.status} for {url}, "
                                         f"waiting {wait_time:.2f}s before retry {attempt + 1}/{retry_count}")
                            await asyncio.sleep(wait_time)
                            continue

                        else:
                            # Client error (4xx) - don't retry except for rate limits
                            logger.warning(f"HTTP {response.status} for {url} on attempt {attempt + 1}")
                            if attempt < retry_count - 1 and response.status not in [400, 401, 403]:
                                # For some 4xx errors, still attempt retry with exponential backoff
                                wait_time = 2 ** attempt
                                await asyncio.sleep(wait_time)
                            continue

            except asyncio.TimeoutError:
                # Network timeout - retry with exponential backoff
                self._release_tokens(token, yahoo_token)
                if source_token is not None:
                    source_limiter.release(source_token)
                token = yahoo_token = None
                source_token = None
                logger.warning(f"Timeout error on attempt {attempt + 1}/{retry_count} for {url}")
                if attempt < retry_count - 1:
                    wait_time = 2 ** attempt + random.uniform(0, 1)
                    await asyncio.sleep(wait_time)
                continue

            except aiohttp.ClientError as e:
                # Network-related errors (connection refused, DNS failure, etc.)
                self._release_tokens(token, yahoo_token)
                if source_token is not None:
                    source_limiter.release(source_token)
                token = yahoo_token = None
                source_token = None
                logger.error(f"Network error on attempt {attempt + 1}/{retry_count} for {url}: {e!s}")
                if attempt < retry_count - 1:
                    wait_time = 2 ** attempt + random.uniform(0, 1)
                    await asyncio.sleep(wait_time)
                continue

            except Exception as e:
                # Unexpected errors (JSON parsing, etc.)
                self._release_tokens(token, yahoo_token)
                if source_token is not None:
                    source_limiter.release(source_token)
                token = yahoo_token = None
                source_token = None
                logger.error(f"Unexpected error on attempt {attempt + 1}/{retry_count} for {url}: {e!s}")
                if attempt < retry_count - 1:
                    wait_time = 2 ** attempt + random.uniform(0, 1)
                    await asyncio.sleep(wait_time)
                continue

        # All retry attempts exhausted
        logger.error(f"All {retry_count} retry attempts failed for {url}")
        return None

    async def fetch_binance_klines(self, symbol: str, interval: str = '1h',
                                   limit: int = 500) -> pd.DataFrame | None:
        """
        Fetch OHLCV candlestick data from Binance API.

        This method retrieves historical candlestick data from Binance's public API.
        The data includes Open, High, Low, Close prices and Volume for each time period.

        Args:
            symbol: Trading pair symbol in Binance format (e.g., 'BTCUSDT', 'ETHUSDT').
                The symbol must be a valid trading pair on Binance exchange.
            interval: Time interval for candlesticks. Supported intervals:
                - '1m', '3m', '5m', '15m', '30m': Minute intervals
                - '1h', '2h', '4h', '6h', '8h', '12h': Hour intervals
                - '1d', '3d': Day intervals
                - '1w': Week interval
                - '1M': Month interval
                Default is '1h'.
            limit: Number of candles to fetch (max 1000 for most intervals).
                Default is 500. Be mindful of rate limits when fetching large amounts.

        Returns:
            Optional[pd.DataFrame]: DataFrame with columns ['timestamp', 'open', 'high', 'low', 'close', 'volume']
                indexed by timestamp, or None if the request failed after retries.

        Raises:
            ValueError: If symbol format is invalid or parameters are out of range

        Example:
            ```python
            # Fetch 1-hour candles for Bitcoin
            df = await collector.fetch_binance_klines('BTCUSDT', '1h', limit=100)
            if df is not None:
                print(f"Fetched {len(df)} candles for BTCUSDT")
                print(df.head())

            # Fetch daily candles for Ethereum
            eth_df = await collector.fetch_binance_klines('ETHUSDT', '1d', limit=30)
            ```

        Note:
            - Uses Binance's public API (no API key required)
            - Data is automatically cleaned and validated
            - Numeric values are converted to float with error handling
            - Returns most recent data first
            - Respects global rate limiting (20 requests/minute)

        Time Complexity:
            O(n) where n is the number of candles requested

        Space Complexity:
            O(n) for storing the returned DataFrame

        See Also:
            make_request: For underlying HTTP request logic
            validate_data: For data cleaning and validation
        """
        try:
            params = {
                'symbol': symbol,
                'interval': interval,
                'limit': limit
            }

            data = await self.make_request(f"{self.base_urls['binance']}/klines", params)

            if not data:
                logger.error(f"Failed to fetch klines for {symbol}")
                return None

            # Convert to DataFrame
            df = pd.DataFrame(data, columns=[
                'timestamp', 'open', 'high', 'low', 'close', 'volume',
                'close_time', 'quote_asset_volume', 'number_of_trades',
                'taker_buy_base_asset_volume', 'taker_buy_quote_asset_volume', 'ignore'
            ])

            # Clean and format data
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            numeric_columns = ['open', 'high', 'low', 'close', 'volume']
            for col in numeric_columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

            df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume']].copy()
            df.set_index('timestamp', inplace=True)

            self.record_fetch(symbol, interval)
            logger.info(f"Successfully fetched {len(df)} klines for {symbol}")
            return df

        except aiohttp.ClientError as e:
            logger.error(f"Network error fetching Binance klines for {symbol}: {e!s}")
            return None
        except Exception as e:
            logger.critical(f"Unexpected critical error fetching Binance klines for {symbol}: {e!s}")
            return None

    async def fetch_binance_ticker(self, symbol: str) -> dict | None:
        """
        Fetch current price from Binance

        Args:
            symbol: Trading pair symbol

        Returns:
            Dictionary with price data or None if failed
        """
        try:
            data = await self.make_request(f"{self.base_urls['binance']}/ticker/price", {'symbol': symbol})

            if data:
                logger.info(f"Successfully fetched ticker for {symbol}: {data['price']}")
                return data
            else:
                logger.error(f"Failed to fetch ticker for {symbol}")
                return None

        except aiohttp.ClientError as e:
            logger.error(f"Network error fetching Binance ticker for {symbol}: {e!s}")
            return None
        except Exception as e:
            logger.critical(f"Unexpected critical error fetching Binance ticker for {symbol}: {e!s}")
            return None

    async def fetch_binance_funding_rate(self, symbol: str, limit: int = 100) -> pd.DataFrame | None:
        """Fetch historical funding rate from Binance Futures API."""
        try:
            data = await self.make_request(
                f"{self.base_urls['binance_futures']}/fundingRate",
                {'symbol': symbol, 'limit': limit}
            )
            if not data:
                logger.error(f"Failed to fetch funding rate for {symbol}")
                return None
            df = pd.DataFrame(data)
            df['fundingTime'] = pd.to_datetime(df['fundingTime'], unit='ms')
            df['fundingRate'] = pd.to_numeric(df['fundingRate'], errors='coerce')
            df = df[['fundingTime', 'fundingRate']].copy()
            df.set_index('fundingTime', inplace=True)
            logger.info(f"Fetched {len(df)} funding rate records for {symbol}")
            return df
        except aiohttp.ClientError as e:
            logger.error(f"Network error fetching funding rate for {symbol}: {e!s}")
            return None
        except Exception as e:
            logger.error(f"Error fetching funding rate for {symbol}: {e!s}")
            return None

    async def fetch_binance_open_interest(self, symbol: str) -> dict | None:
        """Fetch current open interest from Binance Futures API."""
        try:
            data = await self.make_request(
                f"{self.base_urls['binance_futures']}/openInterest",
                {'symbol': symbol}
            )
            if data:
                data['openInterest'] = float(data.get('openInterest', 0))
                logger.info(f"Fetched open interest for {symbol}: {data['openInterest']}")
                return data
            logger.error(f"Failed to fetch open interest for {symbol}")
            return None
        except aiohttp.ClientError as e:
            logger.error(f"Network error fetching open interest for {symbol}: {e!s}")
            return None
        except Exception as e:
            logger.error(f"Error fetching open interest for {symbol}: {e!s}")
            return None

    async def fetch_yahoo_quote(self, symbols: list[str]) -> pd.DataFrame | None:
        """
        Fetch quotes from Yahoo Finance

        Args:
            symbols: List of symbols to fetch

        Returns:
            DataFrame with quote data or None if failed
        """
        # Helper to return cached quotes if available
        def get_cached_quotes():
            cached_rows = []
            for sym in symbols:
                if sym in self._yahoo_quote_cache:
                    cached_rows.append(self._yahoo_quote_cache[sym])
            if cached_rows:
                logger.info(f"Using cached Yahoo quotes for {symbols}")
                df_cache = pd.DataFrame(cached_rows)
                # Ensure all requested columns exist
                columns = ['symbol', 'regularMarketPrice', 'regularMarketChange',
                          'regularMarketChangePercent', 'regularMarketVolume',
                          'marketCap', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'currency']
                available_columns = [col for col in columns if col in df_cache.columns]
                return df_cache[available_columns].copy()
            return None

        # Check if Yahoo Finance is disabled
        if not self.enable_yahoo_finance:
            logger.info("Yahoo Finance is disabled. Checking cache...")
            return get_cached_quotes()

        try:
            symbols_str = ','.join(symbols)
            params = {
                'symbols': symbols_str,
                'region': 'US'
            }

            data = await self.make_request('https://query1.finance.yahoo.com/v7/finance/quote', params)

            if not data or 'quoteResponse' not in data or 'result' not in data['quoteResponse']:
                logger.warning("Failed to fetch Yahoo quotes from API, falling back to cache")
                return get_cached_quotes()

            quotes = data['quoteResponse']['result']

            if not quotes:
                logger.warning("No quote data returned from Yahoo Finance API, falling back to cache")
                return get_cached_quotes()

            # Convert to DataFrame
            df = pd.DataFrame(quotes)

            # Select relevant columns
            columns = ['symbol', 'regularMarketPrice', 'regularMarketChange',
                      'regularMarketChangePercent', 'regularMarketVolume',
                      'marketCap', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'currency']

            # Filter columns that exist
            available_columns = [col for col in columns if col in df.columns]
            df = df[available_columns].copy()

            # Update cache
            if 'symbol' in df.columns:
                for idx, row in df.iterrows():
                    sym = row['symbol']
                    self._yahoo_quote_cache[sym] = row.to_dict()

            logger.info(f"Successfully fetched {len(df)} Yahoo quotes")
            return df

        except Exception as e:
            logger.error(f"Error fetching Yahoo quotes: {e!s}, falling back to cache")
            return get_cached_quotes()

    async def fetch_yahoo_history(self, symbol: str, period: str = '1y',
                                 interval: str = '1d') -> pd.DataFrame | None:
        """
        Fetch comprehensive historical market data from Yahoo Finance API.

        Args:
            symbol: Market symbol to fetch data for
            period: Historical period to fetch ('1d','5d','1mo','3mo','6mo','1y','2y','5y','10y','ytd','max')
            interval: Data frequency/interval ('1m','2m','5m','15m','30m','60m','90m','1h','1d','5d','1wk','1mo','3mo')

        Returns:
            Optional[pd.DataFrame]: OHLCV DataFrame indexed by timestamp, or None on failure.
        """
        cache_key = (symbol, period, interval)

        # If Yahoo circuit breaker is open, return cache or local CSV immediately
        if self._yahoo_circuit_open():
            cached = self._yahoo_history_cache.get(cache_key)
            if cached is not None:
                logger.info(f"Yahoo circuit open, returning cached data for {symbol}")
                return cached.copy()
            csv_data = self._load_latest_local_csv(symbol, interval)
            if csv_data is not None and not csv_data.empty:
                logger.info(f"Yahoo circuit open, returning local CSV for {symbol}")
                return csv_data
            logger.warning(f"Yahoo circuit open and no cached data for {symbol}, returning None")
            return None

        # Helper to return cached history
        def get_cached_history():
            if cache_key in self._yahoo_history_cache:
                logger.info(f"Using cached Yahoo history for {symbol} ({period}, {interval})")
                return self._yahoo_history_cache[cache_key].copy()
            return None

        # Check if Yahoo Finance is disabled
        if not self.enable_yahoo_finance:
            logger.info(f"Yahoo Finance is disabled. Checking cache for {symbol}...")
            return get_cached_history()

        try:
            # Calculate period based on period string
            now = datetime.now()
            if period == '1d':
                start = now - timedelta(days=1)
            elif period == '5d':
                start = now - timedelta(days=5)
            elif period == '1mo':
                start = now - timedelta(days=30)
            elif period == '3mo':
                start = now - timedelta(days=90)
            elif period == '6mo':
                start = now - timedelta(days=180)
            elif period == '1y':
                start = now - timedelta(days=365)
            elif period == '2y':
                start = now - timedelta(days=730)
            elif period == '5y':
                start = now - timedelta(days=1825)
            else:
                start = now - timedelta(days=365)

            start_timestamp = int(start.timestamp())
            end_timestamp = int(now.timestamp())

            params = {
                'period1': start_timestamp,
                'period2': end_timestamp,
                'interval': interval,
                'includePrePost': 'true',
                'events': 'div%2Csplit'
            }

            data = await self.make_request(
                f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}',
                params
            )

            if not data or 'chart' not in data or 'result' not in data['chart']:
                logger.warning(f"Failed to fetch Yahoo history for {symbol} from API, falling back to cache")
                return get_cached_history()

            result = data['chart']['result']
            if not result:
                logger.warning(f"No historical data returned for {symbol} from API, falling back to cache")
                return get_cached_history()

            result = result[0]  # Take first result
            timestamps = result.get('timestamp', [])

            if not timestamps:
                logger.warning(f"No timestamps found for {symbol} from API, falling back to cache")
                return get_cached_history()
                return get_cached_history()

            quotes = result.get('indicators', {}).get('quote', [{}])[0]

            # Build DataFrame
            df = pd.DataFrame({
                'timestamp': pd.to_datetime(timestamps, unit='s'),
                'open': pd.Series(quotes.get('open')),
                'high': pd.Series(quotes.get('high')),
                'low': pd.Series(quotes.get('low')),
                'close': pd.Series(quotes.get('close')),
                'volume': pd.Series(quotes.get('volume'))
            })

            # Clean data
            df.set_index('timestamp', inplace=True)
            df = df.dropna(subset=['open', 'high', 'low', 'close'])

            # Update cache
            if not df.empty:
                self._yahoo_history_cache[cache_key] = df.copy()

            logger.info(f"Successfully fetched {len(df)} historical records for {symbol}")
            return df

        except Exception as e:
            logger.error(f"Error fetching Yahoo history for {symbol}: {e!s}, falling back to cache")
            return get_cached_history()

    async def fetch_alpha_vantage_forex(self, from_symbol: str, to_symbol: str,
                                       interval: str = '60min') -> pd.DataFrame | None:
        """
        Fetch foreign exchange (forex) rate data from Alpha Vantage API.

        This method retrieves historical forex exchange rate data between two currencies.
        Alpha Vantage provides comprehensive forex data with support for multiple timeframes.

        Args:
            from_symbol: Base currency ISO code (3-letter):
                Major currencies: 'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'AUD', 'CAD', 'NZD'
                Exotic currencies: 'CNY', 'INR', 'BRL', 'MXN', 'ZAR', etc.
                Must be a valid ISO 4217 currency code.
            to_symbol: Quote currency ISO code (3-letter):
                Same format as from_symbol. Represents the currency to convert to.
                Examples: 'USD', 'EUR', 'GBP', 'JPY', etc.
            interval: Data frequency:
                - '1min': 1-minute intervals (real-time during market hours)
                - '5min': 5-minute intervals
                - '15min': 15-minute intervals
                - '30min': 30-minute intervals
                - '60min': 1-hour intervals
                - 'daily': Daily intervals (business days only)
                Default is '60min'.

        Returns:
            Optional[pd.DataFrame]: DataFrame with columns ['timestamp', 'open', 'high', 'low', 'close']
                indexed by timestamp. Returns None if the request fails after retries.

        Raises:
            ValueError: If currency symbols are invalid or interval is not supported

        Example:
            ```python
            # Fetch EUR/USD exchange rate (1-hour intervals)
            eur_usd = await collector.fetch_alpha_vantage_forex('EUR', 'USD', '60min')

            # Fetch GBP/JPY daily rates
            gbp_jpy = await collector.fetch_alpha_vantage_forex('GBP', 'JPY', 'daily')

            # Fetch USD/CAD 5-minute data
            usd_cad = await collector.fetch_alpha_vantage_forex('USD', 'CAD', '5min')

            if eur_usd is not None:
                print(f"EUR/USD current rate: {eur_usd['close'].iloc[-1]}")
                # Calculate volatility
                volatility = eur_usd['close'].pct_change().std() * np.sqrt(252)
            ```

        Note:
            - Requires Alpha Vantage API key (should be set in environment)
            - Forex market is open 24/5 (Monday 00:00 to Friday 24:00 UTC)
            - Intraday data includes bid/ask spread information
            - Daily data represents the daily close rates
            - Rate limits: 5 requests per minute (free tier)
            - Data is automatically sorted chronologically

        Time Complexity:
            O(n) where n is the number of forex data points

        Space Complexity:
            O(n) for storing the returned DataFrame

        See Also:
            fetch_alpha_vantage_crypto: For cryptocurrency data
            fetch_alpha_vantage_indicators: For economic indicators
        """
        try:
            function = 'FX_INTRADAY' if interval != 'daily' else 'FX_DAILY'
            params = {
                'function': function,
                'from_symbol': from_symbol,
                'to_symbol': to_symbol,
                'interval': interval if interval != 'daily' else None,
                'outputsize': 'compact'
            }

            # Remove None values
            params = {k: v for k, v in params.items() if v is not None}

            data = await self.make_request(self.base_urls['alpha_vantage'], params)

            if not data:
                logger.error(f"Failed to fetch Alpha Vantage forex data for {from_symbol}/{to_symbol}")
                return None

            # Parse data based on function
            if function == 'FX_INTRADAY':
                key = f'Time Series FX ({interval})'
            else:
                key = 'Time Series FX (Daily)'

            if key not in data:
                logger.error("No time series data found in Alpha Vantage response")
                return None

            time_series = data[key]

            # Convert to DataFrame
            df_data = []
            for timestamp, values in time_series.items():
                df_data.append({
                    'timestamp': pd.to_datetime(timestamp),
                    'open': float(values['1. open']),
                    'high': float(values['2. high']),
                    'low': float(values['3. low']),
                    'close': float(values['4. close'])
                })

            df = pd.DataFrame(df_data)
            df.set_index('timestamp', inplace=True)
            df.sort_index(inplace=True)

            logger.info(f"Successfully fetched {len(df)} forex records for {from_symbol}/{to_symbol}")
            return df

        except Exception as e:
            logger.error(f"Error fetching Alpha Vantage forex data for {from_symbol}/{to_symbol}: {e!s}")
            return None

    async def fetch_alpha_vantage_crypto(self, symbol: str, market: str = 'USD',
                                        interval: str = '60min') -> pd.DataFrame | None:
        """
        Fetch cryptocurrency data from Alpha Vantage

        Args:
            symbol: Cryptocurrency symbol (e.g., 'BTC')
            market: Market currency (e.g., 'USD')
            interval: Time interval ('1min', '5min', '15min', '30min', '60min', 'daily')

        Returns:
            DataFrame with crypto data or None if failed
        """
        try:
            function = 'CRYPTO_INTRADAY' if interval != 'daily' else 'DIGITAL_CURRENCY_DAILY'
            params = {
                'function': function,
                'symbol': symbol,
                'market': market,
                'interval': interval if interval != 'daily' else None,
                'outputsize': 'compact'
            }

            # Remove None values
            params = {k: v for k, v in params.items() if v is not None}

            data = await self.make_request(self.base_urls['alpha_vantage'], params)

            if not data:
                logger.error(f"Failed to fetch Alpha Vantage crypto data for {symbol}")
                return None

            # Parse data based on function
            if function == 'CRYPTO_INTRADAY':
                key = f'Time Series Crypto ({interval})'
                if key not in data:
                    logger.error("No intraday crypto data found in Alpha Vantage response")
                    return None

                time_series = data[key]

                # Convert to DataFrame
                df_data = []
                for timestamp, values in time_series.items():
                    df_data.append({
                        'timestamp': pd.to_datetime(timestamp),
                        'open': float(values['1a. open (USD)']),
                        'high': float(values['2a. high (USD)']),
                        'low': float(values['3a. low (USD)']),
                        'close': float(values['4a. close (USD)']),
                        'volume': float(values['5. volume'])
                    })
            else:
                key = 'Time Series (Digital Currency Daily)'
                if key not in data:
                    logger.error("No daily crypto data found in Alpha Vantage response")
                    return None

                time_series = data[key]

                # Convert to DataFrame
                df_data = []
                for date_str, values in time_series.items():
                    df_data.append({
                        'timestamp': pd.to_datetime(date_str),
                        'open': float(values[f'1a. open ({market})']),
                        'high': float(values[f'2a. high ({market})']),
                        'low': float(values[f'3a. low ({market})']),
                        'close': float(values[f'4a. close ({market})']),
                        'volume': float(values['5. volume'])
                    })

            df = pd.DataFrame(df_data)
            df.set_index('timestamp', inplace=True)
            df.sort_index(inplace=True)

            logger.info(f"Successfully fetched {len(df)} crypto records for {symbol}")
            return df

        except Exception as e:
            logger.error(f"Error fetching Alpha Vantage crypto data for {symbol}: {e!s}")
            return None

    async def fetch_alpha_vantage_indicators(self, indicator: str, **params) -> dict | None:
        """
        Fetch economic indicators from Alpha Vantage

        Args:
            indicator: Indicator function (e.g., 'WTI', 'REAL_GDP', 'INFLATION')
            **params: Additional parameters for the indicator

        Returns:
            Dictionary with indicator data or None if failed
        """
        try:
            indicator_params = {'function': indicator, **params}

            data = await self.make_request(self.base_urls['alpha_vantage'], indicator_params)

            if not data:
                logger.error(f"Failed to fetch Alpha Vantage indicator: {indicator}")
                return None

            logger.info(f"Successfully fetched Alpha Vantage indicator: {indicator}")
            return data

        except Exception as e:
            logger.error(f"Error fetching Alpha Vantage indicator {indicator}: {e!s}")
            return None

    def _load_latest_local_csv(self, symbol: str, interval: str) -> pd.DataFrame | None:
        """Load the most recent local CSV for `symbol` matching the timeframe.

        Used as a graceful offline fallback when Yahoo Finance is rate-limited
        or unreachable. Returns None if no matching file is found.
        """
        try:
            import glob
            base = symbol.split('-')[0].upper()
            patterns = [
                f"{self.data_dir}/*{base}*{interval}*.csv",
                f"{self.data_dir}/*{base}*.csv",
            ]
            candidates = []
            for pat in patterns:
                candidates.extend(glob.glob(pat))
            if not candidates:
                return None
            latest = max(candidates, key=os.path.getmtime)
            df = pd.read_csv(latest)
            df.columns = [c.lower() for c in df.columns]
            ts_col = next((c for c in ('timestamp', 'date', 'time', 'open_time') if c in df.columns), None)
            if ts_col and ts_col != 'timestamp':
                df['timestamp'] = pd.to_datetime(df[ts_col])
            elif 'timestamp' in df.columns:
                df['timestamp'] = pd.to_datetime(df['timestamp'])
            if 'timestamp' in df.columns and df.index.name != 'timestamp':
                df.set_index('timestamp', inplace=True)
            logger.info(f"Loaded local fallback CSV for {symbol} from {latest} ({len(df)} rows)")
            return df
        except Exception as e:
            logger.debug(f"Local CSV fallback for {symbol} failed: {e}")
            return None

    def validate_data(self, df: pd.DataFrame, source: str) -> pd.DataFrame:
        """
        Comprehensive data validation and cleaning for financial market data.

        This method implements multiple validation checks to ensure data quality:
        - Removes rows with missing required OHLC columns
        - Filters out negative or zero prices (invalid market data)
        - Identifies and removes unrealistic price movements (>50% change)
        - Sorts data chronologically by timestamp
        - Provides detailed logging of cleaning operations

        Args:
            df: DataFrame containing market data to validate. Should contain at minimum
                'open', 'high', 'low', 'close' columns for OHLC data. Additional columns
                like 'volume' are preserved if present.
            source: String identifier for the data source for logging purposes.
                Used in log messages to identify which source the validation
                is being performed on (e.g., 'binance_klines', 'yahoo_history').

        Returns:
            pd.DataFrame: Cleaned and validated DataFrame with the same structure
                as the input but with invalid/missing data removed. The DataFrame
                is sorted chronologically by timestamp.

        Example:
            ```python
            # Validate Binance kline data
            raw_df = await collector.fetch_binance_klines('BTCUSDT', '1h', 100)
            cleaned_df = collector.validate_data(raw_df, 'binance_klines')
            print(f"Cleaned data: {len(cleaned_df)} rows remaining")

            # Validation automatically handles various data quality issues:
            # - Removes rows with all NaN OHLC values
            # - Filters out negative prices
            # - Identifies unrealistic price jumps (>50% change)
            # - Sorts chronologically
            ```

        Note:
            - Required columns: 'open', 'high', 'low', 'close'
            - NaN values in required columns cause row removal
            - Negative or zero prices are filtered out
            - Price movements >50% between consecutive periods are flagged
            - All operations include comprehensive logging
            - Original DataFrame is not modified (creates a copy)

        Time Complexity:
            O(n) where n is the number of rows in the DataFrame

        Space Complexity:
            O(n) for intermediate operations and final cleaned DataFrame

        See Also:
            pandas.DataFrame.dropna: For removing NaN values
            pandas.Series.pct_change: For calculating price changes
        """
        if df is None or df.empty:
            logger.warning(f"Empty DataFrame received from {source}")
            return pd.DataFrame()

        initial_count = len(df)

        # Check for required columns
        required_columns = ['open', 'high', 'low', 'close']
        missing_columns = [col for col in required_columns if col not in df.columns]

        if missing_columns:
            logger.warning(f"Missing required columns from {source}: {missing_columns}")
            # If required columns are missing, the data is invalid for OHLC usage
            return pd.DataFrame()

        # Remove rows with NaN values in required columns
        df = df.dropna(subset=required_columns)

        # Check for negative prices
        if 'open' in df.columns and 'high' in df.columns:
            negative_mask = (df[['open', 'high', 'low', 'close']] <= 0).any(axis=1)
            if negative_mask.any():
                negative_count = negative_mask.sum()
                logger.warning(f"Found {negative_count} rows with negative or zero prices from {source}")
                df = df[~negative_mask]

        # Check for unrealistic price movements (more than 50% change)
        if 'close' in df.columns and len(df) > 1:
            price_changes = df['close'].pct_change().abs()
            unrealistic_mask = price_changes > 0.5
            if unrealistic_mask.any():
                unrealistic_count = unrealistic_mask.sum()
                logger.warning(f"Found {unrealistic_count} rows with unrealistic price movements from {source}")
                df = df[~unrealistic_mask]

        # Sort by index (timestamp)
        df = df.sort_index()

        # Duplicate timestamps arrive when REST pagination overlaps or a stream
        # reconnects and replays the last candle. Keep the latest revision:
        # duplicated bars would double-count volume and skew every indicator.
        if isinstance(df.index, pd.DatetimeIndex):
            duplicate_mask = df.index.duplicated(keep='last')
            if duplicate_mask.any():
                duplicate_count = int(duplicate_mask.sum())
                logger.warning(
                    f"Found {duplicate_count} duplicate timestamps from {source}"
                )
                df = df[~duplicate_mask]

        final_count = len(df)
        if initial_count != final_count:
            logger.info(f"Data validation for {source}: {initial_count} -> {final_count} rows ({initial_count - final_count} removed)")

        return df

    def save_data(self, data: pd.DataFrame | dict[str, Any], filename: str, data_type: str) -> Path | None:
        """
        Save collected data to file with timestamp

        Args:
            data: Data to save
            filename: Base filename (without extension)
            data_type: Type of data (crypto, stock, forex, etc.)
        """
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            # Remove any existing extension from filename to avoid duplicates
            base_filename = filename.rsplit('.', 1)[0] if '.' in filename else filename
            filename = f"{timestamp}_{base_filename}.json" if data_type == 'indicators' else f"{timestamp}_{base_filename}.csv"
            filepath = self.data_dir / filename

            if isinstance(data, pd.DataFrame):
                data.to_csv(filepath)
                logger.info(f"Saved {len(data)} rows of {data_type} data to {filepath}")
            elif isinstance(data, dict):
                with open(filepath, 'w') as f:
                    json.dump(data, f, indent=2, default=str)
                logger.info(f"Saved {data_type} indicators data to {filepath}")

            return filepath

        except Exception as e:
            logger.error(f"Error saving data to {filepath}: {e!s}")
            return None

    async def collect_crypto_data(self, symbols: list[str] | None = None,
                                 intervals: list[str] | None = None,
                                 limit: int = 500) -> list[str]:
        """
        Collect comprehensive cryptocurrency data from multiple sources concurrently.

        This method orchestrates data collection from Binance (primary), Yahoo Finance,
        and Alpha Vantage sources. It implements concurrent execution with semaphore
        limiting and automatic data validation and storage.

        Args:
            symbols: Optional list of cryptocurrency symbols in various formats:
                - Binance format: 'BTCUSDT', 'ETHUSDT', 'ADAUSDT', etc.
                - Yahoo format: 'BTC-USD', 'ETH-USD', etc. (auto-converted)
                - Alpha Vantage format: 'BTC', 'ETH', etc. (auto-converted)
                If None, uses first 5 symbols from predefined list to respect rate limits.
            intervals: Optional list of time intervals for Binance data:
                Supported: '1m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '3d', '1w', '1M'
                Default is ['1h']. Each interval creates a separate data file.
            limit: Maximum number of records to fetch per symbol/interval combination.
                Default is 500. Be mindful of API rate limits when increasing this value.

        Returns:
            List[str]: List of file paths where the collected data has been saved.
                Files are saved in CSV format with timestamp prefixes in the format:
                'YYYYMMDD_HHMMSS_data_type_source_identifier.csv'
                Returns empty list if no data could be collected.

        Example:
            ```python
            # Collect data for Bitcoin and Ethereum with multiple intervals
            symbols = ['BTCUSDT', 'ETHUSDT']
            intervals = ['1h', '4h']
            files = await collector.collect_crypto_data(symbols, intervals, limit=100)
            print(f"Saved {len(files)} crypto data files")

            # Use default symbols and interval
            default_files = await collector.collect_crypto_data()

            # Single symbol collection
            btc_files = await collector.collect_crypto_data(['BTCUSDT'], ['1d'], limit=30)
            ```

        Note:
            - Concurrent execution with semaphore limiting (configurable max_concurrent_requests)
            - Multiple data sources: Binance (primary), Yahoo Finance, Alpha Vantage
            - Automatic data validation and cleaning via validate_data()
            - Rate limiting: 20 requests/minute globally across all sources
            - Data saved with timestamps to prevent overwrites
            - Comprehensive logging of collection progress and results
            - Error handling ensures partial success (some symbols may fail while others succeed)

        Time Complexity:
            O(m * i * t) where m=symbols, i=intervals, t=time_per_request

        Space Complexity:
            O(m * i * limit) for storing intermediate data before persistence

        See Also:
            collect_stock_data: For collecting stock market data
            collect_forex_data: For collecting forex data
            fetch_binance_klines: For primary Binance data source
        """
        if intervals is None:
            intervals = ['1h']
        if symbols is None:
            symbols = self.crypto_symbols[:5]  # Limit to first 5 to avoid rate limits

        saved_files = []

        logger.info(f"Starting crypto data collection for {len(symbols)} symbols")

        # Create tasks for concurrent execution
        tasks = []

        # Binance klines
        for symbol in symbols:
            for interval in intervals:
                task = self.fetch_binance_klines(symbol, interval, limit)
                tasks.append((task, 'binance_klines', f"{symbol}_{interval}", 'crypto'))

        # Yahoo Finance crypto data — diversify across the requested symbols
        # (was previously hard-coded to BTC-USD only).
        yahoo_crypto_symbols = [f"{symbol.replace('USDT', '')}-USD" for symbol in symbols[:3]]
        for y_sym in yahoo_crypto_symbols:
            task = self.fetch_yahoo_history(y_sym, '1y', '1d')
            tasks.append((task, 'yahoo_history', f"{y_sym}_yearly", 'crypto'))

        # Alpha Vantage crypto data
        alpha_crypto_symbols = [symbol.replace('USDT', '') for symbol in symbols[:2]]
        for symbol in alpha_crypto_symbols:
            task = self.fetch_alpha_vantage_crypto(symbol, 'USD', '60min')
            tasks.append((task, 'alpha_crypto', f"{symbol}_USD", 'crypto'))

        # Execute tasks with semaphore limiting
        async def execute_task(task_info):
            async with self.semaphore:
                task, task_type, identifier, data_type = task_info
                result = await task

                if result is not None:
                    # Validate data
                    cleaned_data = self.validate_data(result, task_type)

                    if not cleaned_data.empty:
                        # Save data
                        filename = f"{data_type}_{task_type}_{identifier}"
                        filepath = self.save_data(cleaned_data, filename, data_type)
                        if filepath:
                            saved_files.append(filepath)
                    else:
                        logger.warning(f"No valid data to save for {identifier}")
                else:
                    logger.error(f"Failed to fetch data for {identifier}")

        # Execute all tasks
        await asyncio.gather(*[execute_task(task_info) for task_info in tasks])

        logger.info(f"Crypto data collection completed. Saved {len(saved_files)} files.")
        return saved_files

    async def collect_stock_data(self, symbols: list[str] | None = None,
                                periods: list[str] | None = None) -> list[str]:
        """
        Collect comprehensive stock market and index data from Yahoo Finance.

        This method retrieves both real-time quotes and historical data for stocks,
        indices, ETFs, and other securities. It includes current market prices,
        daily historical data, and major market indices.

        Args:
            symbols: Optional list of securities to collect:
                - Stocks: 'AAPL', 'GOOGL', 'MSFT', 'TSLA', etc.
                - Indices: '^GSPC' (S&P 500), '^IXIC' (NASDAQ), '^DJI' (Dow), etc.
                - ETFs: 'SPY', 'QQQ', 'VTI', 'IWM', etc.
                If None, uses first 5 symbols from predefined stock list.
            periods: Optional list of historical periods to fetch:
                - '1d', '5d': Short-term data
                - '1mo', '3mo', '6mo': Medium-term data
                - '1y', '2y', '5y': Long-term data
                - '10y', 'max': Extended historical data
                Default is ['1y'] (1 year of daily data).

        Returns:
            List[str]: List of file paths where collected data has been saved:
                - Quote files: Real-time market data for multiple symbols
                - Historical files: Time series data per symbol/period combination
                - Index files: Market index data for major indices
                All files saved in CSV format with timestamp prefixes.

        Example:
            ```python
            # Collect data for major tech stocks
            tech_stocks = ['AAPL', 'GOOGL', 'MSFT', 'TSLA']
            files = await collector.collect_stock_data(tech_stocks, ['1y', '6mo'])

            # Collect only quotes (current prices)
            quote_files = await collector.collect_stock_data(['AAPL', 'SPY'])

            # Collect index data with multiple periods
            index_files = await collector.collect_stock_data(
                ['^GSPC', '^IXIC'],
                ['2y', '1y', '6mo']
            )
            ```

        Note:
            - Batch quote fetching: Multiple symbols in single API request
            - Concurrent historical data collection with semaphore limiting
            - Includes major market indices automatically
            - Real-time quotes include market cap, 52-week highs/lows
            - Historical data includes splits, dividends, and corporate actions
            - Automatic validation and cleaning of all data
            - Comprehensive error handling and logging

        Time Complexity:
            O(s * p * t) where s=symbols, p=periods, t=time_per_request

        Space Complexity:
            O(s * p * data_points_per_period) for intermediate storage

        See Also:
            fetch_yahoo_quote: For real-time market quotes
            fetch_yahoo_history: For historical price data
            collect_crypto_data: For cryptocurrency data collection
        """
        if periods is None:
            periods = ['1y']
        if symbols is None:
            symbols = self.stock_symbols[:5]  # Limit to first 5

        saved_files = []

        logger.info(f"Starting stock data collection for {len(symbols)} symbols")

        # Batch fetch quotes
        quote_task = self.fetch_yahoo_quote(symbols)
        result = await quote_task

        if result is not None and not result.empty:
            cleaned_data = self.validate_data(result, 'yahoo_quotes')
            if not cleaned_data.empty:
                filepath = self.save_data(cleaned_data, 'stocks_quotes', 'stock')
                if filepath:
                    saved_files.append(filepath)

        # Create tasks for historical data
        tasks = []
        for symbol in symbols:
            for period in periods:
                task = self.fetch_yahoo_history(symbol, period, '1d')
                tasks.append((task, f"stock_{symbol}_{period}", 'stock'))

        # Execute tasks
        async def execute_task(task_info):
            async with self.semaphore:
                task, identifier, data_type = task_info
                result = await task

                if result is not None and not result.empty:
                    cleaned_data = self.validate_data(result, 'yahoo_history')
                    if not cleaned_data.empty:
                        filepath = self.save_data(cleaned_data, identifier, data_type)
                        if filepath:
                            saved_files.append(filepath)

        await asyncio.gather(*[execute_task(task_info) for task_info in tasks])

        # Also collect index data
        for index_symbol in self.index_symbols:
            task = self.fetch_yahoo_history(index_symbol, '1y', '1d')
            result = await task

            if result is not None and not result.empty:
                cleaned_data = self.validate_data(result, 'yahoo_index')
                if not cleaned_data.empty:
                    filename = f"index_{index_symbol.replace('^', '')}_yearly"
                    filepath = self.save_data(cleaned_data, filename, 'index')
                    if filepath:
                        saved_files.append(filepath)

        logger.info(f"Stock data collection completed. Saved {len(saved_files)} files.")
        return saved_files

    async def collect_forex_data(self, pairs: list[str] | None = None) -> list[str]:
        """
        Collect forex data from Alpha Vantage

        Args:
            pairs: List of forex pairs (default: predefined pairs)

        Returns:
            List of saved file paths
        """
        if pairs is None:
            pairs = self.forex_pairs[:5]  # Limit to first 5

        saved_files = []

        logger.info(f"Starting forex data collection for {len(pairs)} pairs")

        tasks = []
        for pair in pairs:
            from_symbol, to_symbol = pair.split('/')
            task = self.fetch_alpha_vantage_forex(from_symbol, to_symbol, '60min')
            tasks.append((task, f"forex_{pair.replace('/', '_')}", 'forex'))

        # Execute tasks
        async def execute_task(task_info):
            async with self.semaphore:
                task, identifier, data_type = task_info
                result = await task

                if result is not None and not result.empty:
                    cleaned_data = self.validate_data(result, 'alpha_forex')
                    if not cleaned_data.empty:
                        filepath = self.save_data(cleaned_data, identifier, data_type)
                        if filepath:
                            saved_files.append(filepath)

        await asyncio.gather(*[execute_task(task_info) for task_info in tasks])

        logger.info(f"Forex data collection completed. Saved {len(saved_files)} files.")
        return saved_files

    async def collect_economic_indicators(self) -> list[str]:
        """
        Collect economic indicators from Alpha Vantage

        Returns:
            List of saved file paths
        """
        saved_files = []

        logger.info("Starting economic indicators collection")

        indicators = [
            'WTI',  # Oil prices
            'REAL_GDP',  # GDP data
            'INFLATION',  # Inflation data
            'UNEMPLOYMENT',  # Unemployment data
            'FEDERAL_FUNDS_RATE'  # Federal funds rate
        ]

        for indicator in indicators:
            try:
                # Add appropriate parameters for each indicator
                params = {}
                if indicator == 'REAL_GDP':
                    params = {'interval': 'annual'}
                elif indicator == 'INFLATION' or indicator == 'UNEMPLOYMENT':
                    params = {'interval': 'monthly'}
                elif indicator == 'FEDERAL_FUNDS_RATE':
                    params = {'interval': 'daily'}

                data = await self.fetch_alpha_vantage_indicators(indicator, **params)

                if data:
                    filepath = self.save_data(data, f"indicator_{indicator.lower()}", 'indicators')
                    if filepath:
                        saved_files.append(filepath)

                # Add delay between requests to respect rate limits
                await asyncio.sleep(1)

            except Exception as e:
                logger.error(f"Error collecting indicator {indicator}: {e!s}")

        logger.info(f"Economic indicators collection completed. Saved {len(saved_files)} files.")
        return saved_files

    async def collect_all_data(self) -> dict[str, list[str]]:
        """
        Collect data from all sources concurrently

        Returns:
            Dictionary with collection results
        """
        logger.info("Starting comprehensive financial data collection")

        start_time = time.time()

        # Collect data from all sources concurrently
        tasks = {
            'crypto': self.collect_crypto_data(),
            'stocks': self.collect_stock_data(),
            'forex': self.collect_forex_data(),
            'indicators': self.collect_economic_indicators()
        }

        results = {}
        for data_type, task in tasks.items():
            try:
                files = await task
                results[data_type] = files
                logger.info(f"{data_type.capitalize()} collection: {len(files)} files saved")
            except Exception as e:
                logger.error(f"Error in {data_type} collection: {e!s}")
                results[data_type] = []

        end_time = time.time()
        duration = end_time - start_time

        total_files = sum(len(files) for files in results.values())

        logger.info(f"""
        Data collection completed in {duration:.2f} seconds
        Total files saved: {total_files}
        Breakdown: { {k: len(v) for k, v in results.items()} }
        """)

        return results

    async def collect_symbol_data(self, symbol: str, timeframes: list[str] | None = None, days: int = 365) -> list[str]:
        """
        Collect historical data for a symbol across multiple timeframes.

        Args:
            symbol: Trading symbol (e.g., 'BTCUSDT', 'AAPL')
            timeframes: List of timeframes to collect (e.g., ['1h', '4h', '1d'])
            days: Number of days of historical data to collect

        Returns:
            List of file paths where data was saved
        """
        if timeframes is None:
            timeframes = ['1h']

        saved_files = []

        # Determine if symbol is crypto or stock
        is_crypto = 'USDT' in symbol.upper() or symbol.upper() in [s.upper() for s in self.crypto_symbols]

        try:
            if is_crypto:
                # Collect crypto data
                for interval in timeframes:
                    # Map timeframe to Binance interval
                    interval_map = {
                        '1m': '1m', '5m': '5m', '15m': '15m', '30m': '30m',
                        '1h': '1h', '4h': '4h', '1d': '1d', '1w': '1w'
                    }
                    binance_interval = interval_map.get(interval, '1h')

                    # Calculate limit based on days and interval
                    if interval == '1h':
                        limit = min(days * 24, 1000)
                    elif interval == '4h':
                        limit = min(days * 6, 1000)
                    elif interval == '1d':
                        limit = min(days, 1000)
                    else:
                        limit = 500

                    started_at = time.monotonic()
                    data = await self.fetch_binance_klines(symbol, binance_interval, limit=limit)
                    if data is not None and len(data) > 0:
                        self._report_rest_outcome(True, time.monotonic() - started_at, symbol, binance_interval)
                        filename = f"{symbol}_{binance_interval}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                        filepath = self.save_data(data, filename, 'crypto')
                        if filepath:
                            saved_files.append(str(filepath))
                            self._prune_old_snapshots(symbol, binance_interval)
                    else:
                        self._report_rest_outcome(False, time.monotonic() - started_at, symbol, binance_interval)
                        logger.warning(f"Binance fetch failed for {symbol}. Falling back to Yahoo Finance.")
                        yahoo_symbol = f"{symbol.replace('USDT', '')}-USD"
                        period_map = {30: '1mo', 90: '3mo', 180: '6mo', 365: '1y', 730: '2y'}
                        period = period_map.get(days, '1y')
                        data = await self.fetch_yahoo_history(yahoo_symbol, period=period, interval=interval)
                        if data is not None and len(data) > 0:
                            filename = f"{symbol}_{binance_interval}_yahoo_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                            filepath = self.save_data(data, filename, 'crypto')
                            if filepath:
                                saved_files.append(str(filepath))
                        else:
                            logger.error(f"Yahoo fallback also failed for {symbol}")
            else:
                # Collect stock data — try multiple timeframes, fall back to local CSV on failure
                period_map = {
                    30: '1mo', 90: '3mo', 180: '6mo', 365: '1y', 730: '2y'
                }
                period = period_map.get(days, '1y')

                for interval in timeframes:
                    data = await self.fetch_yahoo_history(symbol, period=period, interval=interval)
                    if data is not None and len(data) > 0:
                        filename = f"{symbol}_{period}_{interval}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                        filepath = self.save_data(data, filename, 'stock')
                        if filepath:
                            saved_files.append(str(filepath))
                            break
                else:
                    # All timeframes failed — fall back to local CSV if available
                    local = self._load_latest_local_csv(symbol, '1h')
                    if local is None or local.empty:
                        logger.warning(f"No data available for {symbol} from Yahoo or local cache")
                    else:
                        logger.info(f"Using local CSV fallback for {symbol}")

        except Exception as e:
            logger.error(f"Error collecting data for {symbol}: {e}")

        return saved_files

    def _prune_old_snapshots(self, symbol: str, interval: str, keep: int = 3) -> None:
        """Keep only the newest `keep` CSV snapshots per symbol+interval.

        The periodic monitor refresh writes a new timestamped file every pass;
        without pruning, data/raw grows by ~35 files every few minutes
        (~10k+/day), slowing every glob and wasting disk.
        """
        try:
            pattern = f"{symbol}_{interval}_*.csv"
            files = sorted(
                self.data_dir.glob(pattern),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for old in files[keep:]:
                try:
                    old.unlink()
                except OSError:
                    pass
        except Exception as e:
            logger.debug(f"Snapshot pruning failed for {symbol} {interval}: {e}")

    async def collect_latest_data(self, symbol: str) -> pd.DataFrame | None:
        """
        Collect the latest data for a symbol.

        Args:
            symbol: Trading symbol (e.g., 'BTCUSDT', 'AAPL')

        Returns:
            DataFrame with latest data or None if error
        """
        try:
            # Determine if symbol is crypto or stock
            is_crypto = 'USDT' in symbol.upper() or symbol.upper() in [s.upper() for s in self.crypto_symbols]

            if is_crypto:
                # DATA-1: prefer a fresh candle from the live WebSocket stream;
                # fall back to REST polling only when the stream is unavailable
                # or stale.
                live_frame = self.get_live_ws_data(symbol, "1h")
                if live_frame is not None and not live_frame.empty:
                    return live_frame
                # Get latest ticker data
                started_at = time.monotonic()
                ticker = await self.fetch_binance_ticker(symbol)
                if ticker:
                    # Also get recent klines
                    data = await self.fetch_binance_klines(symbol, '1h', limit=1)
                    self._report_rest_outcome(data is not None and len(data) > 0, time.monotonic() - started_at, symbol, '1h')
                    return data
                else:
                    self._report_rest_outcome(False, time.monotonic() - started_at, symbol, '1h')
                    logger.warning(f"Binance ticker failed for {symbol}. Falling back to Yahoo quote.")
                    yahoo_symbol = f"{symbol.replace('USDT', '')}-USD"
                    quotes = await self.fetch_yahoo_quote([yahoo_symbol])
                    return quotes
            else:
                # Get latest quote
                quotes = await self.fetch_yahoo_quote([symbol])
                return quotes

        except Exception as e:
            logger.error(f"Error collecting latest data for {symbol}: {e}")
            return None

    async def load_symbol_data(self, symbol: str, timeframe: str = '1h') -> pd.DataFrame | None:
        """
        Load previously collected data for a symbol.

        Args:
            symbol: Trading symbol (e.g., 'BTCUSDT', 'AAPL')
            timeframe: Timeframe to load (e.g., '1h', '4h', '1d')

        Returns:
            DataFrame with loaded data or None if not found
        """
        try:
            # Search for data files matching the symbol and timeframe
            pattern = f"*{symbol}_{timeframe}_*.csv"
            matching_files = list(self.data_dir.glob(pattern))

            if not matching_files:
                # Try alternative patterns
                pattern = f"*{symbol}_*.csv"
                matching_files = list(self.data_dir.glob(pattern))

            if matching_files:
                # Load the most recent file
                latest_file = max(matching_files, key=lambda p: p.stat().st_mtime)
                data = pd.read_csv(latest_file)

                # Convert timestamp if present
                if 'timestamp' in data.columns:
                    data['timestamp'] = pd.to_datetime(data['timestamp'])
                elif 'date' in data.columns:
                    data['date'] = pd.to_datetime(data['date'])

                logger.info(f"Loaded {len(data)} rows from {latest_file}")
                return data
            else:
                # Final fallback: try a directory-wide search by symbol stem
                stem = symbol.split('-')[0].upper()
                if stem != symbol.upper():
                    return await self.load_symbol_data(stem, timeframe)
                logger.warning(f"No data file found for {symbol} with timeframe {timeframe}")
                return None

        except Exception as e:
            logger.error(f"Error loading data for {symbol}: {e}")
            return None

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        """Normalize symbol format (e.g. btcusdt -> BTCUSDT)"""
        return symbol.upper().replace('/', '').replace('-', '')

    @staticmethod
    def _timeframe_to_seconds(interval: str) -> int:
        """Convert timeframe string to seconds.

        Accepts both short (`'5m'`, `'1h'`, `'1d'`) and long (`'5min'`,
        `'1hour'`, `'1day'`, `'1week'`) forms. Unknown units return 0.
        """
        if not interval:
            return 0
        # Identify suffix (long form first, then short form)
        unit = None
        long_units = {'s': 1, 'min': 60, 'h': 3600, 'hour': 3600,
                      'd': 86400, 'day': 86400, 'w': 604800, 'week': 604800,
                      'm': 60, 'month': 2592000}
        for suffix in ('min', 'hour', 'day', 'week', 'month',
                       's', 'm', 'h', 'd', 'w'):
            if interval.endswith(suffix) and suffix in long_units:
                unit = suffix
                break
        if unit is None:
            return 0
        number_part = interval[: -len(unit)]
        try:
            value = int(number_part)
        except ValueError:
            return 0
        return value * long_units[unit]

    @staticmethod
    def _prices_to_dataframe(prices: list[Any]) -> pd.DataFrame:
        """Convert list of price objects/dicts to DataFrame"""
        if not prices:
            return pd.DataFrame()

        data = []
        for p in prices:
            if hasattr(p, '__dict__'):
                d = p.__dict__.copy()
            elif isinstance(p, dict):
                d = p.copy()
            else:
                continue
            data.append(d)

        df = pd.DataFrame(data)
        # Ensure standard columns exist if empty
        if df.empty:
            return pd.DataFrame(columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])

        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            # Don't set index here as some tests might expect it as a column,
            # or handle it differently. The test checks "all(col in df.columns...)"

        return df

    @staticmethod
    def _prices_to_json(prices: list[Any]) -> str:
        """Convert prices to JSON string"""
        data = []
        for p in prices:
            if hasattr(p, '__dict__'):
                d = p.__dict__.copy()
            elif isinstance(p, dict):
                d = p.copy()
            else:
                continue

            # Handle datetime objects
            if 'timestamp' in d:
                if isinstance(d['timestamp'], datetime) or hasattr(d['timestamp'], 'isoformat'):
                    d['timestamp'] = d['timestamp'].isoformat()
            data.append(d)

        return json.dumps(data)

    @staticmethod
    def _json_to_prices(json_str: str) -> list[dict]:
        """Convert JSON string to price dictionaries"""
        return json.loads(json_str)

    # ─── DATA-1/DATA-2: WebSocket lifecycle, REST fallback, feed health ───

    @staticmethod
    def _report_feed_health(name: str, status: str, last_message: str | None = None, latency_ms: int = 0) -> None:
        try:
            from feed_health import get_feed_health
            get_feed_health().update_feed(name, status, last_message=last_message, latency_ms=latency_ms)
        except Exception:
            logger.debug("Feed health update failed for %s", name, exc_info=True)

    def _handle_ws_status(self, status: str, detail: str = "") -> None:
        if status == "LIVE":
            self.ws_rest_fallback_active = False
            self._report_feed_health("binance_ws", "LIVE", last_message=f"ws:{detail}" if detail else None)
        else:
            self.ws_rest_fallback_active = True
            self._report_feed_health("binance_ws", "DEGRADED", last_message=f"ws:{status}:{detail}" if detail else f"ws:{status}")

    def _handle_ws_candle(self, candle: dict) -> None:
        symbol = str(candle.get("symbol", ""))
        timeframe = str(candle.get("timeframe", ""))
        self._last_ws_candle[f"{symbol}_{timeframe}"] = time.monotonic()
        self.ws_rest_fallback_active = False
        self._report_feed_health("binance_ws", "LIVE", last_message=f"candle:{symbol}_{timeframe}")
        # Persist a per-stream live rolling CSV for diagnostics/consumers.
        try:
            out = self.data_dir / f"ws_live_{symbol}_{timeframe}.csv"
            row = {
                "timestamp": candle["timestamp"].isoformat() if hasattr(candle["timestamp"], "isoformat") else candle["timestamp"],
                "open": candle.get("open"), "high": candle.get("high"),
                "low": candle.get("low"), "close": candle.get("close"),
                "volume": candle.get("volume"),
            }
            if out.exists():
                df = pd.read_csv(out)
                df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
                df = df.drop_duplicates(subset=["timestamp"], keep="last").tail(500)
            else:
                df = pd.DataFrame([row])
            df.to_csv(out, index=False)
        except Exception:
            logger.debug("Could not persist live WS candle for %s_%s", symbol, timeframe, exc_info=True)
        if self._ws_user_callback:
            try:
                self._ws_user_callback(candle)
            except Exception:
                logger.exception("User on_candle callback failed")

    def _report_rest_outcome(self, ok: bool, elapsed: float, symbol: str = "", timeframe: str = "") -> None:
        """Update feed health for a REST attempt.

        A successful REST poll while the WebSocket is inactive is reported as
        DEGRADED (WS unavailable, REST fallback working), never LIVE.
        """
        latency_ms = int(max(0.0, elapsed) * 1000)
        ws_live = False
        try:
            ws_live = bool(self._ws_streamer is not None and getattr(self._ws_streamer, "is_connected", False))
        except Exception:
            ws_live = False
        if ws_live:
            self.ws_rest_fallback_active = False
            return
        if ok:
            self.ws_rest_fallback_active = True
            self._report_feed_health(
                "binance_ws", "DEGRADED",
                last_message=f"rest_fallback:{symbol}_{timeframe}",
                latency_ms=latency_ms,
            )
        else:
            self.ws_rest_fallback_active = True
            self._report_feed_health(
                "binance_ws", "STALE",
                last_message=f"rest_failed:{symbol}_{timeframe}",
                latency_ms=latency_ms,
            )

    def get_live_ws_data(self, symbol: str, timeframe: str = "1h") -> pd.DataFrame | None:
        """Return a one-row OHLCV frame from a fresh WS candle, if present."""
        streamer = self._ws_streamer
        if streamer is None:
            return None
        try:
            candle = streamer.get_candle(symbol, timeframe)
        except Exception:
            candle = None
        if not candle:
            return None
        try:
            return pd.DataFrame([{
                "timestamp": candle["timestamp"],
                "open": candle["open"],
                "high": candle["high"],
                "low": candle["low"],
                "close": candle["close"],
                "volume": candle["volume"],
            }])
        except Exception:
            return None

    def has_fresh_ws_data(self, symbol: str, timeframe: str) -> bool:
        return self.get_live_ws_data(symbol, timeframe) is not None

    async def start_ws_streamer(self, symbols: list[str] | None = None, timeframes: list[str] | None = None, on_candle: Callable | None = None) -> bool:
        """Start WebSocket streaming; REST polling remains the fallback.

        Returns True when a streamer was started/exists, False when WS startup
        failed and callers should continue with REST polling.
        """
        self._ws_user_callback = on_candle
        if self._ws_streamer is not None:
            logger.info("WebSocket streamer already provided, ensuring it is running")
            try:
                already_running = bool(getattr(self._ws_streamer, "_running", False))
                if not already_running:
                    await self._ws_streamer.start()
                return True
            except Exception as e:
                self.ws_rest_fallback_active = True
                self._report_feed_health("binance_ws", "DEGRADED", last_message=f"ws_start_failed:{type(e).__name__}")
                logger.error("Failed to start provided WebSocket streamer: %s", str(e))
                return False
        try:
            from ws_streamer import BinanceWSStreamer
            self._ws_streamer = BinanceWSStreamer(
                symbols=symbols or self.crypto_symbols,
                timeframes=timeframes or ["5m", "15m", "1h", "4h", "1d"],
                csv_dir=str(self.data_dir),
                on_candle=self._handle_ws_candle,
                on_status=self._handle_ws_status,
            )
            await self._ws_streamer.start()
            logger.info("WebSocket streaming started for %d pairs x %d timeframes",
                        len(symbols or self.crypto_symbols), len(timeframes or ["5m", "15m", "1h", "4h", "1d"]))
            return True
        except ImportError:
            self.ws_rest_fallback_active = True
            self._report_feed_health("binance_ws", "DEGRADED", last_message="ws_module_unavailable")
            logger.warning("ws_streamer module not available - falling back to REST polling")
            return False
        except Exception as e:
            self.ws_rest_fallback_active = True
            self._report_feed_health("binance_ws", "DEGRADED", last_message=f"ws_start_failed:{type(e).__name__}")
            logger.error("Failed to start WebSocket streamer: %s - falling back to REST polling", str(e))
            return False

    async def cleanup(self) -> None:
        """Cleanup resources"""
        if self._ws_streamer is not None:
            try:
                await self._ws_streamer.stop()
            except Exception:
                pass
            self._report_feed_health("binance_ws", "DEGRADED", last_message="streamer_stopped")
        await self.close_session()
        logger.info("DataCollector cleanup completed")


# Example usage and testing functions
async def test_data_collector() -> None:
    """Test the DataCollector with a small subset of data"""
    collector = DataCollector(max_concurrent_requests=3)

    try:
        # Test Binance ticker
        logger.info("Testing Binance ticker...")
        ticker = await collector.fetch_binance_ticker('BTCUSDT')
        if ticker:
            logger.info(f"Binance BTCUSDT price: {ticker['price']}")

        # Test Yahoo Finance quote
        logger.info("Testing Yahoo Finance quotes...")
        quotes = await collector.fetch_yahoo_quote(['AAPL', 'GOOGL'])
        if quotes is not None and not quotes.empty:
            logger.info(f"Yahoo quotes shape: {quotes.shape}")

        # Test small crypto collection
        logger.info("Testing small crypto collection...")
        crypto_files = await collector.collect_crypto_data(['BTCUSDT', 'ETHUSDT'], ['1h'], limit=10)
        logger.info(f"Test collection saved {len(crypto_files)} files")

    except Exception as e:
        logger.error(f"Test failed: {e!s}")
    finally:
        await collector.cleanup()


async def main() -> None:
    """Main function for standalone execution"""
    import argparse

    parser = argparse.ArgumentParser(description='Financial Market Data Collector')
    parser.add_argument('--mode', choices=['test', 'crypto', 'stocks', 'forex', 'all'],
                       default='test', help='Collection mode')
    parser.add_argument('--symbols', nargs='+', help='Specific symbols to collect')
    parser.add_argument('--intervals', nargs='+', default=['1h'], help='Time intervals')
    parser.add_argument('--limit', type=int, default=500, help='Number of records')

    args = parser.parse_args()

    collector = DataCollector()

    try:
        if args.mode == 'test':
            await test_data_collector()
        elif args.mode == 'crypto':
            files = await collector.collect_crypto_data(args.symbols, args.intervals, args.limit)
            print(f"Collected {len(files)} crypto files")
        elif args.mode == 'stocks':
            files = await collector.collect_stock_data(args.symbols)
            print(f"Collected {len(files)} stock files")
        elif args.mode == 'forex':
            files = await collector.collect_forex_data(args.symbols)
            print(f"Collected {len(files)} forex files")
        elif args.mode == 'all':
            results = await collector.collect_all_data()
            print(f"Collection results: {results}")

    except KeyboardInterrupt:
        logger.info("Collection interrupted by user")
    except Exception as e:
        logger.error(f"Collection failed: {e!s}")
        sys.exit(1)
    finally:
        await collector.cleanup()


if __name__ == '__main__':
    # Set asyncio event loop policy for Windows compatibility
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    # Run main function
    asyncio.run(main())
