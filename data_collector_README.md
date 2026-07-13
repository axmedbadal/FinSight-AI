# Financial Market Data Collector

A comprehensive Python library for collecting financial market data from multiple sources including Binance, Yahoo Finance, and Alpha Vantage.

## Features

### 🔄 Multi-Source Data Collection
- **Binance API**: Real-time cryptocurrency prices, OHLCV data
- **Yahoo Finance**: Stocks, ETFs, commodities, market indices
- **Alpha Vantage**: Forex pairs, additional crypto data, economic indicators

### ⚡ Async Operations
- Concurrent API calls using aiohttp
- Rate limiting and throttling
- Retry logic with exponential backoff
- Configurable concurrency limits

### 🛡️ Robust Error Handling
- Network timeout handling
- API rate limit detection
- Graceful degradation
- Comprehensive logging

### 📊 Data Validation
- Check for None/empty data
- Validate data types and ranges
- Clean and standardize formats
- Handle missing values

### 💾 Data Output
- Timestamped CSV/JSON files
- Organized storage in `data/raw/`
- Professional logging to file and console

## Installation

1. Install required dependencies:
```bash
pip install -r requirements.txt
```

2. The main dependencies include:
- `pandas>=2.3.0` - Data manipulation
- `aiohttp>=3.8.0` - Async HTTP client
- `yfinance>=0.2.0` - Yahoo Finance data
- `alpha-vantage>=2.3.0` - Alpha Vantage API
- `python-binance>=1.0.0` - Binance API client

## Quick Start

### Basic Usage

```python
import asyncio
from data_collector import DataCollector

async def collect_data():
    collector = DataCollector(max_concurrent_requests=5)
    
    try:
        # Collect cryptocurrency data
        crypto_files = await collector.collect_crypto_data(
            symbols=['BTCUSDT', 'ETHUSDT', 'ADAUSDT'],
            intervals=['1h', '4h'],
            limit=100
        )
        print(f"Collected {len(crypto_files)} crypto files")
        
        # Collect stock data
        stock_files = await collector.collect_stock_data(
            symbols=['AAPL', 'GOOGL', 'MSFT'],
            periods=['1y']
        )
        print(f"Collected {len(stock_files)} stock files")
        
        # Collect forex data
        forex_files = await collector.collect_forex_data(
            pairs=['EUR/USD', 'GBP/USD', 'USD/JPY']
        )
        print(f"Collected {len(forex_files)} forex files")
        
    finally:
        await collector.cleanup()

# Run the collection
asyncio.run(collect_data())
```

### Command Line Usage

```bash
# Test the collector with minimal data
python data_collector.py --mode test

# Collect crypto data only
python data_collector.py --mode crypto --symbols BTCUSDT ETHUSDT --intervals 1h 4h

# Collect stock data
python data_collector.py --mode stocks --symbols AAPL GOOGL MSFT

# Collect forex data
python data_collector.py --mode forex --symbols EUR/USD GBP/USD

# Collect everything
python data_collector.py --mode all
```

## API Reference

### DataCollector Class

#### Constructor
```python
DataCollector(max_concurrent_requests=10)
```
- `max_concurrent_requests`: Maximum number of concurrent API requests (default: 10)

#### Binance Methods

##### fetch_binance_ticker(symbol)
Fetch current price for a trading pair.

```python
ticker = await collector.fetch_binance_ticker('BTCUSDT')
# Returns: {'symbol': 'BTCUSDT', 'price': '43250.50'}
```

##### fetch_binance_klines(symbol, interval='1h', limit=500)
Fetch OHLCV data from Binance.

```python
klines = await collector.fetch_binance_klines('BTCUSDT', '1h', 100)
# Returns: DataFrame with columns ['timestamp', 'open', 'high', 'low', 'close', 'volume']
```

#### Yahoo Finance Methods

##### fetch_yahoo_quote(symbols)
Fetch current quotes for multiple symbols.

```python
quotes = await collector.fetch_yahoo_quote(['AAPL', 'GOOGL'])
# Returns: DataFrame with price and volume data
```

##### fetch_yahoo_history(symbol, period='1y', interval='1d')
Fetch historical data for a symbol.

```python
history = await collector.fetch_yahoo_history('AAPL', '1y', '1d')
# Returns: DataFrame with OHLCV data
```

#### Alpha Vantage Methods

##### fetch_alpha_vantage_forex(from_symbol, to_symbol, interval='60min')
Fetch forex data.

```python
forex_data = await collector.fetch_alpha_vantage_forex('EUR', 'USD', '60min')
# Returns: DataFrame with OHLC data
```

##### fetch_alpha_vantage_crypto(symbol, market='USD', interval='60min')
Fetch cryptocurrency data.

```python
crypto_data = await collector.fetch_alpha_vantage_crypto('BTC', 'USD', '60min')
# Returns: DataFrame with OHLCV data
```

##### fetch_alpha_vantage_indicators(indicator, **params)
Fetch economic indicators.

```python
wti_data = await collector.fetch_alpha_vantage_indicators('WTI')
# Returns: Dictionary with economic data
```

#### Collection Methods

##### collect_crypto_data(symbols=None, intervals=['1h'], limit=500)
Collect cryptocurrency data from all sources.

```python
files = await collector.collect_crypto_data(
    symbols=['BTCUSDT', 'ETHUSDT'],
    intervals=['1h', '4h'],
    limit=100
)
```

##### collect_stock_data(symbols=None, periods=['1y'])
Collect stock and index data.

```python
files = await collector.collect_stock_data(
    symbols=['AAPL', 'TSLA'],
    periods=['6mo', '1y']
)
```

##### collect_forex_data(pairs=None)
Collect forex data.

```python
files = await collector.collect_forex_data(
    pairs=['EUR/USD', 'GBP/USD']
)
```

##### collect_economic_indicators()
Collect economic indicators.

```python
files = await collector.collect_economic_indicators()
```

##### collect_all_data()
Collect data from all sources concurrently.

```python
results = await collector.collect_all_data()
# Returns: {'crypto': [...], 'stocks': [...], 'forex': [...], 'indicators': [...]}
```

## Configuration

### Symbol Lists
The collector comes with predefined symbol lists:
- `crypto_symbols`: Major cryptocurrency pairs (BTCUSDT, ETHUSDT, etc.)
- `forex_pairs`: Major forex pairs (EUR/USD, GBP/USD, etc.)
- `stock_symbols`: Major stock symbols (AAPL, GOOGL, etc.)
- `index_symbols`: Market indices (^GSPC, ^IXIC, etc.)

### Rate Limiting
Default rate limits:
- 20 requests per minute
- Configurable via `RateLimiter(max_calls, time_window)`

### Time Intervals
Supported timeframes:
- **Binance**: 1m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 3d, 1w, 1M
- **Yahoo**: 1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo, 3mo
- **Alpha Vantage**: 1min, 5min, 15min, 30min, 60min, daily

## Data Validation

The collector automatically validates data:
- Removes rows with all NaN values
- Filters out negative or zero prices
- Identifies unrealistic price movements (>50% change)
- Sorts data by timestamp
- Validates data types and ranges

## Error Handling

### Retry Logic
- 3 retry attempts with exponential backoff
- Automatic handling of HTTP 429 (rate limit) responses
- Timeout handling (30s total, 10s connect)

### Logging
- Comprehensive logging to file and console
- Log file: `data_collector.log`
- Log levels: INFO, WARNING, ERROR

### Graceful Degradation
- Continues processing if individual requests fail
- Reports successful and failed operations
- Returns partial results when some data is unavailable

## Examples

### Example 1: Crypto Trading Bot Data
```python
async def collect_trading_data():
    collector = DataCollector(max_concurrent_requests=5)
    
    # Get short-term data for trading
    crypto_files = await collector.collect_crypto_data(
        symbols=['BTCUSDT', 'ETHUSDT', 'ADAUSDT'],
        intervals=['5m', '15m', '1h'],
        limit=200  # Recent data only
    )
    
    # Get forex for BTC pairs
    forex_files = await collector.collect_forex_data(
        pairs=['EUR/USD', 'USD/JPY']
    )
    
    return crypto_files + forex_files
```

### Example 2: Portfolio Analysis Data
```python
async def collect_portfolio_data():
    collector = DataCollector(max_concurrent_requests=3)
    
    # Long-term historical data for analysis
    stock_files = await collector.collect_stock_data(
        symbols=['AAPL', 'MSFT', 'GOOGL', 'AMZN'],
        periods=['2y', '5y']  # Multiple time periods
    )
    
    # Add market indices for benchmarking
    index_files = await collector.collect_stock_data()
    # This automatically includes index data
    
    return stock_files + index_files
```

### Example 3: Economic Analysis Data
```python
async def collect_economic_data():
    collector = DataCollector(max_concurrent_requests=2)
    
    # Get economic indicators
    indicator_files = await collector.collect_economic_indicators()
    
    # Get forex data for currency analysis
    forex_files = await collector.collect_forex_data([
        'EUR/USD', 'GBP/USD', 'USD/JPY', 'USD/CHF'
    ])
    
    # Get gold and oil prices via Yahoo Finance
    commodity_files = await collector.collect_stock_data([
        'GLD',  # Gold ETF
        'USO',  # Oil ETF
        'DIA'   # Diamond ETF
    ])
    
    return indicator_files + forex_files + commodity_files
```

## File Output

Data is saved to `/workspace/data/raw/` with timestamps:

```
20251106_054310_crypto_binance_klines_BTCUSDT_1h.csv
20251106_054312_stocks_yahoo_history_AAPL_1y.csv
20251106_054315_forex_alpha_forex_EUR_USD.csv
20251106_054320_indicator_wti.json
```

## Testing

Run the test suite:

```bash
# Basic functionality tests
python test_data_collector.py

# Run usage examples
python data_collector_examples.py

# Test specific functionality
python -c "
import asyncio
from data_collector import DataCollector

async def test():
    collector = DataCollector(max_concurrent_requests=1)
    ticker = await collector.fetch_binance_ticker('BTCUSDT')
    print('Ticker test:', ticker)
    await collector.cleanup()

asyncio.run(test())
"
```

## Performance Considerations

### Rate Limiting
- Respect API rate limits to avoid being blocked
- Use lower concurrency for free APIs
- Implement delays between requests

### Memory Usage
- Process data in batches for large datasets
- Use appropriate DataFrame sizes
- Clear data after saving to files

### Network Efficiency
- Use session reuse for HTTP connections
- Implement connection pooling
- Handle timeouts gracefully

## Troubleshooting

### Common Issues

#### API Rate Limits
```
WARNING - Rate limit hit, waiting 1.00s before retry 1
```
**Solution**: Reduce `max_concurrent_requests` or add delays

#### Network Timeouts
```
ERROR - Timeout on attempt 1 for https://api.binance.com/api/v3/ticker/price
```
**Solution**: Increase timeout values or check network connectivity

#### Empty Data Response
```
WARNING - No valid data to save for symbol
```
**Solution**: Check symbol availability and API endpoints

#### Invalid Symbol Error
```
ERROR - Failed to fetch Binance ticker for INVALID_SYMBOL
```
**Solution**: Verify symbol formats and availability

### Debug Mode
Enable debug logging:
```python
import logging
logging.getLogger('data_collector').setLevel(logging.DEBUG)
```

## License

This project is open source. Please check the license file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## Support

For issues and questions:
- Check the log files for detailed error messages
- Review the examples for correct usage
- Test with minimal configurations first
- Report issues with sample code and error logs