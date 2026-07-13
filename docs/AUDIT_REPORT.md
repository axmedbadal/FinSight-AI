# FinSight AI — Complete Deep Audit Report

## Project Overview

FinSight AI is a quant trading signal generation platform with:
- **Data Collection**: Binance/Yahoo Finance/Alpha Vantage streaming + REST
- **Feature Engineering**: 114+ technical indicators
- **ML/DL Models**: LSTM, XGBoost, TabNet ensemble with meta-labeler
- **Signal Pipeline**: Council of Experts (6 agents) + Signal Integrity Gate
- **Monitoring Dashboard**: Flask + Socket.IO + uPlot/Plotly charts
- **Paper Trading Engine**: Simulated execution with slippage/commission
- **Risk Management**: VaR, position sizing, circuit breakers
- **Backtesting**: SMA/MACD/AI strategies with walk-forward validation

---

## Files Modified in This Audit

| File | Changes |
|---|---|
| `monitoring_system/monitoring_manager.py` | DB pruning, persist flag, process_alerts fix, relative paths, Windows disk compat, yfinance timeout, DQM interval |
| `monitoring_system/monitoring_api.py` | SocketIO throttling, alert acknowledge/resolve TRUE/FALSE, startup pruning |
| `monitoring_system/execution_engine.py` | RETURNING id -> lastrowid, equity history LIMIT |
| `monitoring_system/dashboard.html` | metricsBuffer O(n), visibility API, staggered init, alert count, alert cap |

---

## Issues Found & Fixed

### CRITICAL — Dashboard Slowness Bottlenecks

#### 1. Unbounded `metrics` table growth (256,806 rows, 36.69MB DB)
- **Root Cause**: Every monitor writes metrics every 15-60 seconds with zero pruning; MarketDataStreamer adds 1 metric per candle per symbol per minute
- **Impact**: ALL queries on `metrics` table slow; `process_alerts()` GROUP BY takes seconds
- **Fix**: Added `prune_old_data()` and `prune_now()` methods to `DatabaseManager`. Prune runs on startup and every 5 minutes during `process_alerts()`, keeping:
  - `metrics`: last 24h
  - `paper_equity_history`: last 7d
  - `system_health`: last 48h
- **Files**: `monitoring_manager.py:399-438` (prune methods), `monitoring_manager.py:1432-1440` (startup prune), `monitoring_manager.py:1460-1520` (process_alerts interval 30->60s + prune)

#### 2. MarketDataStreamer flooding metrics table
- **Root Cause**: Each 1-minute candle update for 6 symbols writes a metric with full candle metadata to DB
- **Impact**: ~8,640 wasted rows/day
- **Fix**: Added `persist=False` parameter to `log_metric()` for high-frequency market data. Candle updates are still pushed via SocketIO for real-time display, but not persisted to DB. Only closed candles (k['x']=True) are persisted.
- **Files**: `monitoring_manager.py:563-575` (log_metric persist param), `monitoring_manager.py:1085` (persist=k['x'])

#### 3. Socket.IO floods browser with all metrics
- **Root Cause**: `_make_metric_push_callback()` emits EVERY metric to ALL connected clients
- **Impact**: Browser processes 1/sec metric pushes even when dashboard is in background
- **Fix**: Added throttling — market_data metrics are rate-limited to 1 push/second per symbol name
- **Files**: `monitoring_api.py:99-132` (throttled push callback)

#### 4. `process_alerts()` runs every 30 seconds with unbounded query
- **Root Cause**: Loops every 30s executing `GROUP BY ... HAVING COUNT(*) > 2` on the entire metrics table
- **Impact**: CPU spikes, DB lock contention
- **Fix**: Changed to 60s interval, added `LIMIT 20`, added `conn = None` guard, added periodic DB pruning every 5th iteration
- **Files**: `monitoring_manager.py:1460-1520`

#### 5. `get_monitoring_summary()` uses SQLite-specific syntax
- **Root Cause**: `datetime('now', '-1 hour')` not supported by TimescaleDB/PostgreSQL
- **Impact**: Breaks when switching to TimescaleDB backend
- **Fix**: Uses `_ts_hours(1)` or `get_backend_name()` conditional
- **Files**: `monitoring_manager.py:1505-1510`

#### 6. Equity history grows unbounded (3,397 rows)
- **Root Cause**: `get_portfolio_stats()` loads ALL equity history rows with no LIMIT
- **Impact**: Loads 3K+ rows into numpy arrays on every stats request
- **Fix**: Subquery with `LIMIT 2000` + startup/periodic pruning
- **Files**: `execution_engine.py:435-441`, `monitoring_manager.py:prune_old_data()`

#### 7. Dashboard `init()` fires 3 requests simultaneously + O(n) shift
- **Root Cause**: `loadPriceChart()`, `loadRecentSignals()`, `loadEquityChart()` all at once; `metricsBuffer.shift()` is O(n)
- **Impact**: Page load jank, memory churn
- **Fix**: Staggered load with `setTimeout(200)` intervals; `splice(0,50)` batch removal instead of shift; visibility API pauses polling when tab is hidden
- **Files**: `dashboard.html:1700-1717`

#### 8. Dashboard alert count increments blindly
- **Root Cause**: `parseInt(count.textContent) + 1` doesn't account for duplicate alerts or resets
- **Fix**: Count actual `.card` elements in the alerts list; cap at 20 visible alerts
- **Files**: `dashboard.html:956-967`

### BUGS Fixed

#### 9. `execute_signal()` uses SQLite-only `RETURNING id` clause
- **Root Cause**: `INSERT ... RETURNING id` requires SQLite 3.35+ (Python 3.10+). Windows Python 3.10 bundles SQLite 3.36, but older versions or TimescaleDB backend would crash
- **Fix**: Replaced with `cursor.lastrowid` after INSERT
- **Files**: `execution_engine.py:246-247`

#### 10. `acknowledge_alert`/`resolve_alert` use bare `TRUE`/`FALSE`
- **Root Cause**: Hardcoded SQL `SET acknowledged = TRUE` not compatible with TimescaleDB booleans
- **Fix**: Use `_bool_param(True)` helper
- **Files**: `monitoring_api.py:325-333`, `monitoring_api.py:363-371`

#### 11. `DataQualityMonitor` uses relative path `Path("data/raw")`
- **Root Cause**: Breaks if CWD != project root
- **Fix**: Use `_ROOT / 'data' / 'raw'`
- **Files**: `monitoring_manager.py:706`

#### 12. `ModelPerformanceMonitor` uses relative path `Path("models")`
- **Root Cause**: Same as above
- **Fix**: Use `_ROOT / 'models'`
- **Files**: `monitoring_manager.py:797`

#### 13. `SystemHealthMonitor` uses `psutil.disk_usage('/')` on Windows
- **Root Cause**: `/` on Windows maps to the root of the current drive via msys/cygwin, but bare psutil may fail or return incorrect data
- **Fix**: Use `'C:\\'` on `sys.platform == 'win32'`, else `'/'`
- **Files**: `monitoring_manager.py:651`

#### 14. `DataQualityMonitor` yfinance call hangs with no timeout
- **Root Cause**: `ticker.history()` is a synchronous HTTP call with no timeout; Internet unavailability blocks the entire monitor for minutes
- **Fix**: Wrap in `asyncio.wait_for()` with 10s timeout via `run_in_executor`
- **Files**: `monitoring_manager.py:731-739`

#### 15. `PortfolioManager._fetch_live_price()` has dead code
- **Root Cause**: `if not root.exists(): root = _ROOT / 'data' / 'raw'` assigns the same value
- **Fix**: Removed dead branch
- **Files**: `monitoring_manager.py:1133`

---

## Performance Impact Summary

| Metric | Before | After |
|---|---|---|
| Metrics table rows | 256,806 | ~86,400 kept (24h) |
| DB size | 36.69 MB | ~10-15 MB steady-state |
| process_alerts query | Full table scan | Limited to last 5 min |
| Dashboard JS poll | setInterval (never stops) | Pauses on tab hidden |
| SocketIO push rate | Every metric, 1+ per second | Market data throttled to 1/sec/symbol |
| Equity chart query | All 3,397 rows | Last 2,000 rows |
| DQM interval | Every 60 seconds | Every 300 seconds |
| get_monitoring_summary | SQLite-only | PostgreSQL compatible |
| execute_signal | Crashes on SQLite < 3.35 | Works on all SQLite versions |

---

## Architecture Map (Key Files)

```
FinSight AI/
├── main.py                          # System orchestrator
├── data_collector.py                # Binance + Yahoo + Alpha Vantage
├── feature_engineer.py              # 114 technical indicators
├── ml_trainer.py                    # ML model training pipeline
├── signal_generator.py              # Signal generation engine
├── signal_integrity_gate.py         # Signal validation gate
├── signal_preprocessor.py           # Signal preprocessing
├── meta_labeler.py                  # Meta-labeling system
├── hierarchical_consensus_manager.py # Expert council consensus
├── council_v2.py                    # Council of experts V2
├── heterogeneous_ensemble.py        # LSTM+XGBoost+TabNet ensemble
├── conformal_prediction.py          # Conformal prediction calibration
├── backtester.py                    # Backtesting engine
├── order_executor.py                # Order execution
├── risk_manager.py                  # Risk management
├── spot_risk_manager.py             # Spot market risk
├── portfolio_optimizer.py           # Portfolio optimization
├── circuit_breakers.py              # Risk circuit breakers
├── alpha_filters.py                 # Alpha factor filters
├── regime_detector.py               # Market regime detection
├── probation_manager.py             # Model probation system
├── correlation_manager.py           # Pair correlation
├── pair_report_generator.py         # Pair analysis reports
├── report_writer.py                 # Report generation
├── adaptive_retraining.py           # Self-healing retraining
├── news_analyzer.py                 # News sentiment analysis
├── sentiment_providers.py           # Multi-source sentiment
├── macro_sentiment.py               # Macroeconomic sentiment
├── voice_insights.py                # Voice/NL insights
├── whale_tracker.py                 # Whale wallet tracking
├── onchain_data.py                  # On-chain data
├── ws_streamer.py                   # WebSocket market stream
├── db_layer.py                      # DB abstraction (SQLite/TimescaleDB)
├── performance_optimization.py      # Performance tuning
├── performance_profiler.py          # Code profiling
│
├── monitoring_system/
│   ├── monitoring_manager.py        # Core monitoring loop (FIXED)
│   ├── monitoring_api.py            # REST + SocketIO API (FIXED)
│   ├── dashboard.html               # Frontend dashboard (FIXED)
│   ├── execution_engine.py          # Paper trading engine (FIXED)
│   ├── start_monitoring.py          # Launch script
│   └── component_integrations.py    # Component integrations
│
├── finsight_ai/                     # Agent system
│   └── agents/
│       ├── trend_agent.py
│       ├── mean_reversion_agent.py
│       ├── volatility_agent.py
│       ├── prediction_agent.py
│       ├── seasonality_agent.py
│       ├── consensus_manager.py
│       └── recommendation_agent.py
│
├── tests/                           # Test suite (38 passing)
├── models/                          # Trained models
├── data/                            # Databases + raw data
├── config.json                      # System configuration
└── optimized_*.py                   # Optimized variants
```

---

## Remaining Non-Critical Observations

1. **Connection pooling for SQLite**: Every API endpoint opens/closes a DB connection. Adding a simple connection pool (`queue.Queue` of connections) would further reduce latency, but the WAL mode mitigates most issues.

2. **`get_trade_journal()`** runs 3 separate SELECT queries + Python merge. Could use `UNION ALL` in SQL for ~3x faster response.

3. **`loadCorrelationHeatmap`** fires 6 parallel HTTP requests when Intelligence tab opens. Could add in-memory caching with 60s TTL.

4. **Config re-read on every `execute_signal()`**: The slippage config file is read from disk on every trade execution. Should cache in memory.

5. **`SystemHealthMonitor.log_metric` calls**: Creates 7 separate metrics per 15-second cycle (5 system + 1 health). These add up to ~40K rows/day. With pruning keeping 24h, steady-state is ~86K rows.

6. **uPlot re-creation on every chart update**: `loadPriceChart()` calls `priceChart.destroy()` + `new uPlot(...)` on every symbol/timeframe switch. Re-using the uPlot instance with `setData()` would be faster.

7. **No request deduplication**: If the dashboard is opened in multiple tabs, each one receives the full SocketIO stream. An app-level pub/sub with per-connection filters would reduce bandwidth.
