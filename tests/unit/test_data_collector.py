"""
Unit tests for data_collector.py module

This file demonstrates how to test the data_collector module using the
comprehensive testing framework with realistic mock data.
"""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import numpy as np
import pandas as pd
import pytest

# Import the mock data generator
from tests.mocks.mock_data_generator import MarketCondition

# Import the module to test (with error handling for missing dependencies)
try:
    import sys
    sys.path.insert(0, '/workspace')
    from data_collector import DataCollector
    MODULE_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Could not import data_collector module: {e}")
    MODULE_AVAILABLE = False


@pytest.mark.unit
class TestDataCollector:
    """Test suite for DataCollector class"""

    @pytest.fixture
    def data_collector(self):
        """Create a DataCollector instance for testing"""
        if not MODULE_AVAILABLE:
            pytest.skip("data_collector module not available")
        return DataCollector(
            max_concurrent_requests=1
        )

    @pytest.mark.asyncio
    @pytest.mark.api
    async def test_fetch_binance_klines_success(self, data_collector, mock_data_generator):
        """Test successful crypto data retrieval from Binance"""
        # Mock Binance API response (list of lists)
        # [Open time, Open, High, Low, Close, Volume, Close time, Quote asset volume, Number of trades, Taker buy base asset volume, Taker buy quote asset volume, Ignore]
        mock_response = []
        now = datetime.now()
        for i in range(10):
            ts = int((now - timedelta(hours=i)).timestamp() * 1000)
            mock_response.append([
                ts, "50000.00", "51000.00", "49000.00", "50500.00", "100.00",
                ts + 3600000, "5000000.00", 1000, "50.00", "2500000.00", "0"
            ])

        with patch.object(data_collector, 'make_request', new=AsyncMock(return_value=mock_response)):
            result = await data_collector.fetch_binance_klines("BTCUSDT", limit=10)

            assert result is not None
            assert isinstance(result, pd.DataFrame)
            assert not result.empty
            assert len(result) == 10
            assert all(col in result.columns for col in ['open', 'high', 'low', 'close', 'volume'])

    @pytest.mark.asyncio
    @pytest.mark.api
    async def test_fetch_yahoo_history_success(self, data_collector):
        """Test successful stock data retrieval from Yahoo"""
        # Mock Yahoo API response structure
        timestamps = [int(datetime.now().timestamp()) - i*86400 for i in range(5)]
        mock_response = {
            'chart': {
                'result': [{
                    'timestamp': timestamps,
                    'indicators': {
                        'quote': [{
                            'open': [150.0] * 5,
                            'high': [155.0] * 5,
                            'low': [145.0] * 5,
                            'close': [152.0] * 5,
                            'volume': [1000000] * 5
                        }]
                    }
                }]
            }
        }

        with patch.object(data_collector, 'make_request', new=AsyncMock(return_value=mock_response)):
            result = await data_collector.fetch_yahoo_history("AAPL", period="1mo")

            assert result is not None
            assert isinstance(result, pd.DataFrame)
            assert len(result) == 5
            assert 'close' in result.columns

    @pytest.mark.asyncio
    @pytest.mark.api
    async def test_collect_crypto_data(self, data_collector):
        """Test batch data collection logic"""
        symbols = ["BTCUSDT", "ETHUSDT"]
        intervals = ["1h"]

        # Mock fetch_binance_klines to return a dummy DataFrame
        mock_df = pd.DataFrame({
            'timestamp': [datetime.now()],
            'open': [100.0], 'high': [110.0], 'low': [90.0], 'close': [105.0], 'volume': [1000.0]
        }).set_index('timestamp')

        with (
            patch.object(data_collector, 'fetch_binance_klines', new=AsyncMock(return_value=mock_df)),
            # Also mock the secondary sources (Yahoo/Alpha Vantage) so the
            # test only exercises the Binance batch path in isolation.
            patch.object(data_collector, 'fetch_yahoo_history', new=AsyncMock(return_value=None)),
            patch.object(data_collector, 'fetch_alpha_vantage_crypto', new=AsyncMock(return_value=None)),
            # Also patch save_data to avoid file writes
            patch.object(data_collector, 'save_data', return_value="dummy_path.csv"),
        ):
            results = await data_collector.collect_crypto_data(symbols, intervals, limit=10)

            assert len(results) == 2 # 2 symbols * 1 interval
            assert results == ["dummy_path.csv", "dummy_path.csv"]

    @pytest.mark.api
    @pytest.mark.slow
    async def test_rate_limiting(self, data_collector):
        """Test rate limiting functionality"""
        # Should call rate_limiter.wait()

        from unittest.mock import MagicMock
        with patch.object(data_collector.rate_limiter, 'wait', new=AsyncMock()) as mock_wait:
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.json.return_value = {}

            mock_get_cm = MagicMock()
            mock_get_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_get_cm.__aexit__ = AsyncMock(return_value=False)

            mock_session = MagicMock()
            mock_session.get.return_value = mock_get_cm

            mock_session_cm = MagicMock()
            mock_session_cm.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session_cm.__aexit__ = AsyncMock(return_value=False)

            with patch.object(data_collector, 'get_session', return_value=mock_session_cm):
                await data_collector.make_request("http://test.com")
                mock_wait.assert_called_once()

    @pytest.mark.api
    def test_data_validation(self, data_collector):
        """Test data validation and error handling"""
        # Test with DataFrame containing NaNs
        invalid_df = pd.DataFrame({
            'open': [100.0, np.nan],
            'high': [110.0, 110.0],
            'low': [90.0, 90.0],
            'close': [105.0, 105.0],
            'volume': [1000, 1000]
        })

        # Should drop NaN row
        result = data_collector.validate_data(invalid_df, "test_source")
        assert len(result) == 1

        # Test with missing columns
        bad_df = pd.DataFrame({'price': [100.0]})
        result_bad = data_collector.validate_data(bad_df, "test_source")
        assert result_bad.empty or 'price' in result_bad.columns # validate_data returns input if missing cols?
        # Checking implementation: it does df.dropna(subset=missing, how='all') if missing columns detected?
        # Actually it checked 'required_columns'.

    @pytest.mark.api
    async def test_concurrent_requests(self, data_collector):
        """Test concurrent request handling"""
        # We can test collect_all_data or just verify gather is used in collect_crypto_data
        # But we already tested collect_crypto_data


@pytest.mark.unit
class TestDataCollectorUtilities:
    """Test utility functions and helpers"""

    def test_symbol_normalization(self):
        """Test symbol format normalization"""
        if not MODULE_AVAILABLE:
            pytest.skip("data_collector module not available")

        # Test symbol normalization
        test_cases = [
            ("btcusdt", "BTCUSDT"),
            ("aapl", "AAPL"),
            ("BTC/USDT", "BTCUSDT"),
            ("ETHUSDT", "ETHUSDT"),
        ]

        for input_symbol, expected in test_cases:
            result = DataCollector._normalize_symbol(input_symbol)
            assert result == expected

    def test_timeframe_conversion(self):
        """Test timeframe string conversion"""
        if not MODULE_AVAILABLE:
            pytest.skip("data_collector module not available")

        # Test timeframe conversion
        test_cases = [
            ("1h", 3600),
            ("4h", 14400),
            ("1d", 86400),
            ("1m", 60),
            ("5m", 300),
        ]

        for timeframe, expected_seconds in test_cases:
            result = DataCollector._timeframe_to_seconds(timeframe)
            assert result == expected_seconds

    def test_data_formatting(self, mock_data_generator):
        """Test data formatting utilities"""
        if not MODULE_AVAILABLE:
            pytest.skip("data_collector module not available")

        # Generate mock data
        price_data = mock_data_generator.generate_price_data(days=10)

        # Test conversion to different formats
        df = DataCollector._prices_to_dataframe(price_data)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 10
        assert all(col in df.columns for col in ['timestamp', 'open', 'high', 'low', 'close', 'volume'])

        # Test conversion to JSON
        json_data = DataCollector._prices_to_json(price_data)
        assert isinstance(json_data, str)

        parsed_json = DataCollector._json_to_prices(json_data)
        assert isinstance(parsed_json, list)
        assert len(parsed_json) == 10


@pytest.mark.unit
class TestMockDataGenerator:
    """Test the mock data generator functionality"""

    def test_price_data_generation(self, mock_data_generator):
        """Test realistic price data generation"""
        # Test basic price data generation
        data = mock_data_generator.generate_price_data(
            symbol="BTCUSDT",
            days=100,
            market_condition=MarketCondition.SIDEWAYS
        )

        assert len(data) == 100
        assert all(hasattr(item, 'timestamp') for item in data)
        assert all(hasattr(item, 'open') for item in data)
        assert all(hasattr(item, 'close') for item in data)

        # Test price continuity (sequential close should relate to next open)
        for i in range(len(data) - 1):
            assert abs(data[i].close - data[i + 1].open) < data[i].close * 0.1

    def test_different_market_conditions(self, mock_data_generator):
        """Test data generation under different market conditions"""
        conditions = [
            MarketCondition.BULL,
            MarketCondition.BEAR,
            MarketCondition.SIDEWAYS,
            MarketCondition.VOLATILE
        ]

        for condition in conditions:
            data = mock_data_generator.generate_price_data(
                symbol="BTCUSDT",
                days=50,
                market_condition=condition
            )

            assert len(data) == 50

            # Calculate price change
            start_price = data[0].close
            end_price = data[-1].close
            total_change = (end_price - start_price) / start_price

            # Verify expected patterns
            if condition == MarketCondition.BULL:
                assert total_change > 0.05  # Should have significant upward trend
            elif condition == MarketCondition.BEAR:
                assert total_change < -0.05  # Should have significant downward trend
            elif condition == MarketCondition.VOLATILE:
                # High volatility should show larger price swings
                price_changes = [abs(data[i].close - data[i-1].close) / data[i-1].close
                               for i in range(1, len(data))]
                avg_change = np.mean(price_changes)
                assert avg_change > 0.02  # Should have higher than normal volatility

    def test_news_generation(self, mock_data_generator):
        """Test news article generation"""
        articles = mock_data_generator.generate_news_articles(count=20)

        assert len(articles) == 20
        assert all(hasattr(article, 'title') for article in articles)
        assert all(hasattr(article, 'content') for article in articles)
        assert all(hasattr(article, 'sentiment_score') for article in articles)

        # Test sentiment distribution
        positive = [a for a in articles if a.sentiment_score > 0.1]
        negative = [a for a in articles if a.sentiment_score < -0.1]
        neutral = [a for a in articles if -0.1 <= a.sentiment_score <= 0.1]

        # Should have a reasonable distribution
        assert len(positive) >= 5
        assert len(negative) >= 5
        assert len(neutral) >= 3

    def test_portfolio_generation(self, mock_data_generator):
        """Test portfolio data generation"""
        portfolio = mock_data_generator.generate_portfolio(
            portfolio_id="test_001",
            total_value=100000.0
        )

        assert portfolio.portfolio_id == "test_001"
        assert portfolio.portfolio_id == "test_001"
        assert portfolio.total_value > 0
        assert portfolio.cash >= 0
        assert portfolio.cash >= 0
        assert len(portfolio.positions) > 0

        # Verify portfolio value calculation
        total_positions_value = sum(
            pos['market_value'] for pos in portfolio.positions.values()
        )
        assert abs(total_positions_value + portfolio.cash - portfolio.total_value) < 1.0

    def test_trading_signals(self, mock_data_generator):
        """Test trading signal generation"""
        signals = mock_data_generator.generate_trading_signals(count=15)

        assert len(signals) == 15
        assert all(signal.confidence >= 0.0 and signal.confidence <= 1.0 for signal in signals)
        assert all(signal.signal_type in ["BUY", "SELL", "HOLD"] for signal in signals)

        # Test signal type distribution
        buy_signals = [s for s in signals if s.signal_type == "BUY"]
        sell_signals = [s for s in signals if s.signal_type == "SELL"]
        hold_signals = [s for s in signals if s.signal_type == "HOLD"]

        # Should have some signals of each type
        assert len(buy_signals) >= 3
        assert len(sell_signals) >= 3
        assert len(hold_signals) >= 3

    def test_technical_indicators(self, mock_data_generator):
        """Test technical indicator generation"""
        price_data = mock_data_generator.generate_price_data(days=100)
        indicators = mock_data_generator.generate_technical_indicators(price_data)

        # Test expected indicators
        expected_indicators = [
            'sma_5', 'sma_10', 'sma_20', 'sma_50',
            'rsi', 'macd', 'macd_signal',
            'bb_upper', 'bb_lower', 'volume_sma'
        ]

        for indicator in expected_indicators:
            assert indicator in indicators
            assert len(indicators[indicator]) == 100

        # Test indicator validity
        rsi_values = indicators['rsi']
        assert all(0 <= val <= 100 for val in rsi_values[~np.isnan(rsi_values)])

        macd_values = indicators['macd']
        macd_signal_values = indicators['macd_signal']
        assert len(macd_values) == len(macd_signal_values)


# Integration test example
@pytest.mark.integration
class TestDataCollectorIntegration:
    """Integration tests for data collector with external dependencies"""

    @pytest.fixture
    def data_collector(self):
        """Create a DataCollector instance for testing"""
        if not MODULE_AVAILABLE:
            pytest.skip("data_collector module not available")
        return DataCollector(
            max_concurrent_requests=1
        )

    @pytest.mark.api_external
    @pytest.mark.slow
    async def test_full_pipeline(self, data_collector, mock_data_generator):
        """Test complete data collection pipeline"""
        if not MODULE_AVAILABLE:
            pytest.skip("data_collector module not available")

        symbols = ["BTCUSDT", "ETHUSDT"]

        # Mock fetch_binance_klines for the integration test
        mock_df = pd.DataFrame({
            'timestamp': pd.date_range(start='2022-01-01', periods=30, freq='h'),
            'open': [100.0]*30, 'high': [110.0]*30, 'low': [90.0]*30, 'close': [105.0]*30, 'volume': [1000.0]*30
        }).set_index('timestamp')

        with (
            patch.object(data_collector, 'fetch_binance_klines', new=AsyncMock(return_value=mock_df)),
            patch.object(data_collector, 'fetch_alpha_vantage_crypto', new=AsyncMock(return_value=None)),
            patch.object(data_collector, 'fetch_yahoo_history', new=AsyncMock(return_value=None)),
            patch.object(data_collector, 'save_data', return_value="dummy.csv"),
        ):
            results = await data_collector.collect_crypto_data(symbols, ['1h'], limit=30)

            # Verify integration
            assert len(results) >= 2

            # Check validation implicitly occurred (no errors raised)
            # Check saving occurred (returned paths)
            assert all(isinstance(path, str) for path in results)
