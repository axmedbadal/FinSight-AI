# Architecture

FinSight AI is a Python 3.10+ research and paper-trading platform. It ingests
crypto market data, engineers features, asks a council of 15 agents for
opinions, validates the consensus through a mandatory integrity gate, sizes the
trade with a risk engine, and records simulated fills in a portfolio ledger.
A Flask + Socket.IO dashboard reads the same database.

> **No live trading.** There is no exchange order-placement path in this
> repository. `trade` mode is a simulation and paper trading is the default.

## End-to-end data flow

```text
Binance REST / WebSocket            Yahoo Finance fallback        News & sentiment providers
        │                                   │                                  │
        └──────────────┬────────────────────┴──────────────────┬───────────────┘
                       ▼                                       ▼
                data_collector.py                       news_analyzer.py
                       │                                sentiment_providers.py
                       ▼
                feature_engineer.py  (OHLCV validation → 28+ indicator groups → feature frame)
                       │
                       ▼
     council_v2.CouncilOrchestrator  (15 agents, 4 committees)
        Technical  Execution  ML  Sentiment
                       │  weighted hierarchical consensus
                       ▼
     signal_integrity_gate.SignalIntegrityGate  (meta-labeler, regime permission,
        │                                        calibrated confidence, expiry)
        ├── rejected → signal_performance / rejection log (auditable)
        ▼
     risk_manager.RiskManager  (position sizing, VaR/CVaR, drawdown, circuit breakers)
        │
        ▼
     order_executor.py / monitoring_system/execution_engine.PaperTradingEngine
        │  simulated fills + fees + slippage
        ▼
     db_layer.py  (SQLite by default, TimescaleDB/PostgreSQL optional)
        │
        ├──► monitoring_system/monitoring_api.py  (REST + Socket.IO)
        │           └── dashboard (static HTML/JS/CSS, no CDN dependency)
        └──► report_writer.py / pair_report_generator.py
```

## Layered view

| Layer | Modules | Responsibility |
|:--|:--|:--|
| Entry points | `main.py`, `admin.py`, `demo_main.py`, `monitoring_system/monitoring_api.py` | CLI modes, admin tasks, dashboard server |
| Ingestion | `data_collector.py`, `ws_streamer.py`, `feed_health.py`, `slippage_model.py` | OHLCV acquisition, live streaming, feed health |
| Features | `feature_engineer.py`, `signal_preprocessor.py`, `regime_detector.py` | Indicators, normalisation, market regime |
| Intelligence | `council_v2.py`, `hierarchical_consensus_manager.py`, `dynamic_committee_weights.py`, `ensemble_diversity_tracker.py` | Agent orchestration and consensus |
| Validation | `signal_integrity_gate.py`, `meta_labeler.py`, `alpha_filters.py`, `conformal_prediction.py` | Signal acceptance and calibration |
| ML | `ml_trainer.py`, `heterogeneous_ensemble.py`, `shap_explainer.py`, `probation_manager.py` | Training, inference, explainability, promotion |
| Risk | `risk_manager.py`, `circuit_breakers.py`, `correlation_manager.py`, `portfolio_optimizer.py` | Sizing and capital protection |
| Execution | `order_executor.py`, `monitoring_system/execution_engine.py` | Paper order handling and ledger |
| Persistence | `db_layer.py`, `migrate_to_*.py` | Backend abstraction and migration |
| Presentation | `monitoring_system/` | REST API, Socket.IO, dashboard, reports |
| Operations | `logging_config.py`, `adaptive_retraining.py`, `performance_profiler.py`, `scripts/` | Logging, retraining, benchmarks, audits |

## Council of 15 agents

The council is implemented in `council_v2.py`. Each agent returns
`(signal, confidence)`. The orchestrator groups votes into committees, applies
per-pair strategy boosts from `config.json`, and aggregates with a weighted
hierarchical consensus. Agents have no network side effects during evaluation
and can be disabled independently; a failing agent contributes a neutral vote
instead of aborting the council.

| Committee | Weight | Agents |
|:--|:--:|:--|
| Technical | 1.0 | Momentum, MeanReversion, VolBreakout, Scalper, PatternRecog, Seasonality |
| Execution | 0.8 | SmartRouter, MarketMaker, TWAP, VWAP |
| ML | 0.9 | PairsTrading, DLAnalysis, DRL, AdaptiveGA |
| Sentiment | 0.6 | Sentiment |

Consensus output is a `CouncilSignal` containing direction, confidence,
per-agent contributions and committee breakdowns. Rejected signals carry a
reason, so the dashboard's Forensics view can explain every decision.

## Signal integrity gate

`signal_integrity_gate.py` is intentionally fail-closed. A signal must pass:

1. **Data freshness** — stale candles are rejected.
2. **Regime permission** — the current regime must allow the strategy.
3. **Meta-label probability** — XGBoost estimate of success must clear
   `meta_labeler.min_prob_success`.
4. **Walk-forward stability** — configurable stability check.
5. **Signal expiry** — a signal older than its lifetime is rejected.

Any exception inside the gate rejects the signal rather than allowing it
through.

## Risk and paper execution

`risk_manager.RiskManager.check_risk()` returns a `RiskCheck` with an
accept/reject decision, recommended size, risk score and explanation. It
enforces per-trade risk, portfolio exposure, maximum drawdown, daily loss and
consecutive-loss circuit breakers. Sizing defaults to fractional Kelly with
conservative floors and ATR-based stops.

Accepted orders go to the paper engine (`monitoring_system/execution_engine.py`
or `order_executor.py`), which applies commission and the adaptive slippage
model, then writes the position, trade and PnL to the ledger exactly once.

## Persistence

`db_layer.DatabaseManager` selects a backend at startup:

- `sqlite` — default; WAL mode and a 5 s busy timeout.
- `timescaledb` — via `asyncpg`; time-series tables become hypertables.

The dashboard uses a synchronous connection wrapper over the same backend.
See [DATABASE.md](DATABASE.md).

## Process model

- `python main.py monitor` starts the orchestrator loop and, on port 5000, a
  daemon dashboard thread.
- `python monitoring_system/monitoring_api.py` starts the dashboard standalone
  (useful for demo mode and frontend work).
- Background work is in-process threads; there is no Celery/Redis dependency.
- The Docker image runs `main.py monitor` as a non-root-capable Python process.

## Non-goals

- Real-money order execution or exchange API keys with trade permission.
- Distributed multi-host execution.
- Guaranteed profitability. Backtests and paper results are research outputs.
