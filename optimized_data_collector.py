#!/usr/bin/env python3
"""
Optimized Data Collector for FinSight AI

Performance optimizations implemented:
1. Connection pooling and session reuse
2. Intelligent caching with TTL
3. Vectorized data processing
4. Async batch operations
5. Rate limiting with token bucket
6. Memory-efficient data streaming
7. Parallel API calls with proper limits

Author: FinSight AI Team
Date: 2025-11-06
Version: 2.0.0
"""

import asyncio
import aiohttp
import logging
import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union, Any, Tuple
import os
import sys
from pathlib import Path
import time
import hashlib
import pickle
from contextlib import asynccontextmanager
from collections import defaultdict, deque
import gzip
import pickle
import weakref

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AsyncCache:
    """Thread-safe async cache with TTL and LRU eviction"""
    
    def __init__(self, max_size: int = 1000, default_ttl: int = 300):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self._cache = {}
        self._access_order = deque()
        self._lock = asyncio.Lock()
        self._cleanup_task = None
        
    async def start_cleanup(self):
        """Start background cache cleanup"""
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
    
    async def stop_cleanup(self):
        """Stop background cache cleanup"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.debug(f"Background cleanup task ended with: {e}")
    
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        async with self._lock:
            if key not in self._cache:
                return None
            
            item = self._cache[key]
            if item['expires_at'] < time.time():
                # Expired, remove it
                del self._cache[key]
                if key in self._access_order:
                    self._access_order.remove(key)
                return None
            
            # Update access order
            if key in self._access_order:
                self._access_order.remove(key)
            self._access_order.append(key)
            
            return item['value']
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """Set value in cache"""
        async with self._lock:
            ttl = ttl or self.default_ttl
            expires_at = time.time() + ttl
            
            # Add/update item
            self._cache[key] = {
                'value': value,
                'expires_at': expires_at,
                'created_at': time.time()
            }
            
            # Update access order
            if key in self._access_order:
                self._access_order.remove(key)
            self._access_order.append(key)
            
            # Evict if necessary
            while len(self._cache) > self.max_size:
                oldest_key = self._access_order.popleft()
                if oldest_key in self._cache:
                    del self._cache[oldest_key]
    
    async def _cleanup_loop(self):
        """Background cleanup of expired items"""
        while True:
            try:
                await asyncio.sleep(60)  # Cleanup every minute
                await self._cleanup_expired()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Cache cleanup error: {e}")
    
    async def _cleanup_expired(self):
        """Remove expired items from cache"""
        async with self._lock:
            current_time = time.time()
            expired_keys = [
                key for key, item in self._cache.items()
                if item['expires_at'] < current_time
            ]
            
            for key in expired_keys:
                del self._cache[key]
                if key in self._access_order:
                    self._access_order.remove(key)


class TokenBucketRateLimiter:
    """Efficient token bucket rate limiter"""
    
    def __init__(self, rate: float, capacity: int = None):
        """
        Args:
            rate: Tokens per second
            capacity: Maximum tokens (defaults to rate)
        """
        self.rate = rate
        self.capacity = capacity or rate
        self.tokens = self.capacity
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()
    
    async def acquire(self, tokens: int = 1) -> bool:
        """Acquire tokens (blocking)"""
        async with self._lock:
            now = time.monotonic()
            # Add tokens based on elapsed time
            elapsed = now - self.last_update
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.last_update = now
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False
    
    async def wait_for_tokens(self, tokens: int = 1) -> None:
        """Wait until enough tokens are available"""
        while True:
            acquired = await self.acquire(tokens)
            if acquired:
                break
            # Calculate wait time
            async with self._lock:
                now = time.monotonic()
                elapsed = now - self.last_update
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.last_update = now
                
                if self.tokens < tokens:
                    wait_time = (tokens - self.tokens) / self.rate
                    await asyncio.sleep(wait_time)
                else:
                    self.tokens -= tokens
                    break


class OptimizedSessionManager:
    """Manages HTTP sessions with connection pooling and reuse"""
    
    def __init__(self, max_connections: int = 100, max_connections_per_host: int = 30):
        self.max_connections = max_connections
        self.max_connections_per_host = max_connections_per_host
        self._sessions = {}
        self._session_locks = defaultdict(asyncio.Lock)
        self._global_lock = asyncio.Lock()
    
    @asynccontextmanager
    async def get_session(self, base_url: str):
        """Get or create HTTP session for base_url"""
        if base_url not in self._sessions:
            async with self._global_lock:
                if base_url not in self._sessions:  # Double-check pattern
                    connector = aiohttp.TCPConnector(
                        limit=self.max_connections_per_host,
                        limit_per_host=self.max_connections_per_host,
                        keepalive_timeout=30,
                        enable_cleanup_closed=True
                    )
                    
                    timeout = aiohttp.ClientTimeout(
                        total=30,
                        connect=10,
                        sock_read=30
                    )
                    
                    self._sessions[base_url] = aiohttp.ClientSession(
                        connector=connector,
                        timeout=timeout,
                        headers={'User-Agent': 'FinSight-AI/2.0.0'}
                    )
        
        async with self._session_locks[base_url]:
            yield self._sessions[base_url]
    
    async def close_all(self):
        """Close all sessions"""
        async with self._global_lock:
            for session in self._sessions.values():
                await session.close()
            self._sessions.clear()


class OptimizedDataCollector:
    """High-performance data collector with optimizations"""
    
    def __init__(self, 
                 max_concurrent_requests: int = 50,
                 cache_size: int = 1000,
                 cache_ttl: int = 300,
                 enable_yahoo_finance: Optional[bool] = None):
        self.max_concurrent_requests = max_concurrent_requests
        self.semaphore = asyncio.Semaphore(max_concurrent_requests)
        self.session_manager = OptimizedSessionManager()
        self.cache = AsyncCache(max_size=cache_size, default_ttl=cache_ttl)
        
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
        
        # Rate limiters for different APIs
        self.rate_limiters = {
            'binance': TokenBucketRateLimiter(rate=20, capacity=20),  # 20 req/sec
            'yahoo': TokenBucketRateLimiter(rate=10, capacity=10),    # 10 req/sec
            'alpha_vantage': TokenBucketRateLimiter(rate=5, capacity=5)  # 5 req/sec
        }
        
        self.base_urls = {
            'binance': 'https://api.binance.com/api/v3',
            'binance_us': 'https://api.binance.us/api/v3',
            'alpha_vantage': 'https://www.alphavantage.co/query'
        }
        
        self._performance_metrics = {
            'requests_total': 0,
            'requests_cached': 0,
            'requests_failed': 0,
            'total_response_time': 0.0,
            'average_response_time': 0.0
        }
        
    async def start(self):
        """Start the data collector"""
        await self.cache.start_cleanup()
        logger.info("Optimized Data Collector started")
    
    async def stop(self):
        """Stop the data collector"""
        await self.cache.stop_cleanup()
        await self.session_manager.close_all()
        logger.info("Optimized Data Collector stopped")
    
    def _get_cache_key(self, url: str, params: Dict) -> str:
        """Generate cache key for request"""
        param_str = json.dumps(params, sort_keys=True) if params else ""
        cache_input = f"{url}|{param_str}"
        return hashlib.md5(cache_input.encode()).hexdigest()
    
    async def fetch_with_cache(self, url: str, params: Dict, 
                              cache_ttl: int = None, 
                              api_name: str = 'default') -> Optional[Dict]:
        """Fetch data with caching"""
        cache_key = self._get_cache_key(url, params)
        
        # Try cache first
        cached_result = await self.cache.get(cache_key)
        if cached_result is not None:
            self._performance_metrics['requests_cached'] += 1
            return cached_result
        
        # Rate limiting
        rate_limiter = self.rate_limiters.get(api_name, TokenBucketRateLimiter(rate=10))
        await rate_limiter.wait_for_tokens()
        
        # Make request
        async with self.semaphore:
            start_time = time.perf_counter()
            
            try:
                async with self.session_manager.get_session(url) as session:
                    async with session.get(url, params=params) as response:
                        response_time = time.perf_counter() - start_time
                        
                        # Update metrics
                        self._performance_metrics['requests_total'] += 1
                        self._performance_metrics['total_response_time'] += response_time
                        self._performance_metrics['average_response_time'] = (
                            self._performance_metrics['total_response_time'] / 
                            self._performance_metrics['requests_total']
                        )
                        
                        if response.status == 200:
                            data = await response.json()
                            
                            # Cache successful responses
                            await self.cache.set(cache_key, data, cache_ttl)
                            
                            return data
                        else:
                            self._performance_metrics['requests_failed'] += 1
                            logger.warning(f"HTTP {response.status} for {url}")
                            return None
                            
            except Exception as e:
                self._performance_metrics['requests_failed'] += 1
                logger.error(f"Request failed: {e}")
                return None
    
    async def fetch_binance_ohlcv_batch(self, symbols: List[str], 
                                       interval: str = '1h', 
                                       limit: int = 500) -> Dict[str, pd.DataFrame]:
        """Batch fetch OHLCV data from Binance"""
        logger.info(f"Batch fetching OHLCV for {len(symbols)} symbols")
        
        tasks = []
        for symbol in symbols:
            task = self._fetch_binance_ohlcv_single(symbol, interval, limit)
            tasks.append((symbol, task))
        
        results = {}
        
        # Process in batches to avoid overwhelming the API
        batch_size = 10
        for i in range(0, len(tasks), batch_size):
            batch = tasks[i:i + batch_size]
            batch_results = await asyncio.gather(
                *[self._process_ohlcv_task(symbol, task) for symbol, task in batch],
                return_exceptions=True
            )
            
            for symbol, result in zip([t[0] for t in batch], batch_results):
                if isinstance(result, pd.DataFrame):
                    results[symbol] = result
                elif isinstance(result, Exception):
                    logger.error(f"Error fetching {symbol}: {result}")
        
        return results
    
    async def _fetch_binance_ohlcv_single(self, symbol: str, interval: str, limit: int) -> Optional[pd.DataFrame]:
        """Fetch OHLCV data for a single symbol"""
        cache_ttl = 60  # Cache for 1 minute
        
        params = {
            'symbol': symbol,
            'interval': interval,
            'limit': limit
        }
        
        url = f"{self.base_urls['binance']}/klines"
        data = await self.fetch_with_cache(url, params, cache_ttl, 'binance')
        
        if not data:
            return None
        
        try:
            # Use list comprehension for faster conversion
            df_data = [
                {
                    'timestamp': pd.to_datetime(item[0], unit='ms'),
                    'open': float(item[1]),
                    'high': float(item[2]),
                    'low': float(item[3]),
                    'close': float(item[4]),
                    'volume': float(item[5])
                }
                for item in data
            ]
            
            df = pd.DataFrame(df_data)
            df.set_index('timestamp', inplace=True)
            
            # Use efficient pandas operations
            df = df.astype({
                'open': np.float64,
                'high': np.float64,
                'low': np.float64,
                'close': np.float64,
                'volume': np.float64
            })
            
            return df
            
        except Exception as e:
            logger.error(f"Error processing OHLCV data for {symbol}: {e}")
            return None
    
    async def _process_ohlcv_task(self, symbol: str, task):
        """Process a single OHLCV fetch task"""
        try:
            return await task
        except Exception as e:
            logger.error(f"Error in OHLCV task for {symbol}: {e}")
            return e
    
    async def fetch_yahoo_quotes_batch(self, symbols: List[str]) -> pd.DataFrame:
        """Batch fetch quotes from Yahoo Finance"""
        logger.info(f"Batch fetching quotes for {len(symbols)} symbols")
        
        # Yahoo allows batch requests
        batch_size = 50
        all_results = []
        
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i:i + batch_size]
            batch_result = await self._fetch_yahoo_batch(batch)
            
            if batch_result is not None and not batch_result.empty:
                all_results.append(batch_result)
        
        if all_results:
            return pd.concat(all_results, ignore_index=True)
        else:
            return pd.DataFrame()
    
    async def _fetch_yahoo_batch(self, symbols: List[str]) -> Optional[pd.DataFrame]:
        """Fetch quotes for a batch of symbols"""
        symbols_str = ','.join(symbols)
        params = {
            'symbols': symbols_str,
            'region': 'US'
        }
        
        cache_ttl = 30  # Cache for 30 seconds
        
        url = 'https://query1.finance.yahoo.com/v7/finance/quote'
        
        if not getattr(self, 'enable_yahoo_finance', True):
            logger.info("Yahoo Finance is disabled. Checking cache in OptimizedDataCollector...")
            cache_key = self._get_cache_key(url, params)
            data = await self.cache.get(cache_key)
        else:
            data = await self.fetch_with_cache(url, params, cache_ttl, 'yahoo')
        
        if not data or 'quoteResponse' not in data or 'result' not in data['quoteResponse']:
            return None
        
        quotes = data['quoteResponse']['result']
        
        if not quotes:
            return None
        
        try:
            # Process using vectorized operations
            df = pd.json_normalize(quotes)
            
            # Select and rename columns efficiently
            desired_columns = ['symbol', 'regularMarketPrice', 'regularMarketChange', 
                             'regularMarketChangePercent', 'regularMarketVolume']
            available_columns = [col for col in desired_columns if col in df.columns]
            
            if available_columns:
                df = df[available_columns].copy()
            
            return df
            
        except Exception as e:
            logger.error(f"Error processing Yahoo quotes: {e}")
            return None
    
    async def collect_market_data_optimized(self, symbols: List[str], 
                                          data_types: List[str] = ['ohlcv', 'quotes']) -> Dict[str, Any]:
        """Collect market data with optimizations"""
        start_time = time.perf_counter()
        
        results = {}
        
        # Parallel collection of different data types
        tasks = []
        
        if 'ohlcv' in data_types:
            ohlcv_task = self.fetch_binance_ohlcv_batch(symbols)
            tasks.append(('ohlcv', ohlcv_task))
        
        if 'quotes' in data_types:
            quotes_task = self.fetch_yahoo_quotes_batch(symbols)
            tasks.append(('quotes', quotes_task))
        
        # Execute all tasks concurrently
        for data_type, task in tasks:
            try:
                result = await task
                results[data_type] = result
                logger.info(f"Collected {data_type} data for {len(symbols)} symbols")
            except Exception as e:
                logger.error(f"Error collecting {data_type} data: {e}")
                results[data_type] = None
        
        execution_time = time.perf_counter() - start_time
        
        # Add metadata
        results['_metadata'] = {
            'symbols': symbols,
            'data_types': data_types,
            'execution_time': execution_time,
            'timestamp': datetime.now().isoformat(),
            'performance_metrics': self._performance_metrics.copy()
        }
        
        logger.info(f"Market data collection completed in {execution_time:.2f}s")
        
        return results
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics"""
        metrics = self._performance_metrics.copy()
        
        # Calculate additional metrics
        if metrics['requests_total'] > 0:
            metrics['cache_hit_rate'] = metrics['requests_cached'] / metrics['requests_total']
            metrics['success_rate'] = (metrics['requests_total'] - metrics['requests_failed']) / metrics['requests_total']
        else:
            metrics['cache_hit_rate'] = 0.0
            metrics['success_rate'] = 0.0
        
        return metrics
    
    def optimize_for_production(self):
        """Apply production-specific optimizations"""
        # Increase concurrency for production
        self.max_concurrent_requests = 100
        self.semaphore = asyncio.Semaphore(self.max_concurrent_requests)
        
        # Reduce cache TTL for real-time data
        self.cache.default_ttl = 30
        
        # Enable aggressive rate limiting
        self.rate_limiters['binance'] = TokenBucketRateLimiter(rate=50, capacity=50)
        self.rate_limiters['yahoo'] = TokenBucketRateLimiter(rate=20, capacity=20)
        self.rate_limiters['alpha_vantage'] = TokenBucketRateLimiter(rate=10, capacity=10)
        
        logger.info("Applied production optimizations")


# Optimized feature engineer with vectorization
class OptimizedFeatureEngineer:
    """High-performance feature engineering with vectorized operations"""
    
    @staticmethod
    def calculate_technical_indicators_vectorized(df: pd.DataFrame) -> pd.DataFrame:
        """Calculate technical indicators using vectorized operations"""
        df = df.copy()
        
        # RSI with vectorized calculation
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        # Use rolling windows efficiently
        avg_gain = gain.rolling(window=14).mean()
        avg_loss = loss.rolling(window=14).mean()
        
        rs = avg_gain / avg_loss
        df['rsi'] = 100 - (100 / (1 + rs))
        
        # MACD with vectorized calculation
        ema_12 = df['close'].ewm(span=12).mean()
        ema_26 = df['close'].ewm(span=26).mean()
        df['macd'] = ema_12 - ema_26
        df['macd_signal'] = df['macd'].ewm(span=9).mean()
        df['macd_histogram'] = df['macd'] - df['macd_signal']
        
        # Bollinger Bands
        sma_20 = df['close'].rolling(window=20).mean()
        std_20 = df['close'].rolling(window=20).std()
        df['bb_upper'] = sma_20 + (std_20 * 2)
        df['bb_lower'] = sma_20 - (std_20 * 2)
        df['bb_width'] = (df['bb_upper'] - df['bb_lower']) / sma_20
        df['bb_percent'] = (df['close'] - df['bb_lower']) / (df['bb_upper'] - df['bb_lower'])
        
        # Moving averages (vectorized)
        for window in [5, 10, 20, 50]:
            df[f'sma_{window}'] = df['close'].rolling(window=window).mean()
            df[f'ema_{window}'] = df['close'].ewm(span=window).mean()
        
        # Price-based features (vectorized)
        df['price_change'] = df['close'].pct_change()
        df['high_low_ratio'] = df['high'] / df['low']
        df['close_open_ratio'] = df['close'] / df['open']
        
        # Volume features
        df['volume_sma_20'] = df['volume'].rolling(window=20).mean()
        df['volume_ratio'] = df['volume'] / df['volume_sma_20']
        
        return df
    
    @staticmethod
    def add_time_based_features(df: pd.DataFrame) -> pd.DataFrame:
        """Add time-based features efficiently"""
        df = df.copy()
        
        # Extract time components
        df['hour'] = df.index.hour
        df['day_of_week'] = df.index.dayofweek
        df['month'] = df.index.month
        df['quarter'] = df.index.quarter
        
        # Cyclical encoding for time features
        df['hour_sin'] = np.sin(2 * np.pi * df['hour'] / 24)
        df['hour_cos'] = np.cos(2 * np.pi * df['hour'] / 24)
        df['day_sin'] = np.sin(2 * np.pi * df['day_of_week'] / 7)
        df['day_cos'] = np.cos(2 * np.pi * df['day_of_week'] / 7)
        df['month_sin'] = np.sin(2 * np.pi * df['month'] / 12)
        df['month_cos'] = np.cos(2 * np.pi * df['month'] / 12)
        
        return df
    
    @staticmethod
    def calculate_lagged_features(df: pd.DataFrame, lags: Optional[List[int]] = None) -> pd.DataFrame:
        """Calculate lagged features efficiently"""
        if lags is None:
            lags = [1, 2, 3, 5, 10]
        df = df.copy()
        
        # Create lagged features
        for col in ['close', 'volume', 'rsi']:
            if col in df.columns:
                for lag in lags:
                    df[f'{col}_lag_{lag}'] = df[col].shift(lag)
        
        # Rolling statistics
        for window in [5, 10, 20]:
            if 'close' in df.columns:
                df[f'close_mean_{window}'] = df['close'].rolling(window=window).mean()
                df[f'close_std_{window}'] = df['close'].rolling(window=window).std()
                df[f'close_min_{window}'] = df['close'].rolling(window=window).min()
                df[f'close_max_{window}'] = df['close'].rolling(window=window).max()
        
        return df


if __name__ == "__main__":
    # Example usage
    async def main():
        collector = OptimizedDataCollector()
        
        try:
            await collector.start()
            
            # Collect data for multiple symbols
            symbols = ['BTCUSDT', 'ETHUSDT', 'AAPL', 'GOOGL']
            results = await collector.collect_market_data_optimized(symbols)
            
            print("Data collection results:")
            for data_type, data in results.items():
                if data_type != '_metadata':
                    print(f"  {data_type}: {len(data) if hasattr(data, '__len__') else 'N/A'} records")
            
            print(f"Performance metrics: {collector.get_performance_metrics()}")
            
        finally:
            await collector.stop()
    
    asyncio.run(main())