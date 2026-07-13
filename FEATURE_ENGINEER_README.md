# Feature Engineer Documentation

## Overview

The `feature_engineer.py` module provides comprehensive feature engineering capabilities for financial data analysis. It implements technical indicators, feature preparation, and multi-timeframe analysis with a focus on performance optimization and data quality validation.

## Features Implemented

### 1. Technical Indicators
- **RSI (Relative Strength Index)**: Momentum oscillator measuring speed and magnitude of price changes
- **MACD**: Moving Average Convergence Divergence with signal line and histogram
- **Bollinger Bands**: Upper, middle, lower bands with width and percent position
- **Moving Averages**: SMA and EMA for multiple periods (5, 10, 20, 50, 200)
- **Stochastic Oscillator**: %K and %D for momentum analysis
- **Williams %R**: Momentum indicator measuring overbought/oversold levels
- **CCI (Commodity Channel Index)**: Price deviation from statistical mean
- **ATR (Average True Range)**: Volatility measure using true range
- **Volume Indicators**: VPT, OBV, volume SMA, volume ratio

### 2. Feature Engineering Categories

#### Momentum Features
- Price momentum across multiple timeframes (1, 3, 5, 10, 20 periods)
- Log returns and percentage changes
- High-low ratios for trend analysis

#### Volatility Features
- Rolling volatility calculations
- Realized volatility (annualized)
- GARCH-like squared returns
- Price range ratios

#### Volume-Price Relationship Features
- Volume-price correlation
- Volume-weighted average price (VWAP)
- Volume momentum
- Accumulation/Distribution line

#### Market Structure Features
- Support and resistance levels
- Trend strength indicators
- Market regime detection (high/low volatility)
- Price position relative to moving averages

#### Lagged Features
- Time-delayed versions of key indicators
- Multiple lag periods (1, 2, 3, 5, 10)

### 3. Data Preprocessing
- **Missing Value Handling**: Forward fill, backward fill, interpolation, or drop
- **Normalization**: Standard, MinMax, or Robust scaling
- **Feature Selection**: Removes constant and highly correlated features
- **Data Validation**: Quality checks for anomalies and edge cases

### 4. Multi-timeframe Analysis
- Support for multiple timeframes (1m, 5m, 15m, 30m, 1h, 4h, 1d, 1w, 1M)
- Cross-timeframe feature alignment
- Multi-timeframe consensus signals

## Usage Examples

### Basic Usage
```python
from feature_engineer import FeatureEngineer, create_sample_data

# Create sample data
data = create_sample_data('1h', 500)

# Initialize feature engineer
fe = FeatureEngineer(output_dir="data/processed/features")

# Process data
features_df = fe.process_dataset(data, symbol="AAPL")

print(f"Generated {len(features_df.columns)} features")
```

### Advanced Usage
```python
# Custom processing with specific parameters
features_df = fe.process_dataset(
    df=data, 
    symbol="BTCUSD",
    target_column="close",  # For feature selection
    save_features=True
)

# Batch processing multiple symbols
data_dict = {
    "AAPL": apple_data,
    "GOOGL": google_data,
    "BTCUSD": btc_data
}

results = fe.batch_process(data_dict, symbols=list(data_dict.keys()))
```

### Custom Technical Indicators
```python
# Access individual indicator calculations
indicators = TechnicalIndicators()

# RSI calculation
rsi = indicators.rsi(prices_data['close'], window=14)

# MACD calculation
macd_data = indicators.macd(prices_data['close'], fast=12, slow=26, signal=9)

# Bollinger Bands
bb_data = indicators.bollinger_bands(prices_data['close'], window=20, num_std=2)
```

## File Structure

```
data/processed/features/
├── features_{SYMBOL}_{TIMESTAMP}.csv      # Feature matrix
└── feature_summary_{SYMBOL}_{TIMESTAMP}.txt # Feature documentation
```

## Performance Optimizations

### Vectorized Operations
- All calculations use pandas/numpy vectorized operations
- Efficient rolling window computations
- Memory-efficient processing with chunking support

### Parallel Processing
- Batch processing with ThreadPoolExecutor
- Configurable worker processes
- Concurrent feature calculation

### Memory Management
- Efficient data types (float32 for large datasets)
- Automatic garbage collection
- Streaming processing for large files

## Data Validation

### Quality Checks
- Missing value detection
- Zero volume identification
- Price anomaly detection (high < low)
- Extreme return flagging
- Negative price validation

### Sanity Checks
- Indicator value ranges (RSI: 0-100, etc.)
- Statistical outliers detection
- Data consistency validation

## Configuration Options

### Timeframe Support
- **Intraday**: 1m, 5m, 15m, 30m
- **Daily**: 1h, 4h, 1d
- **Weekly**: 1w
- **Monthly**: 1M

### Indicator Parameters
```python
# Customizable indicator windows
rsi_window = 14
macd_fast = 12
macd_slow = 26
bb_window = 20
atr_window = 14
```

### Feature Selection
```python
# Correlation and variance thresholds
correlation_threshold = 0.95
variance_threshold = 0.01
```

## Integration with ML Models

### Feature Export
Features are automatically saved in CSV format with:
- Timestamp index
- All engineered features
- Proper naming convention
- Metadata in summary file

### Model-Ready Data
```python
# Features are ready for ML models
X = features_df.drop(['close', 'open', 'high', 'low'], axis=1)
y = features_df['close'].shift(-1)  # Next period prediction target

# Time series split for validation
from sklearn.model_selection import TimeSeriesSplit
tscv = TimeSeriesSplit(n_splits=5)
```

## Error Handling

### Robust Processing
- Graceful handling of missing data
- Invalid price data filtering
- Automatic fallback calculations
- Comprehensive error logging

### Data Quality Reporting
- Detailed validation reports
- Anomaly detection
- Feature quality metrics
- Processing statistics

## Best Practices

### Data Preparation
1. Ensure OHLCV data quality
2. Handle missing timestamps
3. Verify data frequency consistency
4. Check for data gaps

### Feature Selection
1. Remove highly correlated features
2. Consider domain knowledge
3. Use feature importance scores
4. Validate with cross-validation

### Model Training
1. Use time series splits
2. Feature scaling for algorithms
3. Regular feature importance evaluation
4. Monitor feature drift

## Troubleshooting

### Common Issues
1. **Missing Data**: Use appropriate fill methods
2. **Memory Errors**: Process data in chunks
3. **Performance**: Enable parallel processing
4. **Data Quality**: Check validation reports

### Performance Tuning
1. Adjust batch size for large datasets
2. Use appropriate data types
3. Enable parallel processing
4. Optimize memory usage

## API Reference

### FeatureEngineer Class
- `__init__(output_dir)`: Initialize with output directory
- `process_dataset(df, symbol, target_column, save_features)`: Complete feature pipeline
- `batch_process(data_dict, symbols)`: Process multiple datasets
- `calculate_all_indicators(df)`: Calculate technical indicators
- `create_momentum_features(df)`: Generate momentum features
- `create_volatility_features(df)`: Generate volatility features
- `handle_missing_values(df, method)`: Clean missing data
- `normalize_features(df, method)`: Scale features
- `feature_selection(df, target_column)`: Select relevant features

### TechnicalIndicators Class
- `rsi(prices, window)`: Relative Strength Index
- `macd(prices, fast, slow, signal)`: MACD indicators
- `bollinger_bands(prices, window, num_std)`: Bollinger Bands
- `moving_averages(prices, windows)`: Multiple moving averages
- `stochastic(high, low, close, k_window, d_window)`: Stochastic oscillator
- `williams_r(high, low, close, window)`: Williams %R
- `cci(high, low, close, window)`: Commodity Channel Index
- `atr(high, low, close, window)`: Average True Range
- `volume_indicators(volume, close, window)`: Volume-based indicators

## Changelog

### Version 1.0 (2025-11-06)
- Initial release with comprehensive feature engineering
- All technical indicators implemented
- Multi-timeframe support
- Batch processing capabilities
- Data validation and quality checks
- Performance optimizations
- Comprehensive documentation