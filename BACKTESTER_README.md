# Comprehensive Trading Strategy Backtester

A sophisticated backtesting framework for validating trading strategies with comprehensive performance metrics, risk analysis, optimization capabilities, and detailed reporting.

## Features

### 🚀 Core Backtesting
- **Historical Data Simulation**: Backtest strategies on historical market data
- **Multiple Timeframes**: Support for 1-minute, 1-hour, and daily data
- **Transaction Cost Modeling**: Realistic commission, slippage, and spread simulation
- **Position Management**: Full position tracking with entry/exit logic

### 📊 Performance Metrics
- **Return Metrics**: Total return, annualized return
- **Risk-Adjusted Metrics**: Sharpe ratio, Sortino ratio, Calmar ratio
- **Drawdown Analysis**: Maximum drawdown, drawdown duration
- **Trading Metrics**: Win rate, profit factor, trade statistics
- **Risk Metrics**: Value at Risk (VaR) at multiple confidence levels

### 🔬 Strategy Testing
- **Individual Signal Testing**: Test single indicators and signals
- **Combined Strategies**: Multi-signal strategy testing
- **Parameter Optimization**: Grid search and evolutionary optimization
- **Walk-Forward Analysis**: Time-series cross-validation
- **Monte Carlo Simulation**: Probabilistic performance analysis

### ⚠️ Risk Analysis
- **Portfolio Risk Metrics**: Beta, alpha, information ratio
- **Correlation Analysis**: Asset correlation tracking
- **Stress Testing**: Multiple market scenario testing
- **Regime Change Detection**: Performance degradation tracking

### 📈 Reporting & Visualization
- **Interactive HTML Reports**: Plotly-based interactive charts
- **Equity Curve Visualization**: Portfolio performance over time
- **Drawdown Analysis**: Visual drawdown representation
- **Monthly/Yearly Performance Tables**: Detailed performance breakdown
- **Risk Dashboard**: Comprehensive risk-adjusted metrics

### 🔄 Cross-Validation
- **Out-of-Sample Testing**: Train/test data splits
- **Time Series Cross-Validation**: Walk-forward validation
- **Performance Degradation Tracking**: Strategy robustness testing

### ⚙️ Optimization
- **Hyperparameter Tuning**: Automated parameter optimization
- **Multi-Objective Optimization**: Balance multiple performance metrics
- **Robustness Testing**: Strategy stability analysis

## Installation

### Requirements
Install the base requirements:
```bash
pip install -r requirements.txt
```

Install additional backtesting dependencies:
```bash
pip install -r backtester_requirements.txt
```

### Core Dependencies
- pandas >= 2.3.0
- numpy >= 1.26.0
- matplotlib >= 3.6.0
- plotly >= 5.14.0
- scipy >= 1.11.0
- scikit-learn >= 1.1.0
- yfinance >= 0.2.0 (for real market data)

## Quick Start

### Basic Usage

```python
from backtester import Backtester, BacktestConfig, SMAStrategy, create_sample_data

# Create sample data
data = create_sample_data('2020-01-01', '2024-01-01')

# Configure backtester
config = BacktestConfig(
    initial_capital=100000,
    commission=0.001,
    slippage=0.0005,
    risk_free_rate=0.02
)

# Initialize backtester
backtester = Backtester(config)

# Create strategy
strategy = SMAStrategy(20, 50)  # 20-day / 50-day SMA crossover

# Run backtest
result = backtester.run_backtest(data, strategy)

# Display results
metrics = result['performance_metrics']
print(f"Total Return: {metrics.total_return:.2%}")
print(f"Sharpe Ratio: {metrics.sharpe_ratio:.2f}")
print(f"Max Drawdown: {metrics.max_drawdown:.2%}")
```

### With Real Market Data

```python
import yfinance as yf

# Fetch real data
data = yf.download('AAPL', start='2020-01-01', end='2024-01-01')

# Run backtest
result = backtester.run_backtest(data, strategy)
```

### Generate Report

```python
from backtester import ReportGenerator

# Generate comprehensive report
report_generator = ReportGenerator()
report_path = report_generator.generate_report(backtester, strategy.name)
print(f"Report generated: {report_path}")
```

## Strategy Classes

### Available Strategies

1. **SMAStrategy**: Simple Moving Average Crossover
   ```python
   strategy = SMAStrategy(short_window=20, long_window=50)
   ```

2. **RSIStrategy**: RSI Mean Reversion
   ```python
   strategy = RSIStrategy(rsi_period=14, oversold=30, overbought=70)
   ```

3. **MACDStrategy**: MACD Momentum
   ```python
   strategy = MACDStrategy(fast=12, slow=26, signal=9)
   ```

### Custom Strategy

```python
from backtester import Strategy

class CustomStrategy(Strategy):
    def __init__(self, param1=10, param2=20):
        super().__init__("Custom", {'param1': param1, 'param2': param2})
    
    def generate_signals(self, data):
        # Your signal generation logic here
        signals = pd.Series(0, index=data.index)
        # ... implement your strategy logic ...
        return signals
    
    def get_position_size(self, data, signals, capital):
        # Your position sizing logic here
        positions = signals.copy()
        positions[positions != 0] = capital * 0.95
        return positions
```

## Advanced Features

### Parameter Optimization

```python
# Grid search optimization
optimization_result = backtester.optimize_parameters(
    data, SMAStrategy,
    {'short_window': [10, 15, 20], 'long_window': [40, 50, 60]},
    'sharpe_ratio',
    'grid'
)

print(f"Best parameters: {optimization_result['best_parameters']}")
print(f"Best score: {optimization_result['best_score']:.4f}")
```

### Walk-Forward Analysis

```python
# Walk-forward analysis
wfa_results = backtester.walk_forward_analysis(
    data, strategy,
    train_months=12,     # 12 months training
    test_months=3,       # 3 months testing
    step_months=1        # Step forward 1 month
)
```

### Monte Carlo Simulation

```python
# Monte Carlo simulation
mc_results = backtester.monte_carlo_simulation(
    data, strategy, 
    num_simulations=1000
)

print(f"Probability of profit: {(mc_results['cumulative_returns'][:, -1] > 1).mean():.2%}")
```

### Stress Testing

```python
# Stress testing
stress_results = backtester.stress_test(
    data, strategy,
    scenarios=[
        {'shock': -0.10, 'duration': 5},    # 10% shock for 5 days
        {'shock': -0.20, 'duration': 10},   # 20% shock for 10 days
        {'volatility_increase': 2.0}        # Double volatility
    ]
)
```

## Configuration Options

### BacktestConfig Parameters

```python
config = BacktestConfig(
    initial_capital=100000.0,      # Starting capital
    commission=0.001,              # Commission rate (0.1%)
    slippage=0.0005,              # Slippage (0.05%)
    spread=0.0002,                # Bid-ask spread (0.02%)
    risk_free_rate=0.02,          # Risk-free rate (2%)
    benchmark='^GSPC',            # Benchmark symbol
    max_drawdown_threshold=0.20,  # Max drawdown limit (20%)
    confidence_level=0.95,        # VaR confidence level (95%)
    rebalance_frequency='D',      # Rebalance frequency
    transaction_cost_model='linear' # Cost model type
)
```

## Performance Metrics

### Return Metrics
- **Total Return**: Overall portfolio return
- **Annualized Return**: Compound annual growth rate

### Risk Metrics
- **Volatility**: Annualized standard deviation
- **Sharpe Ratio**: Risk-adjusted return measure
- **Sortino Ratio**: Downside risk-adjusted return
- **Maximum Drawdown**: Largest peak-to-trough decline
- **Calmar Ratio**: Return/maximum drawdown ratio

### Trading Metrics
- **Win Rate**: Percentage of profitable trades
- **Profit Factor**: Gross profit/gross loss ratio
- **VaR**: Value at Risk at specified confidence levels

## Demo Script

Run the comprehensive demo to see all features:

```bash
python backtester_demo.py
```

The demo includes:
1. Sample data backtesting
2. Real market data testing
3. Parameter optimization
4. Walk-forward analysis
5. Monte Carlo simulation
6. Stress testing
7. Report generation

## Output Files

### Reports Location
- HTML reports: `output/reports/backtest_report_[strategy]_[timestamp].html`
- JSON summaries: `output/reports/backtest_report_[strategy]_[timestamp].json`
- Charts: `output/reports/charts/`

### Report Contents
- Performance metrics dashboard
- Interactive equity curve
- Drawdown analysis
- Monthly returns table
- Trade history
- Risk analysis charts

## Examples

### Multi-Strategy Comparison

```python
strategies = [
    SMAStrategy(20, 50),
    RSIStrategy(14, 30, 70),
    MACDStrategy(12, 26, 9)
]

results = {}
for strategy in strategies:
    result = backtester.run_backtest(data, strategy)
    results[strategy.name] = result
    
    metrics = result['performance_metrics']
    print(f"{strategy.name}: Return={metrics.total_return:.2%}, Sharpe={metrics.sharpe_ratio:.2f}")
```

### Portfolio Analysis

```python
# Analyze multiple assets
assets = ['AAPL', 'MSFT', 'GOOGL']
portfolio_results = {}

for asset in assets:
    data = yf.download(asset, start='2020-01-01', end='2024-01-01')
    result = backtester.run_backtest(data, strategy)
    portfolio_results[asset] = result

# Calculate portfolio metrics
portfolio_return = sum(r['performance_metrics'].total_return for r in portfolio_results.values()) / len(assets)
```

## Error Handling

The backtester includes comprehensive error handling for:
- Missing data columns
- Invalid date ranges
- Strategy parameter validation
- Performance calculation edge cases

## Logging

Enable detailed logging:

```python
import logging
logging.basicConfig(level=logging.INFO)
```

## Best Practices

1. **Data Quality**: Ensure data is clean and properly formatted
2. **Strategy Validation**: Test strategies on out-of-sample data
3. **Risk Management**: Use appropriate position sizing
4. **Transaction Costs**: Include realistic trading costs
5. **Robustness Testing**: Use multiple validation methods

## Limitations

- Single asset backtesting (can be extended to portfolios)
- Fixed position sizing strategies included by default
- No support for complex derivatives strategies
- Limited to price-based strategies (can be extended)

## Extensions

The system can be extended with:
- Multi-asset portfolio backtesting
- Options and futures strategies
- Machine learning-based strategies
- Real-time strategy deployment
- Portfolio optimization integration

## License

This backtester is part of the Financial AI System project.

## Support

For issues and questions:
1. Check the demo script for usage examples
2. Review the strategy base class for implementation patterns
3. Verify data format requirements
4. Ensure all dependencies are installed

---

*Generated on 2025-11-06 by the Financial AI System*