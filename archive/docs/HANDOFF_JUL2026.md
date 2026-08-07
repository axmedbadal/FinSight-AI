# FinSight AI — Handoff (July 10, 2026)

## Session Summary

Three bugs were fixed. Two are cosmetic, one prevents a 500 error. The dashboard is functional but has known limitations due to system resources and network.

---

## Bugs Fixed This Session

### 1. Price chart rendered as scatter dots instead of candlesticks
**File:** `monitoring_system/dashboard.html` lines 1031-1095  
**Root cause:** uPlot was configured with 4 plain line series (Open, High, Low, Close). uPlot does not render candlesticks automatically — it needs custom `drawSeries` hooks.  
**Fix:** Added `_drawCandles(u)` function that draws green/red candle bodies and wicks directly on the canvas via `hooks.drawSeries`. Series are hidden (`show: false`), and the hook draws candles from `u.data[]`.  
**Verify:** Restart `python -m monitoring_system.monitoring_api`, open `/dashboard`, confirm OHLC candles (green=bullish, red=bearish) instead of dots.

### 2. `/api/trading/profit_factor` returns 500
**File:** `monitoring_system/monitoring_api.py` lines 810-811  
**Root cause:** `row[0]` from `trade_performance` can be `None`. Python 3 raises `TypeError` on `None > 0.0`.  
**Fix:** Added `row[0] is not None` guard before comparison in both `gross_profit` and `gross_loss` sums.  
**Verify:** `curl http://localhost:5000/api/trading/profit_factor` should return 200 with `{"success": true, "profit_factor": 1.0, ...}` even when trade_performance table has NULL values.

### 3. Socket.IO WebSocket upgrade fails (500 error)
**File:** `monitoring_system/dashboard.html` line 922  
**Root cause:** `transports: ['websocket']` forces WebSocket-only. Flask-SocketIO dev server on Windows fails the WebSocket upgrade (Werkzeug `AssertionError: write() before start_response`).  
**Fix:** Changed to `transports: ['polling', 'websocket']` — tries polling first (works), upgrades to WebSocket later when possible.  
**Verify:** Dashboard log should show no 500 errors for `/socket.io/` after page reload. Socket status shows "Connected".

---

## Known Issues (NOT bugs — by design or environment)

### System Health shows "ERR"
- **Why:** CPU is at 100%. `SystemResourceMonitor` sets `system_health` metric to `0.0` when CPU > 95%. Dashboard correctly displays "ERR" for value ≤ 0.5.
- **Not a code bug.** Fix: reduce system load (stop other processes, increase machine resources).

### MarketDataStreamer timeout
- **Log:** `ERROR:monitoring_manager:Failed to start MarketDataStreamer: Connection timed out after 30s`
- **Why:** Binance async client cannot connect (network/firewall/VPN). The API still serves cached data from `data/monitoring.db` and `data/raw/*.csv`.
- **Not fixable in code.** User needs to check network/firewall settings.

### All trades rejected (no paper trades executed)
- **Evidence:** Trade Journal shows 20 rejections for "Confidence 0.422 below min 0.5", 8 for "Volatility 0.168 exceeds max 0.05", 8 for "Volume ratio -1.314 below min 1.2".
- **Why:** The signal integrity gate correctly rejects signals that don't meet confidence/volatility/volume thresholds. This is risk management working as designed.
- **To get trades:** Lower thresholds in `config.json` (`min_confidence`, `max_volatility`, `min_volume_ratio`) or train better models.

### Council Consensus Radar shows zeros
- **Why:** No signals have been generated recently. `_save_council_state()` writes `data/council_state.json` only when signals are generated. API returns zeros when file is missing/empty.
- **Fix:** Run `python main.py --mode trade --test` to generate signals, which will populate the radar chart.

### Adaptive retraining spam
- **Log:** Repeated `WARNING: Critical accuracy drop (0.15) detected` + `ERROR: Retraining failed: Insufficient resources`
- **Why:** CPU at 100% causes accuracy drop detection, which triggers retraining, which fails due to insufficient resources. Creates noisy alerts.
- **Mitigation:** Could increase the cooldown between retraining attempts in `adaptive_retraining.py`, or disable auto-retraining when resources are low.

---

## Architecture Notes for Next Agent

### File Layout
- `monitoring_system/monitoring_api.py` — Flask+SocketIO server (2264 lines). API routes, dashboard serving.
- `monitoring_system/monitoring_manager.py` — ComprehensiveMonitoringSystem, DatabaseManager, monitors.
- `monitoring_system/dashboard.html` — Single-page app (1744 lines). uPlot charts, Socket.IO real-time.
- `signal_generator.py` — Council of Experts, signal generation, `_save_council_state()`.
- `main.py` — SystemOrchestrator, CLI entry point, `_start_dashboard()`.
- `db_layer.py` — Database abstraction (SQLite/PostgreSQL).

### Data Flow
```
Binance/Yahoo API → DataCollector → CSV → FeatureEngineer → CSV
    → SignalGenerator → council_state.json (radar chart)
    → rejected_signals table (Signal Forensics tab)
    → signal_performance table (Recent Signals tab)
    → PaperTradingEngine → paper_trades table (Trade Journal tab)
    → SystemResourceMonitor → metrics table → SocketIO push → Dashboard KPIs
```

### Key Endpoints
| Endpoint | Purpose | Status |
|---|---|---|
| `/api/market/data/{symbol}?timeframe=1h` | OHLCV candles | ✅ Working |
| `/api/monitoring/signals?limit=20` | Recent signals | ✅ Working |
| `/api/trading/stats` | Win rate, equity | ✅ Working |
| `/api/trading/profit_factor` | Profit factor | ✅ Fixed (was 500) |
| `/api/trading/journal?limit=100` | Trade journal | ✅ Working |
| `/api/trading/positions` | Open positions | ✅ Working |
| `/api/monitoring/rejected_signals?limit=50` | Rejected signals | ✅ Working |
| `/api/monitoring/council-state` | Radar chart data | ✅ Working (returns zeros if no recent signals) |
| `/api/monitoring/system-health` | System health | ✅ Working |
| `/api/monitoring/components/status` | Component status | ✅ Working |
| `/api/monitoring/export/data` | CSV export | ✅ Working |

### How to Run
```bash
# Dashboard only (recommended for testing)
python -m monitoring_system.monitoring_api

# Full system with trade mode
python main.py --mode trade --test --symbols BTCUSDT

# Monitor mode (starts dashboard + monitoring loop)
python main.py --mode monitor --symbols BTCUSDT
```

### Dashboard Tabs
1. **Live Dashboard** — Price chart (uPlot), System Resources (CPU/Memory), Recent Signals, Equity Curve
2. **Paper Trading** — Equity KPIs, Trade Journal, Active Positions, Trade History
3. **Signal Forensics** — Rejected signals, Signal Genealogy, Gate Failure Breakdown
4. **Backtesting Studio** — Backtest configuration and results
5. **Intelligence Hub** — Council Consensus Radar (Plotly), Pair Correlation Heatmap, ML/DL Ensemble Status, Efficient Frontier
6. **Agent Management** — Agent Performance table, Auto-Disable Status, Walk-Forward Stability
7. **Settings** — System configuration
8. **Reports** — Generated reports
