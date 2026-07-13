# FinSight AI — End-to-End System Test Script

## Prerequisites

- All code changes committed or stashed (`git status` clean aside from data/logs)
- `pip install -r requirements.txt` done
- Port 5000 free (`netstat -ano | Select-String ":5000 "`)

---

## Launch Rehearsal Checklist

Run these **before** starting the full test:

```powershell
# 1. Quick smoke — trade mode (2 min)
python main.py --mode trade --symbols BTCUSDT --test --dry-run

# 2. Quick smoke — endpoint regression (30 sec)
python -m pytest tests/test_monitoring_api_endpoints.py -m fast -o "addopts=" -o "filterwarnings=default"

# 3. Verify DB file exists and has data
python -c "import sqlite3; c=sqlite3.connect('data/monitoring.db'); print('Tables:', [r[0] for r in c.execute('SELECT name FROM sqlite_master WHERE type=\"table\"').fetchall()]); c.close()"

# 4. Verify council state file exists
python -c "import json; d=json.load(open('data/council_state.json')); print('Council agents:', d.get('agent_count')); print('Regime:', d.get('regime'))"
```

**UI pre-check (in browser):**
- Open `http://localhost:5000/dashboard` after a quick `python monitoring_system/monitoring_api.py` (Ctrl+C after load)
- Confirm all 6 tabs render: Live Dashboard, Trading, Backtesting, Settings, Intelligence, Reports
- Confirm no browser console errors (F12 → Console tab)

**Logs to keep open during test:**

| Window | Command |
|--------|---------|
| Terminal 1 (server) | `python monitoring_system/monitoring_api.py` |
| Terminal 2 (trade test) | `python main.py --mode trade --symbols BTCUSDT --test --dry-run` |
| Terminal 3 (log tail) | `Get-Content logs\data_collector.log -Tail 20 -Wait` |

---

## Phase 1 — Standalone Dashboard (15 min)

### Step 1.1 — Start the API

```powershell
python monitoring_system/monitoring_api.py
```

Wait for `Dashboard available at http://localhost:5000/dashboard`.

### Step 1.2 — Inspect Live Dashboard tab

**What to look for:**

| Panel | Expected behavior | Acceptable if… |
|-------|-------------------|----------------|
| System Resources chart | CPU/memory lines appearing within 5-10s | Shows "no data" text but no error |
| Equity chart | Line appears from portfolio history | Empty with no error |
| Signal chart | Signal rate line appears | Empty with no error |
| Performance/Risk charts | Lines from DB metrics | Empty with no error |
| Health strip (top) | DB/Signals show "OK", Market shows age in seconds | "unavailable" for Market if no freshness metric |
| Alerts panel | List of recent alerts | "No alerts" empty state |
| Candle chart (bottom) | OHLC candles for BTCUSDT | Loading spinner then candles within 10s |
| Recent signals table | Fills with signal rows within 10s | Empty table, no error |
| Last update timestamp | Clock ticking every 5s | Static timestamp (means no metrics flowing) |

**Console (F12):** Zero red errors. Yellow warnings for stale sentiment are normal.

### Step 1.3 — Inspect Trading tab

Click the **Trading** tab.

| Panel | Expected behavior |
|-------|-------------------|
| Trade Journal | Entries appear (signals + rejections + trades) within 10s |
| Rejected Signals | Shows rejection reasons like "Volume ratio…" |
| Active Positions | Lists open positions if any |
| Trade History | Lists completed trades if any |
| Portfolio stats | Equity, win rate, Sharpe, drawdown populated |

Click **"Why?"** button on a journal entry → Explain panel slides open showing: Regime, ML score, Sentiment, Agent votes.

### Step 1.4 — Inspect Intelligence tab

Click the **Intelligence** tab.

| Panel | Expected behavior |
|-------|-------------------|
| Council Consensus Radar | Loading spinner → fills with 7-dimension radar chart (colored polygon) within 5s |
| Efficient Frontier | Scatter plot with frontier points, max sharpe star, min volatility diamond |
| Macro Sentiment | Fed rate, CPI, sentiment score populated or "unavailable" |
| Model Probation | Model status table or "no models" empty state |

### Step 1.5 — Inspect remaining tabs

- **Backtesting** tab: Form renders. No need to run a backtest yet.
- **Settings** tab: Config form loads.
- **Reports** tab: Report list loads or "no reports" empty state.

### Step 1.6 — Verify WebSocket updates

Keep the Live Dashboard tab visible for 2 minutes. Confirm:

- SocketIO indicator (top-right) shows green "Connected"
- The `Last Update` timestamp changes every 5 seconds
- New data points appear on charts

---

## Phase 2 — Trade Mode Integration (10 min)

### Step 2.1 — Start trade test

In a **separate terminal** (keep dashboard running):

```powershell
python main.py --mode trade --symbols BTCUSDT --test --dry-run
```

### Step 2.2 — Verify trade test output

**Expected log sequence (watch Terminal 2):**

```
SystemOrchestrator initialized
Initializing FinSight AI in trade mode
TEST MODE: Using minimal initialization
All components initialized successfully
Starting trading simulation...
Test mode: stopping after limited iterations
Stopping FinSight AI system...
System uptime: 0:XX:XX
FinSight AI system stopped successfully
```

**Error patterns to watch for (these are serious):**

| Pattern | Severity | Action |
|---------|----------|--------|
| `Traceback` | Critical | Record stack trace |
| `_save_council_state` | Critical (regression) | Was fixed, should not appear |
| `Error generating signals` | Important | Note the error message |
| `Component X failed` | Important | Note which component |
| `Could not start web dashboard` | Low (expected in trade mode) | Ignore |

**Normal noise (ignore):**
```
Sentiment data is stale (XXXm old)
Calibrated ML score X to probability Y
Rejected signal logged for BTCUSDT: Volume ratio...
```

### Step 2.3 — Switch back to Dashboard

After trade test completes, refresh the dashboard. New data should appear:

- Rejected Signals tab: fresh entries with `Volume ratio…` reasons
- Trade Journal: new signal entries
- Council State: updated timestamp (check Intelligence tab radar chart)

---

## Phase 3 — Monitor Mode Integration (30 min, optional stretch to 2h)

### Step 3.1 — Start monitor mode

Stop the standalone API (Ctrl+C). Then:

```powershell
python main.py --mode monitor --symbols BTCUSDT
```

This starts the orchestrator + dashboard together.

### Step 3.2 — Wait for full initialization

Watch Terminal 1 for:

- `All components initialized successfully!`
- Dashboard available on port 5000 (may take 30-60s)

**During startup, expected non-fatal messages:**
```
Calibrator file not found at ... — ignore
Could not start web dashboard — only if port 5000 is taken
```

### Step 3.3 — Monitor over time

Let it run. Every 15 minutes:

1. **Refresh dashboard** — confirm charts are updating
2. **Check Logs** (Terminal 3): `Get-Content logs\data_collector.log -Tail 20 -Wait`
3. **Check system output** (Terminal 1): look for periodic health checks

### Step 3.4 — End the test

```powershell
# In the monitor terminal: Ctrl+C
# Or kill the process:
netstat -ano | Select-String ":5000 " | ForEach-Object {
    $_.ToString().TrimEnd() -split '\s+' | Select-Object -Last 1
} | ForEach-Object { taskkill /PID $_ /F }
```

---

## Phase 4 — Backtest Mode (5 min)

```powershell
python main.py --mode backtest --symbols BTCUSDT
```

Expected: exits cleanly, no tracebacks. Backtest report generated in `output/reports/`.

---

## Issue Classification Guide

After you run the test and paste results, I will classify every issue as:

| Label | Meaning | Response |
|-------|---------|----------|
| **Critical** | Crashes, wrong financial data, data loss | Fix immediately with smallest safe change |
| **Important** | Feature doesn't work, wrong display, degraded UX | Fix this session |
| **Cosmetic** | Visual glitch, stale placeholder, missing icon | Fix if trivial, backlog otherwise |
| **Normal noise** | Expected log messages, known minor gaps | No action |

---

## Quick Reference Card

Save this as `TEST_QUICKSTART.md`:

```markdown
# Pre-launch (2 min)
python main.py --mode trade --symbols BTCUSDT --test --dry-run
python -m pytest tests/test_monitoring_api_endpoints.py -m fast -o "addopts=" -o "filterwarnings=default"

# Start dashboard (standalone, no orchestrator)
python monitoring_system/monitoring_api.py
# → http://localhost:5000/dashboard

# Start with orchestrator (replaces standalone)
python main.py --mode monitor --symbols BTCUSDT

# Run trade test (separate terminal, dashboard stays up)
python main.py --mode trade --symbols BTCUSDT --test --dry-run

# Run backtest
python main.py --mode backtest --symbols BTCUSDT

# Logs to watch
Get-Content logs\data_collector.log -Tail 20 -Wait

# Emergency kill
netstat -ano | Select-String ":5000 " | ForEach-Object {
    $_.ToString().TrimEnd() -split '\s+' | Select-Object -Last 1
} | ForEach-Object { taskkill /PID $_ /F }

# Fast endpoint regression suite
python -m pytest tests/test_monitoring_api_endpoints.py -m fast -o "addopts=" -o "filterwarnings=default"

# Full regression (excluding slow)
python -m pytest tests/test_monitoring_api_endpoints.py tests/test_trade_mode_smoke.py tests/test_monitor_startup_smoke.py -m "not slow" -o "addopts=" -o "filterwarnings=default"

# Console error patterns
# CRITICAL: Traceback, AttributeError, KeyError
# IGNORE:  stale sentiment, calibrator not found, volume ratio rejections
```
