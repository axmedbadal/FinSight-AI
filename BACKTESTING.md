# Backtesting

`backtester.py` evaluates strategies on historical OHLCV data with explicit
transaction costs and a set of risk/return metrics. It is a research tool: a
backtest is a simulation, not evidence of future returns.

## Running a backtest

```bash
python main.py backtest --symbols BTCUSDT ETHUSDT
```

`main.py` seeds missing history, loads `1h` candles, wraps the strategy in
`AISignalStrategy`, and runs `Backtester.run_backtest()`. Reports are written
under `output/`.

For programmatic use:

```python
from backtester import Backtester, BacktestConfig, SMAStrategy

bt = Backtester(BacktestConfig(initial_capital=100_000, commission=0.001))
result = bt.run_backtest(data, SMAStrategy(short_window=10, long_window=30))
```

## Built-in strategies

| Class | Logic |
|:--|:--|
| `SMAStrategy` | Moving-average crossover |
| `RSIStrategy` | Oversold/overbought mean reversion |
| `MACDStrategy` | MACD/signal crossover |
| `CustomStrategy` | Declarative indicator conditions |
| `AISignalStrategy` | Delegates to the AI signal stack |

## Cost model

`BacktestConfig` defaults:

| Cost | Default |
|:--|:--:|
| Commission | 0.10% |
| Legacy fixed slippage | 0.05% |
| Spread | 0.02% |
| Adaptive slippage | `base_bps=5`, `impact_factor=10` bps per 1% of portfolio, capped at 50 bps |

The adaptive model in `slippage_model.py` overrides the legacy fixed slippage
when enabled, so results reflect pair/regime-dependent costs more realistically
than a flat assumption.

## Metrics

`calculate_performance_metrics()` returns a `PerformanceMetrics` object. The
available measures include:

1. Total return
2. Annualised return
3. Win rate
4. Profit factor
5. Average winning trade
6. Average losing trade
7. Expectancy
8. Maximum drawdown
9. Sharpe ratio
10. Sortino ratio
11. Calmar ratio
12. Recovery factor
13. Average holding period
14. Trade frequency
15. Fee impact
16. Slippage impact

Not every metric is meaningful for every dataset. A short sample, a strategy
with very few trades, or missing benchmark data can make annualised return,
Sharpe or Calmar unreliable. Treat those values as **N/A** rather than truth
when the inputs are thin.

## Validation methods

- **Walk-forward analysis** (`walk_forward_analysis`) — anchored/rolling
  in-sample/out-of-sample splits.
- **Monte Carlo simulation** (`monte_carlo_simulation`) — resampling of trade
  order to estimate dispersion.
- **Parameter optimisation** (`optimize_parameters`) — grid search or
  differential evolution.
- **Stress testing** (`stress_test`) — adverse return/volatility scenarios.
- **Meta-labeler walk-forward** — `meta_labeler.walk_forward_rounds` controls
  the stability check used by the integrity gate.

### Bias checklist

Before trusting a result, confirm:

- Signals are generated on close and filled on the **next** bar (no look-ahead).
- Features are computed only from data available at the decision time.
- Train/validation/test splits are chronological, not random.
- Parameters were chosen on in-sample data and checked out-of-sample.
- Fees and slippage are enabled.
- The universe is the one you would actually trade (no survivorship bias).
- The sample covers more than one market regime.

The code supports these practices, but it cannot enforce them for a custom
strategy. Review your strategy's `generate_signals()` for future information.

## Report generation

`ReportGenerator` writes an HTML report with equity, drawdown and returns
charts, plus a JSON summary. Matplotlib is imported lazily, so backtests that do
not generate charts do not pay the pyplot startup cost.

## Honest limitations

- Historical crypto data can contain gaps and exchange-specific artefacts.
- Simulated fills do not model order-book depth or queue position.
- The AI strategy's historical inputs may differ from live availability.
- Past simulated performance does not predict future results.

See [PERFORMANCE_BENCHMARK_REPORT.md](PERFORMANCE_BENCHMARK_REPORT.md) for
measured backtest runtime on the reference machine.
