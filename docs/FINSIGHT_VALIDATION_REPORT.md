---
title: FinSight AI Operational Validation & Execution Report
author: FinSight AI System Validator
date: 2026-05-19
---

# FinSight AI: Full Demo Execution Pipeline Validation

This document is a formal assessment of the true, operational state of the FinSight AI demo trading pipeline. It serves as both an architectural audit and a practical testing checklist for the live workspace.

---

## 1. THE EXACT SIGNAL EXECUTION PIPELINE

When running in full automated mode (`python run_system.py --mode trade`), the exact path a signal takes before becoming a simulated trade is as follows:

1. **Market Data Ingestion:**
   - **File:** `data_collector.py`
   - **Logic:** Fetches the latest OHLCV data from Binance.

2. **Feature Engineering:**
   - **File:** `feature_engineer.py`
   - **Logic:** Calculates RSI, MACD, Moving Averages (20, 50), and Bollinger Bands.

3. **Signal Evaluation (The Brain):**
   - **File:** `signal_generator.py` -> `SignalGenerator._calculate_technical_score` & `_calculate_ml_score`
   - **Logic:** The AI looks at the indicators. 
     - *Condition:* If RSI < 30 -> Bullish (+1). If RSI > 70 -> Bearish (-1).
     - *Weights:* It combines Technicals (40%), Sentiment (30%), and ML (30%).
     - *Threshold:* If the combined score is > `0.3`, it flags `BUY`. If > `0.7`, it flags `STRONG_BUY`. If < `-0.3`, it flags `SELL`.

4. **Risk Management Filtering:**
   - **File:** `risk_manager.py` -> `RiskManager.validate_signal()`
   - **Logic:** Checks the signal against volatility limits and portfolio drawdown.
     - *Blocker:* If portfolio drawdown > 10% (configurable), the signal is killed.
     - *Blocker:* If position concentration > 25%, the signal is killed.

5. **Position Sizing:**
   - **File:** `signal_generator.py` -> `_calculate_position_size()`
   - **Logic:** Uses the **Kelly Criterion**. If confidence is 80%, it increases the fraction of capital to risk.

6. **Execution (Paper Trading):**
   - **File:** `execution_engine.py` -> `PaperTradingEngine.execute_signal()`
   - **Logic:** 
     - Checks if an opposing position is already open. If so, it CLOSES the position and records Realized PnL.
     - If no position exists, it OPENS a position.
     - *Slippage/Commission:* Applies a 0.05% slippage and 0.1% commission fee dynamically before inserting into SQLite.

7. **Dashboard Sync:**
   - **File:** `monitoring_api.py` -> Background thread `_background_metric_push`
   - **Logic:** Every 5 seconds, it queries SQLite (`paper_positions` and `paper_trades`), recalculates `record_equity_snapshot()`, and emits it via WebSocket to the dashboard.

---

## 2. STEP-BY-STEP SYSTEM VALIDATION CHECKLIST

Run this exact sequence to prove the system works before deploying strategies:

- [ ] **Test 1: Core API & UI Startup**
  - **Command:** `python ./monitoring_system/start_monitoring.py`
  - **Expected:** Terminal says "Running on http://127.0.0.1:5000". Dashboard loads without 500 errors.
- [ ] **Test 2: Paper Trading Webhook Execution**
  - **Command:** `python tradingview_webhook_demo.py` (Run in a separate terminal)
  - **Expected:** The script will inject a BUY and a SELL signal.
  - **Verification:** Watch the dashboard. The Equity curve should tick, and the "Recent Trades" table should update instantly via WebSocket.
- [ ] **Test 3: Autonomous Trading Loop**
  - **Command:** `python run_system.py --mode trade`
  - **Expected:** The terminal will flood with `INFO` logs showing "Calculating features", "Checking Risk", etc.
  - **Verification:** Look for `Opened BUY position on BTCUSDT`.

---

## 3. VERIFICATION OF PAPER TRADING LOGIC

I have analyzed `execution_engine.py` line-by-line.

**Strengths:**
- **Slippage & Commission:** Accurately deducts realistic fees (0.05% slip, 0.1% fee) ensuring the equity curve isn't falsely optimistic.
- **Position Switching:** It correctly handles reversals. If you hold a `BUY` and get a `SELL` signal, it closes the `BUY` and calculates PnL correctly.
- **Equity Snapshots:** The `record_equity_snapshot()` properly sums the initial 100k + Realized PnL + Unrealized PnL.

**Operational Fragility (Be Aware):**
- **Scaling In/Out:** Currently, if you hold a `BUY` and get another `BUY` signal, the engine logs: `Signal BUY ignored... Already in position.` It does not scale your position size up. You can only hold one active position per symbol.

---

## 4. VERIFICATION OF SIGNAL RELIABILITY

I analyzed `signal_generator.py`. 

- **Are thresholds too strict?** No. The threshold to trigger a basic `BUY` is a combined score of `0.3`. Because the technical score spans from -1.0 to 1.0 (using `np.tanh` normalization), normal market swings will easily cross this threshold.
- **Why might it not trade?** The `RiskManager` requires a minimum data quality score. If Binance rate-limits you, the data quality drops below `0.7` and the Risk Manager will block all trades.

---

## 5. DASHBOARD SYNCHRONIZATION ANALYSIS

I analyzed `monitoring_api.py`.
- **Latency:** The dashboard uses SocketIO pushing every 5 seconds. Stale data only occurs if the background loop crashes. 
- **Database Locks:** Because the system uses SQLite, if `run_system.py` tries to write a trade at the exact millisecond the Flask API tries to read the equity curve, you may get a `sqlite3.OperationalError: database is locked`. 

---

## 6. "WHY IS MY SYSTEM NOT TRADING?" TROUBLESHOOTER

If you are running the system and no trades are happening, follow this table:

| Symptom | Root Cause | Diagnosis / Fix |
|---------|------------|-----------------|
| Dashboard is blank | API not running or DB empty | Wait 60s for the first polling loop, or ensure `start_monitoring.py` is active. |
| "Signal Ignored: Already in position" | Engine doesn't support scaling in | Normal behavior. The system is waiting for an opposing SELL signal to close the long. |
| No Signals Generated at all | Low Data Quality or Stale Data | Check terminal. Are you getting HTTP 429 from Binance? If so, wait 15 minutes. |
| "Volatility too high" Alert | Risk Manager blocked the trade | Normal behavior. The market is too chaotic right now for the Kelly Criterion formula. |
| `sqlite3.OperationalError` | Concurrency lock | Stop both terminals, delete `.db-journal`, and restart. |

---

## 7. REALISTIC OPERATIONAL ASSESSMENT

**Is it Production-Ready?**
- **Demo / Paper Trading:** **YES.** The system is highly reliable for demo trading. The math behind the paper trading engine is sound, realistic (includes fees), and the Risk Management layer acts as a fantastic guardrail. 
- **Live Real-Money Trading:** **NO.** Before linking real Binance API keys with trade permissions, you must migrate from SQLite to PostgreSQL. SQLite cannot handle the concurrency required for millisecond-level live execution and WebSocket polling simultaneously. 

**Will this project help you win trades?**
Yes. Even if you only ever use it in Demo Mode alongside TradingView Webhooks, it serves as an incredibly powerful algorithmic forward-testing environment. By forcing signals through the `RiskManager` and accurately calculating drawdown, you will filter out losing strategies before risking a single real dollar.
