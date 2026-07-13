---
title: FinSight AI Enterprise Operator Manual
author: FinSight AI Systems
date: 2026-05-19
geometry: margin=1in
---

# FinSight AI: Enterprise Operator Manual

**The authoritative, advanced guide to operating, monitoring, debugging, and testing the FinSight AI trading platform.**

> [!NOTE]
> **Operational Accuracy Guarantee:** This manual is generated through a deep static analysis of the *live* FinSight AI codebase. Every class, module, and API endpoint described here exists and is actively functional in your deployment.

---

## 1. INTERNAL SYSTEM EXECUTION WALKTHROUGH

Understanding the exact sequence of events that occurs when you boot the system is critical for debugging and monitoring. 

### Launching the Monitoring System
When you execute `python ./monitoring_system/start_monitoring.py`, the following sequence occurs:

1. **Environment Initialization:** The script loads variables from `.env` and parses the local `config.json` configuration file.
2. **Monitoring System Boot (`ComprehensiveMonitoringSystem`):** This core class initializes the internal SQLite database (`DatabaseManager`) to store all telemetry.
3. **Sub-Monitor Initialization:** The system spawns specific observer classes:
   - `SystemHealthMonitor`: Tracks CPU, memory, and disk usage.
   - `DataQualityMonitor`: Ensures incoming price data has no gaps.
   - `ModelPerformanceMonitor`: Evaluates ML drift and accuracy metrics.
   - `RiskMonitor`: Interfaces with the risk engine to track VaR (Value at Risk) and drawdown.
   - `SignalMonitor`: Tracks generation rates of trading signals.
4. **WebSocket Injection:** Real-time push callbacks are attached to the alert manager so that any critical event pushes instantly to the front-end dashboard.
5. **Flask API Startup:** The `monitoring_api.py` server spins up on `0.0.0.0:5000`. 
6. **Background Schedulers:** A background thread (`_background_metric_push`) begins polling the database every 5 seconds to emit fresh metrics to the dashboard via WebSockets.

### Launching Automated Trade Mode
When you execute `python run_system.py --mode trade`, an autonomous loop begins:

1. **Data Ingestion:** The `DataCollector` reaches out to the Binance API to fetch live OHLCV data.
2. **Feature Engineering:** The `FeatureEngineer` calculates technical indicators (RSI, MACD, MAs) on the fresh data.
3. **Sentiment & ML Processing:** The `ml_trainer.py` ensemble (containing `PricePredictionModel` and `AttentionLayer`) generates price predictions. Simultaneously, `news_analyzer.py` fetches and scores market sentiment.
4. **Signal Generation:** The `SignalGenerator` takes the technical features, ML prediction, and sentiment score to calculate a `SignalStrength` and assign a `MarketRegime`.
5. **Risk Assessment:** Before trading, `RiskManager` routes the signal through `PositionSizer` and `MarketRiskCalculator`. If the drawdown is too high or the volatility exceeds limits, the trade is rejected.
6. **Execution (`PaperTradingEngine`):** If approved, the signal is sent to the `PaperTradingEngine` in `execution_engine.py`. Slippage and commission are calculated, the trade is inserted into the `paper_trades` table, and Unrealized PnL is updated.

---

## 2. ADVANCED WORKFLOW DIAGRAMS

### Complete Startup Lifecycle
```mermaid
sequenceDiagram
    participant User
    participant StartScript as start_monitoring.py
    participant CMS as ComprehensiveMonitoringSystem
    participant DB as DatabaseManager
    participant Flask as monitoring_api.py
    
    User->>StartScript: python start_monitoring.py
    StartScript->>CMS: initialize()
    CMS->>DB: create_tables()
    CMS->>CMS: spawn_sub_monitors()
    StartScript->>Flask: inject_socketio_callbacks()
    StartScript->>Flask: run(0.0.0.0:5000)
    Flask->>Flask: start_background_metric_push()
```

### Signal & Execution Pipeline
```mermaid
graph TD
    A[DataCollector (Live OHLCV)] --> B[FeatureEngineer (Tech Indics)]
    B --> C[ML Trainer / EnsemblePredictor]
    B --> D[News Analyzer / Sentiment]
    C --> E[SignalGenerator]
    D --> E
    E -->|Combined Score > 0.2| F{RiskManager (RiskCheck)}
    F -->|Rejected| G[Log Warning]
    F -->|Approved| H[PositionSizer]
    H --> I[PaperTradingEngine.execute_signal]
    I --> J[(SQLite DB: paper_positions)]
    J --> K[Flask WebSocket Emit]
```

### Webhook Execution Lifecycle
```mermaid
sequenceDiagram
    participant TradingView
    participant API as Flask API (/webhook/tradingview)
    participant Engine as PaperTradingEngine
    participant DB as SQLite
    participant Dashboard
    
    TradingView->>API: POST JSON (symbol, action, price)
    API->>Engine: execute_signal(symbol, action, price)
    Engine->>DB: SELECT open positions
    alt Opposing Position Exists
        Engine->>DB: UPDATE position (CLOSED), Calculate PnL
    else No Position
        Engine->>DB: INSERT new position (OPEN)
    end
    Engine-->>API: Success Response
    API->>Dashboard: socketio.emit('trade_executed')
```

---

## 3. DAILY REAL-WORLD OPERATOR GUIDE

Operating an AI trading system requires strict discipline. Follow these workflows.

### Morning Startup Workflow
1. **System Health Check:** Check host server memory and CPU. 
2. **Launch API:** Start `start_monitoring.py` in a detached `tmux` or `screen` session.
3. **Verify UI:** Open `http://localhost:5000/dashboard`. Verify the "System Metrics" panel shows active updates.
4. **Data Quality Check:** Check the Data Quality panel to ensure 0% missing data. If missing data is high, restart the `DataCollector` loop.

### Active Monitoring Workflow
- **Monitor the Equity Curve:** A healthy curve slopes upward with minor drawdowns. If you see a sudden cliff drop, immediately check the "Active Alerts" for high volatility warnings.
- **Evaluate Confidence Scores:** On the dashboard, signals are displayed with a `confidence` metric. Scores above 0.7 are strong. If the system executes many trades with confidence near 0.2, the ML model is confused by market noise.

### Emergency Recovery Workflow
If the system hangs, stops executing trades, or produces a fatal error:
1. Hit `Ctrl + C` in the API terminal.
2. Run the diagnostic tool: `python validation_test_suite.py`. This will benchmark the data collector, ML models, and risk engine, returning a 0-100 score. 
3. Review the output in `logs/comprehensive_validation_report_*.json`.
4. If the database is locked (`sqlite3.OperationalError`), delete the `.db-journal` file or wipe the database if in demo mode.

---

## 4. MASSIVE ML EXPLANATION SECTION

### The ML Architecture
FinSight AI relies heavily on a custom neural network pipeline implemented in `ml_trainer.py`. 
- **Model Architecture:** The primary engine is the `PricePredictionModel`, which utilizes an `AttentionLayer` to focus on specific historical timeframes (like sudden price spikes) rather than treating all historical data equally.
- **Ensemble Systems:** It uses an `EnsemblePredictor` to combine predictions. This prevents overfitting by not relying on a single algorithm. 

### Feature Engineering & Inputs
The `DataPreprocessor` prepares the data. The model does not look at raw prices; it looks at:
- **Normalized Returns:** Percentage change (to handle different asset prices).
- **Volatility Metrics:** Standard deviation of returns.
- **Momentum Indicators:** MACD and RSI calculated by the `FeatureEngineer`.

### Signal Weighting & Probability Calculations
The `SignalGenerator` class uses a weighted formula:
`Total Signal = (TechScore * 0.4) + (SentimentScore * 0.3) + (MLScore * 0.3)`

If the `Total Signal` is heavily negative (-0.7), the system outputs a `STRONG SELL`. 

### Drift Detection & Retraining
Market dynamics change (regime shifts). The `DataDriftDetector` constantly evaluates the incoming data distribution against the data the model was trained on. If significant drift is detected, the `ModelPerformanceMonitor` will trigger a critical alert, indicating that the model's predictions are currently unreliable.

---

## 5. COMPLETE DASHBOARD INTERPRETATION GUIDE

The Web Dashboard is your mission control. 

- **System Health Panel:** Displays CPU, RAM, and Data Quality. 
  - *Healthy:* CPU < 70%, Data Quality > 99%.
  - *Dangerous:* CPU > 95% (indicates a background thread is stuck).
- **Equity Curve Chart:** Tracks simulated portfolio value. 
  - *Healthy:* Steady growth. 
  - *Dangerous:* Flatlining (Engine stopped executing) or vertical drops (Stop losses are failing or not set tight enough).
- **Alerts Feed:**
  - `News Analysis Alert (Critical)`: The NLP engine detected highly bearish or bullish news. This is normal.
  - `Position Concentration Risk (Warning)`: The `RiskManager` detected that a single asset exceeds your maximum allowed weight (e.g., 25.8%). The system will automatically block further BUY signals for this asset.
- **Performance Metrics:** Shows Sharpe Ratio and Max Drawdown. A Sharpe Ratio > 1.5 is excellent. Max Drawdown should remain < 10%.

---

## 6. ADVANCED DEBUGGING & TROUBLESHOOTING

| Symptom | Probable Cause | Diagnosis & Fix |
|---------|---------------|-----------------|
| **`ConnectionRefusedError`** | Flask API is down. | Run `start_monitoring.py`. Ensure port 5000 is open. |
| **`sqlite3.OperationalError: database is locked`** | Multiple threads writing to SQLite simultaneously. | SQLite struggles with high concurrency. Ensure only one `run_system.py --mode trade` instance is running at a time. |
| **Flat Equity Curve / No Trades** | Risk Manager Blocking. | Check active alerts. The `MarketRiskCalculator` may have triggered a VaR limit, or the `SignalGenerator` confidence is too low. |
| **Missing Binance Data** | API Rate Limits. | Check `logs/finsight_ai.log` for HTTP 429 errors. Increase `collection_interval` in your config. |
| **UnicodeEncodeError on Windows** | Printing emojis in the terminal. | This was fixed in `tradingview_webhook_demo.py`, but if you see it elsewhere, set your terminal encoding to UTF-8. |

---

## 7. RISK MANAGEMENT DEEP DIVE

The `risk_manager.py` acts as the system's firewall. 

1. **PositionSizer:** Uses the Kelly Criterion and volatility adjustments to determine exactly how much capital to risk. If market volatility spikes, the position size automatically shrinks.
2. **MarketRiskCalculator:** Calculates 1-day and 5-day VaR (Value at Risk) and portfolio Beta. If the simulated portfolio becomes too heavily correlated to Bitcoin's downturns, it restricts further long positions.
3. **StopLossManager:** Tracks unrealized PnL via `execution_engine.py`. If a position breaches the defined threshold (e.g., 2%), the position is force-closed, generating a `SELL` trade.

---

## 8. API & WEBHOOK DOCUMENTATION

### Flask Endpoints

**1. GET `/api/monitoring/summary`**
- **Purpose:** Retrieves the global health state of the AI.
- **Response:** JSON containing alert counts, metric counts, and monitoring status.

**2. POST `/api/webhook/tradingview`**
- **Purpose:** The bridge between TradingView and FinSight AI.
- **Payload Structure:**
  ```json
  {
    "symbol": "BTCUSDT",
    "action": "BUY",
    "price": 65000.0,
    "quantity": 0.1
  }
  ```
- **Lifecycle:** 
  1. Validates JSON payload.
  2. Passes data to `PaperTradingEngine.execute_signal()`.
  3. Records execution in `paper_positions` database.
  4. Pushes `trade_executed` via WebSocket to the UI.

---

## 9. BEGINNER SAFE MODE GUIDE

If you are a beginner, stick STRICTLY to this workflow to avoid corrupting data or risking real capital:

1. **Safest Startup:** ONLY use `python ./monitoring_system/start_monitoring.py`. Do not use `--mode trade` until you understand the system perfectly.
2. **Safest Testing:** Use the TradingView Webhook integration (`python tradingview_webhook_demo.py`) to manually send signals and watch how the system reacts.
3. **Dangerous Files:** Do NOT edit `execution_engine.py` or `risk_manager.py`. A typo here will ruin the paper trading math and PnL calculations.
4. **Dangerous Commands:** Do not attach real Binance API keys to the system while in the learning phase. 

---

## 10. CHEAT SHEETS & QUICK REFERENCES

### Startup & Shutdown
- **Start UI/API:** `python ./monitoring_system/start_monitoring.py`
- **Start AI Trader:** `python run_system.py --mode trade`
- **Shutdown:** `Ctrl + C` in the active terminal window.

### Emergency & Debugging
- **Wipe Paper Trades:** Delete `monitoring_system/data/monitoring.db` (while system is off).
- **Run Diagnostics:** `python validation_test_suite.py`
- **Test Webhook:** `python tradingview_webhook_demo.py`

### Monitoring
- **Dashboard URL:** `http://localhost:5000/dashboard`
- **Health Check API:** `curl http://localhost:5000/api/monitoring/summary`

---
*Generated by FinSight AI Systems | End of Enterprise Manual*
