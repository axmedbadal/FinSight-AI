"""
Pytest Configuration and Fixtures for FinSight AI Testing Framework

This module provides pytest fixtures and configuration for testing all FinSight AI modules.
"""

import pytest
import asyncio
import tempfile
import os
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from typing import AsyncGenerator, Generator
import pandas as pd
import numpy as np

# Add the parent directory to Python path to import FinSight modules
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import our mock data generator
from tests.mocks.mock_data_generator import (
    MockDataGenerator, 
    get_test_data_generator,
    MarketCondition,
    NewsType
)

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir

@pytest.fixture
def mock_data_generator():
    """Get a mock data generator with deterministic seed"""
    return get_test_data_generator(seed=42)

@pytest.fixture
def sample_price_data(mock_data_generator):
    """Generate sample price data for testing"""
    return mock_data_generator.generate_price_data(
        symbol="BTCUSDT",
        days=100,
        market_condition=MarketCondition.SIDEWAYS
    )

@pytest.fixture
def sample_news_articles(mock_data_generator):
    """Generate sample news articles for testing"""
    return mock_data_generator.generate_news_articles(count=25)

@pytest.fixture
def sample_portfolio(mock_data_generator):
    """Generate sample portfolio for testing"""
    return mock_data_generator.generate_portfolio(portfolio_id="test_portfolio")

@pytest.fixture
def sample_trading_signals(mock_data_generator):
    """Generate sample trading signals for testing"""
    return mock_data_generator.generate_trading_signals(count=15)

@pytest.fixture
def sample_trading_history(mock_data_generator):
    """Generate sample trading history for testing"""
    return mock_data_generator.generate_trading_history(trades=50)

@pytest.fixture
def sample_technical_indicators(mock_data_generator, sample_price_data):
    """Generate sample technical indicators for testing"""
    return mock_data_generator.generate_technical_indicators(sample_price_data)

# Fixtures for mocking external APIs and services
@pytest.fixture
def mock_binance_client():
    """Mock Binance API client"""
    mock_client = Mock()
    mock_client.get_symbol_price_ticker = Mock()
    mock_client.get_klines = Mock()
    mock_client.get_account = Mock()
    mock_client.create_order = Mock()
    return mock_client

@pytest.fixture
def mock_yfinance():
    """Mock Yahoo Finance client"""
    mock_yf = Mock()
    mock_yf.download = Mock()
    mock_yf.Ticker = Mock()
    return mock_yf

@pytest.fixture
def mock_newsapi():
    """Mock NewsAPI client"""
    mock_api = Mock()
    mock_api.get_news = Mock()
    mock_api.get_sources = Mock()
    return mock_api

@pytest.fixture
def mock_transformers():
    """Mock transformers library"""
    mock_pipeline = Mock()
    mock_pipeline.return_value = [
        {"label": "POSITIVE", "score": 0.8},
        {"label": "NEGATIVE", "score": 0.2}
    ]
    return mock_pipeline

@pytest.fixture
def mock_torch():
    """Mock PyTorch library"""
    mock_torch = Mock()
    mock_torch.tensor = Mock()
    mock_torch.nn = Mock()
    mock_torch.optim = Mock()
    mock_torch.cuda = Mock()
    mock_torch.cuda.is_available = Mock(return_value=False)
    return mock_torch

@pytest.fixture
def mock_pandas():
    """Mock pandas with basic DataFrame functionality"""
    mock_pd = Mock(spec=pd.DataFrame)
    mock_pd.head = Mock()
    mock_pd.tail = Mock()
    mock_pd.describe = Mock()
    mock_pd.info = Mock()
    mock_pd.corr = Mock()
    mock_pd.rolling = Mock()
    mock_pd.ewm = Mock()
    mock_pd.diff = Mock()
    mock_pd.where = Mock()
    return mock_pd

# Fixtures for different market conditions
@pytest.fixture
def bull_market_data(mock_data_generator):
    """Generate bull market price data"""
    return mock_data_generator.generate_price_data(
        market_condition=MarketCondition.BULL,
        days=200
    )

@pytest.fixture
def bear_market_data(mock_data_generator):
    """Generate bear market price data"""
    return mock_data_generator.generate_price_data(
        market_condition=MarketCondition.BEAR,
        days=200
    )

@pytest.fixture
def volatile_market_data(mock_data_generator):
    """Generate volatile market price data"""
    return mock_data_generator.generate_price_data(
        market_condition=MarketCondition.VOLATILE,
        days=100
    )

# Fixtures for error scenarios
@pytest.fixture
def error_scenarios():
    """Define common error scenarios for testing"""
    return {
        "network_timeout": "Request timeout",
        "rate_limit": "Rate limit exceeded",
        "invalid_symbol": "Invalid symbol",
        "insufficient_funds": "Insufficient balance",
        "api_error": "API service unavailable",
        "data_corruption": "Data corrupted"
    }

@pytest.fixture
def mock_api_responses():
    """Define mock API responses for different scenarios"""
    return {
        "success": {"status": "success", "data": []},
        "timeout": {"status": "timeout", "message": "Request timeout"},
        "rate_limited": {"status": "rate_limited", "message": "Rate limit exceeded"},
        "error": {"status": "error", "message": "Internal server error"},
        "empty_data": {"status": "success", "data": []}
    }

# Async fixtures for testing async functions
@pytest.fixture
async def async_data_collector():
    """Mock async data collector"""
    class MockAsyncDataCollector:
        def __init__(self):
            self.data_buffer = []
        
        async def collect_data(self, symbol: str) -> dict:
            await asyncio.sleep(0.1)  # Simulate async operation
            return {"symbol": symbol, "data": "mock_data"}
        
        async def batch_collect(self, symbols: list) -> list:
            tasks = [self.collect_data(symbol) for symbol in symbols]
            return await asyncio.gather(*tasks)
        
        def add_to_buffer(self, data: dict):
            self.data_buffer.append(data)
        
        def get_buffer(self) -> list:
            return self.data_buffer.copy()
    
    return MockAsyncDataCollector()

@pytest.fixture
async def async_news_analyzer():
    """Mock async news analyzer"""
    class MockAsyncNewsAnalyzer:
        def __init__(self):
            self.processed_articles = []
        
        async def analyze_article(self, article: dict) -> dict:
            await asyncio.sleep(0.05)  # Simulate processing time
            return {
                "article": article,
                "sentiment": {"score": 0.5, "label": "neutral"},
                "keywords": ["test", "financial"],
                "processed_at": "mock_timestamp"
            }
        
        async def batch_analyze(self, articles: list) -> list:
            tasks = [self.analyze_article(article) for article in articles]
            return await asyncio.gather(*tasks)
        
        def get_processed_count(self) -> int:
            return len(self.processed_articles)
    
    return MockAsyncNewsAnalyzer()

# Performance testing fixtures
@pytest.fixture
def performance_monitor():
    """Monitor performance metrics during tests"""
    import time
    import psutil
    import threading
    
    class PerformanceMonitor:
        def __init__(self):
            self.metrics = {
                "start_time": None,
                "end_time": None,
                "cpu_usage": [],
                "memory_usage": [],
                "execution_time": None
            }
            self.monitoring = False
        
        def start(self):
            self.metrics["start_time"] = time.time()
            self.monitoring = True
            self._monitor_system_resources()
        
        def stop(self):
            self.metrics["end_time"] = time.time()
            self.metrics["execution_time"] = self.metrics["end_time"] - self.metrics["start_time"]
            self.monitoring = False
        
        def _monitor_system_resources(self):
            """Monitor system resources in background thread"""
            while self.monitoring:
                cpu_percent = psutil.cpu_percent()
                memory_percent = psutil.virtual_memory().percent
                self.metrics["cpu_usage"].append(cpu_percent)
                self.metrics["memory_usage"].append(memory_percent)
                time.sleep(0.1)  # Sample every 100ms
        
        def get_summary(self) -> dict:
            if not self.metrics["start_time"] or not self.metrics["end_time"]:
                return {"error": "Monitor was not started/stopped"}
            
            return {
                "execution_time_seconds": self.metrics["execution_time"],
                "avg_cpu_usage": np.mean(self.metrics["cpu_usage"]) if self.metrics["cpu_usage"] else 0,
                "peak_cpu_usage": max(self.metrics["cpu_usage"]) if self.metrics["cpu_usage"] else 0,
                "avg_memory_usage": np.mean(self.metrics["memory_usage"]) if self.metrics["memory_usage"] else 0,
                "peak_memory_usage": max(self.metrics["memory_usage"]) if self.metrics["memory_usage"] else 0,
                "samples_count": len(self.metrics["cpu_usage"])
            }
    
    return PerformanceMonitor()

# Configuration fixtures
@pytest.fixture
def test_config():
    """Test configuration settings"""
    return {
        "api": {
            "binance": {"api_key": "test_key", "api_secret": "test_secret"},
            "newsapi": {"api_key": "test_news_key"},
            "alpha_vantage": {"api_key": "test_alpha_key"},
            "yahoo_finance": {"enabled": True}
        },
        "trading": {
            "default_symbols": ["BTCUSDT", "ETHUSDT", "AAPL"],
            "max_position_size": 0.2,
            "stop_loss_percent": 0.05,
            "take_profit_percent": 0.1
        },
        "ml": {
            "model_path": "/tmp/test_models",
            "batch_size": 32,
            "learning_rate": 0.001,
            "epochs": 10
        },
        "logging": {
            "level": "DEBUG",
            "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        }
    }

# Database fixtures for testing
@pytest.fixture
def mock_database():
    """Mock database connection and operations"""
    class MockDatabase:
        def __init__(self):
            self.data = {
                "prices": [],
                "news": [],
                "signals": [],
                "portfolios": [],
                "trades": []
            }
            self.connected = False
        
        def connect(self):
            self.connected = True
            return self
        
        def disconnect(self):
            self.connected = False
        
        def insert_price_data(self, data):
            self.data["prices"].append(data)
        
        def get_price_data(self, symbol, limit=100):
            return [item for item in self.data["prices"] if item.get("symbol") == symbol][-limit:]
        
        def insert_news(self, news):
            self.data["news"].append(news)
        
        def get_news(self, symbol, limit=50):
            return [item for item in self.data["news"] if symbol in item.get("symbols", [])][-limit:]
        
        def insert_signal(self, signal):
            self.data["signals"].append(signal)
        
        def get_signals(self, symbol, limit=10):
            return [item for item in self.data["signals"] if item.get("symbol") == symbol][-limit:]
        
        def clear_all(self):
            for key in self.data:
                self.data[key] = []
    
    return MockDatabase()

# Additional utility fixtures
@pytest.fixture
def mock_time():
    """Mock datetime for consistent testing"""
    from datetime import datetime
    fixed_time = datetime(2025, 1, 1, 12, 0, 0)
    
    with patch('datetime.datetime') as mock_datetime:
        mock_datetime.now.return_value = fixed_time
        mock_datetime.fromtimestamp.return_value = fixed_time
        yield mock_datetime

@pytest.fixture
def mock_random():
    """Mock random for deterministic testing"""
    with patch('random.random') as mock_random, \
         patch('random.uniform') as mock_uniform, \
         patch('random.choice') as mock_choice, \
         patch('random.sample') as mock_sample:
        
        # Set deterministic return values
        mock_random.return_value = 0.5
        mock_uniform.return_value = 0.5
        mock_choice.side_effect = lambda x: x[0] if x else None
        mock_sample.side_effect = lambda x, k: x[:k] if k <= len(x) else x
        
        yield {
            'random': mock_random,
            'uniform': mock_uniform,
            'choice': mock_choice,
            'sample': mock_sample
        }

@pytest.fixture
def mock_numpy():
    """Mock numpy for deterministic testing"""
    with patch('numpy.random.seed') as mock_seed, \
         patch('numpy.random.normal') as mock_normal, \
         patch('numpy.random.uniform') as mock_uniform:
        
        mock_normal.return_value = np.array([0.1, -0.05, 0.2])
        mock_uniform.return_value = np.array([0.5, 0.3, 0.7])
        
        yield {
            'seed': mock_seed,
            'normal': mock_normal,
            'uniform': mock_uniform
        }

# Mark definitions for test categorization
def pytest_configure(config):
    """Configure custom pytest markers"""
    config.addinivalue_line("markers", "fast: quick pure-HTTP endpoint tests (no subprocess)")
    config.addinivalue_line("markers", "unit: mark test as unit test")
    config.addinivalue_line("markers", "integration: mark test as integration test")
    config.addinivalue_line("markers", "performance: mark test as performance test")
    config.addinivalue_line("markers", "slow: mark test as slow running")
    config.addinivalue_line("markers", "async: mark test as async test")
    config.addinivalue_line("markers", "api: mark test as API test")
    config.addinivalue_line("markers", "ml: mark test as machine learning test")
    config.addinivalue_line("markers", "trading: mark test as trading functionality test")
    config.addinivalue_line("markers", "risk: mark test as risk management test")

# Test environment setup
@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """Setup test environment once per test session"""
    print("Setting up FinSight AI test environment...")
    
    # Create necessary directories
    test_dirs = [
        "/tmp/finsight_test_data",
        "/tmp/finsight_test_logs", 
        "/tmp/finsight_test_models"
    ]
    
    for test_dir in test_dirs:
        os.makedirs(test_dir, exist_ok=True)
    
    # Set environment variables for testing
    os.environ["FINIGHT_TEST_MODE"] = "true"
    os.environ["FINIGHT_LOG_LEVEL"] = "DEBUG"
    os.environ["FINIGHT_DATA_PATH"] = "/tmp/finsight_test_data"
    
    yield
    
    # Cleanup after all tests
    print("Cleaning up FinSight AI test environment...")
    
    # Clean up test directories
    import shutil
    for test_dir in test_dirs:
        if os.path.exists(test_dir):
            shutil.rmtree(test_dir)
    
    # Remove test environment variables
    test_env_vars = ["FINIGHT_TEST_MODE", "FINIGHT_LOG_LEVEL", "FINIGHT_DATA_PATH"]
    for var in test_env_vars:
        os.environ.pop(var, None)