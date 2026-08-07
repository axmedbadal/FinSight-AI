# FinSight AI — Complete System Guide

> A comprehensive reference for understanding every component, data flow, and connection in the FinSight AI trading intelligence system. Designed to be read sequentially like a book, or used as a lookup reference.

---

## Table of Contents

1. [What Is FinSight AI?](#1-what-is-finsight-ai)
2. [How to Run the System](#2-how-to-run-the-system)
3. [Project Structure](#3-project-structure)
4. [Configuration](#4-configuration)
5. [The Orchestrator — main.py](#5-the-orchestrator--mainpy)
6. [Data Collection — data_collector.py](#6-data-collection--data_collectorpy)
7. [Feature Engineering — feature_engineer.py](#7-feature-engineering--feature_engineerpy)
8. [Machine Learning — ml_trainer.py](#8-machine-learning--ml_trainerpy)
9. [Signal Generation — signal_generator.py](#9-signal-generation--signal_generatorpy)
10. [The Council of Experts](#10-the-council-of-experts)
11. [Risk Management — risk_manager.py](#11-risk-management--risk_managerpy)
12. [News Analysis — news_analyzer.py](#12-news-analysis--news_analyzerpy)
13. [Market Intelligence](#13-market-intelligence)
14. [Adaptive Retraining — adaptive_retraining.py](#14-adaptive-retraining--adaptive_retrainingpy)
15. [The Monitoring System](#15-the-monitoring-system)
16. [The Dashboard — dashboard.html](#16-the-dashboard--dashboardhtml)
17. [The REST API — monitoring_api.py](#17-the-rest-api--monitoring_apipy)
18. [Paper Trading — execution_engine.py](#18-paper-trading--execution_enginepy)
19. [Backtesting — backtester.py](#19-backtesting--backtesterpy)
20. [Logging — logging_config.py](#20-logging--logging_configpy)
21. [The Database — monitoring.db](#21-the-database--monitoringdb)
22. [Data Flow: End-to-End](#22-data-flow-end-to-end)
23. [Dashboard Status Surfaces Explained](#23-dashboard-status-surfaces-explained)
24. [How a Signal Travels Through the System](#24-how-a-signal-travels-through-the-system)
25. [How the Dashboard Gets Real-Time Data](#25-how-the-dashboard-gets-real-time-data)
26. [Command-Line Reference](#26-command-line-reference)
27. [Troubleshooting](#27-troubleshooting)
28. [Glossary](#28-glossary)

---

## 1. What Is FinSight AI?

FinSight AI is a **multi-asset trading intelligence platform** that combines:

- **Data collection** from crypto exchanges (Binance) and stock APIs (Yahoo Finance, Alpha Vantage)
- **Technical feature engineering** (RSI, MACD, Bollinger Bands, moving averages, etc.)
- **Deep learning models** (LSTM, GRU, BiLSTM, Attention) for price prediction
- **Multi-agent signal generation** via a "Council of Experts" voting system
- **Sentiment analysis** from news (NewsAPI, Finviz) and whale tracking
- **Risk management** with Kelly criterion position sizing, VaR, and stop-loss
- **Paper trading** with realistic slippage and commission models
- **Real-time monitoring** dashboard with WebSocket push
- **Backtesting** against historical data
- **Adaptive model retraining** triggered by performance degradation

The system operates in **paper-trading mode only** — it never places real trades on real exchanges. All trading is simulated with configurable slippage and commission.

---

## 2. How to Run the System

### Prerequisites

```bash
pip install -r requirements.txt
```

Key dependencies: `flask`, `flask-socketio`, `torch`, `pandas`, `numpy`, `yfinance`, `scikit-learn`, `psutil`, `python-binance`, `vaderSentiment`, `hmmlearn`.

### Running

```bash
# Monitor mode (default) — starts dashboard + data collection + signal generation
python main.py --mode monitor --symbols BTCUSDT ETHUSDT

# Collect data only
python main.py --mode collect --symbols BTCUSDT ETHUSDT

# Run analysis / signal generation
python main.py --mode analyze --symbols BTCUSDT

# Paper trading simulation
python main.py --mode trade --initial-capital 100000

# Backtest historical strategies
python main.py --mode backtest --symbols AAPL GOOGL

# Train ML models
python main.py --mode train --model-type lstm
```

The dashboard appears at **http://localhost:5000/dashboard**.

### Architecture Overview

When `--mode monitor` runs:

1. `main.py` creates a `SystemOrchestrator` with all components
2. `_start_dashboard()` spawns `monitoring_api.start_dashboard_only()` in a background thread
3. `monitor_system()` enters an async loop that runs every 30 seconds
4. The Flask-SocketIO server pushes real-time metrics to the browser

---

## 3. Project Structure

```
FinSight AI/
├── main.py                          # Entry point + SystemOrchestrator
├── config.json                      # Central configuration file
├── requirements.txt                 # Python dependencies
├── logging_config.py                # Structured logging setup
│
├── data_collector.py                # Async multi-source data collection
├── feature_engineer.py              # Technical indicator computation
├── ml_trainer.py                    # Deep learning model training
├── signal_generator.py              # Multi-source signal generation + Council
├── risk_manager.py                  # Position sizing, VaR, stop-loss
├── news_analyzer.py                 # NewsAPI + Finviz sentiment
├── whale_tracker.py                 # Large-wallet crypto tracking
├── regime_detector.py               # HMM-based market regime detection
├── correlation_manager.py           # Cross-asset correlation matrix
├── portfolio_optimizer.py            # Markowitz efficient frontier
├── probation_manager.py             # Model probation/promotion lifecycle
├── adaptive_retraining.py           # Drift detection + automated retraining
├── backtester.py                    # Strategy backtesting framework
├── report_writer.py                 # Report generation (HTML/PDF/JSON)
├── macro_sentiment.py               # Macro-economic sentiment tracker
├── voice_insights.py                # Natural-language query engine
├── orchestrator.py                  # Alternative orchestrator with workflow engine
│
├── finsight_ai/                     # Agent architecture package
│   ├── agents/
│   │   ├── base_agent.py            # TradingAgent ABC + AgentSignal types
│   │   ├── consensus_manager.py    # Weighted voting + regime-boosted aggregation
│   │   ├── trend_agent.py          # TrendFollowing expert (EMA + MACD)
│   │   ├── mean_reversion_agent.py # Mean-reversion expert (RSI + BB)
│   │   └── volatility_agent.py     # Volatility expert (ATR + VIX)
│   └── models/
│       ├── model_manager.py         # Model lifecycle management
│       └── sentiment_model.py       # Sentiment model
│
├── monitoring_system/
│   ├── monitoring_manager.py        # ComprehensiveMonitoringSystem + all monitors
│   ├── monitoring_api.py            # Flask + SocketIO REST API (dashboard backend)
│   ├── execution_engine.py          # PaperTradingEngine (SQLite-backed)
│   ├── dashboard.html              # Real-time monitoring dashboard (single-page)
│   ├── component_integrations.py   # Integration helpers
│   └── start_monitoring.py          # Standalone startup script
│
├── data/                            # Runtime data directory
│   └── monitoring.db                # Shared SQLite database
│
├── models/                          # Trained model files
├── logs/                            # Log files (structured JSON + console)
├── output/                          # Generated reports
└── tests/                           # Test suite
```

---

## 4. Configuration

The system reads `config.json` from the project root. Here is the full structure:

```json
{
  "newsapi_key": "your_newsapi_key_here",
  "data_dir": "data",
  "log_level": "INFO",
  "max_concurrent_requests": 5,
  "retry_attempts": 3,

  "newsapi": {
    "base_url": "https://newsapi.org/v2",
    "rate_limit_requests_per_month": 1000
  },
  "finviz": {
    "base_url": "https://finviz.com",
    "rate_limit_interval": 2.0
  },
  "processing": {
    "relevance_threshold": 0.3,
    "sentiment_threshold": 0.1
  },
  "monitoring": {
    "background_monitoring_enabled": false,
    "monitor_interval_minutes": 30
  },
  "council_of_experts": {
    "consensus_threshold": 0.3,
    "agreement_threshold": 0.6,
    "agent_weights": {
      "TrendAgent": 1.0,
      "MeanReversionAgent": 1.0,
      "VolatilityAgent": 1.0
    },
    "regime_boosts": {
      "TRENDING_UP":   {"TrendAgent": 1.5},
      "TRENDING_DOWN":  {"TrendAgent": 1.5},
      "SIDEWAYS":       {"MeanReversionAgent": 1.5},
      "VOLATILE":       {"VolatilityAgent": 1.5}
    }
  },
  "macro_sentiment": { "enabled": true, "weight": 0.15 },
  "sentiment_weight": 0.15,
  "use_calibrated_confidence": true,
  "enable_yahoo_finance": true,
  "base_bps": 5.0,
  "impact_factor_bps_per_percent": 10.0,
  "stop_loss": 0.02,
  "take_profit": 0.06
}
```

Command-line arguments override these values. The `SystemConfig` dataclass in `main.py` (line 98) defines all fields with their defaults.

### Key Config Parameters

| Parameter | Default | Purpose |
|-----------|---------|---------|
| `stop_loss` | 0.02 (2%) | Default stop-loss percentage |
| `take_profit` | 0.06 (6%) | Default take-profit percentage |
| `base_bps` | 5.0 | Base commission in basis points |
| `impact_factor_bps_per_percent` | 10.0 | Market impact cost scaling |
| `sentiment_weight` | 0.15 | How much sentiment affects signals |
| `consensus_threshold` | 0.3 | Minimum score for Council to emit a signal |
| `agreement_threshold` | 0.6 | How many agents must agree |

---

## 5. The Orchestrator — main.py

`main.py` contains two key structures:

### SystemConfig (dataclass, line 98)

Holds all configuration. Loaded from `config.json` and overridden by CLI args. Every component receives relevant fields.

### SystemOrchestrator (line 183)

The master coordinator. Key lifecycle:

```
initialize()
  → DataCollector
  → FeatureEngineer
  → MLTrainer (alias for ModelTrainer)
  → SignalGenerator
  → RiskManager
  → Backtester
  → NewsAnalyzer
  → AdaptiveRetraining
```

### Operation Modes

| Mode | What Happens |
|------|-------------|
| `monitor` | Starts dashboard + data collection + signal generation loop |
| `collect` | Collects market data only |
| `analyze` | Runs feature engineering + signal generation |
| `trade` | Full paper-trading simulation loop |
| `backtest` | Historical strategy backtesting |
| `train` | Trains ML models on collected data |

### The Monitor Loop (`monitor_system()`, line 642)

Every `monitoring_interval` seconds (default 30):

1. `_check_system_health()` — Are required components present?
2. `_check_performance_metrics()` — Trade count, win rate, Sharpe, drawdown
3. `_check_data_quality()` — File ages, data staleness
4. `_check_risk_metrics()` — VaR, concentration, correlation
5. `_persist_monitoring_snapshot()` — Writes all results to `data/monitoring.db`

The monitor loop also calls `_seed_data_if_missing()` for each symbol and refreshes sentiment data.

### Dashboard Startup (`_start_dashboard()`, line 712)

Spawns `monitoring_api.start_dashboard_only()` in a daemon thread. This:

1. Lazy-initializes `ComprehensiveMonitoringSystem`
2. Injects SocketIO push callbacks into all monitors
3. Starts `_background_metric_push` (polls DB every 5s for new rows)
4. Runs Flask-SocketIO on port 5000

---

## 6. Data Collection — data_collector.py

The `DataCollector` class provides asynchronous multi-source data collection:

- **Binance** — Crypto OHLCV via REST and WebSocket
- **Yahoo Finance** — Stock/crypto data via `yfinance`
- **Alpha Vantage** — Alternative stock data source

### How It Works

1. Uses `RateLimiter` (token bucket) to respect API limits
2. Connects to each source for each configured symbol
3. Saves raw CSV data to `data/raw/{source}_{symbol}_{timeframe}.csv`
4. Supports concurrent requests up to `max_concurrent_requests`

### Data Storage

```
data/
├── raw/                              # Raw OHLCV CSVs
│   ├── binance_BTCUSDT_1h.csv
│   └── yahoo_AAPL_1d.csv
├── processed/
│   ├── features/                     # Technical indicator features
│   │   └── features_BTCUSDT_1h.csv
│   └── sentiment_scores_*.json       # News sentiment aggregates
└── monitoring.db                      # Shared SQLite database
```

---

## 7. Feature Engineering — feature_engineer.py

The `FeatureEngineer` class computes technical indicators from raw OHLCV data.

### `TechnicalIndicators` (static methods)

| Method | Output |
|--------|--------|
| `calculate_rsi()` | Relative Strength Index |
| `calculate_macd()` | MACD line, signal, histogram |
| `calculate_bollinger_bands()` | Upper, middle, lower bands |
| `calculate_moving_averages()` | SMA and EMA at multiple periods |
| `calculate_stochastic()` | %K and %D |
| `calculate_williams_r()` | Williams %R |
| `calculate_atr()` | Average True Range |
| `calculate_obv()` | On-Balance Volume |
| `calculate_vwap()` | Volume-Weighted Average Price |

### Pipeline

Raw CSV → `FeatureEngineer.process_dataset()` → Feature columns appended → Saved to `data/processed/features/`

---

## 8. Machine Learning — ml_trainer.py

### Models

| Model | Description |
|-------|-------------|
| `LSTMPredictor` | Long Short-Term Memory network |
| `GRUPredictor` | Gated Recurrent Unit network |
| `BiLSTMPredictor` | Bidirectional LSTM |
| `AttentionPredictor` | Multi-head attention mechanism |

### ModelConfig Fields

- `model_type`: One of `lstm`, `gru`, `bilstm`, `attention`
- `sequence_length`: Input window (default 60)
- `hidden_dim`: Hidden layer size (default 128)
- `num_layers`: Stacked layers (default 2)
- `dropout`: Dropout rate (default 0.2)
- `ensemble_size`: Number of ensemble members (default 3)
- `prediction_horizons`: Future timesteps to predict

### Training Flow

1. Load processed features from `data/processed/features/`
2. Create sliding windows of `sequence_length` timesteps
3. Split into train/validation/test
4. Train with early stopping (patience=10)
5. Save best model to `models/`
6. Evaluate on test set

### Ensemble

When `use_ensemble=True`, trains `ensemble_size` models with different random seeds and averages their predictions. The final confidence is the mean prediction with spread as uncertainty.

---

## 9. Signal Generation — signal_generator.py

The `SignalGenerator` is the central decision engine. It combines multiple scoring dimensions:

### Signal Types

| Enum Value | Meaning |
|-----------|---------|
| `BUY` | Buy signal |
| `SELL` | Sell signal |
| `HOLD` | No action |
| `STRONG_BUY` | High-confidence buy |
| `STRONG_SELL` | High-confidence sell |

### Scoring Dimensions

Each signal receives a composite score from:

1. **Technical Score** (`_calculate_technical_score`): RSI, MACD, moving averages, Bollinger Bands, volume patterns
2. **Sentiment Score** (`_calculate_sentiment_score`): NewsAPI sentiment + Finviz sentiment + whale tracking
3. **ML Score** (`_calculate_ml_score`): Model prediction confidence from calibrator
4. **Council Vote** (Council of Experts, next section)

### Signal Output Structure

```python
{
    'symbol': 'BTCUSDT',
    'signal_type': SignalType.BUY,
    'confidence': 0.82,
    'technical_score': 0.75,
    'sentiment_score': 0.68,
    'ml_score': 0.91,
    'council_agreement': 0.73,
    'market_regime': 'TRENDING_UP',
    'position_size': 0.042,
    'entry_price': 43250.50,
    'stop_loss': 42385.49,
    'take_profit': 45846.53,
    'reasoning': 'Strong uptrend + positive sentiment + high model confidence',
    'timestamp': '2026-06-20T12:00:00'
}
```

---

## 10. The Council of Experts

The Council of Experts is a multi-agent voting system inside `signal_generator.py` that uses `finsight_ai/agents/`.

### Architecture

```
                ┌─────────────────────┐
                │   ConsensusManager   │
                │  (weighted voting)   │
                └─────────┬───────────┘
                          │
          ┌───────────────┼───────────────┐
          │               │               │
 ┌────────▼────────┐ ┌───▼────────────┐ ┌▼──────────────┐
 │   TrendAgent    │ │MeanReversion  │ │VolatilityAgent │
 │  (EMA + MACD)   │ │  (RSI + BB)   │ │  (ATR + VIX)  │
 └─────────────────┘ └───────────────┘ └───────────────┘
```

### How It Works

1. Each agent receives the same market data and generates a `SignalType` with confidence
2. The `ConsensusManager` aggregates votes using **regime-boosted weights**
3. Regime boosts come from `config.json`:
   - In `TRENDING_UP` regime: TrendAgent gets 1.5x weight
   - In `SIDEWAYS` regime: MeanReversionAgent gets 1.5x weight
   - In `VOLATILE` regime: VolatilityAgent gets 1.5x weight
4. If the weighted consensus exceeds `consensus_threshold` (0.3), a signal is emitted
5. If agent agreement exceeds `agreement_threshold` (0.6), confidence is boosted

### Agent Types

| Agent | File | Strategy |
|-------|------|----------|
| `TrendAgent` | `finsight_ai/agents/trend_agent.py` | EMA crossovers, MACD divergences, trend-following |
| `MeanReversionAgent` | `finsight_ai/agents/mean_reversion_agent.py` | RSI extremes, Bollinger Band touches |
| `VolatilityAgent` | `finsight_ai/agents/volatility_agent.py` | ATR breakouts, volatility regime changes |

---

## 11. Risk Management — risk_manager.py

### Key Data Classes

| Class | Purpose |
|-------|---------|
| `Position` | Full position metadata (symbol, qty, prices, sector, beta, stops) |
| `RiskLimits` | Portfolio-level constraints (max position 5%, max sector 25%, etc.) |
| `RiskMetrics` | Computed risk measures (VaR,Sharpe, drawdown, exposures) |
| `RiskCheck` | Approval result for a signal (approved/rejected, violations, warnings) |

### Position Sizing Methods (`PositionSizer`)

| Method | Formula |
|--------|---------|
| **Kelly Criterion** | f* = (bp - q) / b where b=win/loss ratio, p=win probability |
| **Fixed Fractional** | Risk a fixed % of equity per trade |
| **Volatility-Adjusted** | Size inversely proportional to ATR |
| **Risk Parity** | Equal risk contribution per position |

### Stop-Loss Methods (`StopLossManager`)

| Method | Description |
|--------|-------------|
| **Trailing Stop** | Follows price up by a percentage |
| **Volatility Stop** | Based on ATR multiples |
| **Time Stop** | Exits if position age exceeds threshold |
| **Profit Target** | Scales out at profit levels |

### Risk Check Flow

When a signal arrives:

1. `RiskManager.check_signal_risk()` evaluates portfolio-level constraints
2. Checks: position size limit, sector exposure, geographic concentration, VaR threshold
3. Returns `RiskCheck` with `approved=True/False`, `recommended_size`, `violations` list
4. If approved, the signal proceeds to paper trading execution

---

## 12. News Analysis — news_analyzer.py

The `NewsAnalyzer` class provides sentiment scoring from news sources:

### Sources

1. **NewsAPI** — Fetches articles by keyword/symbol, applies rate limiting
2. **Finviz** — Scrapes news headlines with rate limiting
3. **VADER** — Applies the VADER sentiment analyzer to article text

### Sentiment Pipeline

```
NewsAPI/Finviz → Raw articles
    → Deduplication (by URL/title)
    → Relevance scoring (keyword matching + ticker extraction)
    → VADER sentiment analysis
    → Weighted aggregation per symbol
    → Sentiment score: [-1.0, +1.0]
```

### Output

Each symbol gets a sentiment score between -1.0 (extremely bearish) and +1.0 (extremely bullish), weighted by article relevance and recency.

---

## 13. Market Intelligence

### Whale Tracker (`whale_tracker.py`)

Tracks large-wallet crypto movements. Calculates a "smart money score" based on:
- Large transaction volume
- Net flow direction (accumulation vs distribution)
- Wallet classification (smart money vs retail)

### Regime Detector (`regime_detector.py`)

Uses a **Hidden Markov Model** (GaussianHMM from hmmlearn) to classify the current market regime:

| Regime | Meaning |
|--------|---------|
| `TRENDING_UP` | Sustained upward movement |
| `TRENDING_DOWN` | Sustained downward movement |
| `SIDEWAYS` | Range-bound, mean-reverting |
| `VOLATILE` | High volatility, unpredictable |
| `UNKNOWN` | Insufficient data |

The regime feeds into the Council of Experts to boost agent weights.

### Correlation Manager (`correlation_manager.py`)

Computes a rolling-window correlation matrix across all tracked assets. Provides:

- `get_highly_correlated_pairs()` — Pairs above correlation threshold
- `get_diversification_score()` — Portfolio diversification metric
- `get_portfolio_correlation_risk()` — Aggregate correlation risk score

### Macro Sentiment (`macro_sentiment.py`)

Tracks macroeconomic indicators (interest rates, inflation, etc.) and converts them to a sentiment score weighted by `macro_sentiment.weight` in config.

---

## 14. Adaptive Retraining — adaptive_retraining.py

### When Models Degrade

The `ModelPerformanceMonitor` (in `monitoring_manager.py`) tracks model accuracy over time. If accuracy drops below `retrain_trigger_threshold` (default 0.80), it calls `trigger_system_retraining()`.

### Drift Detection (`DriftMetrics`)

| Metric | What It Measures |
|--------|-----------------|
| `feature_drift` | Statistical distribution shift in input features |
| `prediction_drift` | Shift in model output distribution |
| `concept_drift` | Shift in the relationship between features and targets |

### Retraining Pipeline

```
Accuracy drops below threshold
  → DriftMetrics computed
  → RetrainingConfig created
  → New model trained on recent data
  → A/B test against current model
  → If new model wins: promote (via ProbationManager)
  → If new model loses: discard, keep current
```

### Probation Manager (`probation_manager.py`)

Manages model lifecycle through probation periods:

- `enroll_model()` — New model starts on probation
- `update_performance()` — Track live performance
- `check_for_promotions()` — Promote models that exceed performance thresholds

Registry stored at `models/probation_registry.json`.

---

## 15. The Monitoring System

The monitoring system is a set of components in `monitoring_system/` that continuously collect metrics, generate alerts, and feed the real-time dashboard.

### Component Overview

```
monitoring_system/
├── monitoring_manager.py    # Core: monitors, alerts, DB, dashboard broadcast
├── monitoring_api.py         # Flask + SocketIO server (35+ endpoints)
├── execution_engine.py       # Paper trading engine (SQLite-backed)
├── dashboard.html            # Single-page real-time dashboard
├── component_integrations.py # Integration helpers
└── start_monitoring.py       # Standalone launcher
```

### Monitors

Each monitor extends `RealTimeMonitor` (base class) and runs on a configurable interval:

| Monitor | Interval | What It Emits | metric_type |
|---------|----------|---------------|-------------|
| `SystemHealthMonitor` | 15s | `cpu_usage`, `memory_usage`, `disk_usage`, `network_bytes_sent/recv`, `system_health` | `system` |
| `DataQualityMonitor` | 60s | `data_processing_freshness`, data availability metrics | `data_quality` |
| `ModelPerformanceMonitor` | 300s | `model_accuracy`, `model_accuracy_drop` | `performance` |
| `RiskMonitor` | 120s | `portfolio_var_1d`, `portfolio_var_5d`, `concentration_risk` | `risk` |
| `SignalMonitor` | 30s | Signal rate and accuracy | `signal` |
| `MarketDataStreamer` | Continuous | OHLC candle updates | `market_data` |
| `PortfolioManager` | 30s | `paper_portfolio_equity`, `paper_total_return` | `equity` |

### How Metrics Flow

```
Monitor.monitor()
  → MonitoringMetric(name, value, timestamp, metric_type, severity)
  → RealTimeMonitor.log_metric()
    → DatabaseManager (writes to metrics table)
    → All registered callbacks (broadcast_metrics)
      → SocketIO push (dashboard)
```

### Alert System (`AlertManager`)

- Creates alerts based on severity thresholds
- Supports escalation: `info` → `warning` → `critical` → `emergency`
- Notification channels: email, webhook, SMS (configurable)
- Alerts stored in `alerts` table with lifecycle: created → acknowledged → resolved

---

## 16. The Dashboard — dashboard.html

A 3,200-line single-page application using Bootstrap 5 + Chart.js + Lightweight Charts + Socket.IO.

### Page Layout

```
┌──────────────────────────────────────────────────────────┐
│ Navbar: Logo | Tabs | Connection Indicator | Theme Toggle│
├──────────────────────────────────────────────────────────┤
│ Health Strip: System | Market | Signals | Alerts | ...  │
├──────────────────────────────────────────────────────────┤
│ System Overview: System Health | Data Quality | Model    │
│                  Accuracy | Alerts                       │
├──────────────────────────────────────────────────────────┤
│ Portfolio / Risk: Equity | Daily P&L | Max Drawdown |Positions │
├──────────────────────────────────────────────────────────┤
│ Portfolio Equity Curve chart                              │
├───────────────────────────┬──────────────────────────────┤
│ Asset Analysis (candles)  │ AI Insights / Council Radar  │
├───────────────────────────┴──────────────────────────────┤
│ System Resources chart | Performance chart               │
├──────────────────────────┬───────────────────────────────┤
│ Alerts Panel             │ Monitoring Components Panel   │
├──────────────────────────┴───────────────────────────────┤
│ Signals Table | Rejected Signals                         │
└──────────────────────────────────────────────────────────┘
```

### Tabs

| Tab | Content |
|-----|---------|
| **Live Dashboard** | Real-time metrics, charts, alerts, components |
| **Paper Trading** | Active positions, trade history, P&L |
| **Backtesting Studio** | Strategy selection, parameter config, run backtests |
| **Settings** | Model config, monitoring thresholds, UI preferences |
| **Intelligence Hub** | Council radar chart, macro sentiment, whale tracking |
| **Reports** | Generated report viewing |

### Three Status Surfaces

The dashboard has three surfaces that show system status. They are now consolidated to use the same data sources:

#### 1. Top Health Strip (`loadHealthStrip()`)

| Pill | Data Source | Update Method |
|------|-----------|---------------|
| **System** | Components panel badge `#component-system-health` → `metric_type="system"` | Synced from Components panel via `syncHealthStripFromComponents()` |
| **Market** | `/api/monitoring/metrics?limit=5&name=data_processing_freshness` | Polled every 30s |
| **Signals** | Components panel badge `#component-signals` → `metric_type="signal"` | Synced from Components panel |
| **Alerts** | `/api/monitoring/summary` → `alert_summary` | Polled every 30s |
| **Webhook** | `/api/trading/journal?limit=1` | Polled every 30s |
| **Paper Trade** | `/api/trading/history?limit=1` | Polled every 30s |

#### 2. System Overview KPI Cards (`updateMetricDisplay()`)

| Card | DOM ID | Data Source | Update Method |
|------|--------|-----------|---------------|
| System Health | `#system-health-status` | Socket `metric` where `name="system_health"` | Real-time push |
| Data Quality | `#data-quality-status` | Socket `metric` where `name="data_processing_freshness"` | Real-time push |
| Model Accuracy | `#model-performance-status` | Socket `metric` where `name="model_accuracy"` | Real-time push |
| Alerts | `#active-alerts-count` | Server alert total from `/api/monitoring/summary` | 30s poll + real-time increment |

**Initial load**: `primeKPIs()` fetches the latest value for each KPI from `/api/monitoring/metrics?limit=1&name=<name>`.

#### 3. Monitoring Components Panel (`updateComponentStatus()`)

| Row | DOM ID | Data Source | Update Method |
|-----|--------|-----------|---------------|
| System Health | `#component-system-health` | Socket `metric` where `metric_type="system"` | Real-time push |
| Data Quality | `#component-data-quality` | Socket `metric` where `metric_type="data_quality"` or `"data"` | Real-time push |
| Model Performance | `#component-model-performance` | Socket `metric` where `metric_type="performance"` or `"model"` | Real-time push |
| Risk | `#component-risk` | Socket `metric` where `metric_type="risk"` | Real-time push |
| Signal Monitor | `#component-signals` | Socket `metric` where `metric_type="signal"` or `"signals"` | Real-time push |

**Initial load**: `loadComponentStatus()` fetches `/api/monitoring/metrics?limit=50`, finds latest per `metric_type`, and seeds all badges.

### Cross-Surface Consistency

The health strip "System" and "Signals" pills are **mirrored** from the Components panel badges via `syncHealthStripFromComponents()`. This function:

1. Reads the badge class (`badge-online`, `badge-warning`, `badge-critical`, `badge-offline`) from the Components panel
2. Translates to health-strip status classes
3. Writes to the corresponding pills

This is called:
- After `loadComponentStatus()` seeds the badges on page load
- After every `updateComponentStatus()` call (every live metric update)

---

## 17. The REST API — monitoring_api.py

A Flask + SocketIO server with 35+ endpoints serving the dashboard.

### Startup

```python
start_dashboard_only()
  → Lazy-init ComprehensiveMonitoringSystem
  → Inject SocketIO push callbacks into all monitors
  → Start _background_metric_push (polls DB every 5s)
  → Run Flask-SocketIO on port 5000
```

### Key Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/monitoring/summary` | GET | Overall monitoring summary (metrics + alerts) |
| `/api/monitoring/metrics` | GET | Filtered metrics query (type, name, hours, limit) |
| `/api/monitoring/alerts` | GET | Alert listing with filters |
| `/api/monitoring/alerts/<id>/acknowledge` | POST | Acknowledge an alert |
| `/api/monitoring/alerts/<id>/resolve` | POST | Resolve an alert |
| `/api/monitoring/signals` | GET | Recent trading signals |
| `/api/market/data/<symbol>` | GET | OHLC data for charts |
| `/api/market/insights/<symbol>` | GET | Multi-timeframe AI insights |
| `/api/trading/positions` | GET | Active paper positions |
| `/api/trading/history` | GET | Paper trade history |
| `/api/trading/stats` | GET | Portfolio statistics |
| `/api/trading/journal` | GET | Unified journal (signals + rejections + trades) |
| `/api/webhook/tradingview` | POST | TradingView webhook handler |
| `/api/backtest/run` | POST | Run a backtest |
| `/api/monitoring/rejected-signals` | GET | Rejected signal audit log |
| `/api/monitoring/council-state` | GET | Council-of-experts radar data |
| `/api/monitoring/components/status` | GET | Component health from system_health table |
| `/api/monitoring/export/data` | GET | CSV export of monitoring data |
| `/api/portfolio/frontier` | GET | Efficient frontier data |
| `/api/models/probation` | GET | Model probation status |
| `/api/voice/query` | GET | Natural language query |
| `/api/settings` | GET/POST | Read/write monitoring config |

### Background Metric Push (`_background_metric_push`)

Every 5 seconds:

1. Queries new rows from `metrics`, `system_health`, `risk_metrics`, `model_performance` tables since last watermark
2. Emits each row as a SocketIO `metric` event
3. Deduplicates using per-table watermarks (timestamp of last emitted row)

### Socket.IO Events

| Event | Direction | Data |
|-------|-----------|------|
| `metric` | Server → Client | `{type: 'metric', data: {name, value, timestamp, metric_type, severity, metadata}}` |
| `alert` | Server → Client | `{id, title, description, severity, category, timestamp}` |
| `trade_executed` | Server → Client | `{symbol, type, price, ...}` |
| `connect` | Bidirectional | Client connection established |
| `disconnect` | Bidirectional | Client disconnected |

---

## 18. Paper Trading — execution_engine.py

The `PaperTradingEngine` simulates realistic trading without real money.

### Key Features

- **Adaptive slippage model**: `slippage_bps = base_bps + impact_factor_bps * position_size_pct`
- **Commission**: Applied per trade
- **Stop-loss/take-profit**: Automatically enforced on `update_unrealized_pnl()`
- **Position tracking**: Full lifecycle from open to close

### Schema (SQLite tables in monitoring.db)

| Table | Purpose |
|-------|---------|
| `paper_positions` | Open positions with entry, stops, unrealized PnL |
| `paper_trades` | Completed trades with PnL |
| `paper_equity_history` | Equity snapshots over time |
| `trade_performance` | Win/loss tracking with confidence and signal strength |

### Trade Lifecycle

```
Signal approved by RiskManager
  → PaperTradingEngine.execute_signal()
    → Calculate slippage and commission
    → Open position in paper_positions
    → Record in paper_trades
  → PortfolioManager (every 30s)
    → update_unrealized_pnl()
      → Check stop-loss/take-profit
      → If hit: close position, record PnL
    → record_equity_snapshot()
      → Calculate total equity
      → Write to paper_equity_history
```

---

## 19. Backtesting — backtester.py

### Strategy Types

| Strategy | Parameters |
|----------|-----------|
| `SMA` | Fast/slow SMA periods |
| `MACD` | Fast/slow/signal periods |
| `Custom` | User-defined logic |
| `AISignalStrategy` | Uses FinSight AI signal generation |

### How It Works

1. Load historical data for symbol(s)
2. Create strategy instance with parameters
3. Iterate through data bar-by-bar
4. Strategy generates signals (BUY/SELL/HOLD)
5. PaperTradingEngine executes signals
6. Compute PerformanceMetrics (Sharpe, drawdown, win rate, etc.)
7. Return results via `/api/backtest/run`

---

## 20. Logging — logging_config.py

### Components

| Component | Purpose |
|-----------|---------|
| `StructuredFormatter` | JSON-formatted log entries |
| `ColoredFormatter` | Colorized console output |
| `ComponentLogger` | Per-component loggers with rotation |
| `setup_logging()` | Initialize logging system |

### Log Files

- `logs/finsight.log` — General log (10MB max, 5 backups)
- `logs/error.log` — Errors only
- `logs/performance.log` — Performance metrics
- `logs/signal_trace.log` — Signal component scores (when `--trace-signals` is enabled)

### Usage

```python
from logging_config import get_logger
logger = get_logger("MyComponent")
logger.info("Something happened")
```

---

## 21. The Database — monitoring.db

A single shared SQLite database at `data/monitoring.db` using WAL mode for concurrent access.

### Tables

| Table | Written By | Key Columns |
|-------|-----------|-------------|
| `metrics` | Monitors, main.py | `name, value, timestamp, metric_type, severity, metadata` |
| `alerts` | AlertManager | `id, title, description, severity, category, timestamp, acknowledged, resolved` |
| `system_health` | main.py `_persist_monitoring_snapshot()` | `component, status, timestamp, response_time, error_count` |
| `model_performance` | ModelPerformanceMonitor | `model_name, accuracy, precision, recall, f1_score, timestamp` |
| `risk_metrics` | RiskMonitor, main.py | `var_1d, var_5d, concentration_risk, portfolio_beta, timestamp` |
| `signal_performance` | SignalMonitor | `signal_type, confidence, actual_return, timestamp` |
| `paper_positions` | PaperTradingEngine | `symbol, side, quantity, entry_price, stop_loss, take_profit, status` |
| `paper_trades` | PaperTradingEngine | `symbol, side, entry_price, exit_price, quantity, pnl, commission, slippage` |
| `paper_equity_history` | PaperTradingEngine | `timestamp, equity, unrealized_pnl, realized_pnl` |
| `trade_performance` | PaperTradingEngine | `symbol, side, pnl_pct, confidence, signal_strength, timestamp` |

### Database Access

- All writes go through `DatabaseManager` (in `monitoring_manager.py`) or `PaperTradingEngine`
- `FileLock` ensures serialized SQLite writes from concurrent monitors
- WAL mode allows concurrent reads while writes are in progress
- The API reads directly from the database for REST endpoints
- SocketIO uses `_background_metric_push()` which reads new rows via watermark tracking

---

## 22. Data Flow: End-to-End

### Full Pipeline (monitor mode)

```
1. STARTUP
   main.py → SystemOrchestrator.initialize()
     → DataCollector, FeatureEngineer, MLTrainer, SignalGenerator,
       RiskManager, NewsAnalyzer, AdaptiveRetraining
   main.py → _start_dashboard()
     → Thread: monitoring_api.start_dashboard_only()
       → ComprehensiveMonitoringSystem (lazy)
       → Inject SocketIO callbacks into all monitors
       → Start _background_metric_push (5s cycle)
       → Flask-SocketIO on port 5000

2. DATA COLLECTION (every 60s)
   DataCollector.collect_data()
     → Binance/Yahoo/AlphaVantage API calls
     → Save raw CSVs to data/raw/

3. FEATURE ENGINEERING
   FeatureEngineer.process_dataset()
     → Technical indicators on raw data
     → Save to data/processed/features/

4. SIGNAL GENERATION (every monitoring_interval)
   SignalGenerator.generate_signals()
     → _calculate_technical_score()
     → _calculate_sentiment_score()
     → _calculate_ml_score()
     → Council of Experts (TrendAgent + MeanReversionAgent + VolatilityAgent)
     → ConsensusManager (regime-boosted weighted vote)
     → RiskManager.check_signal_risk()
     → If approved: PaperTradingEngine.execute_signal()

5. MONITORING (every 30s in monitor mode)
   SystemHealthMonitor (15s) → metric_type="system"
   DataQualityMonitor (60s) → metric_type="data_quality"
   ModelPerformanceMonitor (300s) → metric_type="performance"
   RiskMonitor (120s) → metric_type="risk"
   SignalMonitor (30s) → metric_type="signal"
   MarketDataStreamer (continuous) → metric_type="market_data"
   PortfolioManager (30s) → metric_type="equity"

   Each monitor:
     → log_metric() → DatabaseManager → metrics table
     → callback → SocketIO → Dashboard (real-time)

6. DASHBOARD (browser)
   Socket.IO connects
     → Real-time metric updates → Charts, KPIs, Components
     → Real-time alerts → Alert panel
   Polls (30s):
     → /api/monitoring/summary → Alert count
     → /api/monitoring/metrics → Market freshness
     → /api/trading/journal → Webhook status
     → /api/trading/history → Trade status
   On load:
     → loadComponentStatus() → Seed component badges
     → primeKPIs() → Seed KPI values
     → loadHistoricalData() → Seed chart data
     → syncHealthStripFromComponents() → Seed health pills
```

---

## 23. Dashboard Status Surfaces Explained

The dashboard has three surfaces that display overlapping-but-different views of system health. Here is exactly how each surface works and how they stay consistent.

### Surface 1: Top Health Strip

Located in the navbar, showing 6 pills: **System**, **Market**, **Signals**, **Alerts**, **Webhook**, **Paper Trade**.

| Pill | Where the data comes from | How it updates |
|------|---------------------------|---------------|
| System | Components panel badge `#component-system-health` | `syncHealthStripFromComponents()` called after every metric update |
| Market | `/api/monitoring/metrics?limit=5&name=data_processing_freshness` | Polled every 30s |
| Signals | Components panel badge `#component-signals` | `syncHealthStripFromComponents()` called after every metric update |
| Alerts | `/api/monitoring/summary` → `alert_summary` | Polled every 30s |
| Webhook | `/api/trading/journal?limit=1` | Polled every 30s |
| Paper Trade | `/api/trading/history?limit=1` | Polled every 30s |

**Key insight**: The System and Signals pills do NOT have their own data source. They mirror the Components panel badges. When a `metric_type="system"` or `metric_type="signal"` event arrives via Socket.IO, `updateComponentStatus()` updates the badge, then calls `syncHealthStripFromComponents()` which copies that state to the pill.

### Surface 2: System Overview Cards

Four KPI cards in the main content area:

| Card | DOM ID | Data Source |
|------|--------|-------------|
| System Health | `system-health-status` | Socket `metric` where `name="system_health"`, shows severity word (Healthy/Warning/Critical) |
| Data Quality | `data-quality-status` | Socket `metric` where `name="data_processing_freshness"`, shows category (Excellent/Good/Lagging) |
| Model Accuracy | `model-performance-status` | Socket `metric` where `name="model_accuracy"`, shows percentage |
| Alerts | `active-alerts-count` | Server-side total from `/api/monitoring/summary`, incremented/decremented by socket events |

**Initial load**: `primeKPIs()` fetches the latest value from `/api/monitoring/metrics?limit=1&name=<name>` for each KPI to avoid showing "--" on first load.

### Surface 3: Monitoring Components Panel

Five badge rows:

| Row | DOM ID | Data Source |
|-----|--------|-------------|
| System Health | `component-system-health` | Socket `metric` where `metric_type="system"`, badge shows severity (Online/Warning/Critical/Offline) |
| Data Quality | `component-data-quality` | Socket `metric` where `metric_type="data_quality"` or `"data"` |
| Model Performance | `component-model-performance` | Socket `metric` where `metric_type="performance"` or `"model"` |
| Risk | `component-risk` | Socket `metric` where `metric_type="risk"` |
| Signal Monitor | `component-signals` | Socket `metric` where `metric_type="signal"` or `"signals"` |

**Initial load**: `loadComponentStatus()` fetches `/api/monitoring/metrics?limit=50`, finds the latest metric per `metric_type`, and calls `updateComponentStatus()` for each.

**Severity mapping** (in `updateComponentStatus`):

| Socket severity | Badge class | Badge text |
|----------------|-------------|------------|
| `normal` | `badge-online` | Online |
| `info` | `badge-online` | Online |
| `online` | `badge-online` | Online |
| `warning` | `badge-warning` | Warning |
| `critical` | `badge-critical` | Critical |
| anything else | `badge-offline` | Offline |

---

## 24. How a Signal Travels Through the System

Here is the complete lifecycle of a trading signal, from market data to dashboard display:

```
Step 1: Market Data Arrives
  DataCollector fetches OHLCV from Binance/Yahoo
    → Saved to data/raw/binance_BTCUSDT_1h.csv

Step 2: Feature Engineering
  FeatureEngineer processes the raw data
    → Computes RSI, MACD, BB, EMA, etc.
    → Saves to data/processed/features/features_BTCUSDT_1h.csv

Step 3: Signal Generation
  SignalGenerator.generate_signals() is called
    → Technical score computed from indicators
    → Sentiment score loaded from news analysis
    → ML score from model prediction
    → Council of Experts votes:
        TrendAgent scores → weighted vote
        MeanReversionAgent scores → weighted vote
        VolatilityAgent scores → weighted vote
        ConsensusManager aggregates with regime boosts
    → Final signal: BUY/SELL with confidence, stop-loss, take-profit

Step 4: Risk Check
  RiskManager.check_signal_risk()
    → Evaluates position size, sector exposure, VaR
    → Returns RiskCheck (approved/rejected)
    → If rejected: logged to /api/monitoring/rejected-signals

Step 5: Paper Trading Execution
  PaperTradingEngine.execute_signal()
    → Calculates slippage: base_bps + impact_factor * position_pct
    → Calculates commission
    → Opens position in paper_positions table
    → Records trade in paper_trades table

Step 6: Monitoring
  SignalMonitor detects the new signal
    → Emits metric_type="signal" with confidence value
    → Emits alert if confidence is high

Step 7: Dashboard Display
  Socket.IO pushes to browser
    → Component badge "Signal Monitor" → "Online"
    → Health strip "Signals" pill → "OK"
    → Signals chart updates
    → Alert notification appears if high confidence

Step 8: Risk Monitoring
  RiskMonitor (every 120s)
    → Calculates portfolio VaR
    → Checks concentration limits
    → Updates risk_metrics table

Step 9: Periodic Updates
  PortfolioManager (every 30s)
    → update_unrealized_pnl(): checks stop-loss/take-profit
    → record_equity_snapshot(): writes to paper_equity_history
    → Emits metric_type="equity" with portfolio value
    → Dashboard equity chart updates in real-time
```

---

## 25. How the Dashboard Gets Real-Time Data

### Socket.IO Connection

```
Browser                                    Server
  │                                          │
  │  socket = io()                           │
  │  ──────────────────────────────────────► │  Connect
  │                                          │
  │  ◄──────────────────────────────────────  │  metric event
  │     {type:'metric', data:{...}}          │  (every monitor cycle)
  │                                          │
  │  ◄──────────────────────────────────────  │  alert event
  │     {id, title, severity, ...}            │  (on new alert)
  │                                          │
  │  ◄──────────────────────────────────────  │  trade_executed event
  │     {symbol, type, price, ...}           │  (on trade execution)
  │                                          │
  │  (every 5s, background push)             │
  │  ◄──────────────────────────────────────  │  metric event
  │     (watermark-gated DB replay)          │
```

### What Happens When a Metric Arrives

```javascript
// In the browser:
socket.on('metric', function(data) {
    handleNewMetric(data);
    // handleNewMetric calls:
    //   1. updateMetricDisplay(metric)  → Updates KPI cards
    //   2. updateCharts(metric)          → Updates chart data
    //   3. updateComponentStatus(type, severity)
    //        → Updates Components panel badge
    //        → Calls syncHealthStripFromComponents()
    //            → Updates health strip pills
});
```

### Fallback When Socket Disconnects

If Socket.IO disconnects, `updateDashboard()` polls `/api/monitoring/metrics?limit=50` every 10 seconds and replays new metrics through `handleNewMetric()`.

### Initial Page Load Sequence

```
1. loadInitialState()
   ├── loadHistoricalData()        ─→ /api/monitoring/metrics?limit=500 → Seed charts
   ├── loadSymbolData('BTCUSDT')   ─→ /api/market/data/BTCUSDT → Candle chart
   ├── loadRecentSignals()          ─→ /api/monitoring/signals?limit=8 → Signals table
   ├── loadTradeJournal()            ─→ /api/trading/journal → Journal table
   ├── loadHealthStrip()            ─→ Multiple API calls → Health strip
   ├── loadPortfolioRisk()          ─→ /api/trading/stats + positions → Portfolio card
   ├── primeKPIs()                  ─→ 3 API calls → KPI card values
   └── loadComponentStatus()        ─→ /api/monitoring/metrics?limit=50 → Component badges

2. Sync from initial load:
   loadComponentStatus()
     → updateComponentStatus(type, severity)
       → syncHealthStripFromComponents()     ─→ Health strip pills update

3. Then real-time updates flow via Socket.IO
```

---

## 26. Command-Line Reference

```
python main.py [OPTIONS]

OPTIONS:
  --mode {collect,analyze,trade,monitor,backtest,train}
                        Operation mode (default: monitor)
  --config PATH         Configuration file (default: config.json)
  --symbols SYM [SYM...]  Symbols to process (e.g., BTCUSDT ETHUSDT)
  --timeframes TF [TF...]  Timeframes (default: 1h 4h 1d)
  --initial-capital FLOAT  Starting capital (default: 100000)
  --max-position-size FLOAT  Max position as fraction (default: 0.1)
  --model-type {lstm,gru,bilstm,attention}  ML model (default: lstm)
  --sequence-length INT  Input window size (default: 60)
  --monitoring-interval INT  Seconds between monitoring cycles (default: 30)
  --collection-interval INT  Seconds between data collections (default: 60)
  --max-workers INT     Worker threads (default: 4)
  --log-level {DEBUG,INFO,WARNING,ERROR}  (default: INFO)
  --verbose, -v         Enable debug logging
  --test                Test mode (minimal operations)
  --dry-run             No actual trading operations
  --sentiment-off       Bypass sentiment analysis
  --trace-signals       Log signal component scores
  --disable-yahoo-finance  Disable Yahoo Finance
```

---

## 27. Troubleshooting

### Dashboard shows "unavailable" for System/Signals

**Cause**: The Component badges start as "Offline" until a metric with the matching `metric_type` arrives via Socket.IO. On fresh page load, `loadComponentStatus()` fixes this by seeding from `/api/monitoring/metrics?limit=50`.

**Fix**: Ensure at least one monitor cycle has run (SystemHealthMonitor runs every 15s). If monitors haven't started yet, the badges will correctly show "Offline" until data arrives.

### Dashboard shows "--" for KPI cards

**Cause**: `primeKPIs()` fetches from the metrics DB. If no metrics exist yet (fresh start), the cards show "--".

**Fix**: Wait for monitors to produce their first cycle (15-60s depending on monitor).

### No real-time updates on dashboard

**Cause**: Socket.IO disconnection. Check browser console for "Socket.IO Disconnected".

**Fix**: The page has a fallback that polls `/api/monitoring/metrics?limit=50` every 10 seconds when disconnected. If even that fails, check that the Flask server is running on port 5000.

### Charts not updating

**Cause**: Either Socket is disconnected or no new metrics are being pushed. The `_background_metric_push` only emits new rows (using watermarks).

**Fix**: Verify `data/monitoring.db` is receiving new rows. Check that monitors are running.

### "Checking..." in health strip

**Cause**: The initial API calls in `loadHealthStrip()` haven't completed yet.

**Fix**: Should resolve within seconds. If persistent, check browser network tab for failed API calls.

---

## 28. Glossary

| Term | Definition |
|------|-----------|
| **Council of Experts** | Multi-agent voting system that combines Trend, MeanReversion, and Volatility agents with regime-boosted weights |
| **metric_type** | Category of a monitoring metric: `system`, `data_quality`, `data`, `performance`, `model`, `risk`, `signal`, `equity`, `market_data` |
| **severity** | Alert/metric level: `normal`, `info`, `online`, `warning`, `critical` |
| **Paper Trading** | Simulated trading with configurable slippage and commission, no real money |
| **VaR** | Value at Risk — the maximum expected loss over a time period at a given confidence level |
| **Sharpe Ratio** | Risk-adjusted return metric: (return - risk_free_rate) / standard_deviation |
| **Kelly Criterion** | Position sizing formula that maximizes long-term growth rate |
| **ATR** | Average True Range — a volatility indicator |
| **HMM** | Hidden Markov Model — used for regime detection |
| **Socket.IO** | Real-time bidirectional event-based communication library |
| **WAL mode** | Write-Ahead Logging — SQLite journaling mode that allows concurrent reads during writes |
| **Watermark dedup** | Tracking the last-emitted timestamp per table to avoid re-emitting old data |
| **Regime Boost** | Multiplying an agent's weight based on the detected market regime |
| **Slippage** | The difference between expected price and actual fill price in paper trading |
| **Impact Factor** | Market impact cost scaling: `slippage_bps = base_bps + impact_factor * position_size_pct` |

---

*This document covers FinSight AI as of the current codebase version. For the latest API endpoints, see the API reference built into the dashboard at http://localhost:5000/ when the server is running.*